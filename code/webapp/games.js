// Nexora Social — games (Phase 212 kept four; Phase 301 adds a
// fifth, Phase 337 a sixth, Phase 399 a seventh — Archery, Forest
// Drive, Runner Rush, Island Plane Landing, Highway Drive,
// Nexora Hole, BOTIXA).
// Pure client-side, no backend. The six games
// (Snake, Tetris, Breakout, Memory, Pong, Space Invaders,
// Minesweeper, Flappy, 2048, Pac-Man) were removed in Phase 212.
const GameRegistry = [];
function registerGame(def) { GameRegistry.push(def); }

// Phase 97 (audit): saved game progress belongs to ONE account,
// like the theme (Phase 96) — the old plain keys were shared by
// every Telegram account on the same phone, so a second account
// inherited the first account's Archery run and best scores. The
// old shared value is claimed once by the account signed in now.
function nxUid() {
  try {
    return (typeof me !== "undefined" && me && me.telegram_id)
      ? String(me.telegram_id) : "anon";
  } catch (e) { return "anon"; }
}
function nxGet(k) {
  try {
    const mine = localStorage.getItem(k + "_" + nxUid());
    if (mine !== null) return mine;
    if (nxUid() === "anon") return null;
    const legacy = localStorage.getItem(k);
    if (legacy !== null) {
      localStorage.setItem(k + "_" + nxUid(), legacy);
      localStorage.removeItem(k);
      return legacy;
    }
  } catch (e) { /* storage blocked */ }
  return null;
}
function nxSet(k, v) {
  try { localStorage.setItem(k + "_" + nxUid(), v); } catch (e) {}
}


// Phase 304: smooth sound + music choice for the two driving
// games (owner Dec 14: smooth sound, smooth music, user chooses
// original sound or music). One shared preference + engine;
// four built-in WebAudio music loops (original chord / melody
// patterns composed here, no copyrighted tracks). Phase 306:
// owner asked for a Kawasaki sound — the Original voice in BOTH
// games is now a synthesised superbike inline-4 (see driveRpm).
const DRIVE_TRACKS = [
  { id: "chill", name: "Chill Drive", bpm: 72, root: 220,
    wave: "triangle", tick: false,
    chords: [[0, 3, 7, 10], [-4, 0, 3, 7], [-9, -5, 0, 3], [-2, 2, 5, 9]],
    mel: [12, null, 15, null, 19, null, 15, null,
          12, null, 10, null, 12, null, null, null] },
  { id: "sunset", name: "Sunset Lo-fi", bpm: 66, root: 196,
    wave: "sine", tick: true,
    chords: [[0, 4, 7, 11], [-3, 0, 4, 7], [-8, -4, 0, 3], [-5, -1, 2, 5]],
    mel: [12, null, null, 11, null, 7, null, null,
          9, null, null, 7, null, 4, null, null] },
  { id: "night", name: "Night Cruise", bpm: 84, root: 174.61,
    wave: "triangle", tick: false,
    chords: [[0, 3, 7, 10], [-2, 2, 5, 8], [-4, 0, 3, 7], [-7, -3, 0, 3]],
    mel: [12, null, null, 15, null, null, 19, null,
          15, null, 12, null, 10, null, null, null] },
  { id: "happy", name: "Happy Road", bpm: 96, root: 261.63,
    wave: "triangle", tick: true,
    chords: [[0, 4, 7, 11], [5, 9, 12, 16], [7, 11, 14, 17], [0, 4, 7, 11]],
    mel: [12, null, 16, null, 19, null, 16, null,
          14, null, 12, null, 16, null, 12, null] },
  // Phase 307: phonk-style drift track (owner reference video:
  // BMW drift with phonk music) — dark minor cowbell melody,
  // composed here, no copyrighted track.
  { id: "phonk", name: "Phonk Drift", bpm: 128, root: 146.83,
    wave: "square", tick: true,
    chords: [[0, 3, 7, 10], [0, 3, 7, 10], [-2, 2, 5, 8], [-4, 0, 3, 7]],
    mel: [24, null, 22, 24, null, 19, null, 22,
          24, null, 27, 24, 22, null, 19, null] },
];
const DRIVE_MODES = ["original", "music", "both", "off"];
// Phase 307: selectable horn tones (owner reference video:
// many car horns) — dual-tone WebAudio horns, selectable in the
// sound menu with a preview honk. No brand samples.
const HORN_TONES = [
  { id: "classic", name: "Classic Horn", freqs: [400, 500] },
  { id: "sport", name: "Sport Horn", freqs: [440, 554] },
  { id: "truck", name: "Truck Horn", freqs: [220, 277] },
  { id: "melody", name: "Melody Horn", freqs: [523, 659, 784] },
];
function hornTone(id) {
  return HORN_TONES.find((t) => t.id === id) || HORN_TONES[0];
}
const HORN_COOLDOWN_MS = 900;
const HORN_RANGE = 55;
function hornReady(lastMs, nowMs) {
  return nowMs - (Number(lastMs) || 0) >= HORN_COOLDOWN_MS;
}
// Traffic ahead in the player's path gives side (owner: horn
// dile gari side dibe). Pure so the harness can prove it.
function hornShouldYield(dz, latGap) {
  return dz > 2 && dz < HORN_RANGE && Math.abs(latGap) < 3.4;
}
function hornYieldTarget(playerLat, vehLat, minLat, maxLat) {
  const side = vehLat >= playerLat ? 1 : -1;
  return Math.max(minLat, Math.min(maxLat, vehLat + side * 3.0));
}
// Drift (Phase 307, owner reference: BMW drift): holding drift
// while steering at speed slides the rear and scores points;
// banked points pay coins when the drift ends.
function driftRate(kmh, steerAbs, active) {
  if (!active || kmh < 55 || steerAbs < 0.3) return 0;
  return kmh * steerAbs * 0.9;
}
function driftCoinsFor(points) {
  return Math.floor(Math.max(0, Number(points) || 0) / 60);
}
// Loading veil watchdog (Phase 307): lift after first frame,
// offer retry if no frame renders within 6s.
function veilAction(frames, elapsedMs) {
  if (frames > 0) return "lift";
  return elapsedMs > 6000 ? "retry" : "wait";
}
function drivePrefSanitize(raw, legacyMuted) {
  let p = null;
  try { p = typeof raw === "string" ? JSON.parse(raw) : raw; } catch (e) {}
  if (!p || typeof p !== "object") p = {};
  const mode = DRIVE_MODES.indexOf(p.mode) >= 0 ? p.mode
    : (legacyMuted ? "off" : "both");
  const track = DRIVE_TRACKS.some((t) => t.id === p.track) ? p.track : "chill";
  let vol = Number(p.vol);
  if (!Number.isFinite(vol)) vol = 0.7;
  vol = Math.max(0, Math.min(1, vol));
  const horn = HORN_TONES.some((t) => t.id === p.horn) ? p.horn : "classic";
  return { mode, track, vol, horn };
}
function drivePrefSave(p) {
  nxSet("nx_drive_audio", JSON.stringify(p));
  // Keep the Phase 301/302 mute keys mirrored so nothing else
  // that reads them disagrees with the shared preference.
  nxSet("nx_forestdrive_muted", p.mode === "off" ? "1" : "0");
  nxSet("nx_highway_muted", p.mode === "off" ? "1" : "0");
}
function drivePrefLoad() {
  const raw = nxGet("nx_drive_audio");
  const legacy = nxGet("nx_forestdrive_muted") === "1" ||
                 nxGet("nx_highway_muted") === "1";
  const pref = drivePrefSanitize(raw, legacy && !raw);
  if (!raw) drivePrefSave(pref);  // migrate old mute, keep it muted
  return pref;
}
// Phase 306: Kawasaki-style superbike inline-4 voice, synthesised
// in WebAudio (no copyrighted sample): six gears, RPM climbs in
// each gear and drops on the shift, fundamental screams upward.
const DRIVE_GEARS = [0, 0.16, 0.32, 0.48, 0.64, 0.8, 1];
function driveRpm(norm) {
  const n = Math.max(0, Math.min(1, Number(norm) || 0));
  let gear = 0;
  while (gear < 5 && n >= DRIVE_GEARS[gear + 1]) gear++;
  const lo = DRIVE_GEARS[gear], hi = DRIVE_GEARS[gear + 1];
  const frac = Math.max(0, Math.min(1, (n - lo) / (hi - lo)));
  return { gear: gear + 1, rpm: 0.3 + frac * 0.7 };
}
function drivePitch(kind, norm) {
  const r = driveRpm(norm).rpm;
  return Math.round(70 + Math.pow(r, 1.35) * 520);
}
function driveModeGains(mode) {
  if (mode === "original") return { engine: 1, music: 0 };
  if (mode === "music") return { engine: 0, music: 1 };
  if (mode === "both") return { engine: 0.55, music: 0.8 };
  return { engine: 0, music: 0 };
}

// Phase 364 SND364: layered procedural sound (same method as
// the Phase 363 graphics list, applied to audio). No samples,
// no copyrighted audio, no cheap beeps: every layer is shaped
// noise / harmonic stacks through filters, a generated-impulse
// convolver (space), StereoPanner (spatial) and a compressor.
// Layers: exhaust breath, tyre/road roar, drift screech, rain
// patter, night ambience (cricket pulse + low air), wind.
// Dynamic with speed/gas/drift/rain/night; quality governor
// sheds rain/night/reverb first when FPS drops (like gfx363
// items 7/8/10), engine+tyre always stay. Mute = existing
// sound menu Off mode + volume.
function snd364Tier(fps, cur) {
  const c = Math.max(0, Math.min(3, cur | 0));
  if (!Number.isFinite(fps) || fps <= 0) return c;
  if (fps < 24) return 3;
  if (fps < 32) return Math.max(c, 2);
  if (fps < 45) return Math.max(c, 1);
  if (fps > 58 && c > 0) return c - 1;
  return c;
}
function snd364Mix(o) {
  const n = Math.max(0, Math.min(1, Number(o.norm) || 0));
  const rpm = Math.max(0, Math.min(1, Number(o.rpm) || 0));
  const drift = o.drift ? 1 : 0;
  const rain = Math.max(0, Math.min(1, Number(o.rain) || 0));
  const night = Math.max(0, Math.min(1, Number(o.night) || 0));
  const tier = Math.max(0, Math.min(3, o.tier | 0));
  const eng = o.engine ? 1 : 0;
  return {
    exhaust: eng * (0.010 + rpm * 0.030 + (o.gas ? 0.012 : 0)),
    tyre: eng * n * n * 0.055,
    drift: eng * drift * Math.min(1, n * 1.6) * 0.050,
    rain: tier >= 1 ? 0 : eng * rain * 0.045,
    night: tier >= 2 ? 0 : eng * night * (1 - n * 0.7) * 0.020,
    reverb: tier >= 1 ? 0 : 0.16,
    pan: Math.max(-0.7, Math.min(0.7, (Number(o.steer) || 0) * 0.55)),
  };
}
function createDriveAudio(kind) {
  let pref = drivePrefLoad();
  let ctx = null, master = null, engineGain = null, musicGain = null;
  let windGain = null, lp = null, oscs = [], noiseBuf = null;
  let schedTimer = 0, stepIdx = 0, nextStep = 0, curNorm = 0, curGas = false;
  let curGear = 1, formant = null;
  let snd = null, scene = { drift: false, rain: 0, night: 0,
    steer: 0, fps: 60 }, sndTier = 0;
  let chipBtn = null, menuEl = null, stopped = false;
  const track = () => DRIVE_TRACKS.find((t) => t.id === pref.track) ||
                      DRIVE_TRACKS[0];
  const icon = () => pref.mode === "off" ? "🔇"
    : pref.mode === "music" ? "🎵" : "🔊";
  function refreshChip() { if (chipBtn) chipBtn.textContent = icon(); }
  function note(freq, t0, dur, peak, wave, dest) {
    const o = ctx.createOscillator(), gn = ctx.createGain();
    o.type = wave;
    o.frequency.value = freq;
    gn.gain.setValueAtTime(0.0001, t0);
    gn.gain.exponentialRampToValueAtTime(Math.max(peak, 0.0002), t0 + 0.03);
    gn.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
    o.connect(gn); gn.connect(dest || musicGain);
    o.start(t0); o.stop(t0 + dur + 0.05);
  }
  function scheduleStep(step, t0) {
    const tr = track();
    const bar = Math.floor(step / 8) % tr.chords.length;
    const chord = tr.chords[bar];
    const semi = (s) => tr.root * Math.pow(2, s / 12);
    if (step % 8 === 0) {
      const barDur = (60 / tr.bpm) * 4;
      chord.forEach((s) => {
        const o = ctx.createOscillator(), gn = ctx.createGain();
        o.type = tr.wave;
        o.frequency.value = semi(s);
        o.detune.value = (s % 3) * 3 - 3;
        gn.gain.setValueAtTime(0.0001, t0);
        gn.gain.exponentialRampToValueAtTime(0.045, t0 + barDur * 0.3);
        gn.gain.exponentialRampToValueAtTime(0.0001, t0 + barDur);
        o.connect(gn); gn.connect(musicGain);
        o.start(t0); o.stop(t0 + barDur + 0.05);
      });
      note(semi(chord[0] - 12), t0, barDur * 0.9, 0.09, "sine");
    }
    const m = tr.mel[step % 16];
    if (m !== null && m !== undefined)
      note(semi(m), t0, (60 / tr.bpm) * 0.9, 0.07, tr.wave);
    if (tr.tick && step % 2 === 1 && noiseBuf) {
      const src = ctx.createBufferSource(), hp = ctx.createBiquadFilter();
      const gn = ctx.createGain();
      src.buffer = noiseBuf;
      hp.type = "highpass"; hp.frequency.value = 6000;
      gn.gain.setValueAtTime(0.012, t0);
      gn.gain.exponentialRampToValueAtTime(0.0001, t0 + 0.05);
      src.connect(hp); hp.connect(gn); gn.connect(musicGain);
      src.start(t0); src.stop(t0 + 0.07);
    }
  }
  function schedulerTick() {
    if (!ctx || stopped) return;
    const stepDur = 60 / track().bpm / 2;
    if (nextStep < ctx.currentTime) nextStep = ctx.currentTime + 0.06;
    while (nextStep < ctx.currentTime + 0.7) {
      scheduleStep(stepIdx, nextStep);
      stepIdx += 1;
      nextStep += stepDur;
    }
  }
  function applyPref() {
    refreshChip();
    if (!ctx) return;
    const t = ctx.currentTime, gains = driveModeGains(pref.mode);
    master.gain.setTargetAtTime(pref.vol * 0.9, t, 0.05);
    musicGain.gain.setTargetAtTime(gains.music * 0.55, t, 0.1);
    setSpeed(curNorm, curGas);
    if (gains.music > 0 && !schedTimer) {
      stepIdx = 0;
      nextStep = ctx.currentTime + 0.08;
      schedTimer = setInterval(schedulerTick, 200);
      schedulerTick();
    } else if (gains.music === 0 && schedTimer) {
      clearInterval(schedTimer);
      schedTimer = 0;
    }
  }
  function ensure() {
    if (stopped) return;
    try {
      if (!ctx) {
        const AC = window.AudioContext || window.webkitAudioContext;
        if (!AC) return;
        ctx = new AC();
        master = ctx.createGain();
        const comp = ctx.createDynamicsCompressor();
        comp.threshold.value = -18; comp.ratio.value = 6;
        master.connect(comp); comp.connect(ctx.destination);
        engineGain = ctx.createGain(); engineGain.gain.value = 0;
        engineGain.connect(master);
        musicGain = ctx.createGain(); musicGain.gain.value = 0;
        musicGain.connect(master);
        // Inline-4 stack: fundamental saw + detuned twin, square
        // 2nd/3rd harmonics, sub sine; formant bandpass + lowpass
        // open with RPM for the superbike scream.
        formant = ctx.createBiquadFilter();
        formant.type = "bandpass";
        formant.frequency.value = 900;
        formant.Q.value = 0.9;
        formant.connect(engineGain);
        lp = ctx.createBiquadFilter();
        lp.type = "lowpass";
        lp.frequency.value = 1400;
        lp.connect(formant);
        const layers = [["sawtooth", 1, 0.3, 0], ["sawtooth", 1, 0.18, 7],
                        ["square", 2, 0.13, -4], ["sawtooth", 3, 0.06, 3],
                        ["sine", 0.5, 0.4, 0], ["triangle", 4, 0.03, 0]];
        oscs = layers.map(([wave, mul, amp, det]) => {
          const o = ctx.createOscillator(), gn = ctx.createGain();
          o.type = wave;
          o.frequency.value = drivePitch(kind, 0) * mul;
          if (o.detune) o.detune.value = det;
          gn.gain.value = amp;
          o.connect(gn); gn.connect(lp);
          o.start();
          return { o, mul };
        });
        noiseBuf = ctx.createBuffer(1, ctx.sampleRate, ctx.sampleRate);
        const data = noiseBuf.getChannelData(0);
        let last = 0;
        for (let i = 0; i < data.length; i++) {
          const white = Math.random() * 2 - 1;
          last = last * 0.72 + white * 0.28;  // softened, no harsh hiss
          data[i] = last * 1.8;
        }
        const noise = ctx.createBufferSource();
        noise.buffer = noiseBuf;
        noise.loop = true;
        const bp = ctx.createBiquadFilter();
        bp.type = "bandpass"; bp.frequency.value = 620; bp.Q.value = 0.5;
        windGain = ctx.createGain(); windGain.gain.value = 0;
        noise.connect(bp); bp.connect(windGain); windGain.connect(master);
        noise.start();
        // SND364 layers: shaped-noise sources, spatial panner,
        // generated-impulse convolver reverb send.
        const mkNoise = (type, freq, q) => {
          const src = ctx.createBufferSource();
          src.buffer = noiseBuf; src.loop = true;
          src.playbackRate.value = 0.7 + Math.random() * 0.6;
          const f = ctx.createBiquadFilter();
          f.type = type; f.frequency.value = freq; f.Q.value = q;
          const g = ctx.createGain(); g.gain.value = 0;
          src.connect(f); f.connect(g); g.connect(master);
          src.start();
          return { f, g };
        };
        const pan = ctx.createStereoPanner
          ? ctx.createStereoPanner() : null;
        if (pan) pan.connect(master);
        const driftL = mkNoise("bandpass", 2400, 7);
        if (pan) { driftL.g.disconnect(); driftL.g.connect(pan); }
        const rev = ctx.createConvolver();
        const irLen = Math.floor(ctx.sampleRate * 1.4);
        const ir = ctx.createBuffer(2, irLen, ctx.sampleRate);
        for (let ch = 0; ch < 2; ch++) {
          const d = ir.getChannelData(ch);
          for (let i = 0; i < irLen; i++)
            d[i] = (Math.random() * 2 - 1) *
              Math.pow(1 - i / irLen, 2.6);
        }
        rev.buffer = ir;
        const revGain = ctx.createGain(); revGain.gain.value = 0.16;
        rev.connect(revGain); revGain.connect(master);
        engineGain.connect(rev);
        // Night crickets: pulsed high sine, gain follows scene.
        const cricket = ctx.createOscillator();
        cricket.type = "sine"; cricket.frequency.value = 4300;
        const cricketGain = ctx.createGain(); cricketGain.gain.value = 0;
        const lfo = ctx.createOscillator();
        lfo.type = "square"; lfo.frequency.value = 13;
        const lfoGain = ctx.createGain(); lfoGain.gain.value = 0.5;
        const lfoBase = ctx.createConstantSource
          ? ctx.createConstantSource() : null;
        if (lfoBase) {
          lfoBase.offset.value = 0.5;
          lfo.connect(lfoGain); lfoGain.connect(cricketGain.gain);
          lfoBase.connect(cricketGain.gain);
          cricket.connect(cricketGain); cricketGain.connect(master);
          cricket.start(); lfo.start(); lfoBase.start();
        }
        snd = {
          exhaust: mkNoise("bandpass", 480, 0.8),
          tyre: mkNoise("lowpass", 700, 0.4),
          drift: driftL,
          rain: mkNoise("highpass", 3800, 0.3),
          nightAir: mkNoise("lowpass", 320, 0.3),
          cricketGain: lfoBase ? cricketGain : null,
          cricketBase: lfoBase, cricketLfo: lfoGain,
          revGain, pan,
        };
      }
      if (ctx.state === "suspended") ctx.resume();
      applyPref();
    } catch (e) { /* audio unavailable: game stays silent */ }
  }
  function setSpeed(norm, gas) {
    curNorm = Math.max(0, Math.min(1, Number(norm) || 0));
    curGas = !!gas;
    if (!ctx) return;
    const t = ctx.currentTime, gains = driveModeGains(pref.mode);
    const rr = driveRpm(curNorm);
    const f = drivePitch(kind, curNorm) * (curGas ? 1.05 : 1);
    // setTargetAtTime glides every change: smooth, no zipper steps.
    // Gear shift: quick pitch drop + tiny gain dip, then scream up.
    const shifted = rr.gear !== curGear;
    curGear = rr.gear;
    oscs.forEach(({ o, mul }) =>
      o.frequency.setTargetAtTime(f * mul, t, shifted ? 0.035 : 0.07));
    lp.frequency.setTargetAtTime(900 + rr.rpm * 3400, t, 0.08);
    if (formant) formant.frequency.setTargetAtTime(
      700 + rr.rpm * 2600, t, 0.08);
    engineGain.gain.setTargetAtTime(
      gains.engine * (0.026 + rr.rpm * 0.062 + (curGas ? 0.016 : 0)) *
        (shifted ? 0.55 : 1), t, shifted ? 0.02 : 0.09);
    windGain.gain.setTargetAtTime(
      gains.engine * curNorm * curNorm * 0.045, t, 0.15);
    applySnd364(rr.rpm);
  }
  function applySnd364(rpm) {
    if (!ctx || !snd) return;
    const t = ctx.currentTime;
    sndTier = snd364Tier(scene.fps, sndTier);
    const m = snd364Mix({ norm: curNorm, rpm: rpm || 0,
      gas: curGas, drift: scene.drift, rain: scene.rain,
      night: scene.night, steer: scene.steer, tier: sndTier,
      engine: driveModeGains(pref.mode).engine > 0 });
    snd.exhaust.g.gain.setTargetAtTime(m.exhaust, t, 0.09);
    snd.exhaust.f.frequency.setTargetAtTime(
      320 + (rpm || 0) * 900, t, 0.09);
    snd.tyre.g.gain.setTargetAtTime(m.tyre, t, 0.15);
    snd.drift.g.gain.setTargetAtTime(m.drift, t, 0.06);
    snd.drift.f.frequency.setTargetAtTime(
      2100 + curNorm * 900, t, 0.08);
    snd.rain.g.gain.setTargetAtTime(m.rain, t, 0.3);
    snd.nightAir.g.gain.setTargetAtTime(m.night, t, 0.4);
    if (snd.cricketBase) {
      const amp = m.night * 0.35;
      snd.cricketBase.offset.setTargetAtTime(amp / 2, t, 0.4);
      snd.cricketLfo.gain.setTargetAtTime(amp / 2, t, 0.4);
    }
    snd.revGain.gain.setTargetAtTime(m.reverb, t, 0.2);
    if (snd.pan) snd.pan.pan.setTargetAtTime(m.pan, t, 0.08);
  }
  function setScene(s) {
    if (s) scene = { ...scene, ...s };
    if (ctx) applySnd364(driveRpm(curNorm).rpm);
  }
  function event(name) {
    if (!ctx || stopped) return;
    if (name === "horn") {
      // Dual-tone horn; sounds in every mode except Off.
      if (pref.mode === "off") return;
      try {
        const t = ctx.currentTime;
        const tone = hornTone(pref.horn);
        const lp2 = ctx.createBiquadFilter();
        lp2.type = "lowpass"; lp2.frequency.value = 2600;
        lp2.connect(master);
        tone.freqs.forEach((f, i) => {
          const t0 = t + (tone.freqs.length > 2 ? i * 0.16 : 0);
          [f, f * 2].forEach((ff, j) => {
            const o = ctx.createOscillator(), gn = ctx.createGain();
            o.type = j ? "triangle" : "square";
            o.frequency.value = ff;
            gn.gain.setValueAtTime(0.0001, t0);
            gn.gain.exponentialRampToValueAtTime(j ? 0.03 : 0.085, t0 + 0.02);
            gn.gain.setValueAtTime(j ? 0.03 : 0.085, t0 + 0.34);
            gn.gain.exponentialRampToValueAtTime(0.0001, t0 + 0.46);
            o.connect(gn); gn.connect(lp2);
            o.start(t0); o.stop(t0 + 0.5);
          });
        });
      } catch (e) {}
      return;
    }
    if (pref.mode !== "original" && pref.mode !== "both") return;
    try {
      const t = ctx.currentTime;
      if (name === "thud") {
        const o = ctx.createOscillator(), gn = ctx.createGain();
        o.type = "sine";
        o.frequency.setValueAtTime(110, t);
        o.frequency.exponentialRampToValueAtTime(42, t + 0.18);
        gn.gain.setValueAtTime(0.18, t);
        gn.gain.exponentialRampToValueAtTime(0.0001, t + 0.2);
        o.connect(gn); gn.connect(master);
        o.start(t); o.stop(t + 0.22);
        return;
      }
      const notes = name === "big" ? [659, 784, 988, 1319]
        : name === "welcome" ? [523, 784] : [659, 880];
      notes.forEach((f, i) =>
        note(f, t + i * 0.13, 0.36, 0.1, "sine", master));
    } catch (e) {}
  }
  function menu(wrap, btn) {
    chipBtn = btn;
    refreshChip();
    menuEl = document.createElement("div");
    menuEl.className = "drv-sound-menu";
    menuEl.hidden = true;
    const title = document.createElement("div");
    title.className = "drv-sound-title";
    title.textContent = "🎵 Sound";
    menuEl.appendChild(title);
    const modeRow = document.createElement("div");
    modeRow.className = "drv-sound-row";
    const modeBtns = {};
    [["original", "Original"], ["music", "Music"],
     ["both", "Both"], ["off", "Off"]].forEach(([mode, label]) => {
      const b = document.createElement("button");
      b.className = "drv-sound-opt";
      b.textContent = label;
      b.onclick = () => {
        pref.mode = mode;
        drivePrefSave(pref);
        ensure();
        applyPref();
        refreshMenu();
      };
      modeBtns[mode] = b;
      modeRow.appendChild(b);
    });
    menuEl.appendChild(modeRow);
    const trackTitle = document.createElement("div");
    trackTitle.className = "drv-sound-sub";
    trackTitle.textContent = "Music track";
    menuEl.appendChild(trackTitle);
    const trackRow = document.createElement("div");
    trackRow.className = "drv-sound-row drv-sound-tracks";
    const trackBtns = {};
    DRIVE_TRACKS.forEach((tr) => {
      const b = document.createElement("button");
      b.className = "drv-sound-opt";
      b.textContent = tr.name;
      b.onclick = () => {
        pref.track = tr.id;
        if (pref.mode === "original" || pref.mode === "off")
          pref.mode = "music";
        drivePrefSave(pref);
        ensure();
        stepIdx = 0;
        if (ctx) nextStep = ctx.currentTime + 0.08;
        applyPref();
        refreshMenu();
      };
      trackBtns[tr.id] = b;
      trackRow.appendChild(b);
    });
    menuEl.appendChild(trackRow);
    const hornTitle = document.createElement("div");
    hornTitle.className = "drv-sound-sub";
    hornTitle.textContent = "📯 Horn tone";
    menuEl.appendChild(hornTitle);
    const hornRow = document.createElement("div");
    hornRow.className = "drv-sound-row drv-sound-tracks";
    const hornBtns = {};
    HORN_TONES.forEach((tone) => {
      const b = document.createElement("button");
      b.className = "drv-sound-opt";
      b.textContent = tone.name;
      b.onclick = () => {
        pref.horn = tone.id;
        drivePrefSave(pref);
        ensure();
        event("horn");  // preview honk
        refreshMenu();
      };
      hornBtns[tone.id] = b;
      hornRow.appendChild(b);
    });
    menuEl.appendChild(hornRow);
    const volRow = document.createElement("div");
    volRow.className = "drv-sound-vol";
    const volLabel = document.createElement("span");
    volLabel.textContent = "Volume";
    const vol = document.createElement("input");
    vol.type = "range";
    vol.min = "0"; vol.max = "100";
    vol.value = String(Math.round(pref.vol * 100));
    vol.oninput = () => {
      pref.vol = Math.max(0, Math.min(1, Number(vol.value) / 100));
      drivePrefSave(pref);
      ensure();
      applyPref();
    };
    volRow.append(volLabel, vol);
    menuEl.appendChild(volRow);
    function refreshMenu() {
      DRIVE_MODES.forEach((mode) =>
        modeBtns[mode].classList.toggle("on", pref.mode === mode));
      DRIVE_TRACKS.forEach((tr) =>
        trackBtns[tr.id].classList.toggle("on", pref.track === tr.id));
      HORN_TONES.forEach((tone) =>
        hornBtns[tone.id].classList.toggle("on", pref.horn === tone.id));
      vol.value = String(Math.round(pref.vol * 100));
      refreshChip();
    }
    refreshMenu();
    wrap.appendChild(menuEl);
    btn.onclick = () => {
      ensure();
      menuEl.hidden = !menuEl.hidden;
      if (!menuEl.hidden) refreshMenu();
    };
    return menuEl;
  }
  return {
    ensure, setSpeed, setScene, event, menu,
    sndState: () => ({ tier: sndTier, scene: { ...scene } }),
    pref: () => ({ ...pref }),
    suspend: () => { if (ctx && ctx.state === "running") ctx.suspend(); },
    resume: () => { if (ctx && !stopped && ctx.state === "suspended") ctx.resume(); },
    stop: () => {
      stopped = true;
      if (schedTimer) { clearInterval(schedTimer); schedTimer = 0; }
      if (ctx) { try { ctx.close(); } catch (e) {} ctx = null; }
    },
  };
}
// --- end Phase 304 drive audio ---

// --- Phase 306: shared driving helpers (people/mission/nitro) ---
// Animated low-poly roadside people (owner: nobody by the roads,
// shops or offices). matFn(color) supplies each game's material.
const PEOPLE_SHIRTS = [0xE5484D, 0x2F7FBF, 0x22A06B, 0xF59E0B, 0x8B5CF6,
  0xEC4899, 0xF4F7F9, 0x0E7490, 0xE86A17, 0x334155];
const PEOPLE_SKIN = [0xF1C27D, 0xE0AC69, 0xC68642, 0x8D5524, 0xFFDBAC];
const PEOPLE_PANTS = [0x2B3A4A, 0x4A3728, 0x374151, 0x1E3A5F, 0x6B7280];
function makePerson(matFn, seed) {
  const g = new THREE.Group();
  const pick = (arr, s) => arr[Math.floor(Math.abs(s) * arr.length) % arr.length];
  const shirt = matFn(pick(PEOPLE_SHIRTS, seed));
  const pants = matFn(pick(PEOPLE_PANTS, seed * 3.7));
  const skin = matFn(pick(PEOPLE_SKIN, seed * 7.1));
  const box = (w, h, d) => new THREE.BoxGeometry(w, h, d);
  const torso = new THREE.Mesh(box(0.42, 0.62, 0.24), shirt);
  torso.position.y = 1.08;
  torso.castShadow = true;
  g.add(torso);
  const head = new THREE.Mesh(new THREE.SphereGeometry(0.17, 10, 8), skin);
  head.position.y = 1.58;
  head.castShadow = true;
  g.add(head);
  const hair = new THREE.Mesh(box(0.34, 0.14, 0.34), matFn(0x2B2118));
  hair.position.y = 1.72;
  g.add(hair);
  if (seed % 1 > 0.72) {  // some wear a cap
    const cap = new THREE.Mesh(box(0.38, 0.08, 0.38),
      matFn(pick(PEOPLE_SHIRTS, seed * 5.3)));
    cap.position.y = 1.8;
    g.add(cap);
    const brim = new THREE.Mesh(box(0.34, 0.04, 0.24), cap.material);
    brim.position.set(0, 1.76, 0.28);
    g.add(brim);
  }
  const limb = (x, y, len, material, w) => {
    const pivot = new THREE.Group();
    pivot.position.set(x, y, 0);
    const m = new THREE.Mesh(box(w, len, w), material);
    m.position.y = -len / 2;
    m.castShadow = true;
    pivot.add(m);
    g.add(pivot);
    return pivot;
  };
  const legL = limb(-0.12, 0.78, 0.78, pants, 0.16);
  const legR = limb(0.12, 0.78, 0.78, pants, 0.16);
  const armL = limb(-0.3, 1.34, 0.62, shirt, 0.13);
  const armR = limb(0.3, 1.34, 0.62, shirt, 0.13);
  if (seed % 1 > 0.55) {  // shopping bag in one hand
    const bag = new THREE.Mesh(box(0.3, 0.38, 0.16),
      matFn(pick(PEOPLE_SHIRTS, seed * 9.4)));
    bag.position.set(0, -0.78, 0.05);
    armR.add(bag);
  }
  const s = 0.92 + (seed % 1) * 0.18;
  g.scale.set(s, s, s);
  return { group: g, legL, legR, armL, armR, phase: seed * 20,
           speed: 1.1 + (seed % 1) * 0.9, dir: 1, side: 1, lat: 8,
           z: 0, standing: false };
}
function animatePerson(p, dt, moving) {
  if (moving) p.phase += dt * p.speed * 4.6;
  const sw = moving ? Math.sin(p.phase) * 0.62 : Math.sin(p.phase) * 0.05;
  p.legL.rotation.x = sw;
  p.legR.rotation.x = -sw;
  p.armL.rotation.x = -sw * 0.8;
  p.armR.rotation.x = sw * 0.8;
  p.group.position.y += 0;  // base y set by the game each frame
  p.bob = moving ? Math.abs(Math.cos(p.phase)) * 0.05 : 0;
}
// Daily mission per game (Phase 306 expert addition): rotates by
// calendar day, pays bonus coins once when completed.
const DRIVE_MISSIONS = [
  { id: "dist", label: "Drive 15 km today", target: 15, reward: 300 },
  { id: "near", label: "8 near misses today", target: 8, reward: 300 },
  { id: "speed", label: "Reach 260 km/h today", target: 260, reward: 400 },
];
function driveMissionFor(dateStr, offset, list) {
  const missions = list || DRIVE_MISSIONS;
  let h = offset || 0;
  for (let i = 0; i < dateStr.length; i++) h += dateStr.charCodeAt(i) * (i + 3);
  return missions[h % missions.length];
}
function driveMissionLoad(key, offset, list) {
  const today = new Date().toISOString().slice(0, 10);
  const def = driveMissionFor(today, offset, list);
  let st = { date: today, id: def.id, progress: 0, claimed: false };
  try {
    const raw = JSON.parse(nxGet(key) || "null");
    if (raw && raw.date === today && raw.id === def.id) {
      st.progress = Math.max(0, Number(raw.progress) || 0);
      st.claimed = !!raw.claimed;
    }
  } catch (e) {}
  return { def, st, key,
    save() { nxSet(key, JSON.stringify(st)); },
    add(kind, amount) {
      if (st.claimed || def.id !== kind) return 0;
      st.progress = kind === "speed"
        ? Math.max(st.progress, amount) : st.progress + amount;
      if (st.progress >= def.target) {
        st.claimed = true;
        this.save();
        return def.reward;
      }
      this.save();
      return 0;
    },
    text() {
      return st.claimed ? "✅ Mission done +" + def.reward + " 🪙"
        : "🎯 " + def.label + " · " +
          Math.min(def.target, Math.floor(st.progress)) + "/" + def.target +
          " · +" + def.reward + " 🪙";
    } };
}
// Nitro (Phase 306): limited boost, refills by distance + near-miss.
function nitroStep(level, active, dt, distDeltaKm) {
  let lv = Math.max(0, Math.min(100, Number(level) || 0));
  const boosting = !!active && lv > 0.5;
  if (boosting) lv -= 34 * dt;
  else lv += Math.max(0, distDeltaKm) * 9;
  return { level: Math.max(0, Math.min(100, lv)), boosting };
}
// Near miss (Phase 306): close overtake at speed pays +10 coins.
function driveNearMiss(gap, relKmh) {
  return gap >= 1.9 && gap <= 3.8 && relKmh >= 25;
}
// Shop car preview: distinct side profile per model (2D canvas).
function drawCarPreview(cv, modelId, hex) {
  const g = cv.getContext && cv.getContext("2d");
  if (!g) return;
  const W = cv.width, H = cv.height;
  g.clearRect(0, 0, W, H);
  g.fillStyle = "rgba(255,255,255,.08)";
  g.fillRect(0, 0, W, H);
  const col = "#" + (hex || 0xC0392B).toString(16).padStart(6, "0");
  const ground = H - 14;
  g.strokeStyle = "rgba(255,255,255,.35)";
  g.lineWidth = 2;
  g.beginPath(); g.moveTo(6, ground); g.lineTo(W - 6, ground); g.stroke();
  const wheel = (x, r) => {
    g.fillStyle = "#14161A";
    g.beginPath(); g.arc(x, ground - r, r, 0, 6.29); g.fill();
    g.fillStyle = "#C8D2DC";
    g.beginPath(); g.arc(x, ground - r, r * 0.45, 0, 6.29); g.fill();
  };
  g.fillStyle = col;
  const body = (pts) => {
    g.beginPath();
    pts.forEach((p, i) => i ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1]));
    g.closePath(); g.fill();
  };
  if (modelId === "monster") {
    body([[14, ground - 34], [20, ground - 52], [44, ground - 52],
          [52, ground - 66], [86, ground - 66], [96, ground - 52],
          [124, ground - 50], [128, ground - 34]]);
    g.fillStyle = "#16222E"; g.fillRect(56, ground - 64, 26, 12);
    wheel(34, 17); wheel(104, 17);
  } else if (modelId === "sport" || modelId === "hyper" ||
             modelId === "hyperev") {
    body([[8, ground - 16], [30, ground - 26], [52, ground - 40],
          [84, ground - 40], [108, ground - 26], [132, ground - 20],
          [134, ground - 12], [8, ground - 12]]);
    g.fillStyle = "#16222E";
    body([[54, ground - 38], [82, ground - 38], [96, ground - 27],
          [44, ground - 27]]);
    g.fillStyle = "#14161A";
    g.fillRect(4, ground - 40, 26, 5); g.fillRect(14, ground - 36, 5, 14);
    if (modelId !== "sport") {
      g.fillStyle = "#22D3EE"; g.fillRect(20, ground - 15, 104, 3);
    }
    wheel(36, 11); wheel(106, 11);
  } else if (modelId === "pickup") {
    body([[10, ground - 18], [10, ground - 40], [58, ground - 40],
          [66, ground - 56], [96, ground - 56], [104, ground - 40],
          [130, ground - 36], [130, ground - 18]]);
    g.fillStyle = "#16222E"; g.fillRect(70, ground - 54, 22, 13);
    g.fillStyle = "rgba(0,0,0,.35)"; g.fillRect(14, ground - 38, 40, 10);
    wheel(34, 12); wheel(106, 12);
  } else if (modelId === "aeroev" || modelId === "cityev") {
    body([[16, ground - 14], [26, ground - 34], [52, ground - 48],
          [88, ground - 48], [112, ground - 32], [126, ground - 18],
          [126, ground - 12], [16, ground - 12]]);
    g.fillStyle = "#16222E";
    body([[54, ground - 45], [86, ground - 45], [100, ground - 32],
          [42, ground - 32]]);
    g.fillStyle = "#22D3EE"; g.fillRect(24, ground - 16, 96, 3);
    if (modelId === "aeroev") {
      g.fillStyle = col; g.fillRect(8, ground - 34, 18, 5);
    }
    wheel(40, 11); wheel(104, 11);
  } else {  // jeep
    body([[14, ground - 18], [14, ground - 44], [44, ground - 44],
          [52, ground - 58], [92, ground - 58], [100, ground - 44],
          [126, ground - 40], [126, ground - 18]]);
    g.fillStyle = "#16222E"; g.fillRect(56, ground - 56, 32, 13);
    g.fillStyle = "#14161A";
    g.beginPath(); g.arc(12, ground - 32, 9, 0, 6.29); g.fill();
    wheel(36, 12); wheel(104, 12);
  }
}
// --- end Phase 306 shared helpers ---

// --- Phase 307: realistic cars + horn + drift ---
// Generic realistic cars (no brand logos/models): extruded side
// profile with bevelled edges (long bonnet, sloped windshield,
// curved roofline), glass cabin, metallic paint, detailed
// wheels (tyre, rim spokes texture, brake disc), glowing
// lights, grille, mirrors, handles, exhausts. Shared cached
// geometries; pooled traffic reuses them.
const REAL_CAR_PROFILES = {
  jeep:    { len: 4.3, wid: 1.92, wheelR: 0.44, wheelZ: 1.42, lift: 0.32,
    body: [[2.15,0.42],[2.12,0.86],[1.55,0.98],[0.72,1.02],[-1.7,1.04],[-2.12,0.98],[-2.15,0.45]],
    cabin: [[0.78,1.0],[0.42,1.52],[-1.28,1.56],[-1.72,1.02]] },
  pickup:  { len: 4.6, wid: 1.94, wheelR: 0.46, wheelZ: 1.55, lift: 0.3,
    body: [[2.3,0.4],[2.26,0.84],[1.6,0.94],[0.9,0.98],[-2.2,1.0],[-2.3,0.44]],
    cabin: [[0.95,0.96],[0.6,1.5],[-0.35,1.53],[-0.55,0.98]] },
  sport:   { len: 4.5, wid: 1.94, wheelR: 0.39, wheelZ: 1.48, lift: 0.16,
    body: [[2.25,0.3],[2.18,0.52],[1.5,0.66],[0.5,0.74],[-1.6,0.8],[-2.2,0.72],[-2.25,0.34]],
    cabin: [[0.72,0.72],[0.15,1.12],[-0.95,1.14],[-1.55,0.78]] },
  hyper:   { len: 4.7, wid: 2.02, wheelR: 0.4, wheelZ: 1.58, lift: 0.13,
    body: [[2.35,0.24],[2.26,0.44],[1.45,0.58],[0.4,0.66],[-1.7,0.72],[-2.3,0.62],[-2.35,0.28]],
    cabin: [[0.65,0.64],[0.05,1.0],[-0.95,1.02],[-1.6,0.7]] },
  monster: { len: 4.5, wid: 2.05, wheelR: 0.8, wheelZ: 1.5, lift: 0.78,
    body: [[2.25,0.95],[2.2,1.42],[1.5,1.56],[0.85,1.6],[-2.15,1.62],[-2.25,1.0]],
    cabin: [[0.9,1.58],[0.55,2.14],[-0.5,2.17],[-0.72,1.6]] },
  cityev:  { len: 4.1, wid: 1.9, wheelR: 0.37, wheelZ: 1.36, lift: 0.2,
    body: [[2.05,0.32],[1.98,0.62],[1.3,0.8],[0.4,0.9],[-1.55,0.94],[-2.0,0.82],[-2.05,0.36]],
    cabin: [[0.85,0.88],[0.35,1.42],[-1.05,1.46],[-1.6,0.92]] },
  aeroev:  { len: 4.6, wid: 1.94, wheelR: 0.39, wheelZ: 1.52, lift: 0.16,
    body: [[2.3,0.28],[2.2,0.54],[1.45,0.7],[0.4,0.8],[-1.7,0.86],[-2.25,0.74],[-2.3,0.32]],
    cabin: [[0.75,0.78],[0.15,1.2],[-1.0,1.22],[-1.65,0.84]] },
  hyperev: { len: 4.8, wid: 2.04, wheelR: 0.4, wheelZ: 1.62, lift: 0.12,
    body: [[2.4,0.22],[2.3,0.42],[1.5,0.56],[0.4,0.64],[-1.8,0.7],[-2.35,0.6],[-2.4,0.26]],
    cabin: [[0.65,0.62],[0.0,0.98],[-1.0,1.0],[-1.7,0.68]] },
  sedan:   { len: 4.6, wid: 1.88, wheelR: 0.39, wheelZ: 1.52, lift: 0.18,
    body: [[2.3,0.34],[2.24,0.64],[1.55,0.8],[0.6,0.88],[-1.7,0.92],[-2.24,0.84],[-2.3,0.38]],
    cabin: [[0.85,0.86],[0.3,1.32],[-1.0,1.34],[-1.65,0.9]] },
  hatch:   { len: 4.1, wid: 1.86, wheelR: 0.38, wheelZ: 1.36, lift: 0.18,
    body: [[2.05,0.34],[1.98,0.66],[1.3,0.84],[0.4,0.92],[-1.6,0.96],[-2.0,0.86],[-2.05,0.38]],
    cabin: [[0.8,0.9],[0.3,1.38],[-1.05,1.42],[-1.62,0.94]] },
  van:     { len: 4.7, wid: 1.96, wheelR: 0.42, wheelZ: 1.58, lift: 0.26,
    body: [[2.35,0.36],[2.3,0.9],[1.75,1.28],[1.2,1.72],[-2.2,1.78],[-2.35,0.42]],
    cabin: [[1.85,0.95],[1.32,1.62],[0.7,1.66],[0.55,0.98]] },
  pod:     { len: 4.0, wid: 1.9, wheelR: 0.35, wheelZ: 1.3, lift: 0.18,
    body: [[2.0,0.3],[1.94,0.66],[1.25,0.9],[0.3,1.0],[-1.5,1.02],[-1.95,0.86],[-2.0,0.34]],
    cabin: [[0.95,0.96],[0.4,1.5],[-1.0,1.54],[-1.6,1.0]] },
};
const _realGeoCache = {};
function _profileGeo(model, part, pts, wid) {
  const key = model + ":" + part;
  if (_realGeoCache[key]) return _realGeoCache[key];
  let geo;
  if (THREE.ExtrudeGeometry && THREE.Shape) {
    // Phase 363 item 1: Chaikin corner-cutting rounds the body
    // and curved canopy instead of flat polygon facets.
    let smooth = pts;
    for (let pass = 0; pass < 2; pass++) {
      const out = [];
      for (let i = 0; i < smooth.length; i++) {
        const a = smooth[i], b = smooth[(i + 1) % smooth.length];
        out.push([a[0] * 0.75 + b[0] * 0.25, a[1] * 0.75 + b[1] * 0.25]);
        out.push([a[0] * 0.25 + b[0] * 0.75, a[1] * 0.25 + b[1] * 0.75]);
      }
      smooth = out;
    }
    const shape = new THREE.Shape();
    smooth.forEach((p, i) => i ? shape.lineTo(p[0], p[1]) : shape.moveTo(p[0], p[1]));
    shape.closePath();
    const depth = Math.max(0.3, wid - 0.14);
    geo = new THREE.ExtrudeGeometry(shape, { depth, steps: 1,
      bevelEnabled: true, bevelThickness: 0.07, bevelSize: 0.06,
      bevelSegments: 3, curveSegments: 6 });
    geo.rotateY(-Math.PI / 2);       // shape X -> world +Z (front)
    geo.translate(depth / 2, 0, 0);  // centre across width
  } else {
    geo = new THREE.BoxGeometry(wid, 0.6, 4);
  }
  _realGeoCache[key] = geo;
  return geo;
}
let _rimTex = null;
function _rimTexture() {
  if (_rimTex) return _rimTex;
  const c = document.createElement("canvas");
  c.width = 128; c.height = 128;
  const g = c.getContext("2d");
  g.fillStyle = "#191D22"; g.fillRect(0, 0, 128, 128);
  g.strokeStyle = "#39424C"; g.lineWidth = 7;
  g.beginPath(); g.arc(64, 64, 34, 0, 6.29); g.stroke();  // brake disc
  g.fillStyle = "#D7DEE6";
  for (let i = 0; i < 5; i++) {
    g.save(); g.translate(64, 64); g.rotate(i * 1.2566);
    g.beginPath();
    g.moveTo(-6, -8); g.lineTo(6, -8); g.lineTo(10, -56); g.lineTo(-10, -56);
    g.closePath(); g.fill(); g.restore();
  }
  g.beginPath(); g.arc(64, 64, 13, 0, 6.29); g.fill();
  g.fillStyle = "#39424C";
  g.beginPath(); g.arc(64, 64, 6, 0, 6.29); g.fill();
  _rimTex = new THREE.CanvasTexture(c);
  _rimTex.encoding = THREE.sRGBEncoding;
  return _rimTex;
}
function buildRealCar(opts) {
  const model = REAL_CAR_PROFILES[opts.model] ? opts.model : "sedan";
  const P = REAL_CAR_PROFILES[model];
  const detail = opts.detail !== false;
  const g = new THREE.Group();
  const indMat = new THREE.MeshStandardMaterial(
    { color: 0x7A4A08, emissive: 0xB45309, emissiveIntensity: 0.25,
      roughness: 0.4 });
  const tailMat = opts.tail || new THREE.MeshStandardMaterial(
    { color: 0x7A1414, emissive: 0xCC2222, emissiveIntensity: 1.25,
      roughness: 0.3 });
  const add = (geo, material, x, y, z, sx, sy, sz) => {
    const m = new THREE.Mesh(geo, material);
    m.position.set(x, y, z);
    if (sx) m.scale.set(sx, sy || 1, sz || 1);
    g.add(m);
    return m;
  };
  const box = (w, h, d) => new THREE.BoxGeometry(w, h, d);
  const body = add(_profileGeo(model, "body", P.body, P.wid), opts.paint, 0, 0, 0);
  body.castShadow = true;
  const cabin = add(_profileGeo(model, "cabin", P.cabin, P.wid * 0.86),
    opts.glass, 0, 0, 0);
  cabin.castShadow = true;
  const front = P.len / 2, rear = -P.len / 2;
  const beltY = P.body[3][1];
  // Roof panel in paint over the glass cabin.
  const roofY = Math.max(...P.cabin.map((p) => p[1])) + 0.015;
  const roofZ = (P.cabin[1][0] + P.cabin[2][0]) / 2;
  const roofLen = Math.abs(P.cabin[1][0] - P.cabin[2][0]) + 0.24;
  if (model !== "van" && model !== "pod")
    add(box(P.wid * 0.8, 0.055, roofLen), opts.paint, 0, roofY, roofZ);
  // Grille + chrome slats + front bumper + plate.
  add(box(P.wid * 0.62, 0.2, 0.07), opts.black, 0, beltY - 0.34, front - 0.03);
  if (detail) for (let i = 0; i < 3; i++)
    add(box(P.wid * 0.58, 0.028, 0.02), opts.chrome,
      0, beltY - 0.42 + i * 0.075, front + 0.012);
  add(box(P.wid * 0.96, 0.2, 0.14), opts.black, 0, 0.3, front - 0.06);
  add(box(P.wid * 0.96, 0.2, 0.14), opts.black, 0, 0.32, rear + 0.06);
  add(box(0.52, 0.15, 0.03), opts.chrome, 0, 0.46, rear - 0.015);
  // Glowing headlights + DRL strip, tail light bar, indicators.
  for (const s of [-1, 1]) {
    const hl = add(new THREE.SphereGeometry(0.16, 18, 12), opts.light,
      s * P.wid * 0.34, beltY - 0.16, front - 0.1);
    hl.scale.set(1.5, 0.62, 0.7);
    add(box(0.3, 0.07, 0.05), indMat, s * P.wid * 0.42, beltY - 0.3, front - 0.04);
    add(box(0.3, 0.08, 0.05), indMat, s * P.wid * 0.4, beltY - 0.12, rear + 0.02);
    if (detail) {
      // Mirrors on stalks, door handles, side skirt, exhaust.
      add(box(0.16, 0.045, 0.045), opts.black, s * (P.wid / 2 + 0.05),
        P.cabin[0][1] + 0.18, P.cabin[0][0] - 0.12);
      add(box(0.07, 0.17, 0.26), opts.paint, s * (P.wid / 2 + 0.14),
        P.cabin[0][1] + 0.2, P.cabin[0][0] - 0.12);
      add(box(0.03, 0.14, 0.2), opts.glass, s * (P.wid / 2 + 0.18),
        P.cabin[0][1] + 0.2, P.cabin[0][0] - 0.12);
      add(box(0.035, 0.045, 0.3), opts.chrome, s * (P.wid / 2 + 0.012),
        beltY - 0.1, 0.28);
      add(box(0.035, 0.045, 0.3), opts.chrome, s * (P.wid / 2 + 0.012),
        beltY - 0.1, -0.72);
      add(box(0.07, 0.14, P.wheelZ * 1.15), opts.black,
        s * (P.wid / 2 - 0.02), 0.24, 0);
      const ex = add(new THREE.CylinderGeometry(0.055, 0.055, 0.22, 10),
        opts.chrome, s * P.wid * 0.32, 0.24, rear - 0.05);
      ex.rotation.x = Math.PI / 2;
    }
  }
  add(box(P.wid * 0.82, 0.11, 0.06), tailMat, 0, beltY - 0.1, rear + 0.01);
  if (opts.accent) {
    add(box(P.wid * 0.8, 0.055, 0.05), opts.accent, 0, beltY - 0.3, front - 0.02);
    for (const s of [-1, 1])
      add(box(0.045, 0.06, P.len * 0.72), opts.accent,
        s * (P.wid / 2 + 0.008), 0.36, 0);
  }
  // Model signatures kept distinct (306 silhouettes).
  if (model === "sport" || model === "hyper" || model === "hyperev") {
    for (const s of [-1, 1])
      add(box(0.09, 0.3, 0.3), opts.black, s * P.wid * 0.4, beltY + 0.16, rear + 0.22);
    add(box(P.wid * 1.04, 0.07, 0.46), opts.black, 0, beltY + 0.34, rear + 0.18);
  }
  if (model === "hyper" || model === "hyperev" || model === "aeroev")
    add(box(0.07, 0.3, 0.95), opts.paint, 0, beltY + 0.2, rear + 0.75);
  if (model === "pickup") {
    add(box(P.wid * 0.88, 0.07, 1.65), opts.black, 0, 0.99, -1.35);
    for (const s of [-1, 1])
      add(box(0.14, 0.07, 1.15), opts.chrome, s * (P.wid / 2 + 0.05), 0.34, 0.35);
  }
  if (model === "jeep") {
    const spare = add(new THREE.CylinderGeometry(0.42, 0.42, 0.24, 20),
      opts.tyre, 0, 0.92, rear - 0.14);
    spare.rotation.x = Math.PI / 2;
    add(box(P.wid * 0.8, 0.07, 1.5), opts.black, 0, roofY + 0.05, roofZ);
  }
  if (model === "monster") {
    for (const s of [-1, 1]) for (const zz of [P.wheelZ, -P.wheelZ])
      add(box(0.15, 0.85, 0.15), opts.black, s * 0.72, 0.72, zz);
    add(box(P.wid * 0.9, 0.16, 0.5), opts.black, 0, 1.28, front - 0.3);
  }
  if (model === "van")
    for (const s of [-1, 1])
      add(box(0.04, 0.62, 2.5), opts.glass, s * (P.wid / 2 + 0.01), 1.38, -0.75);
  // Detailed wheels: tyre torus, rim-spoke disc, brake disc, hub.
  const wheels = [], steer = [];
  const rimMat = new THREE.MeshStandardMaterial(
    { map: _rimTexture(), roughness: 0.28, metalness: 0.75, envMapIntensity: 1.1 });
  const discMat = new THREE.MeshStandardMaterial(
    { color: 0x8A939E, roughness: 0.32, metalness: 0.9, envMapIntensity: 1.1 });
  for (const s of [-1, 1]) for (const zz of [P.wheelZ, -P.wheelZ]) {
    const pivot = new THREE.Group();
    pivot.position.set(s * (P.wid / 2 - 0.1), P.wheelR * 1.08, zz);
    const spin = new THREE.Group();
    const tyre = new THREE.Mesh(
      new THREE.TorusGeometry(P.wheelR * 0.78, P.wheelR * 0.3, 14, 32),
      opts.tyre);
    tyre.rotation.y = Math.PI / 2;
    tyre.castShadow = true;
    spin.add(tyre);
    const disc = new THREE.Mesh(
      new THREE.CylinderGeometry(P.wheelR * 0.52, P.wheelR * 0.52, 0.05, 18),
      discMat);
    disc.rotation.z = Math.PI / 2;
    spin.add(disc);
    const rim = new THREE.Mesh(
      new THREE.CircleGeometry(P.wheelR * 0.72, 32), rimMat);
    rim.position.x = s * P.wheelR * 0.26;
    rim.rotation.y = s > 0 ? Math.PI / 2 : -Math.PI / 2;
    spin.add(rim);
    const hub = new THREE.Mesh(
      new THREE.CylinderGeometry(P.wheelR * 0.16, P.wheelR * 0.16,
        P.wheelR * 0.62, 12), opts.chrome);
    hub.rotation.z = Math.PI / 2;
    spin.add(hub);
    pivot.add(spin);
    g.add(pivot);
    wheels.push(spin);
    if (zz > 0) steer.push(pivot);
    if (detail) {
      const arch = new THREE.Mesh(
        new THREE.TorusGeometry(P.wheelR * 1.14, 0.055, 8, 20, Math.PI),
        opts.black);
      arch.position.set(s * (P.wid / 2 + 0.01), P.wheelR * 1.08, zz);
      arch.rotation.y = Math.PI / 2;
      g.add(arch);
    }
  }
  return { group: g, wheels, steer, indMat, tailMat,
           wheelR: P.wheelR, len: P.len, parts: g.children.length };
}
// Pooled tyre smoke for drifting (shared by both games).
function makeTyreSmoke() {
  const N = 90;
  const pos = new Float32Array(N * 3);
  const vel = new Float32Array(N * 3);
  const life = new Float32Array(N);
  for (let i = 0; i < N; i++) pos[i * 3 + 1] = -50;
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  const points = new THREE.Points(geo, new THREE.PointsMaterial(
    { color: 0xE8EEF2, size: 0.85, transparent: true, opacity: 0.34,
      depthWrite: false }));
  let head = 0;
  return { points,
    puff(x, y, z, vx, vz) {
      const i = head; head = (head + 1) % N;
      pos[i * 3] = x; pos[i * 3 + 1] = y; pos[i * 3 + 2] = z;
      vel[i * 3] = vx + (Math.random() - 0.5) * 1.6;
      vel[i * 3 + 1] = 1.1 + Math.random() * 1.2;
      vel[i * 3 + 2] = vz + (Math.random() - 0.5) * 1.6;
      life[i] = 0.9 + Math.random() * 0.5;
    },
    update(dt) {
      for (let i = 0; i < N; i++) {
        if (life[i] <= 0) continue;
        life[i] -= dt;
        if (life[i] <= 0) { pos[i * 3 + 1] = -50; continue; }
        pos[i * 3] += vel[i * 3] * dt;
        pos[i * 3 + 1] += vel[i * 3 + 1] * dt;
        pos[i * 3 + 2] += vel[i * 3 + 2] * dt;
      }
      geo.attributes.position.needsUpdate = true;
    } };
}
// --- end Phase 307 shared helpers ---

// GFX363-BEGIN
// Phase 363: Games graphics pack (owner screenshot list 1-10).
// Honest browser limits: no HDRI file, no post-process bloom, no
// true planar reflection in this stack. Instead: procedural
// canvas textures, MeshStandardMaterial PBR values + a PMREM
// environment generated from a tiny procedural scene, additive
// glow sprites (fake bloom), translucent headlight cones (fake
// volumetrics), emissive wet-road streaks (fake reflections),
// InstancedMesh string lights + streaks, Points rain, and a CSS
// edge motion-blur vignette at speed. Items 7 (beams), 8 (wet
// streaks) and 10 (blur) auto-off when the FPS governor drops a
// tier; pixel ratio steps down after that so phones stay smooth.
function gfx363Tier(fps, cur) {
  // Downgrade fast, upgrade only with real headroom (hysteresis,
  // so the tier never flaps around one threshold).
  const c = Math.max(0, Math.min(3, cur | 0));
  if (!Number.isFinite(fps) || fps <= 0) return c;
  if (fps < 24) return 3;
  if (fps < 32) return Math.max(c, 2);
  if (fps < 45) return Math.max(c, 1);
  if (fps > 58 && c > 0) return c - 1;
  return c;
}
function gfx363Blur(kmh, tier) {
  if (tier >= 1) return 0;               // item 10 auto-off
  const k = Math.max(0, Number(kmh) || 0);
  return Math.max(0, Math.min(0.6, (k - 120) / 240));
}
function gfx363Wet(night, tier) {
  if (tier >= 1) return 0;               // item 8 auto-off
  return Math.max(0, Math.min(1, Number(night) || 0)) * 0.55;
}
function gfx363Beams(amt, tier) {
  if (tier >= 1) return 0;               // item 7 auto-off
  return Math.max(0, Math.min(1, Number(amt) || 0));
}
function gfx363Neon(aName, bName, t) {
  const w = (n) => (n === "neon" ? 1 : 0);
  const u = Math.max(0, Math.min(1, Number(t) || 0));
  return w(aName) * (1 - u) + w(bName) * u;
}
const _gfx363Tex = {};
function gfx363CanvasTex(key, w, h, draw, repeat) {
  if (_gfx363Tex[key]) return _gfx363Tex[key];
  if (typeof document === "undefined" ||
      typeof THREE === "undefined") return null;
  const c = document.createElement("canvas");
  c.width = w; c.height = h;
  draw(c.getContext("2d"), w, h);
  const tex = new THREE.CanvasTexture(c);
  tex.encoding = THREE.sRGBEncoding;
  tex.anisotropy = 4;
  if (repeat) {
    tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
    tex.repeat.set(repeat[0], repeat[1]);
  }
  _gfx363Tex[key] = tex;
  return tex;
}
let _gfx363Seed = 363;
const gfx363Rnd = () => {
  _gfx363Seed = (_gfx363Seed * 1103515245 + 12345) & 0x7fffffff;
  return _gfx363Seed / 0x7fffffff;
};
// Item 2: cracked asphalt (light grey base so biome tint works).
function gfx363AsphaltTex() {
  return gfx363CanvasTex("asphalt", 256, 256, (g) => {
    g.fillStyle = "#8E959C"; g.fillRect(0, 0, 256, 256);
    for (let i = 0; i < 2600; i++) {
      const v = 118 + gfx363Rnd() * 62;
      g.fillStyle = "rgb(" + v + "," + (v + 3) + "," + (v + 8) + ")";
      g.fillRect(gfx363Rnd() * 256, gfx363Rnd() * 256, 2, 2);
    }
    for (let i = 0; i < 7; i++) {        // tar patches
      g.fillStyle = "rgba(52,58,66,.55)";
      g.fillRect(gfx363Rnd() * 200, gfx363Rnd() * 200,
                 30 + gfx363Rnd() * 60, 22 + gfx363Rnd() * 44);
    }
    g.strokeStyle = "rgba(30,34,40,.8)"; // cracks: random walks
    for (let i = 0; i < 9; i++) {
      let x = gfx363Rnd() * 256, y = gfx363Rnd() * 256;
      g.lineWidth = 1 + gfx363Rnd() * 1.6;
      g.beginPath(); g.moveTo(x, y);
      for (let s = 0; s < 14; s++) {
        x += (gfx363Rnd() - 0.5) * 44; y += (gfx363Rnd() - 0.35) * 34;
        g.lineTo(x, y);
      }
      g.stroke();
    }
    g.fillStyle = "rgba(240,240,230,.16)";  // worn paint ghost
    g.fillRect(120, 0, 16, 256);
  }, [1, 3]);
}
// Item 2: painted old wall — plaster, stains, peeling, brick foot.
function gfx363WallTex() {
  return gfx363CanvasTex("wall", 256, 256, (g) => {
    g.fillStyle = "#E9E2D4"; g.fillRect(0, 0, 256, 256);
    for (let i = 0; i < 1500; i++) {
      const v = 205 + gfx363Rnd() * 42;
      g.fillStyle = "rgb(" + v + "," + (v - 8) + "," + (v - 26) + ")";
      g.fillRect(gfx363Rnd() * 256, gfx363Rnd() * 256, 3, 3);
    }
    for (let i = 0; i < 12; i++) {       // rain stains
      const x = gfx363Rnd() * 256;
      const gr = g.createLinearGradient(x, 0, x, 256);
      gr.addColorStop(0, "rgba(110,96,74,.34)");
      gr.addColorStop(1, "rgba(110,96,74,0)");
      g.fillStyle = gr;
      g.fillRect(x, gfx363Rnd() * 90, 5 + gfx363Rnd() * 13, 190);
    }
    for (let i = 0; i < 10; i++) {       // peeling paint patches
      g.fillStyle = "rgba(168,152,128,.65)";
      g.beginPath();
      g.ellipse(gfx363Rnd() * 256, gfx363Rnd() * 210,
                12 + gfx363Rnd() * 30, 8 + gfx363Rnd() * 20,
                gfx363Rnd() * 3, 0, 6.29);
      g.fill();
    }
    g.fillStyle = "rgba(146,84,62,.85)"; // exposed brick foot
    g.fillRect(0, 226, 256, 30);
    g.strokeStyle = "rgba(90,52,38,.8)"; g.lineWidth = 2;
    for (let y = 226; y < 256; y += 10) {
      g.beginPath(); g.moveTo(0, y); g.lineTo(256, y); g.stroke();
      for (let x = (y % 20 ? 18 : 0); x < 256; x += 36) {
        g.beginPath(); g.moveTo(x, y); g.lineTo(x, y + 10); g.stroke();
      }
    }
    g.fillStyle = "rgba(178,60,48,.5)";  // faded painted band
    g.fillRect(0, 34, 256, 26);
    g.fillStyle = "rgba(233,226,212,.55)";
    for (let i = 0; i < 40; i++)
      g.fillRect(gfx363Rnd() * 256, 34 + gfx363Rnd() * 26, 7, 3);
  });
}
// Item 6: emissive window maps (warm homes / neon towers).
function gfx363WindowsTex(neon) {
  return gfx363CanvasTex(neon ? "winNeon" : "winWarm", 128, 256, (g) => {
    g.fillStyle = "#000000"; g.fillRect(0, 0, 128, 256);
    const cols = neon ? ["#67E8F9", "#F0ABFC", "#FFE9A8", "#7DD3FC"]
                      : ["#FFD98A", "#FFC37A", "#FFF0C4"];
    for (let y = 8; y < 244; y += 21)
      for (let x = 7; x < 116; x += 21) {
        const hsh = ((x * 37 + y * 19) % 13) / 13;
        if (hsh < (neon ? 0.62 : 0.5)) {
          g.fillStyle = cols[Math.floor(hsh * 97) % cols.length];
          g.globalAlpha = 0.55 + hsh * 0.7;
          g.fillRect(x, y, 15, 14);
          g.globalAlpha = 1;
        }
      }
  });
}
function gfx363GlowTex() {
  return gfx363CanvasTex("glow", 128, 128, (g) => {
    const gr = g.createRadialGradient(64, 64, 2, 64, 64, 62);
    gr.addColorStop(0, "rgba(255,255,255,1)");
    gr.addColorStop(0.28, "rgba(255,255,255,.55)");
    gr.addColorStop(0.62, "rgba(255,255,255,.16)");
    gr.addColorStop(1, "rgba(255,255,255,0)");
    g.fillStyle = gr; g.fillRect(0, 0, 128, 128);
  });
}
function gfx363StreakTex() {
  return gfx363CanvasTex("streak", 64, 128, (g) => {
    const gr = g.createLinearGradient(0, 0, 0, 128);
    gr.addColorStop(0, "rgba(255,255,255,0)");
    gr.addColorStop(0.35, "rgba(255,255,255,.85)");
    gr.addColorStop(1, "rgba(255,255,255,0)");
    g.fillStyle = gr;
    const side = g.createLinearGradient(0, 0, 64, 0);
    side.addColorStop(0, "rgba(0,0,0,1)");
    side.addColorStop(0.5, "rgba(0,0,0,0)");
    side.addColorStop(1, "rgba(0,0,0,1)");
    g.fillRect(0, 0, 64, 128);
    g.globalCompositeOperation = "destination-out";
    g.fillStyle = side; g.fillRect(0, 0, 64, 128);
  });
}
function gfx363RainTex() {
  return gfx363CanvasTex("rain", 8, 32, (g) => {
    const gr = g.createLinearGradient(0, 0, 0, 32);
    gr.addColorStop(0, "rgba(255,255,255,0)");
    gr.addColorStop(0.5, "rgba(255,255,255,.9)");
    gr.addColorStop(1, "rgba(255,255,255,0)");
    g.fillStyle = gr; g.fillRect(3, 0, 2, 32);
  });
}
// Item 4/5: procedural environment (PMREM from a tiny scene —
// sky, ground and neon strips). Not an HDRI file; it gives PBR
// paint/chrome/glass something believable to reflect.
function gfx363Env(renderer, neon) {
  try {
    if (!THREE.PMREMGenerator) return null;
    const env = new THREE.Scene();
    const box = (c, x, y, z, sx, sy, sz, i) => {
      const m = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1),
        new THREE.MeshBasicMaterial({ color: c }));
      if (i) m.material.color.multiplyScalar(i);
      m.position.set(x, y, z); m.scale.set(sx, sy, sz);
      env.add(m);
    };
    box(neon ? 0x16263F : 0x9FD4F2, 0, 18, 0, 60, 2, 60, neon ? 1 : 1.6);
    box(neon ? 0x0B1220 : 0x6B7A5E, 0, -14, 0, 60, 2, 60, 1);
    box(neon ? 0x22D3EE : 0xFFFFFF, -20, 6, 0, 2, 10, 44, neon ? 3.2 : 1.8);
    box(neon ? 0xEC4899 : 0xFFE3B3, 20, 5, 0, 2, 8, 44, neon ? 2.6 : 1.4);
    box(neon ? 0xFACC15 : 0xFFFFFF, 0, 7, -24, 34, 7, 2, neon ? 1.8 : 1.2);
    const pm = new THREE.PMREMGenerator(renderer);
    const tex = pm.fromScene(env, 0.06).texture;
    pm.dispose();
    return tex;
  } catch (e) { return null; }
}
// Shared FX rig for the two driving games. opts: {scene, wrap,
// renderer, roadX, roadY, half, segLen, baseRatio, onRatio}
function gfx363MakeFx(opts) {
  const scene = opts.scene;
  const group = new THREE.Group();
  scene.add(group);
  let tier = 0, fpsEma = 60, evalAcc = 0, night = 0, rainAmt = 0;
  let blurOp = 0, wetOp = 0, beamOp = 0, disposed = false;
  const dummy = new THREE.Object3D();
  const tmpCol = new THREE.Color();
  // Item 4: stars + moon (opacity follows the night factor).
  const starGeo = new THREE.BufferGeometry();
  {
    const N = 420, pos = new Float32Array(N * 3);
    for (let i = 0; i < N; i++) {
      const a = gfx363Rnd() * Math.PI * 2;
      const e = 0.14 + gfx363Rnd() * 1.25, r = 370;
      pos[i * 3] = Math.cos(a) * Math.cos(e) * r;
      pos[i * 3 + 1] = Math.sin(e) * r;
      pos[i * 3 + 2] = Math.sin(a) * Math.cos(e) * r;
    }
    starGeo.setAttribute("position",
      new THREE.BufferAttribute(pos, 3));
  }
  const starMat = new THREE.PointsMaterial({ color: 0xDCEBFF,
    size: 1.7, sizeAttenuation: false, transparent: true,
    opacity: 0, depthWrite: false, fog: false });
  const stars = new THREE.Points(starGeo, starMat);
  group.add(stars);
  const moon = new THREE.Group();
  const moonDisc = new THREE.Mesh(new THREE.CircleGeometry(15, 32),
    new THREE.MeshBasicMaterial({ color: 0xEFF4FF, fog: false,
      transparent: true, opacity: 0, depthWrite: false }));
  const moonGlow = new THREE.Sprite(new THREE.SpriteMaterial({
    map: gfx363GlowTex(), color: 0xA9C6FF, transparent: true,
    opacity: 0, blending: THREE.AdditiveBlending,
    depthWrite: false, fog: false }));
  moonGlow.scale.set(120, 120, 1);
  moon.add(moonGlow); moon.add(moonDisc);
  group.add(moon);
  // Item 3: GPU-instanced string lights across the road.
  const LIGHT_N = 240;
  const lightMat = new THREE.MeshBasicMaterial({ transparent: true,
    opacity: 0, toneMapped: false });
  const stringLights = new THREE.InstancedMesh(
    new THREE.SphereGeometry(0.11, 8, 6), lightMat, LIGHT_N);
  stringLights.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
  stringLights.frustumCulled = false;
  group.add(stringLights);
  const BULB_COLS = [0xFFD98A, 0x67E8F9, 0xF0ABFC, 0xFCA5A5, 0xA7F3D0];
  // Item 6: additive glow sprites (fake bloom) for lamps/tails.
  const glows = [];
  for (let i = 0; i < 44; i++) {
    const s = new THREE.Sprite(new THREE.SpriteMaterial({
      map: gfx363GlowTex(), transparent: true, opacity: 0,
      blending: THREE.AdditiveBlending, depthWrite: false }));
    s.visible = false;
    group.add(s); glows.push(s);
  }
  // Item 7: translucent headlight cones + road light pool.
  const beams = new THREE.Group();
  const beamMat = new THREE.MeshBasicMaterial({ color: 0xFFE9B8,
    transparent: true, opacity: 0, blending: THREE.AdditiveBlending,
    depthWrite: false, side: THREE.DoubleSide, fog: false });
  for (const sx of [-0.68, 0.68]) {
    const cone = new THREE.Mesh(
      new THREE.ConeGeometry(1.75, 15, 20, 1, true), beamMat);
    cone.rotation.x = -Math.PI / 2 + 0.055;
    cone.position.set(sx, 0.62, 7.6);
    beams.add(cone);
  }
  const pool = new THREE.Mesh(new THREE.CircleGeometry(3.4, 24),
    new THREE.MeshBasicMaterial({ map: gfx363GlowTex(),
      color: 0xFFE2A8, transparent: true, opacity: 0,
      blending: THREE.AdditiveBlending, depthWrite: false }));
  pool.rotation.x = -Math.PI / 2;
  pool.scale.set(1, 2.1, 1);
  pool.position.set(0, 0.06, 10.5);
  beams.add(pool);
  group.add(beams);
  // Item 8: wet-road emissive streaks (fake planar reflection).
  const WET_N = 90;
  const wetMat = new THREE.MeshBasicMaterial({
    map: gfx363StreakTex(), transparent: true, opacity: 0,
    blending: THREE.AdditiveBlending, depthWrite: false,
    toneMapped: false });
  const wet = new THREE.InstancedMesh(
    new THREE.PlaneGeometry(0.55, 7), wetMat, WET_N);
  wet.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
  wet.frustumCulled = false;
  group.add(wet);
  // Item 9: rain points around the player (tyre smoke already
  // exists via makeTyreSmoke in both games).
  const RAIN_N = 650;
  const rainGeo = new THREE.BufferGeometry();
  const rainPos = new Float32Array(RAIN_N * 3);
  for (let i = 0; i < RAIN_N; i++) {
    rainPos[i * 3] = (gfx363Rnd() - 0.5) * 38;
    rainPos[i * 3 + 1] = gfx363Rnd() * 24;
    rainPos[i * 3 + 2] = -12 + gfx363Rnd() * 54;
  }
  rainGeo.setAttribute("position",
    new THREE.BufferAttribute(rainPos, 3));
  const rainMat = new THREE.PointsMaterial({ map: gfx363RainTex(),
    color: 0xCFE4F5, size: 0.85, transparent: true, opacity: 0,
    depthWrite: false });
  const rain = new THREE.Points(rainGeo, rainMat);
  rain.frustumCulled = false;
  group.add(rain);
  // Item 10: CSS edge motion-blur vignette overlay.
  let blurEl = null;
  if (opts.wrap && typeof document !== "undefined") {
    blurEl = document.createElement("div");
    blurEl.className = "gfx363-blur";
    blurEl.style.opacity = "0";
    opts.wrap.appendChild(blurEl);
  }
  const applyTier = () => {
    const base = opts.baseRatio || 1;
    const ratio = tier === 0 ? base
      : tier === 1 ? Math.min(base, 1.5)
      : tier === 2 ? Math.min(base, 1.25) : 1;
    if (opts.renderer && opts.renderer.setPixelRatio)
      opts.renderer.setPixelRatio(ratio);
    if (opts.onRatio) opts.onRatio();
  };
  return {
    // FPS governor: call every frame with the RAW frame ms.
    frame(rawMs) {
      if (disposed || !(rawMs > 0) || rawMs > 250) return tier;
      const fps = 1000 / rawMs;
      fpsEma += (fps - fpsEma) * 0.06;
      evalAcc += rawMs;
      if (evalAcc >= 600) {
        evalAcc = 0;
        const next = gfx363Tier(fpsEma, tier);
        if (next !== tier) { tier = next; applyTier(); }
      }
      return tier;
    },
    // state: {px,py,pz,absZ,origin,heading,kmh,night,rain,
    //         lights,beamAmt,glows:[{x,y,z,c,s,o}],
    //         wet:[{x,y,z,c,ry,s}]}
    update(dt, st) {
      if (disposed) return;
      night = Math.max(0, Math.min(1, st.night || 0));
      rainAmt = Math.max(0, Math.min(1, st.rain || 0));
      stars.position.set(st.px, 0, st.pz);
      starMat.opacity = night * 0.95;
      moon.position.set(st.px - 150, 190, st.pz + 300);
      moonDisc.material.opacity = night;
      moonGlow.material.opacity = night * 0.75;
      moon.visible = night > 0.02;
      stars.visible = night > 0.02;
      // String lights: rows across the road, catenary sag.
      const lightsAmt = Math.max(0, Math.min(1, st.lights || 0));
      lightMat.opacity = lightsAmt;
      stringLights.visible = lightsAmt > 0.02;
      if (stringLights.visible) {
        const seg = opts.segLen || 30, half = (opts.half || 6) + 2.6;
        const row0 = Math.floor(st.absZ / seg) - 1;
        let n = 0;
        for (let r = 0; r < 12 && n < LIGHT_N; r++) {
          const zAbs = (row0 + r) * seg + seg * 0.5;
          const cx = opts.roadX(zAbs), cy = opts.roadY(zAbs);
          for (let i = 0; i < 20 && n < LIGHT_N; i++) {
            const u = i / 19, x = (u - 0.5) * 2 * half;
            const sag = 1.15 * (1 - Math.pow(u * 2 - 1, 2));
            dummy.position.set(cx + x, cy + 6.4 - sag,
                               zAbs - st.origin);
            dummy.rotation.set(0, 0, 0);
            dummy.scale.set(1, 1, 1);
            dummy.updateMatrix();
            stringLights.setMatrixAt(n, dummy.matrix);
            stringLights.setColorAt(n,
              tmpCol.setHex(BULB_COLS[(n + r) % BULB_COLS.length]));
            n++;
          }
        }
        stringLights.count = n;
        stringLights.instanceMatrix.needsUpdate = true;
        if (stringLights.instanceColor)
          stringLights.instanceColor.needsUpdate = true;
      }
      // Glow sprites (fake bloom).
      const gl = st.glows || [];
      for (let i = 0; i < glows.length; i++) {
        const s = glows[i], src = gl[i];
        if (!src) { s.visible = false; continue; }
        s.visible = true;
        s.position.set(src.x, src.y, src.z);
        s.scale.set(src.s || 2, src.s || 2, 1);
        s.material.color.setHex(src.c || 0xFFFFFF);
        s.material.opacity = src.o === undefined ? 0.7 : src.o;
      }
      // Headlight beams (item 7, governor-gated).
      beamOp = gfx363Beams(st.beamAmt || 0, tier);
      beams.visible = beamOp > 0.02;
      if (beams.visible) {
        beams.position.set(st.px, st.py, st.pz);
        beams.rotation.y = st.heading || 0;
        beamMat.opacity = beamOp * 0.13;
        pool.material.opacity = beamOp * 0.34;
      }
      // Wet streaks (item 8, governor-gated).
      wetOp = gfx363Wet(Math.max(night, rainAmt * 0.8), tier);
      const wl = st.wet || [];
      wet.visible = wetOp > 0.02 && wl.length > 0;
      wetMat.opacity = wetOp;
      if (wet.visible) {
        let n = 0;
        for (const wsrc of wl) {
          if (n >= WET_N) break;
          dummy.position.set(wsrc.x, wsrc.y, wsrc.z);
          dummy.rotation.set(-Math.PI / 2, 0, wsrc.ry || 0);
          const sc = wsrc.s || 1;
          dummy.scale.set(sc, sc, 1);
          dummy.updateMatrix();
          wet.setMatrixAt(n, dummy.matrix);
          wet.setColorAt(n, tmpCol.setHex(wsrc.c || 0x67E8F9));
          n++;
        }
        wet.count = n;
        wet.instanceMatrix.needsUpdate = true;
        if (wet.instanceColor) wet.instanceColor.needsUpdate = true;
      }
      // Rain (item 9).
      rain.visible = rainAmt > 0.02;
      rainMat.opacity = rainAmt * 0.5;
      if (rain.visible) {
        rain.position.set(st.px, st.py, st.pz);
        const fall = 27 * dt, drift = (st.kmh || 0) * 0.012 * dt;
        for (let i = 0; i < RAIN_N; i++) {
          rainPos[i * 3 + 1] -= fall;
          rainPos[i * 3 + 2] -= drift;
          if (rainPos[i * 3 + 1] < 0) rainPos[i * 3 + 1] += 24;
          if (rainPos[i * 3 + 2] < -12) rainPos[i * 3 + 2] += 54;
        }
        rainGeo.attributes.position.needsUpdate = true;
      }
      // Motion-blur vignette (item 10, governor-gated).
      blurOp = gfx363Blur(st.kmh || 0, tier);
      if (blurEl) blurEl.style.opacity = String(blurOp);
    },
    state() {
      return { tier, fps: Math.round(fpsEma), night,
               rain: rainAmt, blur: blurOp, wet: wetOp,
               beams: beamOp,
               lights: stringLights.visible ? stringLights.count : 0 };
    },
    dispose() {
      disposed = true;
      scene.remove(group);
      group.traverse((o) => {
        if (o.geometry && o.geometry.dispose) o.geometry.dispose();
        if (o.material) {
          const ms = Array.isArray(o.material) ? o.material
                                               : [o.material];
          // Material dispose does not kill the shared cached
          // canvas textures (kept like the rim texture).
          ms.forEach((m) => { if (m.dispose) m.dispose(); });
        }
      });
      if (blurEl && blurEl.parentNode)
        blurEl.parentNode.removeChild(blurEl);
      blurEl = null;
    },
  };
}
// GFX363-END



let gameCleanup = null;
function stopGame() {
  if (gameCleanup) {
    try { gameCleanup(); } catch (e) { /* already gone */ }
    gameCleanup = null;
  }
  const stage = document.getElementById("game-stage");
  if (stage) stage.innerHTML = "";
}

function openGame(id) {
  const def = GameRegistry.find(g => g.id === id);
  if (!def) return;
  stopGame();
  showView("game");
  const _gt = $("game-title");
  _gt.innerHTML = "";
  const _gi = document.createElement("span");
  _gi.className = "gt-icon";
  _gi.innerHTML = def.icon;
  const _tx = document.createElement("span");
  _tx.textContent = " " + def.title;
  _gt.append(_gi, _tx);
  $("game-score").textContent = "";
  $("game-help").textContent = def.help || "";
  gameCleanup = def.start($("game-stage"), s => {
    $("game-score").textContent = s;
  }) || null;
}

// ------------------------------------------------------------- game grid --
// --------------------------------------------------------------- Archery --
// Phase 88 (owner, from the screenshot he shared): the
// overthinker is still aiming — the doer is already shooting.
// Phase 89 (owner): make it prettier, give it LEVELS that get
// harder step by step, and design each level change so the
// player can SEE it is a new level — every level wears its own
// sky, opens with a big LEVEL card naming what is new, and the
// difficulty (bars, target, wind) is table-driven per level.
registerGame({
  id: "archery", icon: '<svg viewBox="0 0 64 64"><rect x="2" y="2" width="60" height="60" rx="14" fill="#FDE8E8"/><circle cx="29" cy="34" r="20" fill="#fff" stroke="#E5E7EB" stroke-width="2"/><circle cx="29" cy="34" r="15" fill="#E5484D"/><circle cx="29" cy="34" r="10" fill="#fff"/><circle cx="29" cy="34" r="5" fill="#E5484D"/><line x1="29" y1="34" x2="54" y2="12" stroke="#8B5E34" stroke-width="3" stroke-linecap="round"/><path d="M54 12 l-8 1 M54 12 l-1 8" stroke="#8B5E34" stroke-width="2.5" fill="none" stroke-linecap="round"/></svg>', name: "Archery",
  title: "Archery — Aim Less, Shoot More",
  desc: "Thread the bars, hit SUCCESS, climb.",
  help: "Drag to aim — the dotted line previews your shot. Release to loose. Solo is a level climb: score the quota in 10 arrows to advance. Bars speed up, multiply, the target shrinks, starts moving, and wind joins in. 2 Players: 6 arrows each on one phone. Invite: a challenge message to a friend.",
  start(stage, setScore) {
    const W = 340, H = 460, GY = H - 44;
    const cv = document.createElement("canvas");
    cv.width = W; cv.height = H;
    cv.style.touchAction = "none";
    stage.appendChild(cv);
    const ctx = cv.getContext("2d");
    const TGT = { x: 252, y: 96, r: 46 };
    const TGT_Y = 96;
    const HAND = { x: 64, y: GY - 60 };
    const PCOL = ["#FFFFFF", "#58B0E6"];
    const THEMES = [
      { name: "Night Range", top: "#0B0B0E", bot: "#1A1A28", hill: "#0D0D14", stars: true },
      { name: "Dawn Ridge", top: "#1B2340", bot: "#51386B", hill: "#120E24", stars: true },
      { name: "Ember Dusk", top: "#2A1428", bot: "#7A3038", hill: "#180B18", stars: false },
      { name: "Meadow Dark", top: "#0C241C", bot: "#22573E", hill: "#07170F", stars: false },
      { name: "Storm Field", top: "#141C26", bot: "#3A5A68", hill: "#0B131B", stars: false },
      { name: "Moonlight", top: "#0A1030", bot: "#2C3C7A", hill: "#090D22", stars: true },
    ];
    const NEW_AT = { 2: "The bars move faster", 3: "One more bar!",
      4: "The target moves!", 5: "Faster bars, smaller target",
      6: "Wind joins the game 💨", 7: "One more bar!",
      8: "The wind picks up", 9: "One more bar!",
      10: "Everything is faster now" };
    function levelCfg(n) {
      const spMul = Math.min(2.2, 1 + (n - 1) * 0.14);
      const count = Math.min(5, 3 + Math.floor((n - 1) / 2));
      const w = n >= 4 ? 84 : 70;
      const base = [
        { y: 180, x: 150, v: -0.7 }, { y: 232, x: 40, v: 0.9 },
        { y: 282, x: 196, v: -1.1 }, { y: 148, x: 60, v: 1.2 },
        { y: 258, x: 236, v: -1.45 },
      ].slice(0, count).map(bb => ({ y: bb.y, x: bb.x, w, v: bb.v * spMul }));
      return {
        quota: Math.min(240, 50 + (n - 1) * 20),
        bars: base,
        tgtR: Math.max(30, 46 - (n - 1) * 2),
        moveAmp: n >= 4 ? Math.min(34, 8 + (n - 4) * 5) : 0,
        moveSp: 0.55 + Math.max(0, n - 4) * 0.09,
        wind: n >= 6 ? (n % 2 ? 1 : -1) *
          Math.min(0.055, 0.02 + (n - 6) * 0.008) : 0,
      };
    }
    let bars = [], arrow = null, stuck = [], aim = null;
    let parts = [];                        // confetti / hit sparks
    let scores = [0, 0], shots = [0, 0], turn = 0;
    let mode = "solo", state = "intro", note = "", noteT = 0;
    let frame = 0, raf = 0, dead = false;
    let level = 1, cfg = levelCfg(1), banked = 0;
    let best = +(nxGet("nx_archery_best") || 0);
    let bestLevel = +(nxGet("nx_archery_level") || 1);
    // Phase 94 (owner: "যে লেভেলে রেখে আসবো সেখান থেকে পরে
    // আসে না কেনো"): bestLevel above is only a display
    // record — the run itself always restarted at Level 1.
    // Now the solo run is saved as {level, banked} and
    // RESUMED on open; a 🆕 New run button starts over.
    let resumed = false;
    const loadRun = () => {
      try {
        const r = JSON.parse(nxGet("nx_archery_run") || "null");
        return r && r.level >= 1 ? r : null;
      } catch (e) { return null; }
    };
    const saveRun = (lv, bk) => {
      if (mode !== "solo") return;
      try {
        nxSet("nx_archery_run",
          JSON.stringify({ level: lv, banked: bk }));
      } catch (e) { /* storage full/blocked: play on */ }
    };
    const theme = () => THEMES[(level - 1) % THEMES.length];
    const perPlayer = () => (mode === "solo" ? 10 : 6);
    const leftFor = p => perPlayer() - shots[p];

    function startLevel(n, keepBanked) {
      level = n; cfg = levelCfg(n);
      if (!keepBanked) banked = 0;
      TGT.r = cfg.tgtR; TGT.y = TGT_Y;
      bars = cfg.bars.map(bb => ({ ...bb }));
      arrow = null; stuck = []; aim = null; parts = [];
      scores = [0, 0]; shots = [0, 0]; turn = 0;
      state = mode === "solo" ? "intro" : "aim";
      note = ""; noteT = 0;
      if (n > bestLevel) {
        bestLevel = n;
        nxSet("nx_archery_level", bestLevel);
      }
      saveRun(level, banked);
      showScore();
    }
    const reset = () => (mode === "solo" ? startSolo()
                                         : startLevel(1, false));
    function showScore() {
      if (mode === "solo")
        setScore("🏹 Level " + level + " · " + scores[0] + "/" +
          cfg.quota + " · Arrows: " + leftFor(0) +
          " · Total: " + (banked + scores[0]));
      else
        setScore("P1 " + scores[0] + " · P2 " + scores[1] +
          (state === "over" ? " · Finished" :
            " · Player " + (turn + 1) + " · Arrows: " + leftFor(turn)));
    }
    const burst = (x, y, cols, n) => {
      for (let i = 0; i < n; i++)
        parts.push({ x, y, vx: (Math.random() - 0.5) * 4.4,
          vy: -Math.random() * 3.6 - 0.6, life: 46 + Math.random() * 26,
          c: cols[i % cols.length], s: 2 + Math.random() * 3 });
    };
    const finishShot = (pts, msg) => {
      scores[turn] += pts;
      shots[turn] += 1;
      note = msg; noteT = 55; state = "show";
      if (arrow) {
        if (pts > 0)
          burst(arrow.x, arrow.y, ["#FFD93D", "#58B0E6", "#FFFFFF"], 16);
        stuck.push(arrow); arrow = null;
      }
      if (stuck.length > 14) stuck.shift();
      showScore();
      return true;
    };
    const advance = () => {
      if (mode === "solo") {
        if (shots[0] < perPlayer()) { state = "aim"; showScore(); return; }
        if (scores[0] >= cfg.quota) {
          banked += scores[0];
          if (banked > best) {
            best = banked;
            nxSet("nx_archery_best", best);
          }
          burst(TGT.x, TGT.y, ["#FFD93D", "#58B0E6", "#7BE0A3", "#FFFFFF"], 70);
          state = "clear"; noteT = 110;
          saveRun(level + 1, banked);
        } else {
          if (banked + scores[0] > best) {
            best = banked + scores[0];
            nxSet("nx_archery_best", best);
          }
          state = "fail";
        }
      } else {
        const other = 1 - turn;
        if (shots[other] < perPlayer()) turn = other;
        state = shots[0] >= perPlayer() && shots[1] >= perPlayer()
          ? "over" : "aim";
      }
      showScore();
    };
    // The target is a board standing at x = TGT.x: the arrow
    // scores where it crosses that plane, by height from the
    // centre — not at the rim, where every shot would land.
    const planeHit = () => {
      if (!(arrow.px < TGT.x && arrow.x >= TGT.x)) return false;
      const t = (TGT.x - arrow.px) / (arrow.x - arrow.px);
      const yc = arrow.py + (arrow.y - arrow.py) * t;
      const dy = Math.abs(yc - TGT.y);
      if (dy > TGT.r) return false;
      arrow.x = TGT.x; arrow.y = yc;
      if (dy <= TGT.r * 0.33) return finishShot(50, "🎯 BULLSEYE! +50");
      if (dy <= TGT.r * 0.65) return finishShot(25, "Great shot! +25");
      return finishShot(10, "On target! +10");
    };
    const resolveHit = () => {
      for (const b of bars)
        if (arrow.x >= b.x && arrow.x <= b.x + b.w &&
            arrow.y >= b.y - 4 && arrow.y <= b.y + 11)
          return finishShot(0, "Blocked by a bar!");
      if (arrow.y >= GY) return finishShot(0, "Into the ground.");
      if (arrow.x > W + 12 || arrow.x < -12 || arrow.y < -24)
        return finishShot(0, "Missed — it flew away.");
      return false;
    };
    const drawArcher = (ang) => {
      const col = PCOL[turn];
      ctx.strokeStyle = col; ctx.fillStyle = col;
      ctx.lineWidth = 4; ctx.lineCap = "round";
      const bx = 52, by = GY;
      ctx.beginPath();
      ctx.moveTo(bx, by - 34);
      ctx.lineTo(bx - 9, by); ctx.moveTo(bx, by - 34);
      ctx.lineTo(bx + 11, by);
      ctx.moveTo(bx, by - 34);
      ctx.lineTo(bx + 3, by - 62);
      ctx.stroke();
      ctx.beginPath();
      ctx.arc(bx + 5, by - 70, 8, 0, 7); ctx.fill();
      const hx = bx + 12, hy = by - 60;
      ctx.beginPath();
      ctx.moveTo(bx + 3, by - 58);
      ctx.lineTo(hx + Math.cos(ang) * 14, hy + Math.sin(ang) * 14);
      ctx.moveTo(bx + 3, by - 58);
      ctx.lineTo(bx - 8, by - 50);
      ctx.stroke();
      ctx.save();
      ctx.translate(hx, hy); ctx.rotate(ang);
      ctx.beginPath(); ctx.arc(10, 0, 20, -1.15, 1.15); ctx.stroke();
      ctx.lineWidth = 1.6;
      ctx.beginPath();
      ctx.moveTo(10 + 20 * Math.cos(-1.15), 20 * Math.sin(-1.15));
      ctx.lineTo(4, 0);
      ctx.lineTo(10 + 20 * Math.cos(1.15), 20 * Math.sin(1.15));
      ctx.stroke();
      ctx.restore();
      ctx.font = "bold 12px system-ui"; ctx.textAlign = "center";
      ctx.fillText(mode === "solo" ? "" : "P" + (turn + 1), bx, by + 18);
    };
    const drawArrowShape = (a, col) => {
      const ang = Math.atan2(a.vy, a.vx);
      ctx.strokeStyle = col; ctx.fillStyle = col; ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.moveTo(a.x - Math.cos(ang) * 22, a.y - Math.sin(ang) * 22);
      ctx.lineTo(a.x, a.y);
      ctx.stroke();
      ctx.beginPath();
      ctx.moveTo(a.x + Math.cos(ang) * 6, a.y + Math.sin(ang) * 6);
      ctx.lineTo(a.x - Math.cos(ang + 2.6) * 8,
                 a.y - Math.sin(ang + 2.6) * 8);
      ctx.lineTo(a.x - Math.cos(ang - 2.6) * 8,
                 a.y - Math.sin(ang - 2.6) * 8);
      ctx.closePath(); ctx.fill();
    };
    const panel = (lines) => {
      ctx.fillStyle = "rgba(6,6,12,.78)";
      ctx.beginPath(); ctx.roundRect(28, H / 2 - 92, W - 56, 184, 18);
      ctx.fill();
      ctx.strokeStyle = "rgba(255,143,190,.65)"; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.roundRect(28, H / 2 - 92, W - 56, 184, 18);
      ctx.stroke();
      ctx.textAlign = "center";
      lines.forEach(([txt, font, col, dy]) => {
        ctx.font = font; ctx.fillStyle = col;
        ctx.fillText(txt, W / 2, H / 2 + dy);
      });
    };
    const draw = () => {
      const th = mode === "solo" ? theme() : THEMES[0];
      const sky = ctx.createLinearGradient(0, 0, 0, H);
      sky.addColorStop(0, th.top); sky.addColorStop(1, th.bot);
      ctx.fillStyle = sky; ctx.fillRect(0, 0, W, H);
      if (th.stars) {
        ctx.fillStyle = "rgba(255,255,255,.75)";
        for (let i = 0; i < 26; i++) {
          const sx = (i * 67 + 23) % W, sy = (i * 41 + 11) % 150;
          ctx.fillRect(sx, sy, i % 3 === 0 ? 2 : 1, i % 3 === 0 ? 2 : 1);
        }
        ctx.fillStyle = "#F4F1DE";                    // the moon
        ctx.beginPath(); ctx.arc(38, 40, 13, 0, 7); ctx.fill();
        ctx.fillStyle = th.top;
        ctx.beginPath(); ctx.arc(45, 36, 11, 0, 7); ctx.fill();
      }
      // distant hills + ground
      ctx.fillStyle = th.hill;
      ctx.beginPath();
      ctx.moveTo(0, GY);
      ctx.quadraticCurveTo(80, GY - 46, 170, GY);
      ctx.quadraticCurveTo(255, GY - 34, W, GY);
      ctx.closePath(); ctx.fill();
      ctx.strokeStyle = "rgba(255,255,255,.28)"; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.moveTo(8, GY); ctx.lineTo(W - 8, GY);
      ctx.stroke();
      // HUD chip: level + theme name, so a new level is obvious
      ctx.textAlign = "left";
      ctx.font = "bold 12px system-ui";
      const chip = mode === "solo"
        ? "LEVEL " + level + " · " + th.name : "2 PLAYERS";
      const cw = ctx.measureText(chip).width + 18;
      ctx.fillStyle = "rgba(6,6,12,.55)";
      ctx.beginPath(); ctx.roundRect(10, 10, cw, 22, 11); ctx.fill();
      ctx.fillStyle = "#FFD9E8";
      ctx.fillText(chip, 19, 25);
      if (cfg.wind) {
        ctx.textAlign = "right"; ctx.fillStyle = "#BFE3FF";
        ctx.font = "bold 13px system-ui";
        ctx.fillText("💨 WIND " + (cfg.wind > 0 ? "→" : "←"),
                     W - 12, 25);
      }
      ctx.textAlign = "center";
      ctx.fillStyle = "#F2F3F5";
      ctx.font = "bold 15px system-ui";
      ctx.fillText("S U C C E S S", TGT.x, TGT.y - TGT.r - 16);
      // target on its pole, rings by the level's radius
      ctx.strokeStyle = "rgba(0,0,0,.45)"; ctx.lineWidth = 5;
      ctx.beginPath(); ctx.moveTo(TGT.x, TGT.y + TGT.r);
      ctx.lineTo(TGT.x, GY); ctx.stroke();
      const rings = [[1, "#F2F3F5"], [0.78, "#17171C"],
                     [0.58, "#F2F3F5"], [0.33, "#E23A3A"]];
      rings.forEach(([f, c]) => {
        ctx.fillStyle = c;
        ctx.beginPath(); ctx.arc(TGT.x, TGT.y, TGT.r * f, 0, 7);
        ctx.fill();
      });
      ctx.fillStyle = "#C9CDD4";
      bars.forEach(b => {
        ctx.beginPath();
        ctx.roundRect(b.x, b.y, b.w, 7, 3.5); ctx.fill();
        ctx.fillStyle = "rgba(255,255,255,.5)";
        ctx.fillRect(b.x + 3, b.y + 1, b.w - 6, 2);
        ctx.fillStyle = "#C9CDD4";
      });
      const ang = aim ? aim.ang
        : (arrow ? Math.atan2(arrow.vy, arrow.vx) : -0.72);
      drawArcher(state === "over" ? -0.72 : ang);
      stuck.forEach(a => drawArrowShape(a, "rgba(230,230,235,.75)"));
      if (arrow) drawArrowShape(arrow, "#FFFFFF");
      if (aim && state === "aim") {
        let px = HAND.x, py = HAND.y;
        let vx = Math.cos(aim.ang) * aim.sp,
            vy = Math.sin(aim.ang) * aim.sp;
        ctx.fillStyle = "rgba(255,255,255,.8)";
        for (let i = 0; i < 30; i++) {
          vy += 0.35; vx += cfg.wind; px += vx; py += vy;
          if (i % 2 === 0) {
            ctx.beginPath(); ctx.arc(px, py, 2.2, 0, 7); ctx.fill();
          }
          if (py > GY) break;
        }
      }
      parts.forEach(pt => {
        ctx.globalAlpha = Math.max(0, pt.life / 60);
        ctx.fillStyle = pt.c;
        ctx.fillRect(pt.x - pt.s / 2, pt.y - pt.s / 2, pt.s, pt.s);
      });
      ctx.globalAlpha = 1;
      if (note && (state === "show" || state === "aim")) {
        ctx.font = "bold 17px system-ui"; ctx.textAlign = "center";
        ctx.fillStyle = note.includes("+") ? "#FFD93D" : "#E8E4DA";
        ctx.fillText(note, W / 2, 336);
      }
      // quota progress, solo only
      if (mode === "solo" && state !== "intro") {
        ctx.fillStyle = "rgba(255,255,255,.18)";
        ctx.beginPath(); ctx.roundRect(60, H - 26, W - 120, 8, 4);
        ctx.fill();
        ctx.fillStyle = scores[0] >= cfg.quota ? "#7BE0A3" : "#58B0E6";
        ctx.beginPath();
        ctx.roundRect(60, H - 26,
          (W - 120) * Math.min(1, scores[0] / cfg.quota), 8, 4);
        ctx.fill();
      }
      if (state === "intro") {
        panel([
          ["LEVEL " + level, "bold 40px system-ui", "#FFD93D", -52],
          [th.name, "bold 17px system-ui", "#FFFFFF", -22],
          ["Score " + cfg.quota + " in 10 arrows to advance",
           "13px system-ui", "#E8E4DA", 8],
          [NEW_AT[level] || (level === 1
             ? "Thread the bars. Hit SUCCESS."
             : "Faster, smaller, trickier…"),
           "bold 13px system-ui", "#58B0E6", 34],
          [resumed
             ? "↩ Resumed — your saved run continues here"
             : "Best level reached: " + bestLevel,
           "12px system-ui", resumed ? "#7BE0A3" : "#B9BDC7", 58],
          ["— tap to start —", "bold 13px system-ui", "#FFFFFF", 80],
        ]);
      } else if (state === "clear") {
        panel([
          ["🎉 LEVEL " + level + " CLEARED!", "bold 24px system-ui",
           "#7BE0A3", -34],
          ["You scored " + scores[0] + " of " + cfg.quota + " needed",
           "14px system-ui", "#FFFFFF", -4],
          ["Total so far: " + banked, "13px system-ui", "#E8E4DA", 20],
          ["— tap for Level " + (level + 1) + " —",
           "bold 14px system-ui", "#FFD93D", 52],
        ]);
      } else if (state === "fail") {
        panel([
          ["Out of arrows", "bold 24px system-ui", "#FF9C9C", -34],
          ["You scored " + scores[0] + " — the level needs " +
           cfg.quota, "13px system-ui", "#FFFFFF", -4],
          ["The doer shoots again 😉", "13px system-ui", "#E8E4DA", 20],
          ["— tap to retry Level " + level + " —",
           "bold 14px system-ui", "#FFD93D", 52],
        ]);
      } else if (state === "over") {
        panel([
          [scores[0] === scores[1] ? "🤝 It's a draw!"
            : "🏆 Player " + (scores[0] > scores[1] ? 1 : 2) + " wins!",
           "bold 22px system-ui", "#FFD93D", -26],
          ["P1 " + scores[0] + " · P2 " + scores[1],
           "15px system-ui", "#FFFFFF", 4],
          ["— ↻ Restart to play again —", "13px system-ui",
           "#E8E4DA", 34],
        ]);
      }
    };
    const step = () => {
      if (dead) return;
      frame++;
      bars.forEach(b => {
        b.x += b.v;
        if (b.x > W + 6) b.x = -b.w - 6;
        if (b.x + b.w < -6) b.x = W + 6;
      });
      if (cfg.moveAmp)
        TGT.y = TGT_Y + Math.sin(frame * cfg.moveSp * 0.03) * cfg.moveAmp;
      parts = parts.filter(pt => pt.life > 0);
      parts.forEach(pt => {
        pt.x += pt.vx; pt.y += pt.vy; pt.vy += 0.12; pt.life--;
      });
      if (state === "fly" && arrow) {
        let done = false;
        for (let k = 0; k < 2 && !done; k++) {   // sub-steps: no tunnelling
          arrow.px = arrow.x; arrow.py = arrow.y;
          arrow.vy += 0.35 / 2;
          arrow.vx += cfg.wind / 2;
          arrow.x += arrow.vx / 2;
          arrow.y += arrow.vy / 2;
          done = planeHit() || resolveHit();
        }
      } else if (state === "show") {
        if (--noteT <= 0) { note = ""; advance(); }
      } else if (state === "clear") {
        if (--noteT <= 0) startLevel(level + 1, true);
      }
      draw();
      raf = requestAnimationFrame(step);
    };
    const pos = e => {
      const r = cv.getBoundingClientRect();
      return { x: (e.clientX - r.left) * W / r.width,
               y: (e.clientY - r.top) * H / r.height };
    };
    const setAim = e => {
      const p = pos(e);
      const dx = p.x - HAND.x, dy = p.y - HAND.y;
      let ang = Math.atan2(dy, dx);
      ang = Math.max(-1.35, Math.min(0.12, ang));
      const sp = Math.max(11, Math.min(27,
        Math.hypot(dx, dy) / 8));
      aim = { ang, sp };
    };
    cv.addEventListener("pointerdown", e => {
      e.preventDefault();
      if (state === "intro") { state = "aim"; resumed = false; return; }
      if (state === "clear") { startLevel(level + 1, true); return; }
      if (state === "fail") { startLevel(level, true); return; }
      if (state !== "aim") return;
      setAim(e);
    });
    cv.addEventListener("pointermove", e => {
      if (aim && state === "aim") setAim(e);
    });
    const release = () => {
      if (!aim || state !== "aim") { aim = null; return; }
      arrow = { x: HAND.x, y: HAND.y, px: HAND.x, py: HAND.y,
                vx: Math.cos(aim.ang) * aim.sp,
                vy: Math.sin(aim.ang) * aim.sp };
      aim = null; state = "fly";
    };
    cv.addEventListener("pointerup", release);
    cv.addEventListener("pointercancel", () => { aim = null; });

    // Solo entry: resume the saved run when there is one,
    // otherwise a fresh Level 1 (Phase 94).
    const startSolo = () => {
      mode = "solo";
      const r = loadRun();
      if (r && (r.level > 1 || r.banked > 0)) {
        banked = r.banked; resumed = true;
        startLevel(r.level, true);
      } else {
        resumed = false;
        startLevel(1, false);
      }
    };

    // controls row
    const row = document.createElement("div");
    row.className = "grow arch-row";
    const mkBtn = (label, fn) => {
      const b = document.createElement("button");
      b.textContent = label; b.onclick = fn;
      row.appendChild(b); return b;
    };
    mkBtn("👤 Solo", startSolo);
    mkBtn("👥 2 Players", () => { mode = "2p"; startLevel(1, false); });
    const inviteBox = document.createElement("div");
    inviteBox.className = "arch-invite";
    inviteBox.hidden = true;
    mkBtn("🏹 Invite friend", async () => {
      inviteBox.hidden = !inviteBox.hidden;
      if (inviteBox.hidden) return;
      inviteBox.textContent = "Loading friends…";
      let users = [];
      try {
        const r = await api("/me/following");
        users = r.users || [];
      } catch (e) { users = []; }
      inviteBox.innerHTML = "";
      const head = document.createElement("div");
      head.className = "arch-invite-head";
      head.textContent = users.length
        ? "Challenge a friend — they get a message with your best:"
        : "You are not following anyone yet — follow a friend first, then invite them.";
      inviteBox.appendChild(head);
      users.slice(0, 12).forEach(u => {
        const b = document.createElement("button");
        b.className = "arch-invite-row";
        b.textContent = "🏹 " + (u.name || "Friend");
        b.onclick = async () => {
          b.disabled = true;
          const text = "🏹 I challenge you to Archery on Nexora " +
            "Social! I reached Level " + bestLevel + " with a " +
            "best total of " + best + " — open the Games page " +
            "and beat it. The doer is already shooting 😉";
          try {
            await api("/messages/" + u.telegram_id,
              { method: "POST", body: JSON.stringify({ text }) });
            b.textContent = "✓ Challenge sent to " + (u.name || "friend");
          } catch (e) {
            b.disabled = false;
            b.textContent = "Could not send — tap to retry";
          }
        };
        inviteBox.appendChild(b);
      });
    });
    mkBtn("↻ Restart", () => startLevel(mode === "solo" ? level : 1,
                                        mode === "solo"));
    mkBtn("🆕 New run", () => {
      if (mode !== "solo") return;
      resumed = false;
      startLevel(1, false);
    });
    stage.appendChild(row);
    stage.appendChild(inviteBox);

    startSolo();
    raf = requestAnimationFrame(step);
    return () => { dead = true; cancelAnimationFrame(raf); };
  }
});

// --------------------------------------------- Phase 195: Forest Drive --
// Phase 300 (owner Dec 14, 12:46 Dhaka): the closed dirt loop becomes
// an endless road — thousands of km, scenery blending gradually
// through forest, meadow, village settlement (houses + shops),
// desert, snow, coast and city (buildings, shopfronts, lamps), with
// a distance counter and best distance. Segments recycle around the
// jeep (bounded memory), colours lerp over a blend zone so nothing
// hard-cuts, and the touch controls sit clear of the bottom nav
// (body.game-open hides the nav; see style.css Phase 300 block).
// Original Phase 195: 3D autumn-forest driving game from his
// reference video, rebuilt in our stack (vanilla JS + vendored
// Three.js r149, no React, no CDN). Arcade physics: gas/brake/
// reverse, speed-sensitive steering, grass slows you down, roadside
// objects stop you (no damage model). Best speed + best distance
// stored per account (nxGet/nxSet) — games award no points.
registerGame({
  id: "forest-drive", icon: '<svg viewBox="0 0 64 64"><rect x="2" y="2" width="60" height="60" rx="14" fill="#BFE3F2"/><circle cx="50" cy="13" r="6" fill="#FFD93D"/><path d="M12 30 l5-10 h4 l5 10z" fill="#2FA84F"/><rect x="16" y="30" width="2" height="6" fill="#8B5E34"/><path d="M46 28 l5-8 h4 l5 8z" fill="#2FA84F"/><rect x="50" y="28" width="2" height="8" fill="#8B5E34"/><rect x="6" y="42" width="52" height="12" rx="6" fill="#6B7280"/><line x1="10" y1="48" x2="54" y2="48" stroke="#F9FAFB" stroke-width="2" stroke-dasharray="6 6"/><path d="M16 42 v-6 h10 l4-6 h8 l4 6 h6 v6z" fill="#E5484D"/><circle cx="22" cy="43" r="4" fill="#1F2937"/><circle cx="22" cy="43" r="1.6" fill="#D1D5DB"/><circle cx="42" cy="43" r="4" fill="#1F2937"/><circle cx="42" cy="43" r="1.6" fill="#D1D5DB"/></svg>', name: "Forest Drive",
  title: "Forest Drive",
  desc: "Endless road — villages, desert, snow and city, thousands of km. Earn coins, build your car in the Garage.",
  help: "WASD or arrow keys to drive. On your phone use the ◀ ▶ steer and GAS / BRAKE buttons below.",
  start(stage, setScore) {
    if (typeof THREE === "undefined" || !window.WebGLRenderingContext) {
      const p = document.createElement("p");
      p.className = "hint";
      p.textContent = "3D is not available on this device — try another phone or browser.";
      stage.appendChild(p);
      return () => {};
    }
    // --- endless road maths: centreline curve + gentle hills ---
    const ROAD_W = 5, SEG_LEN = 24, SEG_N = 22;
    const roadX = (z) => 18 * Math.sin(z * 0.004) + 10 * Math.sin(z * 0.011 + 1.7);
    const roadY = (z) => 2.0 * Math.sin(z * 0.008) + 1.1 * Math.sin(z * 0.021 + 0.6);
    const roadDist = (x, z) => Math.abs(x - roadX(z));
    // --- biomes: lengths in km, colours lerp across the blend zone ---
    // Phase 302: every biome unmistakable at a glance — own sky,
    // ground, road width/edges, leaf colours, landmark, fog depth.
    const BIOMES = [
      { name: "forest", label: "the Forest", km: 2.2, ground: 0x2E6B34, sky: 0xA8D8B9,
        fog: 0x8FC7A4, fogN: 28, fogF: 105, road: 0x8A6B4A, edge: 0xF5E9C9, roadW: 4.6,
        leaf: [0x1E5B2A, 0x2F7A3E, 0x3E8C46], pineCol: 0x1E5B2A, tuft: 0x2F7A3E,
        landmark: "bigtree", objs: [["tree", .6], ["pine", .4]] },
      { name: "meadow", label: "the Meadow", km: 1.8, ground: 0x86C95C, sky: 0x8FD0F2,
        fog: 0xCDEFFA, fogN: 55, fogF: 175, road: 0xC9B18C, edge: 0xFFFFFF, roadW: 5,
        leaf: [0x57A047, 0x6FA84F, 0x86C95C], pineCol: 0x2F6B33, tuft: 0xF27BA7,
        landmark: "windmill", objs: [["tree", .35], ["tuft", .45], ["house", .2]] },
      { name: "village", label: "the Village", km: 2.0, ground: 0x7FA653, sky: 0xA5DCF5,
        fog: 0xD8F0F8, fogN: 50, fogF: 165, road: 0x9C8B74, edge: 0xFFE9A8, roadW: 4.4,
        leaf: [0x3E8C46, 0x57A047], pineCol: 0x2F6B33, tuft: 0x57A047,
        landmark: "watertower",
        objs: [["house", .44], ["shop", .26], ["stall", .15], ["tree", .15]] },
      { name: "desert", label: "the Desert", km: 2.2, ground: 0xE8C87E, sky: 0xF7DC9E,
        fog: 0xF9E8BC, fogN: 55, fogF: 175, road: 0xD9B878, edge: 0xFFF3D6, roadW: 5.2,
        leaf: [0x3E7C4F], pineCol: 0x3E7C4F, tuft: 0xC2A35C,
        landmark: "mesa", objs: [["cactus", .5], ["dune", .28], ["tuft", .22]] },
      { name: "snow", label: "the Snowfields", km: 1.8, ground: 0xF4F8FB, sky: 0xC9DCEC,
        fog: 0xE8F1F8, fogN: 40, fogF: 130, road: 0x8FA3B5, edge: 0xFFFFFF, roadW: 5,
        leaf: [0xDCEEE8, 0xBFDCD2], pineCol: 0xBFDCD2, tuft: 0xE8F1F8,
        landmark: "lake", objs: [["pine", .7], ["lamp", .3]] },
      { name: "coast", label: "the Coast", km: 1.8, ground: 0xEED9A4, sky: 0x6FC4F5,
        fog: 0xBDE9F8, fogN: 55, fogF: 180, road: 0x7E8894, edge: 0xFFFFFF, roadW: 5.4,
        leaf: [0x2FA84F, 0x57A047], pineCol: 0x2F6B33, tuft: 0xE8C87E,
        landmark: "boat", objs: [["palm", .42], ["house", .26], ["stall", .16], ["lamp", .16]] },
      { name: "city", label: "the City", km: 2.4, ground: 0x565D66, sky: 0x7C8DB5,
        fog: 0x9AA8C4, fogN: 45, fogF: 150, road: 0x33373D, edge: 0xFFD93D, roadW: 7,
        leaf: [0x3E7C4F], pineCol: 0x2F6B33, tuft: 0x6B7280,
        landmark: "billboard", objs: [["building", .5], ["shop", .3], ["lamp", .2]] },
    ];
    const CYCLE_KM = BIOMES.reduce((a, b) => a + b.km, 0);
    const BLEND_KM = 0.6;
    const biomeAt = (km) => {
      let d = ((km % CYCLE_KM) + CYCLE_KM) % CYCLE_KM;
      for (let i = 0; i < BIOMES.length; i++) {
        const b = BIOMES[i];
        if (d < b.km) {
          const left = b.km - d;
          const t = left < BLEND_KM
            ? (() => { const u = 1 - left / BLEND_KM; return u * u * (3 - 2 * u); })()
            : 0;
          return { a: b, b: BIOMES[(i + 1) % BIOMES.length], t };
        }
        d -= b.km;
      }
      return { a: BIOMES[0], b: BIOMES[1], t: 0 };
    };
    const lerpCol = (c1, c2, t) => {
      const r = Math.round(((c1 >> 16) & 255) + (((c2 >> 16) & 255) - ((c1 >> 16) & 255)) * t);
      const g = Math.round(((c1 >> 8) & 255) + (((c2 >> 8) & 255) - ((c1 >> 8) & 255)) * t);
      const b = Math.round((c1 & 255) + ((c2 & 255) - (c1 & 255)) * t);
      return (r << 16) | (g << 8) | b;
    };
    const biomeCol = (km, key) => {
      const m = biomeAt(km);
      return lerpCol(m.a[key], m.b[key], m.t);
    };
    const biomeNum = (km, key) => {
      const m = biomeAt(km);
      return m.a[key] + (m.b[key] - m.a[key]) * m.t;
    };
    // --- Phase 302: milestone bonus coins + Garage wallet ---
    // Coins come ONLY from driving milestones (coins only,
    // separate from Nexora points). Saved per member.
    const FD_MILE_KM = 5;
    const fdBonusFor = (km) => km % 100 === 0 ? 2500
      : km % 50 === 0 ? 1000 : km % 25 === 0 ? 500 : 100;
    const FD_GARAGE = {
      colors: [
        { id: "red", name: "Classic Red", price: 0, hex: 0xC0392B },
        { id: "sky", name: "Sky Blue", price: 150, hex: 0x2F7FBF },
        { id: "lime", name: "Lime Green", price: 150, hex: 0x57A047 },
        { id: "orange", name: "Sunset Orange", price: 200, hex: 0xE86A17 },
        { id: "purple", name: "Royal Purple", price: 250, hex: 0x7C3AED },
        { id: "pink", name: "Candy Pink", price: 250, hex: 0xEC4899 },
        { id: "black", name: "Midnight Black", price: 400, hex: 0x1F2937 },
        { id: "gold", name: "Golden", price: 600, hex: 0xD9A404 },
      ],
      // Phase 306: every car visibly distinct AND performs
      // differently — top speed / acceleration / handling stats
      // shown in the Garage; pricier = faster (Monster trades
      // top speed for off-road power). Phase 370: best car reaches 320 km/h (owner).
      models: [
        { id: "jeep", name: "Jeep", price: 0, topKmh: 240, accel: 0.62, handling: 0.62, offroad: 26 },
        { id: "pickup", name: "Pickup Truck", price: 800, topKmh: 265, accel: 0.72, handling: 0.58, offroad: 28 },
        { id: "sport", name: "Sport Car", price: 1200, topKmh: 295, accel: 0.9, handling: 0.92, offroad: 20 },
        { id: "monster", name: "Monster Truck", price: 1800, topKmh: 280, accel: 0.8, handling: 0.5, offroad: 42 },
        { id: "hyper", name: "Hyper GT", price: 3000, topKmh: 320, accel: 1, handling: 1, offroad: 22, isNew: true },
      ],
      roads: [
        { id: "classic", name: "Classic Road", price: 0, edge: null, dash: 0xF9FAFB },
        { id: "sunset", name: "Sunset Glow", price: 500, edge: 0xFB923C, dash: 0xFDE68A },
        { id: "neon", name: "Neon Nights", price: 700, edge: 0x22D3EE, dash: 0x22D3EE },
        { id: "royal", name: "Royal Violet", price: 900, edge: 0xA78BFA, dash: 0xE9D5FF },
      ],
      extras: [
        { id: "none", name: "No Extra", price: 0 },
        { id: "flag", name: "Victory Flag", price: 200 },
        { id: "lights", name: "Roof Lights", price: 300 },
        { id: "rims", name: "Golden Rims", price: 350 },
      ],
    };
    const fdGarageDefaults = () => ({
      coins: 0,
      owned: ["red", "jeep", "classic", "none"],
      equip: { colors: "red", models: "jeep", roads: "classic", extras: "none" },
    });
    const fdLoadGarage = () => {
      const d = fdGarageDefaults();
      try {
        const raw = JSON.parse(nxGet("nx_forestdrive_garage") || "null");
        if (!raw || typeof raw !== "object") return d;
        const allIds = [].concat(...Object.values(FD_GARAGE).map((a) => a.map((i) => i.id)));
        if (Number.isFinite(raw.coins) && raw.coins >= 0)
          d.coins = Math.floor(raw.coins);
        if (Array.isArray(raw.owned))
          d.owned = [...new Set(d.owned.concat(
            raw.owned.filter((id) => allIds.includes(id))))];
        if (raw.equip && typeof raw.equip === "object")
          for (const cat of Object.keys(d.equip)) {
            const id = raw.equip[cat];
            if (FD_GARAGE[cat].some((i) => i.id === id) && d.owned.includes(id))
              d.equip[cat] = id;
          }
      } catch (e) { return fdGarageDefaults(); }
      return d;
    };
    const garage = fdLoadGarage();
    const fdSaveGarage = () => nxSet("nx_forestdrive_garage", JSON.stringify(garage));
    const fdItem = (cat, id) => FD_GARAGE[cat].find((i) => i.id === id) || FD_GARAGE[cat][0];
    const hash = (n) => {
      let t = (n * 2654435761) >>> 0;
      t = Math.imul(t ^ t >>> 15, 2246822519) >>> 0;
      return ((t ^ t >>> 13) >>> 0) / 4294967296;
    };
    // --- DOM: canvas + HUD (help chip/panel, minimap, speed, distance) ---
    const wrap = document.createElement("div");
    wrap.className = "fd-wrap";
    stage.appendChild(wrap);
    const cv = document.createElement("canvas");
    cv.className = "fd-canvas";
    wrap.appendChild(cv);
    const panel = document.createElement("div");
    panel.className = "fd-panel";
    const pTitle = document.createElement("b");
    pTitle.textContent = "Controls";
    const pClose = document.createElement("button");
    pClose.className = "fd-x";
    pClose.textContent = "×";
    pClose.onclick = () => { panel.hidden = true; nxSet("nx_forestdrive_help_seen", "1"); };
    panel.append(pTitle, pClose);
    [["W / ↑", "Gas"], ["S / ↓", "Brake / Reverse"], ["A D / ← →", "Steer"],
     ["🌿 Grass", "slows you down"],
     ["🔥 Nitro", "Shift key or NITRO button"],
     ["🚶 People", "standing and walking by the road"],
     ["🪙 Every 5 km", "bonus coins for the Garage"]].forEach((r) => {
      const row = document.createElement("div");
      row.className = "fd-row";
      const k = document.createElement("span");
      k.className = "fd-key";
      k.textContent = r[0];
      const v = document.createElement("span");
      v.textContent = r[1];
      row.append(k, v);
      panel.appendChild(row);
    });
    if (nxGet("nx_forestdrive_help_seen")) panel.hidden = true;
    wrap.appendChild(panel);
    const helpBtn = document.createElement("button");
    helpBtn.className = "fd-help-btn";
    helpBtn.textContent = "?";
    helpBtn.onclick = () => { panel.hidden = !panel.hidden; };
    wrap.appendChild(helpBtn);
    const mapCv = document.createElement("canvas");
    mapCv.className = "fd-map";
    mapCv.width = 104; mapCv.height = 104;
    wrap.appendChild(mapCv);
    const mapCtx = mapCv.getContext("2d");
    const speedEl = document.createElement("div");
    speedEl.className = "fd-speed";
    const speedNum = document.createElement("b");
    speedNum.textContent = "0";
    const speedUnit = document.createElement("span");
    speedUnit.textContent = "km/h";
    speedEl.append(speedNum, speedUnit);
    wrap.appendChild(speedEl);
    const distEl = document.createElement("div");
    distEl.className = "fd-dist";
    distEl.textContent = "0.0 km";
    wrap.appendChild(distEl);
    const coinEl = document.createElement("div");
    coinEl.className = "fd-coin";
    const updateCoins = () => { coinEl.textContent = "🪙 " + garage.coins; };
    updateCoins();
    wrap.appendChild(coinEl);
    const fdDriveAudio = createDriveAudio("engine");
    const fdSoundBtn = document.createElement("button");
    fdSoundBtn.className = "fd-sound-btn";
    wrap.appendChild(fdSoundBtn);
    fdDriveAudio.menu(wrap, fdSoundBtn);
    const bannerEl = document.createElement("div");
    bannerEl.className = "fd-banner";
    bannerEl.hidden = true;
    wrap.appendChild(bannerEl);
    const confCv = document.createElement("canvas");
    confCv.className = "fd-confetti";
    wrap.appendChild(confCv);
    let garageOpen = false;
    const garageEl = document.createElement("div");
    garageEl.className = "fd-garage";
    garageEl.hidden = true;
    const gHead = document.createElement("div");
    gHead.className = "fd-garage-head";
    const gTitle = document.createElement("b");
    gTitle.textContent = "🛒 Garage";
    const gCoins = document.createElement("span");
    gCoins.className = "fd-garage-coins";
    const gClose = document.createElement("button");
    gClose.className = "fd-garage-x";
    gClose.textContent = "×";
    gClose.onclick = () => { garageEl.hidden = true; garageOpen = false; };
    gHead.append(gTitle, gCoins, gClose);
    const gMsg = document.createElement("div");
    gMsg.className = "fd-garage-msg";
    const gList = document.createElement("div");
    gList.className = "fd-garage-list";
    garageEl.append(gHead, gMsg, gList);
    wrap.appendChild(garageEl);
    const garageBtn = document.createElement("button");
    garageBtn.className = "fd-garage-btn";
    garageBtn.textContent = "🛒 Garage";
    garageBtn.onclick = () => {
      garageOpen = true;
      garageEl.hidden = false;
      renderGarage();
    };
    wrap.appendChild(garageBtn);
    // Phase 306: daily mission chip + nitro + near-miss popup.
    // Phase 370: no traffic in Forest Drive, so no near-miss
    // mission here (Highway keeps its own list unchanged).
    const fdMission = driveMissionLoad("nx_forestdrive_mission", 0, [
      { id: "dist", label: "Drive 15 km today", target: 15, reward: 300 },
      { id: "speed", label: "Reach 280 km/h today", target: 280, reward: 400 },
    ]);
    const missionEl = document.createElement("div");
    missionEl.className = "drv-mission";
    const updateMission = () => { missionEl.textContent = fdMission.text(); };
    updateMission();
    wrap.appendChild(missionEl);
    const popupEl = document.createElement("div");
    popupEl.className = "drv-popup";
    popupEl.hidden = true;
    wrap.appendChild(popupEl);
    let popupTimer = 0;
    const showPopup = (text) => {
      popupEl.textContent = text;
      popupEl.hidden = false;
      clearTimeout(popupTimer);
      popupTimer = setTimeout(() => { popupEl.hidden = true; }, 1400);
    };
    let nitro = 60;
    const nitroBtn = document.createElement("button");
    nitroBtn.className = "drv-nitro-btn";
    nitroBtn.textContent = "🔥 NITRO";
    wrap.appendChild(nitroBtn);
    // Phase 307: horn (traffic gives side) + drift buttons.
    const hornBtn = document.createElement("button");
    hornBtn.className = "drv-horn-btn";
    hornBtn.textContent = "📯 HORN";
    wrap.appendChild(hornBtn);
    const driftBtn = document.createElement("button");
    driftBtn.className = "drv-drift-btn";
    driftBtn.textContent = "🌀 DRIFT";
    wrap.appendChild(driftBtn);
    const nitroMeter = document.createElement("div");
    nitroMeter.className = "drv-nitro-meter";
    const nitroFill = document.createElement("div");
    nitroFill.className = "drv-nitro-fill";
    nitroMeter.appendChild(nitroFill);
    wrap.appendChild(nitroMeter);
    function renderGarage() {
      gCoins.textContent = "🪙 " + garage.coins;
      gList.textContent = "";
      const cats = [["colors", "🎨 Car Colour"], ["models", "🚗 Car"],
                    ["roads", "🛣️ Road"], ["extras", "✨ Extras"]];
      for (const [cat, label] of cats) {
        const h = document.createElement("div");
        h.className = "fd-garage-cat";
        h.textContent = label;
        gList.appendChild(h);
        for (const item of FD_GARAGE[cat]) {
          const row = document.createElement("div");
          row.className = "fd-garage-row";
          const nm = document.createElement("span");
          nm.className = "fd-garage-name";
          nm.textContent = (item.hex !== undefined ? "⬤ " : "") + item.name +
            (item.isNew ? "  🆕 NEW" : "");
          if (item.hex !== undefined)
            nm.style.color = "#" + item.hex.toString(16).padStart(6, "0");
          const btn = document.createElement("button");
          btn.className = "fd-garage-buy";
          const owned = garage.owned.includes(item.id);
          const equipped = garage.equip[cat] === item.id;
          btn.textContent = equipped ? "Equipped ✓"
            : owned ? "Equip" : "🪙 " + item.price;
          btn.disabled = equipped;
          btn.onclick = () => buyItem(cat, item);
          if (cat === "models") {
            // Phase 306: preview + stat bars so each car is a
            // real choice worth saving coins for.
            row.classList.add("fd-garage-row-car");
            const left = document.createElement("div");
            left.className = "fd-garage-carinfo";
            const pv = document.createElement("canvas");
            pv.className = "fd-garage-preview";
            pv.width = 140; pv.height = 72;
            drawCarPreview(pv, item.id,
              fdItem("colors", garage.equip.colors).hex);
            left.append(nm, pv);
            [["Speed " + item.topKmh + " km/h", item.topKmh / 320],
             ["Acceleration", item.accel],
             ["Handling", item.handling]].forEach(([label, frac]) => {
              const sr = document.createElement("div");
              sr.className = "fd-stat-row";
              const sl = document.createElement("span");
              sl.className = "fd-stat-label";
              sl.textContent = label;
              const bar = document.createElement("div");
              bar.className = "fd-stat-bar";
              const fill = document.createElement("div");
              fill.className = "fd-stat-fill";
              fill.style.width = Math.round(frac * 100) + "%";
              bar.appendChild(fill);
              sr.append(sl, bar);
              left.appendChild(sr);
            });
            row.append(left, btn);
          } else {
            row.append(nm, btn);
          }
          gList.appendChild(row);
        }
      }
    }
    const input = { gas: false, brake: false, left: false, right: false, nitro: false, drift: false };
    const touch = document.createElement("div");
    touch.className = "fd-touch";
    const mkBtn = (parent, label, key, cls) => {
      const b = document.createElement("button");
      b.className = "fd-btn " + cls;
      b.textContent = label;
      const on = (e) => { if (e) e.preventDefault(); input[key] = true; fdDriveAudio.ensure(); };
      const off = (e) => { if (e) e.preventDefault(); input[key] = false; };
      b.addEventListener("pointerdown", on);
      b.addEventListener("pointerup", off);
      b.addEventListener("pointercancel", off);
      b.addEventListener("pointerleave", off);
      parent.appendChild(b);
      return b;
    };
    const steerBox = document.createElement("div");
    steerBox.className = "fd-steer";
    mkBtn(steerBox, "◀", "left", "fd-left");
    mkBtn(steerBox, "▶", "right", "fd-right");
    const pedalBox = document.createElement("div");
    pedalBox.className = "fd-pedals";
    mkBtn(pedalBox, "BRAKE", "brake", "fd-brake");
    mkBtn(pedalBox, "GAS", "gas", "fd-gas");
    touch.append(steerBox, pedalBox);
    wrap.appendChild(touch);
    const nitroOn = (e) => { if (e) e.preventDefault(); input.nitro = true; fdDriveAudio.ensure(); };
    const nitroOff = (e) => { if (e) e.preventDefault(); input.nitro = false; };
    nitroBtn.addEventListener("pointerdown", nitroOn);
    nitroBtn.addEventListener("pointerup", nitroOff);
    nitroBtn.addEventListener("pointercancel", nitroOff);
    nitroBtn.addEventListener("pointerleave", nitroOff);
    const driftOn = (e) => { if (e) e.preventDefault(); input.drift = true; fdDriveAudio.ensure(); };
    const driftOff = (e) => { if (e) e.preventDefault(); input.drift = false; };
    driftBtn.addEventListener("pointerdown", driftOn);
    driftBtn.addEventListener("pointerup", driftOff);
    driftBtn.addEventListener("pointercancel", driftOff);
    driftBtn.addEventListener("pointerleave", driftOff);
    hornBtn.addEventListener("pointerdown", (e) => {
      if (e) e.preventDefault();
      fdDriveAudio.ensure();
      honk();
    });
    // --- Three.js scene ---
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x9A86C8);
    scene.fog = new THREE.Fog(0xA990C8, 55, 175);
    const camera = new THREE.PerspectiveCamera(62, 3 / 2, 0.1, 320);
    const renderer = new THREE.WebGLRenderer({ canvas: cv, antialias: true, powerPreference: "low-power" });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.outputEncoding = THREE.sRGBEncoding; if(globalThis.gfx393) gfx393.grade(renderer);
    scene.add(new THREE.HemisphereLight(0xC9B8E8, 0x8A5A2E, 0.95));
    const sun = new THREE.DirectionalLight(0xFFE0B3, 0.85);
    sun.position.set(40, 60, 20);
    scene.add(sun);
    // Phase 363: procedural PBR environment + shared FX rig.
    const fdEnvTex = gfx363Env(renderer, false);
    if (fdEnvTex) scene.environment = fdEnvTex;
    const fdFx = gfx363MakeFx({ scene, wrap, renderer, roadX, roadY,
      half: ROAD_W + 1.5, segLen: SEG_LEN,
      baseRatio: Math.min(window.devicePixelRatio || 1, 2),
      onRatio: () => sizeRenderer() });
    // Gradient sky dome (tinted by biome sky each frame).
    const fdSkyDome = new THREE.Mesh(
      new THREE.SphereGeometry(300, 24, 14),
      new THREE.MeshBasicMaterial({ fog: false, depthWrite: false,
        side: THREE.BackSide,
        map: gfx363CanvasTex("skyGrad", 16, 256, (g) => {
          const gr = g.createLinearGradient(0, 0, 0, 256);
          gr.addColorStop(0, "#7E93AD"); gr.addColorStop(0.55, "#C7D3DE");
          gr.addColorStop(0.82, "#F2EFE6"); gr.addColorStop(1, "#FFFFFF");
          g.fillStyle = gr; g.fillRect(0, 0, 16, 256);
        }) }));
    scene.add(fdSkyDome);
    // Shared geometry + material cache (bounded, reused by recycling).
    const GEO = {
      trunk: new THREE.CylinderGeometry(0.22, 0.34, 1.5, 6),
      blob: new THREE.IcosahedronGeometry(1.9, 1),
      pine: new THREE.ConeGeometry(1.7, 3.4, 10),
      tuft: new THREE.ConeGeometry(0.4, 1.2, 4),
      box: new THREE.BoxGeometry(1, 1, 1),
      roof: new THREE.ConeGeometry(1, 1, 4),
      pole: new THREE.CylinderGeometry(0.09, 0.11, 4.6, 6),
      lampHead: new THREE.IcosahedronGeometry(0.34, 0),
      cactus: new THREE.CylinderGeometry(0.34, 0.4, 2.6, 7),
      sphere: new THREE.SphereGeometry(1, 12, 8),
      disc: new THREE.CylinderGeometry(1, 1, 0.1, 18),
      tank: new THREE.CylinderGeometry(1.9, 1.9, 2.6, 12),
      mesa: new THREE.CylinderGeometry(4, 6.2, 5, 7),
      edge: new THREE.BoxGeometry(0.34, 0.05, SEG_LEN + 0.6),
      sea: new THREE.PlaneGeometry(110, SEG_LEN + 0.6),
      ground: new THREE.PlaneGeometry(260, SEG_LEN + 0.6),
      road: new THREE.PlaneGeometry(ROAD_W * 2, SEG_LEN + 0.6),
      dash: new THREE.BoxGeometry(0.32, 0.04, 2.2),
    };
    const matCache = {};
    const mat = (c, flat) => {
      const k = c + (flat ? "f" : "");
      if (!matCache[k]) matCache[k] = new THREE.MeshLambertMaterial(
        flat ? { color: c, flatShading: true } : { color: c });
      return matCache[k];
    };
    const setMatCol = (m, hex) => {
      if (m.color && m.color.setHex) m.color.setHex(hex);
      else if (m.params) m.params.color = hex;
    };
    // Building window texture (drawn once, shared).
    const winTex = (() => {
      const c = document.createElement("canvas");
      c.width = 64; c.height = 128;
      const g = c.getContext("2d");
      g.fillStyle = "#8A93A3"; g.fillRect(0, 0, 64, 128);
      g.fillStyle = "#FFE9A8";
      for (let y = 8; y < 120; y += 14)
        for (let x = 6; x < 56; x += 14) g.fillRect(x, y, 8, 9);
      const tex = new THREE.CanvasTexture(c);
      tex.encoding = THREE.sRGBEncoding;
      return tex;
    })();
    // Phase 363 items 2/5/6: PBR walls, painted old-wall texture
    // on houses/shops, warm emissive windows (intensity by biome).
    const buildingMats = [0x9AA5B1, 0xB08968, 0x7C8DA6, 0xA67C7C].map((c) =>
      new THREE.MeshStandardMaterial({ color: c, map: winTex,
        roughness: 0.62, metalness: 0.08,
        emissive: 0xFFC37A, emissiveMap: gfx363WindowsTex(false),
        emissiveIntensity: 0 }));
    const wallMats = [0xF2E3C6, 0xE8C39E, 0xD9E2EC, 0xF0D5C0, 0xCFE0C3]
      .map((c) => new THREE.MeshStandardMaterial({ color: c,
        map: gfx363WallTex(), roughness: 0.92, metalness: 0 }));
    const CANOPY = [0xD94F2B, 0xE8862E, 0xE9B949, 0xC23B22, 0x5A8C3C, 0x7BAE4A];
    const WALLS = [0xF2E3C6, 0xE8C39E, 0xD9E2EC, 0xF0D5C0, 0xCFE0C3];
    const ROOFS = [0xB5493A, 0x8A5A2E, 0x5B7C99, 0xA63D2F];
    const SIGNS = [0xE5484D, 0x2F7FBF, 0x22A06B, 0xF59E0B, 0x8B5CF6];
    const mesh = (geo, material, x, y, z, sx, sy, sz, ry) => {
      const m = new THREE.Mesh(geo, material);
      m.position.set(x, y, z);
      m.scale.set(sx || 1, sy || 1, sz || 1);
      if (ry) m.rotation.y = ry;
      return m;
    };
    // One roadside object; returns {group, r} (collision radius).
    const buildObject = (type, h, bio) => {
      const g = new THREE.Group();
      const pick = (arr) => arr[Math.floor(h * arr.length) % arr.length];
      if (type === "tree") {
        const s = 0.85 + h * 0.8;
        g.add(mesh(GEO.trunk, mat(0x6B4226), 0, 0.75 * s, 0, s, s, s));
        g.add(mesh(GEO.blob, mat(pick((bio && bio.leaf) || CANOPY), true), 0, 2.9 * s, 0, s, s, s, h * 6.28));
        return { group: g, r: 1.7 + 1.1 * s };
      }
      if (type === "pine") {
        const s = 0.9 + h * 0.8;
        g.add(mesh(GEO.trunk, mat(0x5A3A22), 0, 0.75 * s, 0, s, s, s));
        g.add(mesh(GEO.pine, mat((bio && bio.pineCol) || 0x2F6B33, true), 0, 3.1 * s, 0, s, s, s, h * 6.28));
        return { group: g, r: 1.7 + 1.1 * s };
      }
      if (type === "tuft") {
        const s = 0.8 + h * 0.9;
        g.add(mesh(GEO.tuft, mat((bio && bio.tuft) || 0x3E6B2F, true), 0, 0.55 * s, 0, s, s, s, h * 6.28));
        return { group: g, r: 0 };
      }
      if (type === "cactus") {
        const s = 0.8 + h * 0.7;
        g.add(mesh(GEO.cactus, mat(0x3E7C4F, true), 0, 1.3 * s, 0, s, s, s));
        g.add(mesh(GEO.cactus, mat(0x3E7C4F, true), 0.55 * s, 1.7 * s, 0, s * 0.45, s * 0.5, s * 0.45));
        return { group: g, r: 1.1 };
      }
      if (type === "lamp") {
        g.add(mesh(GEO.pole, mat(0x3F454D), 0, 2.3, 0));
        g.add(mesh(GEO.lampHead, mat(0xFFE9A8), 0, 4.7, 0));
        return { group: g, r: 0.7 };
      }
      if (type === "house") {
        const w = 4.6 + h * 2, d = 4.2 + h * 1.6, ht = 2.8 + h * 0.8;
        g.add(mesh(GEO.box, pick(wallMats), 0, ht / 2, 0, w, ht, d));
        const roof = mesh(GEO.roof, mat(pick(ROOFS), true), 0, ht + 1.0, 0,
          w * 0.78, 2.0, d * 0.78, Math.PI / 4);
        g.add(roof);
        g.add(mesh(GEO.box, mat(0x5A3A22), 0, 0.95, d / 2 + 0.03, 0.9, 1.9, 0.08));
        g.add(mesh(GEO.box, mat(0xBFE3F2), -w / 4, 1.7, d / 2 + 0.03, 0.9, 0.9, 0.08));
        g.add(mesh(GEO.box, mat(0xBFE3F2), w / 4, 1.7, d / 2 + 0.03, 0.9, 0.9, 0.08));
        return { group: g, r: Math.max(w, d) * 0.62 };
      }
      if (type === "shop") {
        const w = 5.6 + h * 2, d = 4.6, ht = 3.4;
        g.add(mesh(GEO.box, pick(wallMats), 0, ht / 2, 0, w, ht, d));
        g.add(mesh(GEO.box, mat(pick(ROOFS)), 0, ht + 0.18, 0, w + 0.5, 0.36, d + 0.5));
        g.add(mesh(GEO.box, mat(pick(SIGNS)), 0, ht - 0.45, d / 2 + 0.16, w * 0.92, 0.85, 0.3));
        const awn = mesh(GEO.box, mat(pick(SIGNS)), 0, 2.15, d / 2 + 0.75, w * 0.9, 0.1, 1.7);
        awn.rotation.x = 0.42;
        g.add(awn);
        g.add(mesh(GEO.box, mat(0x9FD8F0), 0, 1.05, d / 2 + 0.04, w * 0.8, 1.9, 0.08));
        return { group: g, r: w * 0.62 };
      }
      if (type === "stall") {
        g.add(mesh(GEO.box, mat(0xB08968), 0, 0.65, 0, 2.6, 1.3, 1.6));
        const top = mesh(GEO.box, mat(pick(SIGNS)), 0, 2.15, 0, 3.1, 0.12, 2.1);
        top.rotation.x = 0.3;
        g.add(top);
        g.add(mesh(GEO.pole, mat(0x6B4226), -1.35, 1.0, 0.85, 0.7, 0.45, 0.7));
        g.add(mesh(GEO.pole, mat(0x6B4226), 1.35, 1.0, 0.85, 0.7, 0.45, 0.7));
        return { group: g, r: 1.9 };
      }
      if (type === "dune") {
        const s = 0.8 + h * 0.9;
        g.add(mesh(GEO.sphere, mat(0xDCB26A, true), 0, -0.4 * s, 0, 6.5 * s, 1.7 * s, 4.2 * s, h * 3));
        return { group: g, r: 0 };
      }
      if (type === "palm") {
        const s = 0.9 + h * 0.6;
        const trunk = mesh(GEO.trunk, mat(0x8A6B4A), 0.35 * s, 1.7 * s, 0, s, s * 2.3, s);
        trunk.rotation.z = -0.22;
        g.add(trunk);
        for (let i = 0; i < 5; i++) {
          const fr = mesh(GEO.tuft, mat(0x2FA84F, true), 0.75 * s, 3.6 * s, 0, s * 2.6, s * 0.5, s * 0.7);
          fr.rotation.y = i * 1.257;
          fr.rotation.z = 1.15;
          g.add(fr);
        }
        return { group: g, r: 1.2 };
      }
      if (type === "bigtree") {
        g.add(mesh(GEO.trunk, mat(0x5A3A22), 0, 2.2, 0, 2.4, 3, 2.4));
        g.add(mesh(GEO.blob, mat(0x1E5B2A, true), 0, 6.4, 0, 2.6, 2.6, 2.6));
        g.add(mesh(GEO.blob, mat(0x2F7A3E, true), -2.4, 5.2, 0.6, 1.7, 1.7, 1.7));
        g.add(mesh(GEO.blob, mat(0x3E8C46, true), 2.4, 5.4, -0.6, 1.8, 1.8, 1.8));
        return { group: g, r: 4.2 };
      }
      if (type === "windmill") {
        g.add(mesh(GEO.box, mat(0xF2E3C6), 0, 3.4, 0, 2.2, 6.8, 2.2));
        g.add(mesh(GEO.roof, mat(0xB5493A, true), 0, 7.5, 0, 1.9, 1.6, 1.9, Math.PI / 4));
        const hub = new THREE.Group();
        hub.position.set(0, 6.2, 1.35);
        for (let i = 0; i < 4; i++) {
          const blade = mesh(GEO.box, mat(0xFFFFFF), 0, 1.9, 0, 0.65, 3.8, 0.08);
          const arm = new THREE.Group();
          arm.rotation.z = i * Math.PI / 2 + 0.4;
          arm.add(blade);
          hub.add(arm);
        }
        g.add(hub);
        return { group: g, r: 2.6 };
      }
      if (type === "watertower") {
        for (const [lx, lz] of [[-1.4, -1.4], [1.4, -1.4], [-1.4, 1.4], [1.4, 1.4]])
          g.add(mesh(GEO.pole, mat(0x6B7280), lx, 2.6, lz, 1.4, 1.15, 1.4));
        g.add(mesh(GEO.tank, mat(0x2F7FBF), 0, 6.6, 0));
        g.add(mesh(GEO.roof, mat(0xB5493A, true), 0, 8.6, 0, 2.1, 1.5, 2.1, Math.PI / 4));
        return { group: g, r: 3 };
      }
      if (type === "mesa") {
        const s = 0.9 + h * 0.8;
        g.add(mesh(GEO.mesa, mat(0xC2703E, true), 0, 2.5 * s, 0, s, s, s, h * 3));
        g.add(mesh(GEO.disc, mat(0xA85A30, true), 0, 5.05 * s, 0, 4.1 * s, 1, 4.1 * s));
        return { group: g, r: 6.5 * s };
      }
      if (type === "lake") {
        g.add(mesh(GEO.disc, mat(0xBFE3F2), 0, 0.04, 0, 7.5, 1, 5.5));
        g.add(mesh(GEO.disc, mat(0xE2F2FA), 0, 0.1, 0, 5.4, 1, 3.8));
        return { group: g, r: 6 };
      }
      if (type === "boat") {
        g.add(mesh(GEO.box, mat(pick(SIGNS)), 0, 0.55, 0, 1.7, 1.1, 4.6));
        g.add(mesh(GEO.pole, mat(0x6B4226), 0, 2.6, 0, 0.8, 0.95, 0.8));
        const sail = mesh(GEO.roof, mat(0xFFFFFF, true), 0, 3.1, 0.7, 0.12, 3.4, 1.5);
        g.add(sail);
        return { group: g, r: 0 };
      }
      if (type === "billboard") {
        g.add(mesh(GEO.pole, mat(0x3F454D), -2.2, 2.6, 0, 1.6, 1.15, 1.6));
        g.add(mesh(GEO.pole, mat(0x3F454D), 2.2, 2.6, 0, 1.6, 1.15, 1.6));
        g.add(mesh(GEO.box, mat(pick(SIGNS)), 0, 6.4, 0, 7.4, 3.1, 0.3));
        g.add(mesh(GEO.box, mat(0xFFFFFF), 0, 6.4, 0.18, 6.6, 2.3, 0.08));
        g.add(mesh(GEO.box, mat(pick(SIGNS)), 0, 6.4, 0.24, 4.6, 0.8, 0.08));
        return { group: g, r: 3.4 };
      }
      // building (city)
      if (type === "building") {
      const w = 6 + h * 4, d = 6 + h * 3, ht = 11 + h * 15;
      g.add(mesh(GEO.box, pick(buildingMats), 0, ht / 2, 0, w, ht, d));
      g.add(mesh(GEO.box, mat(0x4A5058), 0, ht + 0.3, 0, w + 0.4, 0.6, d + 0.4));
      g.add(mesh(GEO.box, mat(pick(SIGNS)), 0, 2.6, d / 2 + 0.14, w * 0.8, 0.9, 0.26));
      return { group: g, r: Math.max(w, d) * 0.64 };
      }
      return { group: g, r: 0 };
    };
    // --- recycled road segments around the jeep ---
    const dashMat = new THREE.MeshLambertMaterial(
      { color: fdItem("roads", garage.equip.roads).dash });
    let origin = 0;               // absZ = pos.z + origin
    const segments = new Map();   // idx -> segment record
    const segPool = [];
    let colliders = [];
    const pickType = (mix, h) => {
      const b = h < mix.t ? mix.b : mix.a;
      let u = hash(h * 7919 + 13), acc = 0;
      for (const [type, w] of b.objs) { acc += w; if (u <= acc) return type; }
      return b.objs[b.objs.length - 1][0];
    };
    const buildSegment = (idx) => {
      const seg = segPool.pop() || {
        group: new THREE.Group(),
        groundMat: new THREE.MeshStandardMaterial(
          { color: 0x2E6B34, roughness: 1 }),
        roadMat: new THREE.MeshStandardMaterial(
          { color: 0x8A6B4A, map: gfx363AsphaltTex(),
            roughness: 0.58, metalness: 0.04, envMapIntensity: 0.7 }),
        edgeMat: new THREE.MeshLambertMaterial({ color: 0xF5E9C9 }),
      };
      while (seg.group.children.length) seg.group.remove(seg.group.children[0]);
      const z0 = idx * SEG_LEN, z1 = z0 + SEG_LEN, zm = z0 + SEG_LEN / 2;
      const km = zm / 1000;
      setMatCol(seg.groundMat, biomeCol(km, "ground"));
      setMatCol(seg.roadMat, biomeCol(km, "road"));
      const pitch = -Math.atan2(roadY(z1) - roadY(z0), SEG_LEN);
      const ground = new THREE.Mesh(GEO.ground, seg.groundMat);
      ground.rotation.x = -Math.PI / 2;
      ground.position.set(roadX(zm), roadY(zm) - 0.06, zm);
      seg.group.add(ground);
      const roadG = new THREE.Group();
      roadG.position.set(roadX(zm), roadY(zm) + 0.02, zm);
      roadG.rotation.y = Math.atan2(roadX(z1) - roadX(z0), SEG_LEN);
      roadG.rotation.x = pitch;
      const road = new THREE.Mesh(GEO.road, seg.roadMat);
      road.rotation.x = -Math.PI / 2;
      const rw = biomeNum(km, "roadW");
      road.scale.x = rw / ROAD_W;
      roadG.add(road);
      const theme = fdItem("roads", garage.equip.roads);
      setMatCol(seg.edgeMat, theme.edge !== null ? theme.edge : biomeCol(km, "edge"));
      for (const sx of [-1, 1]) {
        const strip = new THREE.Mesh(GEO.edge, seg.edgeMat);
        strip.position.set(sx * (rw - 0.25), 0.03, 0);
        roadG.add(strip);
      }
      for (const dz of [-SEG_LEN / 4, SEG_LEN / 4]) {
        const dash = new THREE.Mesh(GEO.dash, dashMat);
        dash.position.set(0, 0.03, dz);
        roadG.add(dash);
        if (rw > 6) for (const lx of [-rw / 2, rw / 2]) {
          const lane = new THREE.Mesh(GEO.dash, dashMat);
          lane.position.set(lx, 0.03, dz);
          roadG.add(lane);
        }
      }
      seg.group.add(roadG);
      // Coast: the sea rolls beside the road.
      const mixSea = biomeAt(km);
      if (mixSea.a.name === "coast" || mixSea.b.name === "coast") {
        const sea = new THREE.Mesh(GEO.sea, mat(0x2E9BC6));
        sea.rotation.x = -Math.PI / 2;
        sea.position.set(roadX(zm) + 62, roadY(zm) - 0.02, zm);
        seg.group.add(sea);
      }
      seg.colliders = [];
      const mix = biomeAt(km);
      const settled = mix.a.name === "village" || mix.a.name === "city" ||
                      mix.b.name === "village" || mix.b.name === "city";
      const bioOf = (h) => h < mix.t ? mix.b : mix.a;
      for (let s = 0; s < 6; s++) {
        const h1 = hash(idx * 131 + s * 17 + 3);
        const h2 = hash(idx * 197 + s * 29 + 7);
        const h3 = hash(idx * 251 + s * 41 + 11);
        const side = s % 2 === 0 ? -1 : 1;
        const oz = z0 + (s + 0.5) * (SEG_LEN / 6) + (h1 - 0.5) * 3;
        const lateral = mix.a.name === "village" ? 8 + h2 * 5
          : settled ? 11 + h2 * 6 : 9 + h2 * 22;
        const ox = roadX(oz) + side * lateral;
        const type = pickType(mix, h3);
        const built = buildObject(type, h1, bioOf(h3));
        built.group.position.set(ox, roadY(oz), oz);
        built.group.rotation.y = side < 0 ? Math.PI / 2 : -Math.PI / 2;
        seg.group.add(built.group);
        if (built.r > 0) seg.colliders.push({ x: ox, z: oz, r: built.r, s: 1 });
      }
      // Landmark every ~8 segments: the area's signature silhouette.
      if (((idx % 8) + 8) % 8 === 3) {
        const lmBio = mix.a;
        const lmSide = hash(idx * 307 + 5) < 0.5 ? -1 : 1;
        const lmZ = zm + (hash(idx * 401 + 9) - 0.5) * 8;
        const lmLat = lmBio.landmark === "boat" ? 42
          : lmBio.landmark === "lake" || lmBio.landmark === "mesa" ? 24 : 17;
        const lm = buildObject(lmBio.landmark, hash(idx * 503 + 2), lmBio);
        lm.group.position.set(roadX(lmZ) + lmSide * lmLat, roadY(lmZ), lmZ);
        lm.group.rotation.y = lmSide < 0 ? Math.PI / 2 : -Math.PI / 2;
        seg.group.add(lm.group);
        if (lm.r > 0) seg.colliders.push(
          { x: roadX(lmZ) + lmSide * lmLat, z: lmZ, r: lm.r, s: 1 });
      }
      seg.group.position.z = -origin;
      seg.idx = idx;
      scene.add(seg.group);
      segments.set(idx, seg);
    };
    const refreshSegments = (absZ) => {
      const centre = Math.floor(absZ / SEG_LEN);
      const lo = centre - 5, hi = centre + (SEG_N - 6);
      for (const [idx, seg] of [...segments]) {
        if (idx < lo || idx > hi) {
          scene.remove(seg.group);
          segments.delete(idx);
          segPool.push(seg);
        }
      }
      for (let idx = lo; idx <= hi; idx++)
        if (!segments.has(idx)) buildSegment(idx);
      colliders = [];
      for (const seg of segments.values())
        for (const c of seg.colliders) colliders.push(c);
    };
    // --- the car (primitives, front faces +Z; Garage colour/model/extra) ---
    const jeep = new THREE.Group();
    const darkMat = new THREE.MeshLambertMaterial({ color: 0x1F2937 });
    const blackMat = new THREE.MeshLambertMaterial({ color: 0x111111 });
    const tyreMat = new THREE.MeshLambertMaterial({ color: 0x161616 });
    const lightMat = new THREE.MeshStandardMaterial({ color: 0xFFE9A8, emissive: 0xFFD27A, emissiveIntensity: 1.7, roughness: 0.3 });
    let wheels = [], steerGroups = [], wheelR = 0.42;
    // Speed streaks: pooled points rushing past at high speed.
    const streakGeo = new THREE.BufferGeometry();
    const streakPos = new Float32Array(140 * 3);
    for (let i = 0; i < 140; i++) {
      streakPos[i * 3] = (hash(i * 31 + 7) - 0.5) * 26;
      streakPos[i * 3 + 1] = hash(i * 47 + 3) * 7;
      streakPos[i * 3 + 2] = -8 + hash(i * 59 + 11) * 68;
    }
    streakGeo.setAttribute("position", new THREE.BufferAttribute(streakPos, 3));
    const streakMat = new THREE.PointsMaterial(
      { color: 0xFFFFFF, size: 0.16, transparent: true, opacity: 0, depthWrite: false });
    const streaks = new THREE.Points(streakGeo, streakMat);
    function buildJeep() {
      while (jeep.children.length) jeep.remove(jeep.children[0]);
      const model = garage.equip.models;
      const paint = new THREE.MeshStandardMaterial(
        { color: fdItem("colors", garage.equip.colors).hex,
          roughness: 0.17, metalness: 0.68, envMapIntensity: 1.05 });
      const glass = new THREE.MeshStandardMaterial(
        { color: 0x12222E, roughness: 0.06, metalness: 0.9,
          emissive: 0x0A2A3A, emissiveIntensity: 0.35,
          envMapIntensity: 1.2 });
      const chrome = new THREE.MeshStandardMaterial(
        { color: garage.equip.extras === "rims" ? 0xD9A404 : 0xC8D2DC,
          roughness: 0.12, metalness: 1, envMapIntensity: 1.25 });
      const accent = (model === "hyper")
        ? new THREE.MeshStandardMaterial({ color: 0x164E63,
            emissive: 0x22D3EE, emissiveIntensity: 1.1, roughness: 0.35 })
        : null;
      const built = buildRealCar({ model, paint, glass, chrome, accent,
        black: blackMat, tyre: tyreMat, light: lightMat, detail: true });
      jeep.add(built.group);
      wheels = built.wheels;
      steerGroups = built.steer;
      wheelR = built.wheelR;
      const add = (geo, material, x, y, z) => {
        const m = new THREE.Mesh(geo, material);
        m.position.set(x, y, z);
        jeep.add(m);
        return m;
      };
      const box = (w, h, d) => new THREE.BoxGeometry(w, h, d);
      // Phase 306 nitro flame (shown while boosting).
      const flame = new THREE.Mesh(new THREE.ConeGeometry(0.3, 1.7, 10),
        mat(0x38BDF8));
      flame.rotation.x = -Math.PI / 2;
      flame.position.set(0, model === "monster" ? 1.1 : 0.42,
        model === "hyper" ? -3.1 : -2.9);
      flame.visible = false;
      jeep.add(flame);
      jeep.userData = jeep.userData || {}; jeep.userData.flame = flame;
      if (garage.equip.extras === "lights") {
        const ly = model === "monster" ? 2.34 : model === "sport" ? 1.3 : 1.74;
        add(box(1.3, 0.1, 0.16), blackMat, 0, ly, -0.3);
        for (const lx of [-0.48, -0.16, 0.16, 0.48])
          add(box(0.2, 0.16, 0.1), lightMat, lx, ly, -0.18);
      }
      if (garage.equip.extras === "flag") {
        const pole = add(new THREE.CylinderGeometry(0.03, 0.03, 1.7, 6),
          chrome, -0.85, 1.5, -1.9);
        pole.rotation.z = 0.08;
        add(box(0.06, 0.5, 0.85), new THREE.MeshLambertMaterial({ color: 0xE5484D }),
          -0.92, 2.05, -2.25);
      }
      jeep.add(streaks);
    }
    buildJeep();
    scene.add(jeep);
    // Phase 370 (owner): NO other cars in Forest Drive — only
    // the player's car on the road. Traffic/near-miss removed;
    // Highway Drive keeps its traffic unchanged.
    // --- Phase 306/370: roadside people, standing + walking
    // along both sides of the road in every biome (owner). ---
    const people = [];
    for (let i = 0; i < 28; i++) {
      const p = makePerson((c) => mat(c, true), hash(i * 733 + 11) + i / 28);
      p.z = 18 + i * 11;
      p.side = i % 2 ? 1 : -1;
      p.dir = hash(i * 419) < 0.5 ? 1 : -1;
      p.standing = hash(i * 521) > 0.55;
      scene.add(p.group);
      people.push(p);
    }
    let peopleSeq = 200;
    const PEOPLE_DENSITY = { village: 1, city: 1, coast: 0.9,
      meadow: 0.8, forest: 0.75, desert: 0.55, snow: 0.65 };
    const respawnPerson = (p, absZ) => {
      peopleSeq++;
      const h = hash(peopleSeq * 613);
      p.z = absZ + 70 + h * 170;
      p.side = hash(peopleSeq * 389) < 0.5 ? -1 : 1;
      p.dir = hash(peopleSeq * 419) < 0.5 ? 1 : -1;
      p.standing = hash(peopleSeq * 521) > 0.55;
    };
    // --- arcade physics + chase camera + HUD ---
    let best = +(nxGet("nx_forestdrive_best") || 0);
    let bestDist = +(nxGet("nx_forestdrive_bestdist") || 0);
    let distKm = 0, lastDistShown = -1, lastMile = 0, curBiome = "forest";
    const pos = { x: roadX(0), z: 0 };
    let heading = Math.atan2(roadX(12) - roadX(0), 12), speed = 0, lastKmh = -1;
    // --- Phase 302: milestone celebration + Garage buying ---
    let bannerTimer = 0, confRaf = 0;
    function fdChime(big) {
      fdDriveAudio.event(big ? "big" : "milestone");
    }
    function showBanner(text, sub, big) {
      bannerEl.textContent = "";
      const t = document.createElement("div");
      t.className = "fd-banner-title";
      t.textContent = text;
      bannerEl.appendChild(t);
      if (sub) {
        const s = document.createElement("div");
        s.className = "fd-banner-sub";
        s.textContent = sub;
        bannerEl.appendChild(s);
      }
      bannerEl.className = "fd-banner" + (big ? " fd-banner-big" : "");
      bannerEl.hidden = false;
      clearTimeout(bannerTimer);
      bannerTimer = setTimeout(() => { bannerEl.hidden = true; }, big ? 3400 : 2400);
    }
    function confettiBurst(big) {
      const ctx2 = confCv.getContext && confCv.getContext("2d");
      if (!ctx2) return;
      confCv.width = wrap.clientWidth || 360;
      confCv.height = Math.round((wrap.clientWidth || 360) * 1.4);
      const cols = ["#E5484D", "#F59E0B", "#22A06B", "#2F7FBF", "#8B5CF6", "#EC4899"];
      const parts = [];
      const n = big ? 130 : 70;
      for (let i = 0; i < n; i++) parts.push({
        x: confCv.width / 2 + (Math.random() - 0.5) * confCv.width * 0.5,
        y: confCv.height * 0.32,
        vx: (Math.random() - 0.5) * 9, vy: -Math.random() * 8 - 3,
        s: 5 + Math.random() * 6, r: Math.random() * 6.28,
        vr: (Math.random() - 0.5) * 0.4, c: cols[i % cols.length],
      });
      const t0 = performance.now();
      cancelAnimationFrame(confRaf);
      const tick = (t) => {
        const el = (t - t0) / 1000;
        ctx2.clearRect(0, 0, confCv.width, confCv.height);
        if (el > 1.9) return;
        for (const p of parts) {
          p.x += p.vx; p.y += p.vy; p.vy += 0.32; p.r += p.vr;
          ctx2.save();
          ctx2.translate(p.x, p.y);
          ctx2.rotate(p.r);
          ctx2.fillStyle = p.c;
          ctx2.fillRect(-p.s / 2, -p.s / 2, p.s, p.s * 0.62);
          ctx2.restore();
        }
        confRaf = requestAnimationFrame(tick);
      };
      confRaf = requestAnimationFrame(tick);
    }
    function celebrateMile(km, bonus) {
      const big = km % 25 === 0;
      showBanner("🎉 " + km + " km!", "+" + bonus + " 🪙 bonus — spend it in the Garage", big);
      confettiBurst(big);
      fdChime(big);
    }
    function buyItem(cat, item) {
      if (!garage.owned.includes(item.id)) {
        if (garage.coins < item.price) {
          gMsg.textContent = "Not enough coins — drive to the next milestone! 🪙";
          return;
        }
        garage.coins -= item.price;
        garage.owned.push(item.id);
        gMsg.textContent = "Bought " + item.name + " 🎉";
        fdChime(false);
      } else {
        gMsg.textContent = "";
      }
      garage.equip[cat] = item.id;
      fdSaveGarage();
      updateCoins();
      if (cat === "roads") {
        setMatCol(dashMat, item.dash);
        for (const [idx, seg] of [...segments]) {
          scene.remove(seg.group);
          segments.delete(idx);
          segPool.push(seg);
        }
        refreshSegments(pos.z + origin);
      } else {
        buildJeep();
      }
      renderGarage();
    }
    // Phase 307/370: horn — roadside people step back.
    let lastHonkMs = 0, honkCount = 0;
    const fdSmoke = makeTyreSmoke();
    scene.add(fdSmoke.points);
    let velHeading = heading, driftPts = 0, drifting = false;
    function honk() {
      const now = Date.now();
      if (!hornReady(lastHonkMs, now)) return false;
      lastHonkMs = now;
      honkCount++;
      fdDriveAudio.event("horn");
      const absZ = pos.z + origin;
      for (const p of people) {
        const dz = p.z - absZ;
        if (dz > 0 && dz < 34) p.startle = 1.4;
      }
      return true;
    }
    const scoreText = (kmh) => "🚗 " + kmh + " km/h · " + distKm.toFixed(1) +
      " km · Best " + Math.max(bestDist, distKm).toFixed(1) + " km";
    setScore(scoreText(0));
    distEl.textContent = "0.0 km · Best " + bestDist.toFixed(1) + " km";
    refreshSegments(0);
    const camTarget = new THREE.Vector3(pos.x, 4.6, -9.5);
    camera.position.set(pos.x, 4.6, -9.5);
    camera.lookAt(pos.x, 1.2, 6);
    const cssCol = (hex) => "#" + hex.toString(16).padStart(6, "0");
    const drawMinimap = () => {
      const absZ = pos.z + origin;
      mapCtx.clearRect(0, 0, 104, 104);
      mapCtx.fillStyle = cssCol(biomeCol(absZ / 1000, "ground"));
      mapCtx.fillRect(0, 0, 104, 104);
      mapCtx.strokeStyle = "rgba(255,255,255,0.9)";
      mapCtx.lineWidth = 5;
      mapCtx.beginPath();
      for (let i = 0; i <= 16; i++) {
        const z = absZ - 30 + i * 11;
        const px = 52 + (roadX(z) - pos.x) * 0.55;
        const py = 96 - i * 5.6;
        if (i === 0) mapCtx.moveTo(px, py); else mapCtx.lineTo(px, py);
      }
      mapCtx.stroke();
      mapCtx.fillStyle = "#EF4444";
      mapCtx.beginPath();
      mapCtx.arc(52, 80, 4, 0, 6.2832);
      mapCtx.fill();
    };
    const step = (dt) => {
      let absZ = pos.z + origin;
      const onRoad = roadDist(pos.x, absZ) < biomeNum(absZ / 1000, "roadW") + 1;
      // Phase 306/370: per-car performance, top speed up to
      // 320 km/h (88.89 u/s) on the Hyper GT; nitro to the cap.
      const carStats = fdItem("models", garage.equip.models);
      const topU = carStats.topKmh / 3.6;
      const distBefore = distKm;
      const nStep = nitroStep(nitro, input.nitro && input.gas, dt, 0);
      nitro = nStep.level;
      const boosting = nStep.boosting;
      const maxF = onRoad ? Math.min(320 / 3.6, topU + (boosting ? 9 : 0))
                          : carStats.offroad;
      const accel = (onRoad ? 34 : 15) * carStats.accel *
        Math.max(0.22, 1 - speed / (topU * 1.18)) + (boosting ? 17 : 0);
      if (input.gas) speed += accel * dt;
      else if (input.brake) speed -= (speed > 0.5 ? 52 : 12) * dt;
      else speed -= Math.sign(speed) * Math.min(Math.abs(speed), 8 * dt);
      if (speed > maxF) speed = Math.max(maxF, speed - 30 * dt);
      if (speed < -10) speed = -10;
      if (Math.abs(speed) < 0.05 && !input.gas && !input.brake) speed = 0;
      const steerIn = (input.left ? 1 : 0) - (input.right ? 1 : 0);
      const steerMax = (0.62 - Math.min(0.44, Math.abs(speed) * 0.0052)) *
        (0.72 + carStats.handling * 0.45);
      const steer = steerIn * steerMax;
      // Phase 307 drift: handbrake slides the rear — heading
      // yaws faster than the velocity direction, tyre smoke,
      // points bank into coins when the drift ends.
      const rate = driftRate(Math.abs(speed) * 3.6, Math.abs(steerIn),
        input.drift && onRoad);
      const wasDrifting = drifting;
      drifting = rate > 0 && speed > 15;
      if (drifting) {
        driftPts += rate * dt;
        heading += steer * 2.1 * dt;
        speed = Math.max(14, speed - 4.5 * dt);
        const bx = pos.x - Math.sin(heading) * 1.7;
        const bz = pos.z - Math.cos(heading) * 1.7;
        fdSmoke.puff(bx, roadY(absZ) + 0.25, bz,
          -Math.sin(velHeading) * 2, -Math.cos(velHeading) * 2);
        fdSmoke.puff(bx, roadY(absZ) + 0.25, bz,
          -Math.sin(velHeading) * 2, -Math.cos(velHeading) * 2);
      } else if (wasDrifting && driftPts > 0) {
        const coins = driftCoinsFor(driftPts);
        if (coins > 0) {
          garage.coins += coins;
          fdSaveGarage(); updateCoins();
          showPopup("🌀 Drift +" + coins + " 🪙");
          fdDriveAudio.event("milestone");
        }
        driftPts = 0;
      }
      if (driftBtn.classList && driftBtn.classList.toggle)
        driftBtn.classList.toggle("on", drifting);
      heading += steer * Math.min(1.6, Math.max(-1.6, speed / 9)) * dt * 1.05;
      // Velocity direction lags heading while drifting (slide),
      // catches up smoothly otherwise.
      let dh = heading - velHeading;
      while (dh > Math.PI) dh -= Math.PI * 2;
      while (dh < -Math.PI) dh += Math.PI * 2;
      velHeading += dh * Math.min(1, dt * (drifting ? 1.5 : 7));
      const fx = Math.sin(velHeading), fz = Math.cos(velHeading);
      pos.x += fx * speed * dt;
      pos.z += fz * speed * dt;
      distKm += Math.abs(speed) * dt / 1000;
      if (!boosting)
        nitro = nitroStep(nitro, false, dt, distKm - distBefore).level;
      nitroFill.style.width = Math.round(nitro) + "%";
      if (nitroBtn.classList && nitroBtn.classList.toggle) nitroBtn.classList.toggle("on", boosting);
      if (jeep.userData && jeep.userData.flame) {
        jeep.userData.flame.visible = boosting;
        if (boosting) jeep.userData.flame.scale.set(1, 0.8 + Math.random() * 0.55, 1);
      }
      const missionReward = fdMission.add("dist", distKm - distBefore);
      if (missionReward) {
        garage.coins += missionReward;
        fdSaveGarage(); updateCoins();
        showBanner("🎯 Daily mission done!", "+" + missionReward + " 🪙 bonus", true);
        fdChime(true);
      }
      updateMission();
      // Milestone: bonus coins once per run per milestone.
      const mileIdx = Math.floor(distKm / FD_MILE_KM);
      let mileFired = false;
      if (mileIdx > lastMile) {
        lastMile = mileIdx;
        const mileKm = mileIdx * FD_MILE_KM;
        const bonus = fdBonusFor(mileKm);
        garage.coins += bonus;
        fdSaveGarage();
        updateCoins();
        celebrateMile(mileKm, bonus);
        mileFired = true;
      }
      absZ = pos.z + origin;
      for (const t of colliders) {
        const dx = pos.x - t.x, dz = absZ - t.z;
        if (Math.abs(dx) > 8 || Math.abs(dz) > 8) continue;
        const d = Math.hypot(dx, dz), min = t.r;
        if (d < min && d > 0.001) {
          pos.x = t.x + dx / d * min;
          pos.z = t.z + dz / d * min - origin;
          absZ = pos.z + origin;
          speed *= 0.35;
        }
      }
      // Phase 306/370 people: roadside only, never the driving
      // line; density follows the biome, FPS governor halves
      // the crowd under 45 fps so phones stay smooth.
      const density = (PEOPLE_DENSITY[biomeAt(absZ / 1000).a.name] || 0.6) *
        (fdFx.state().fps < 45 ? 0.5 : 1);
      people.forEach((p, pi) => {
        const active = pi / people.length < density;
        p.group.visible = active;
        if (!active) return;
        if (!p.standing) p.z += p.dir * p.speed * dt;
        const pdz = p.z - absZ;
        if (pdz < -35 || pdz > 280) respawnPerson(p, absZ);
        const rw = biomeNum(p.z / 1000, "roadW");
        if (p.startle > 0) p.startle -= dt;
        const px2 = roadX(p.z) + p.side * (rw + 2.1 + (p.startle > 0 ? 0.85 : 0));
        animatePerson(p, dt, !p.standing);
        p.group.position.set(px2, roadY(p.z) + (p.bob || 0), p.z - origin);
        p.group.rotation.y = p.standing
          ? (p.side < 0 ? Math.PI / 2 : -Math.PI / 2)
          : Math.atan2(roadX(p.z + 8) - roadX(p.z - 8), 16) +
            (p.dir < 0 ? Math.PI : 0);
      });
      // Floating origin: keep render coords small over thousands of km.
      if (pos.z > 2400 || pos.z < -2400) {
        const shift = pos.z > 0 ? 2400 : -2400;
        origin += shift;
        pos.z -= shift;
        camera.position.z -= shift;
        camTarget.z -= shift;
        for (const seg of segments.values()) seg.group.position.z = -origin;
        absZ = pos.z + origin;
      }
      refreshSegments(absZ);
      const gy = roadY(absZ);
      jeep.position.set(pos.x, gy, pos.z);
      jeep.rotation.y = heading;
      const spin = speed * dt / wheelR;
      for (const w of wheels) w.rotation.x += spin;
      for (const g of steerGroups) g.rotation.y = steer * 0.9;
      const spdRatio = Math.min(1, Math.abs(speed) / (320 / 3.6));
      fdDriveAudio.setSpeed(spdRatio, input.gas);
      { const fs = fdFx.state();
        fdDriveAudio.setScene && fdDriveAudio.setScene({ drift: drifting, rain: fs.rain,
          night: fs.night, fps: fs.fps,
          steer: (input.left ? 1 : 0) - (input.right ? 1 : 0) }); }
      const camDist = 9.5 + spdRatio * 2.2;
      camTarget.set(pos.x - fx * camDist, gy + 4.6 + spdRatio * 0.7, pos.z - fz * camDist);
      camera.position.lerp(camTarget, 1 - Math.pow(0.001, dt));
      camera.lookAt(pos.x + fx * 6, gy + 1.2, pos.z + fz * 6);
      const targetFov = 62 + spdRatio * 15 + (boosting ? 5 : 0);
      if (Math.abs(camera.fov - targetFov) > 0.08) {
        camera.fov += (targetFov - camera.fov) * Math.min(1, dt * 3);
        camera.updateProjectionMatrix();
      }
      streakMat.opacity = Math.max(0, Math.min(0.6, (Math.abs(speed) - 28) / 72));
      if (streakMat.opacity > 0) {
        const arr = streakGeo.attributes.position.array;
        for (let i = 0; i < 140; i++) {
          arr[i * 3 + 2] -= speed * dt * 1.35;
          if (arr[i * 3 + 2] < -8) arr[i * 3 + 2] += 68;
        }
        streakGeo.attributes.position.needsUpdate = true;
      }
      // Sky + fog follow the biome blend at the jeep.
      const skyHex = biomeCol(absZ / 1000, "sky");
      if (scene.background && scene.background.setHex) scene.background.setHex(skyHex);
      else scene.background = new THREE.Color(skyHex);
      const fogHex = biomeCol(absZ / 1000, "fog");
      if (scene.fog && scene.fog.color && scene.fog.color.setHex) scene.fog.color.setHex(fogHex);
      else if (scene.fog) scene.fog.c = fogHex;
      if (scene.fog) {
        scene.fog.near = biomeNum(absZ / 1000, "fogN");
        scene.fog.far = biomeNum(absZ / 1000, "fogF");
      }
      const nowBiome = biomeAt(absZ / 1000).a;
      if (nowBiome.name !== curBiome) {
        curBiome = nowBiome.name;
        if (distKm > 0.05 && !mileFired)
          showBanner("Welcome to " + nowBiome.label + "!", "", false);
      }
      const kmh = Math.round(Math.abs(speed) * 3.6);
      const speedReward = fdMission.add("speed", kmh);
      if (speedReward) {
        garage.coins += speedReward;
        fdSaveGarage(); updateCoins(); updateMission();
        showBanner("🎯 Daily mission done!", "+" + speedReward + " 🪙 bonus", true);
        fdChime(true);
      }
      const distShown = Math.round(distKm * 10);
      if (kmh !== lastKmh || distShown !== lastDistShown) {
        lastKmh = kmh;
        lastDistShown = distShown;
        speedNum.textContent = String(kmh);
        if (kmh > best) { best = kmh; nxSet("nx_forestdrive_best", best); }
        if (distKm > bestDist) {
          bestDist = Math.round(distKm * 10) / 10;
          nxSet("nx_forestdrive_bestdist", bestDist);
        }
        setScore(scoreText(kmh));
        distEl.textContent = distKm.toFixed(1) + " km · " +
          biomeAt(absZ / 1000).a.name + " · Best " + bestDist.toFixed(1) + " km";
      }
      fdSmoke.update(dt);
      // Phase 363 FX: biome-driven rain/beams/string lights/
      // glows/wet streaks/blur; governor gates 7/8/10.
      {
        const mix363 = biomeAt(absZ / 1000);
        const fac = (map) => (map[mix363.a.name] || 0) * (1 - mix363.t) +
                             (map[mix363.b.name] || 0) * mix363.t;
        const beamAmt = fac({ city: 0.95, village: 0.6, snow: 0.55,
          forest: 0.42, coast: 0.32, meadow: 0.16, desert: 0.1 });
        const rainAmt = fac({ forest: 0.45, coast: 0.65, city: 0.35,
          village: 0.2, meadow: 0.12 });
        const lightsAmt = fac({ village: 0.95, city: 0.9,
          coast: 0.75, forest: 0.22 });
        const dusk = fac({ city: 0.4, village: 0.18, snow: 0.12 });
        for (const bm of buildingMats)
          bm.emissiveIntensity = dusk * 1.6;
        fdSkyDome.position.set(pos.x, 0, pos.z);
        if (fdSkyDome.material.color && fdSkyDome.material.color.setHex)
          fdSkyDome.material.color.setHex(skyHex);
        const glows363 = [], wet363 = [];
        const fxFwd = { x: Math.sin(heading), z: Math.cos(heading) };
        glows363.push({ x: pos.x + fxFwd.x * 2.4, y: gy + 0.75,
          z: pos.z + fxFwd.z * 2.4, c: 0xFFE2A8, s: 2.6,
          o: 0.5 * beamAmt });
        if (rainAmt > 0.05) {
          wet363.push({ x: pos.x, y: gy + 0.05, z: pos.z - 3.4,
            c: 0xFFD98A, s: 1 });
          for (let i = 1; i <= 8; i++) {
            const lz = absZ + i * 13;
            wet363.push({ x: roadX(lz) - 3.4, y: roadY(lz) + 0.05,
              z: lz - origin, c: 0xFFE9A8, s: 0.7 });
            wet363.push({ x: roadX(lz) + 3.4, y: roadY(lz) + 0.05,
              z: lz - origin, c: 0xFFE9A8, s: 0.7 });
          }
        }
        fdFx.update(dt, { px: pos.x, py: gy, pz: pos.z, absZ, origin,
          heading, kmh, night: dusk, rain: rainAmt,
          lights: lightsAmt, beamAmt, glows: glows363, wet: wet363 });
      }
      drawMinimap();
      renderer.render(scene, camera);
    };
    const KEYS = { KeyW: "gas", ArrowUp: "gas", KeyS: "brake", ArrowDown: "brake",
                   KeyA: "left", ArrowLeft: "left", KeyD: "right", ArrowRight: "right",
                   ShiftLeft: "nitro", ShiftRight: "nitro", KeyN: "nitro",
                   Space: "drift", KeyB: "drift" };
    const onKeyDown = (e) => {
      if (e.code === "KeyH") {
        e.preventDefault();
        if (!e.repeat) { fdDriveAudio.ensure(); honk(); }
        return;
      }
      const k = KEYS[e.code];
      if (!k) return;
      e.preventDefault();
      input[k] = true;
      fdDriveAudio.ensure();
    };
    const onKeyUp = (e) => {
      const k = KEYS[e.code];
      if (k) input[k] = false;
    };
    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("keyup", onKeyUp);
    const sizeRenderer = () => {
      const w = wrap.clientWidth || 360;
      const _vg197 = (typeof document !== "undefined" && document.getElementById)
        ? document.getElementById("view-game") : null;
      const _imm197 = !!(_vg197 && _vg197.classList && _vg197.classList.contains("immersive"));
      const h = (_imm197 && wrap.clientHeight > 0)
        ? wrap.clientHeight : Math.round(w * 2 / 3);
      renderer.setSize(w, h, false);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
    };
    sizeRenderer();
    const onResize = () => sizeRenderer();
    window.addEventListener("resize", onResize);
    let raf = 0, dead = false, paused = false, last = 0;
    const loop = (t) => {
      if (dead || paused) return;
      const rawMs = last ? t - last : 16.7;
      const dt = Math.min(0.05, Math.max(0, last ? (t - last) / 1000 : 0.016));
      last = t;
      fdFx.frame(rawMs);
      if (!garageOpen) step(dt);
      raf = requestAnimationFrame(loop);
    };
    const onVis = () => {
      if (document.hidden) { paused = true; cancelAnimationFrame(raf); fdDriveAudio.suspend(); }
      else if (!dead) { paused = false; last = 0; fdDriveAudio.resume(); raf = requestAnimationFrame(loop); }
    };
    document.addEventListener("visibilitychange", onVis);
    raf = requestAnimationFrame(loop);
    const cleanup = () => {
      dead = true;
      fdDriveAudio.stop();
      clearTimeout(bannerTimer);
      clearTimeout(popupTimer);
      cancelAnimationFrame(confRaf);
      cancelAnimationFrame(raf);
      fdFx.dispose();
      if (fdEnvTex && fdEnvTex.dispose) fdEnvTex.dispose();
      document.removeEventListener("visibilitychange", onVis);
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("keyup", onKeyUp);
      window.removeEventListener("resize", onResize);
      renderer.dispose();
      scene.traverse((o) => {
        if (o.geometry && o.geometry.dispose) o.geometry.dispose();
        if (o.material) {
          const ms = Array.isArray(o.material) ? o.material : [o.material];
          ms.forEach((m) => { if (m.map && m.map.dispose) m.map.dispose(); if (m.dispose) m.dispose(); });
        }
      });
    };
    // Test hook (handy while tuning too): read-only state + teleport.
    cleanup._fd = {
      state: () => ({ x: pos.x, z: pos.z + origin, speed, heading, best,
                      distKm, bestDist,
                      biome: biomeAt((pos.z + origin) / 1000).a.name }),
      teleport: (x, z, h) => {
        pos.x = x; pos.z = z - origin;
        if (typeof h === "number") heading = h;
        speed = 0;
        refreshSegments(z);
      },
      trees: () => colliders.map((t) => ({ x: t.x, z: t.z, s: t.s, r: t.r })),
      setInput: (k, v) => { input[k] = v; },
      audioPref: () => fdDriveAudio.pref(),
      garage: () => JSON.parse(JSON.stringify(garage)),
      bonusFor: fdBonusFor, mileKm: FD_MILE_KM,
      catalog: FD_GARAGE, buyItem,
      setDist: (km) => { distKm = km; },
      roadX, biomeAt,
      segments: () => segments.size,
      colliders: () => colliders.length,
      traffic: () => 0,  // Phase 370: no other cars
      people: () => people.filter((p) => p.group.visible).length,
      peoplePool: () => people.length,
      nitro: () => nitro,
      mission: () => ({ def: fdMission.def, st: { ...fdMission.st } }),
      carStats: () => fdItem("models", garage.equip.models),
      honk, honks: () => honkCount,
      trafficState: () => [],
      drift: () => ({ drifting, points: driftPts }),
      carParts: () => jeep.children.length,
      gfx: () => fdFx.state(),
    };
    return cleanup;
  }
});

// --------------------------------------------- Phase 196: Runner Rush --
// Owner (Nov 27, 13:03 Dhaka): two reference videos — a bike runner
// over water and a carrot runner on a sky track — merged into ONE
// Games-section game: pick Bike Run or Carrot Run when starting.
// Rebuilt in our stack (vanilla JS + vendored Three.js r149, no
// React, no CDN): a shared 3-lane auto-runner engine, per-mode
// worlds restyled so nobody can say it is the source creators'
// game — teal lagoon + sunset + amber track + teal tide gates for
// the bike; purple dusk + mint track + star saws + a juice jar for
// the carrot. Collect, smash, dodge, finish for the multiplier.
// Best level is stored per account (nxGet/nxSet) — games award no
// points. Pauses on visibilitychange; cleanup cancels rAF, removes
// listeners and disposes the renderer.
registerGame({
  id: "runner-rush", icon: '<svg viewBox="0 0 64 64"><rect x="2" y="2" width="60" height="60" rx="14" fill="#D9F2EC"/><circle cx="18" cy="44" r="7" fill="none" stroke="#1F2937" stroke-width="2.5"/><circle cx="42" cy="44" r="7" fill="none" stroke="#1F2937" stroke-width="2.5"/><path d="M18 44 L27 32 L42 44 M27 32 L35 32 M35 32 L38 26 M27 32 L24 26" stroke="#1F2937" stroke-width="2.5" fill="none" stroke-linecap="round" stroke-linejoin="round"/><path d="M48 12 h12 l-3 16 -3 6 -3-6 -3-16z" fill="#F97316"/><path d="M54 12 q-4-6 -8-6 M54 12 q0-7 2-8 M54 12 q4-6 8-5" stroke="#2FA84F" stroke-width="2.5" fill="none" stroke-linecap="round"/></svg>', name: "Runner Rush",
  title: "Runner Rush",
  desc: "Pedal the lagoon track, sprint the sky track — collect, dodge, finish big.",
  help: "← → or swipe to steer. Bike: collect wheels to smash walls. Carrot: dodge the saws. Finish for the multiplier.",
  start(stage, setScore) {
    if (typeof THREE === "undefined" || !window.WebGLRenderingContext) {
      const p = document.createElement("p");
      p.className = "hint";
      p.textContent = "3D is not available on this device — try another phone or browser.";
      stage.appendChild(p);
      return () => {};
    }
    // --- deterministic world: same spawns on every load ---
    let seed = 196196;
    const rng = () => {
      seed |= 0; seed = seed + 0x6D2B79F5 | 0;
      let t = Math.imul(seed ^ seed >>> 15, 1 | seed);
      t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
      return ((t ^ t >>> 14) >>> 0) / 4294967296;
    };
    const LANES = [-2.2, 0, 2.2];
    const laneX = (l) => (l < 0 ? -4.4 : l > 2 ? 4.4 : LANES[l]);
    const TRACK_W = 7.6;
    const GATE_VALS = [2, 3, 4, 5, 6];
    let level = 1;
    let best = +(nxGet("nx_runnerrush_best") || 0);
    let mode = null;             // "bike" | "carrot"
    let status = "picker";       // picker | running | over | done
    let lane = 1, px = 0, pz = 0, speed = 0;
    let wheels = 0, gems = 0, carrots = 0, mult = 1, lastScore = 0;
    let checkpoint = 0, invuln = 0, respawnT = 0, blinkT = 0, levelLen = 600;
    let spawnZ = -24, nextFlagZ = -150;
    let rowsSinceGate = 0, rowsSinceSaw = 0;
    let ents = [];
    let modeGroup = null, player = null;
    let spinWheels = [], spinSaws = [];
    let sliceParts = [];
    const input = { left: false, right: false };
    // --- DOM: picker + canvas + HUD + touch + overlay ---
    const wrap = document.createElement("div");
    wrap.className = "rr-wrap";
    stage.appendChild(wrap);
    const cv = document.createElement("canvas");
    cv.className = "rr-canvas";
    wrap.appendChild(cv);
    const hud = document.createElement("div");
    hud.className = "rr-hud";
    hud.hidden = true;
    const modesBtn = document.createElement("button");
    modesBtn.className = "rr-modes";
    modesBtn.textContent = "‹ Modes";
    modesBtn.onclick = () => toPicker();
    const hudLevel = document.createElement("span");
    hudLevel.className = "rr-level";
    hudLevel.textContent = "Lv 1";
    const hudCount = document.createElement("span");
    hudCount.className = "rr-count";
    hudCount.textContent = "🛞 0";
    const hudGems = document.createElement("span");
    hudGems.className = "rr-gems";
    hudGems.textContent = "💎 0";
    const hudMult = document.createElement("span");
    hudMult.className = "rr-mult";
    hudMult.textContent = "×1";
    const prog = document.createElement("div");
    prog.className = "rr-progress";
    const progFill = document.createElement("div");
    progFill.className = "rr-progress-fill";
    prog.appendChild(progFill);
    hud.append(modesBtn, hudLevel, hudCount, hudGems, hudMult, prog);
    wrap.appendChild(hud);
    const picker = document.createElement("div");
    picker.className = "rr-picker";
    const pickTitle = document.createElement("div");
    pickTitle.className = "rr-pick-title";
    pickTitle.textContent = "Choose your run";
    const pickBest = document.createElement("div");
    pickBest.className = "rr-best";
    pickBest.textContent = "Best level: " + best;
    const mkPick = (label, desc, m) => {
      const b = document.createElement("button");
      b.className = "rr-pick-card";
      b.textContent = label;
      const d = document.createElement("span");
      d.className = "rr-pick-desc";
      d.textContent = desc;
      b.appendChild(d);
      b.onclick = () => startMode(m);
      return b;
    };
    picker.append(pickTitle,
      mkPick("🚲 Bike Run", "Pedal the lagoon track, collect wheels, smash numbered walls", "bike"),
      mkPick("🥕 Carrot Run", "Sprint the sky track, grab carrots, dodge the spinning saws", "carrot"),
      pickBest);
    wrap.appendChild(picker);
    const overlay = document.createElement("div");
    overlay.className = "rr-overlay";
    overlay.hidden = true;
    const ovTitle = document.createElement("div");
    ovTitle.className = "rr-ov-title";
    const ovBody = document.createElement("div");
    ovBody.className = "rr-ov-body";
    const ovBtns = document.createElement("div");
    ovBtns.className = "rr-ov-btns";
    const retryBtn = document.createElement("button");
    retryBtn.className = "rr-btn rr-retry";
    retryBtn.textContent = "↻ Retry";
    retryBtn.onclick = () => startMode(mode);
    const nextBtn = document.createElement("button");
    nextBtn.className = "rr-btn rr-next";
    nextBtn.textContent = "Next level ›";
    nextBtn.onclick = () => { level++; startMode(mode); };
    const ovModesBtn = document.createElement("button");
    ovModesBtn.className = "rr-btn rr-ov-modes";
    ovModesBtn.textContent = "Back to modes";
    ovModesBtn.onclick = () => toPicker();
    ovBtns.append(retryBtn, nextBtn, ovModesBtn);
    overlay.append(ovTitle, ovBody, ovBtns);
    wrap.appendChild(overlay);
    const touch = document.createElement("div");
    touch.className = "rr-touch";
    touch.hidden = true;
    const mkSteer = (label, dir) => {
      const b = document.createElement("button");
      b.className = "rr-btn rr-steer";
      b.textContent = label;
      const on = (e) => { if (e && e.preventDefault) e.preventDefault(); shiftLane(dir); };
      b.addEventListener("pointerdown", on);
      touch.appendChild(b);
      return b;
    };
    mkSteer("◀", -1);
    mkSteer("▶", 1);
    wrap.appendChild(touch);
    // --- Three.js scene (one renderer, per-mode world groups) ---
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0xFF9E57);
    scene.fog = new THREE.Fog(0xFFB37A, 60, 170);
    const camera = new THREE.PerspectiveCamera(62, 3 / 2, 0.1, 400);
    const camTarget = new THREE.Vector3(0, 5.2, 9.5);
    const renderer = new THREE.WebGLRenderer({ canvas: cv, antialias: true, powerPreference: "low-power" });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.outputEncoding = THREE.sRGBEncoding; if(globalThis.gfx393) gfx393.grade(renderer);
    scene.add(new THREE.HemisphereLight(0xFFE8C8, 0x2E6B6B, 0.95));
    const sun = new THREE.DirectionalLight(0xFFE0B3, 0.9);
    sun.position.set(30, 60, 20);
    scene.add(sun);
    const textTex = (txt, fg, bg) => {
      const c = document.createElement("canvas");
      c.width = 128; c.height = 128;
      const g = c.getContext("2d");
      if (bg) { g.fillStyle = bg; g.fillRect(0, 0, 128, 128); }
      g.fillStyle = fg; g.font = "bold 52px sans-serif";
      g.textAlign = "center"; g.textBaseline = "middle";
      g.fillText(txt, 64, 68);
      return new THREE.CanvasTexture(c);
    };
    const stripeTex = () => {
      const c = document.createElement("canvas");
      c.width = 32; c.height = 128;
      const g = c.getContext("2d");
      for (let i = 0; i < 8; i++) {
        g.fillStyle = i % 2 ? "#F8FAFC" : "#7C3AED";
        g.fillRect(0, i * 16, 32, 16);
      }
      return new THREE.CanvasTexture(c);
    };
    const lam = (color, extra) => {
      const p = { color: color };
      if (extra) for (const k in extra) p[k] = extra[k];
      return new THREE.MeshLambertMaterial(p);
    };
    const box = (w, h, d, mat, x, y, z) => {
      const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat);
      m.position.set(x, y, z);
      modeGroup.add(m);
      return m;
    };
    // --- bike world: teal lagoon, sunset sky, amber track, palms ---
    const buildRider = () => {
      player = new THREE.Group();
      const frameMat = lam(0x0F766E);
      const tyreMat = lam(0x1F2937);
      const hubMat = lam(0xD1D5DB);
      const jerseyMat = lam(0xEA580C);
      const skinMat = lam(0xF2C29B);
      const helmetMat = lam(0x0D9488);
      const bar = (x, y, z, rz) => {
        const m = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.05, 1.1, 6), frameMat);
        m.position.set(x, y, z);
        m.rotation.x = rz;
        player.add(m);
        return m;
      };
      bar(0, 0.75, 0.35, 0.9);
      bar(0, 0.75, -0.35, -0.9);
      const top = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.05, 1.15, 6), frameMat);
      top.rotation.x = Math.PI / 2; top.position.set(0, 1.0, 0);
      player.add(top);
      const wheelGeo = new THREE.TorusGeometry(0.42, 0.09, 8, 18);
      spinWheels = [];
      [0.75, -0.75].forEach((wz) => {
        const pivot = new THREE.Group();
        pivot.position.set(0, 0.42, wz);
        const tyre = new THREE.Mesh(wheelGeo, tyreMat);
        tyre.rotation.y = Math.PI / 2;
        const hub = new THREE.Mesh(new THREE.CylinderGeometry(0.09, 0.09, 0.12, 8), hubMat);
        hub.rotation.z = Math.PI / 2;
        pivot.add(tyre, hub);
        player.add(pivot);
        spinWheels.push(pivot);
      });
      const torso = new THREE.Mesh(new THREE.BoxGeometry(0.55, 0.7, 0.4), jerseyMat);
      torso.position.set(0, 1.35, -0.1);
      torso.rotation.x = 0.35;
      player.add(torso);
      const helmet = new THREE.Mesh(new THREE.SphereGeometry(0.3, 12, 8), helmetMat);
      helmet.position.set(0, 1.85, 0.05);
      player.add(helmet);
      const armGeo = new THREE.CylinderGeometry(0.06, 0.06, 0.62, 6);
      const armL = new THREE.Mesh(armGeo, jerseyMat);
      armL.position.set(-0.32, 1.45, 0.35); armL.rotation.x = 0.9;
      const armR = new THREE.Mesh(armGeo, jerseyMat);
      armR.position.set(0.32, 1.45, 0.35); armR.rotation.x = 0.9;
      player.add(armL, armR);
      const legGeo = new THREE.BoxGeometry(0.14, 0.55, 0.14);
      const legL = new THREE.Mesh(legGeo, skinMat);
      legL.position.set(-0.18, 0.95, 0.15);
      const legR = new THREE.Mesh(legGeo, skinMat);
      legR.position.set(0.18, 0.95, 0.15);
      player.add(legL, legR);
      modeGroup.add(player);
    };
    const buildBikeFinish = () => {
      const gold = lam(0xF59E0B, { emissive: 0x92400E });
      const fz = -levelLen;
      [-2.6, 2.6].forEach((x) => {
        const post = new THREE.Mesh(new THREE.CylinderGeometry(0.22, 0.3, 2.6, 8), gold);
        post.position.set(x, 1.3, fz);
        modeGroup.add(post);
      });
      const arch = new THREE.Mesh(new THREE.TorusGeometry(2.6, 0.24, 8, 20, Math.PI), gold);
      arch.position.set(0, 0.4, fz);
      modeGroup.add(arch);
      const chest = new THREE.Mesh(new THREE.BoxGeometry(1.5, 0.85, 0.9), lam(0x7C2D12));
      chest.position.set(0, 0.45, fz - 2);
      modeGroup.add(chest);
      const lid = new THREE.Mesh(new THREE.BoxGeometry(1.5, 0.4, 0.9), lam(0x9A3412));
      lid.position.set(0, 1.05, fz - 2);
      modeGroup.add(lid);
      const band = new THREE.Mesh(new THREE.BoxGeometry(1.56, 0.14, 0.96), gold);
      band.position.set(0, 0.85, fz - 2);
      modeGroup.add(band);
    };
    const buildBikeWorld = () => {
      scene.background = new THREE.Color(0xFF9E57);
      scene.fog = new THREE.Fog(0xFFB37A, 60, 170);
      const water = new THREE.Mesh(new THREE.PlaneGeometry(320, 320), lam(0x0E7C7B));
      water.rotation.x = -Math.PI / 2;
      water.position.set(0, -0.2, -levelLen / 2);
      modeGroup.add(water);
      const track = new THREE.Mesh(new THREE.PlaneGeometry(TRACK_W, levelLen + 90), lam(0xE8A33D));
      track.rotation.x = -Math.PI / 2;
      track.position.set(0, 0, -levelLen / 2 + 10);
      modeGroup.add(track);
      box(TRACK_W + 0.5, 0.18, levelLen + 90, lam(0xC77F22), 0, -0.11, -levelLen / 2 + 10);
      const sandMat = lam(0xE8C98A);
      const trunkMat = lam(0x7A4A21);
      const leafMat = lam(0x2F7D4F, { flatShading: true });
      for (let i = 0; i < 9; i++) {
        const side = i % 2 ? 1 : -1;
        const ix = side * (11 + rng() * 18);
        const iz = -20 - rng() * (levelLen - 40);
        const ir = 3 + rng() * 3.5;
        const isl = new THREE.Mesh(new THREE.CylinderGeometry(ir, ir * 1.15, 0.6, 10), sandMat);
        isl.position.set(ix, -0.05, iz);
        modeGroup.add(isl);
        const trunk = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.26, 2.4, 6), trunkMat);
        trunk.position.set(ix, 1.2, iz);
        trunk.rotation.z = (rng() - 0.5) * 0.25;
        modeGroup.add(trunk);
        for (let l = 0; l < 4; l++) {
          const leaf = new THREE.Mesh(new THREE.ConeGeometry(0.5, 1.9, 4), leafMat);
          const a = l * 1.5708 + rng() * 0.5;
          leaf.position.set(ix + Math.cos(a) * 0.7, 2.6, iz + Math.sin(a) * 0.7);
          leaf.rotation.z = Math.cos(a) * 1.1;
          leaf.rotation.x = -Math.sin(a) * 1.1;
          modeGroup.add(leaf);
        }
      }
      buildRider();
      buildBikeFinish();
    };
    // --- carrot world: purple dusk, mint sky track, pastel clouds ---
    const buildCarrot = () => {
      player = new THREE.Group();
      const bodyMat = lam(0xF97316);
      const leafMat = lam(0x16A34A, { flatShading: true });
      const body = new THREE.Mesh(new THREE.CylinderGeometry(0.55, 0.1, 1.7, 10), bodyMat);
      body.position.y = 1.05;
      player.add(body);
      for (let i = 0; i < 3; i++) {
        const leaf = new THREE.Mesh(new THREE.ConeGeometry(0.16, 0.7, 5), leafMat);
        leaf.position.set((i - 1) * 0.18, 2.1, 0);
        leaf.rotation.z = (i - 1) * -0.35;
        player.add(leaf);
      }
      const lensMat = lam(0x1E3A8A);
      const rimMat = lam(0xF8FAFC);
      [-0.22, 0.22].forEach((x) => {
        const rim = new THREE.Mesh(new THREE.TorusGeometry(0.16, 0.045, 6, 14), rimMat);
        rim.position.set(x, 1.45, -0.5);
        const lens = new THREE.Mesh(new THREE.CylinderGeometry(0.13, 0.13, 0.05, 10), lensMat);
        lens.rotation.x = Math.PI / 2;
        lens.position.set(x, 1.45, -0.5);
        player.add(rim, lens);
      });
      const strap = new THREE.Mesh(new THREE.TorusGeometry(0.5, 0.04, 6, 16), rimMat);
      strap.rotation.x = Math.PI / 2;
      strap.position.set(0, 1.45, 0);
      player.add(strap);
      const scarf = new THREE.Mesh(new THREE.TorusGeometry(0.5, 0.13, 8, 16), lam(0x5EEAD4));
      scarf.rotation.x = Math.PI / 2;
      scarf.position.set(0, 1.15, 0);
      player.add(scarf);
      const scarfTail = new THREE.Mesh(new THREE.BoxGeometry(0.18, 0.6, 0.06), lam(0x5EEAD4));
      scarfTail.position.set(0.3, 0.95, 0.35);
      scarfTail.rotation.z = 0.25;
      player.add(scarfTail);
      const armGeo = new THREE.CylinderGeometry(0.06, 0.06, 0.6, 6);
      const armL = new THREE.Mesh(armGeo, bodyMat);
      armL.position.set(-0.62, 1.2, 0);
      armL.rotation.z = 0.9;
      const armR = new THREE.Mesh(armGeo, bodyMat);
      armR.position.set(0.62, 1.2, 0);
      armR.rotation.z = -0.9;
      player.add(armL, armR);
      player.userData = { armL: armL, armR: armR };
      modeGroup.add(player);
    };
    const buildJarFinish = () => {
      const fz = -levelLen;
      const glass = new THREE.Mesh(new THREE.CylinderGeometry(2.3, 2.3, 4.4, 18),
        lam(0xE0F2FE, { transparent: true, opacity: 0.45 }));
      glass.position.set(0, 2.2, fz);
      modeGroup.add(glass);
      const juice = new THREE.Mesh(new THREE.CylinderGeometry(1.95, 1.95, 3.4, 18), lam(0xF97316));
      juice.position.set(0, 1.7, fz);
      modeGroup.add(juice);
      const rim = new THREE.Mesh(new THREE.TorusGeometry(2.3, 0.16, 8, 22), lam(0xF8FAFC));
      rim.rotation.x = Math.PI / 2;
      rim.position.set(0, 4.4, fz);
      modeGroup.add(rim);
      const zoneCols = [0x22C55E, 0x3B82F6, 0xA855F7, 0xF59E0B];
      const zoneTxt = ["×2", "×4", "×6", "×8"];
      zoneCols.forEach((c, i) => {
        const band = new THREE.Mesh(new THREE.CylinderGeometry(2.0, 2.0, 0.8, 18), lam(c));
        band.position.set(0, 0.45 + i * 0.85, fz);
        modeGroup.add(band);
        const lbl = new THREE.Mesh(new THREE.PlaneGeometry(1.1, 1.1),
          new THREE.MeshBasicMaterial({ map: textTex(zoneTxt[i], "#FFFFFF", null), transparent: true }));
        lbl.position.set(0, 0.45 + i * 0.85, fz + 2.05);
        modeGroup.add(lbl);
      });
    };
    const buildCarrotWorld = () => {
      scene.background = new THREE.Color(0x6B4FA1);
      scene.fog = new THREE.Fog(0x8A6BC0, 60, 170);
      const track = new THREE.Mesh(new THREE.PlaneGeometry(TRACK_W, levelLen + 90), lam(0x7FE3B0));
      track.rotation.x = -Math.PI / 2;
      track.position.set(0, 0, -levelLen / 2 + 10);
      modeGroup.add(track);
      box(TRACK_W + 0.5, 0.18, levelLen + 90, lam(0x4CC98A), 0, -0.11, -levelLen / 2 + 10);
      const cloudCols = [0xFDF6EC, 0xFDE68A, 0xFBCFE8, 0xE0E7FF];
      for (let i = 0; i < 14; i++) {
        const side = i % 2 ? 1 : -1;
        box(2 + rng() * 3, 1 + rng() * 1.6, 2 + rng() * 2, lam(cloudCols[i % cloudCols.length]),
            side * (9 + rng() * 16), 2 + rng() * 6, -20 - rng() * (levelLen - 40));
      }
      const bCols = [0xF9A8D4, 0xA5B4FC, 0xFCD34D, 0x6EE7B7, 0xFDA4AF];
      for (let i = 0; i < 10; i++) {
        const side = i % 2 ? 1 : -1;
        const h = 4 + rng() * 7;
        box(3 + rng() * 2, h, 3 + rng() * 2, lam(bCols[i % bCols.length]),
            side * (10 + rng() * 14), -h / 2 - 0.5, -30 - rng() * (levelLen - 60));
      }
      buildCarrot();
      buildJarFinish();
    };
    // --- spawns (rows ahead of the player, removed behind) ---
    const spawnWheelRow = (z) => {
      const ln = (rng() * 3) | 0;
      const n = 3 + ((rng() * 3) | 0);
      for (let i = 0; i < n; i++) {
        const g = new THREE.Group();
        const tyre = new THREE.Mesh(new THREE.TorusGeometry(0.42, 0.13, 8, 16), lam(0x374151));
        tyre.rotation.y = Math.PI / 2;
        const hub = new THREE.Mesh(new THREE.CylinderGeometry(0.12, 0.12, 0.16, 8), lam(0xF59E0B));
        hub.rotation.z = Math.PI / 2;
        g.add(tyre, hub);
        g.position.set(LANES[ln], 0.55, z - i * 2.6);
        modeGroup.add(g);
        ents.push({ kind: "wheel", g: g, z: z - i * 2.6, lane: ln, done: false });
      }
    };
    const spawnGemRow = (z) => {
      const ln = (rng() * 3) | 0;
      for (let i = 0; i < 2; i++) {
        const g = new THREE.Mesh(new THREE.OctahedronGeometry(0.5, 0), lam(0xEC4899, { emissive: 0x9D174D }));
        g.position.set(LANES[ln], 0.9, z - i * 3);
        modeGroup.add(g);
        ents.push({ kind: "gem", g: g, z: z - i * 3, lane: ln, done: false });
      }
    };
    const spawnWall = (z) => {
      const g = new THREE.Group();
      const costs = [0, 1, 2].map(() => 2 + ((rng() * (6 + level)) | 0));
      const panels = [];
      const panelMat = lam(0x0D9488);
      for (let i = 0; i < 3; i++) {
        const p = new THREE.Group();
        const blk = new THREE.Mesh(new THREE.BoxGeometry(2.0, 2.2, 0.5), panelMat);
        blk.position.y = 1.1;
        p.add(blk);
        const num = new THREE.Mesh(new THREE.PlaneGeometry(1.5, 1.5),
          new THREE.MeshBasicMaterial({ map: textTex(String(costs[i]), "#FFFFFF", "#0F766E") }));
        num.position.set(0, 1.1, 0.28);
        p.add(num);
        p.position.set(LANES[i], 0, 0);
        g.add(p);
        panels.push(p);
      }
      const beam = new THREE.Mesh(new THREE.BoxGeometry(7.2, 0.35, 0.6), lam(0x0F766E));
      beam.position.y = 2.35;
      g.add(beam);
      g.position.set(0, 0, z);
      modeGroup.add(g);
      ents.push({ kind: "wall", g: g, z: z, lane: -1, costs: costs, panels: panels, done: false });
    };
    const spawnGate = (z) => {
      const val = GATE_VALS[(rng() * GATE_VALS.length) | 0];
      const g = new THREE.Group();
      const postMat = lam(0xF59E0B, { emissive: 0x92400E });
      [-3.1, 3.1].forEach((x) => {
        const post = new THREE.Mesh(new THREE.CylinderGeometry(0.14, 0.14, 2.6, 8), postMat);
        post.position.set(x, 1.3, 0);
        g.add(post);
      });
      const bar = new THREE.Mesh(new THREE.BoxGeometry(6.6, 0.3, 0.3), postMat);
      bar.position.y = 2.6;
      g.add(bar);
      const lbl = new THREE.Mesh(new THREE.PlaneGeometry(1.8, 1.8),
        new THREE.MeshBasicMaterial({ map: textTex(val + "X", "#7C2D12", "#FDE68A") }));
      lbl.position.set(0, 2.6, 0.2);
      g.add(lbl);
      g.position.set(0, 0, z);
      modeGroup.add(g);
      ents.push({ kind: "gate", g: g, z: z, lane: -1, val: val, done: false });
    };
    const spawnCarrotRow = (z) => {
      const ln = (rng() * 3) | 0;
      const n = 3 + ((rng() * 3) | 0);
      for (let i = 0; i < n; i++) {
        const g = new THREE.Group();
        const body = new THREE.Mesh(new THREE.ConeGeometry(0.28, 0.7, 8), lam(0xFBBF24));
        body.rotation.x = Math.PI;
        body.position.y = 0.55;
        g.add(body);
        const leaf = new THREE.Mesh(new THREE.ConeGeometry(0.12, 0.35, 5), lam(0x16A34A));
        leaf.position.y = 1.0;
        g.add(leaf);
        g.position.set(LANES[ln], 0, z - i * 2.4);
        modeGroup.add(g);
        ents.push({ kind: "carrot", g: g, z: z - i * 2.4, lane: ln, done: false });
      }
    };
    const spawnSawRow = (z) => {
      const lanes = [0, 1, 2].sort(() => rng() - 0.5);
      const n = rng() < 0.6 ? 1 : 2;
      for (let i = 0; i < n; i++) {
        const ln = lanes[i];
        const g = new THREE.Group();
        const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.12, 0.12, 2.4, 8),
          new THREE.MeshLambertMaterial({ map: stripeTex() }));
        pole.position.y = 1.2;
        g.add(pole);
        const blade = new THREE.Group();
        blade.position.y = 1.1;
        const disc = new THREE.Mesh(new THREE.CylinderGeometry(0.85, 0.85, 0.12, 18), lam(0x7C3AED));
        disc.rotation.x = Math.PI / 2;
        blade.add(disc);
        for (let s = 0; s < 8; s++) {
          const spike = new THREE.Mesh(new THREE.ConeGeometry(0.22, 0.55, 4), lam(0xA855F7));
          const a = s * Math.PI / 4;
          spike.position.set(Math.cos(a) * 1.0, Math.sin(a) * 1.0, 0);
          spike.rotation.z = a - Math.PI / 2;
          blade.add(spike);
        }
        g.add(blade);
        g.position.set(LANES[ln], 0, z);
        modeGroup.add(g);
        ents.push({ kind: "saw", g: g, z: z, lane: ln, blade: blade, done: false });
        spinSaws.push(blade);
      }
    };
    const spawnFlag = (z) => {
      const g = new THREE.Group();
      const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.07, 0.07, 2.2, 6), lam(0xE5E7EB));
      pole.position.y = 1.1;
      g.add(pole);
      const flag = new THREE.Mesh(new THREE.PlaneGeometry(0.9, 0.55),
        new THREE.MeshBasicMaterial({ color: 0x22C55E }));
      flag.position.set(0.5, 1.9, 0);
      g.add(flag);
      g.position.set(3.4, 0, z);
      modeGroup.add(g);
      ents.push({ kind: "flag", g: g, z: z, lane: -1, done: false });
    };
    const spawnRow = (z) => {
      if (z < -levelLen + 30) return;
      const r = rng();
      if (mode === "bike") {
        // A multiplier gate is guaranteed at least every 9 rows so the
        // multiplier is never out of reach for a whole level.
        if (rowsSinceGate >= 8) { spawnGate(z); rowsSinceGate = 0; }
        else if (r < 0.30) { spawnWheelRow(z); rowsSinceGate++; }
        else if (r < 0.42) { spawnGemRow(z); rowsSinceGate++; }
        else if (r < 0.62) { spawnWall(z); rowsSinceGate++; }
        else if (r < 0.76) { spawnGate(z); rowsSinceGate = 0; }
        else rowsSinceGate++;
      } else {
        // A saw is guaranteed at least every 9 rows so the dodge
        // challenge never vanishes for a whole level.
        if (rowsSinceSaw >= 8) { spawnSawRow(z); rowsSinceSaw = 0; }
        else if (r < 0.34) { spawnCarrotRow(z); rowsSinceSaw++; }
        else if (r < 0.58) { spawnSawRow(z); rowsSinceSaw = 0; }
        else rowsSinceSaw++;
      }
    };
    const nextEnt = (kind) => {
      let bestE = null;
      for (const e of ents) {
        if (e.kind !== kind || e.done) continue;
        if (e.z > pz) continue;
        if (!bestE || e.z > bestE.z) bestE = e;
      }
      if (!bestE) return null;
      const out = { z: bestE.z };
      if (kind === "wall") out.costs = bestE.costs.slice();
      if (kind === "saw" || kind === "carrot" || kind === "wheel" || kind === "gem") out.lane = bestE.lane;
      if (kind === "gate") out.val = bestE.val;
      return out;
    };
    // --- HUD / overlays / scoring ---
    const carrotMult = (c) => (c < 10 ? 2 : c < 20 ? 4 : c < 30 ? 6 : 8);
    const updateHUD = () => {
      hudLevel.textContent = "Lv " + level;
      if (mode === "bike") {
        hudCount.textContent = "🛞 " + wheels;
        hudGems.hidden = false;
        hudGems.textContent = "💎 " + gems;
        hudMult.textContent = "×" + mult;
      } else if (mode === "carrot") {
        hudCount.textContent = "🥕 " + carrots;
        hudGems.hidden = true;
        mult = carrotMult(carrots);
        hudMult.textContent = "×" + mult;
      }
      setScore("🏁 Lv " + level + " · " + (mode === "bike"
        ? "🛞 " + wheels + " · 💎 " + gems + " · ×" + mult
        : "🥕 " + carrots + " · ×" + mult) + " · Best Lv " + best);
    };
    const confetti = () => {
      const cols = ["#F59E0B", "#EF4444", "#22C55E", "#3B82F6", "#A855F7", "#FACC15"];
      for (let i = 0; i < 36; i++) {
        const d = document.createElement("div");
        d.className = "rr-confetti";
        d.style.left = (rng() * 100).toFixed(1) + "%";
        d.style.background = cols[i % cols.length];
        d.style.animationDelay = (rng() * 0.4).toFixed(2) + "s";
        wrap.appendChild(d);
        setTimeout(() => { if (d.remove) d.remove(); }, 1600);
      }
    };
    const showOverlay = (title, body, showRetry, showNext) => {
      ovTitle.textContent = title;
      ovBody.textContent = body;
      retryBtn.hidden = !showRetry;
      nextBtn.hidden = !showNext;
      overlay.hidden = false;
    };
    const crash = (reason) => {
      if (status !== "running") return;
      status = "over";
      showOverlay("💥 Crashed!", reason + " Best level: " + best + ".", true, false);
      setScore("🏁 Lv " + level + " · Crashed · Best Lv " + best);
    };
    const finishRun = () => {
      if (status !== "running") return;
      status = "done";
      if (mode === "bike") lastScore = (wheels + gems) * mult;
      else lastScore = carrots * carrotMult(carrots);
      if (level > best) { best = level; nxSet("nx_runnerrush_best", best); }
      pickBest.textContent = "Best level: " + best;
      confetti();
      showOverlay("🏆 Level Clear!",
        (mode === "bike"
          ? "Score: " + lastScore + "  (" + wheels + " wheels + " + gems + " gems) × " + mult
          : "Score: " + lastScore + "  (" + carrots + " carrots × " + carrotMult(carrots) + ")")
        + "  ·  Best level: " + best + ".", false, true);
      setScore("🏁 Lv " + level + " clear! Score " + lastScore + " · Best Lv " + best);
    };
    const spawnSlices = () => {
      for (let i = 0; i < 3; i++) {
        const m = new THREE.Mesh(new THREE.BoxGeometry(0.5, 0.35, 0.3),
          new THREE.MeshLambertMaterial({ color: 0xF97316, transparent: true, opacity: 1 }));
        m.position.set(px + (i - 1) * 0.4, 1.0 + i * 0.2, pz);
        modeGroup.add(m);
        sliceParts.push({ m: m, vx: (i - 1) * 2.2, vy: 3 + i, vz: 1.5, life: 0.8 });
      }
    };
    const respawn = () => {
      pz = checkpoint;
      lane = 1; px = 0;
      invuln = 1.5;
      respawnT = 0.6;
      player.visible = false;
      spawnSlices();
    };
    const sawHit = () => {
      if (carrots >= 5) {
        carrots -= 5;
        respawn();
        updateHUD();
      } else {
        crash("Sliced by a star saw! You needed 5 carrots banked to keep going.");
      }
    };
    const edgeFall = () => {
      carrots = Math.max(0, carrots - 3);
      respawn();
      updateHUD();
    };
    const hitWall = (ent) => {
      const cost = ent.costs[lane];
      if (wheels >= cost) {
        wheels -= cost;
        const p = ent.panels[lane];
        if (p) ent.g.remove(p);
        ent.done = true;
        updateHUD();
      } else {
        crash("The tide gate needed " + cost + " wheels — you only had " + wheels + ".");
      }
    };
    const shiftLane = (dir) => {
      if (status !== "running") return;
      const min = mode === "carrot" ? -1 : 0;
      const max = mode === "carrot" ? 3 : 2;
      lane = Math.max(min, Math.min(max, lane + dir));
    };
    // --- mode lifecycle ---
    const disposeModeGroup = () => {
      if (!modeGroup) return;
      modeGroup.traverse((o) => {
        if (o.geometry && o.geometry.dispose) o.geometry.dispose();
        if (o.material) {
          const ms = Array.isArray(o.material) ? o.material : [o.material];
          ms.forEach((m) => { if (m.map && m.map.dispose) m.map.dispose(); if (m.dispose) m.dispose(); });
        }
      });
      scene.remove(modeGroup);
      modeGroup = null;
    };
    const startMode = (m) => {
      disposeModeGroup();
      mode = m;
      levelLen = 600 + 150 * (level - 1);
      lane = 1; px = 0; pz = 0; speed = 0;
      wheels = 0; gems = 0; carrots = 0; mult = 1; lastScore = 0;
      checkpoint = 0; invuln = 0; respawnT = 0; blinkT = 0;
      spawnZ = -24; nextFlagZ = -150;
      rowsSinceGate = 0; rowsSinceSaw = 0;
      ents = []; spinSaws = []; spinWheels = []; sliceParts = [];
      modeGroup = new THREE.Group();
      scene.add(modeGroup);
      if (m === "bike") buildBikeWorld(); else buildCarrotWorld();
      camera.position.set(0, 5.2, 9.5);
      camera.lookAt(0, 1.0, -8);
      status = "running";
      picker.hidden = true;
      overlay.hidden = true;
      hud.hidden = false;
      touch.hidden = false;
      updateHUD();
    };
    const toPicker = () => {
      disposeModeGroup();
      mode = null;
      status = "picker";
      ents = []; spinSaws = []; spinWheels = []; sliceParts = [];
      picker.hidden = false;
      hud.hidden = true;
      touch.hidden = true;
      overlay.hidden = true;
      pickBest.textContent = "Best level: " + best;
      setScore("🏁 Pick your ride — Bike Run or Carrot Run. Best Lv " + best);
    };
    // --- per-frame step ---
    const step = (dt) => {
      if (status !== "running" || !modeGroup) return;
      if (respawnT > 0) {
        respawnT -= dt;
        for (const s of sliceParts) {
          s.m.position.x += s.vx * dt;
          s.m.position.y += s.vy * dt;
          s.m.position.z += s.vz * dt;
          s.vy -= 9 * dt;
          s.life -= dt;
          if (s.m.material) s.m.material.opacity = Math.max(0, s.life / 0.8);
        }
        if (respawnT <= 0) {
          player.visible = true;
          for (const s of sliceParts) modeGroup.remove(s.m);
          sliceParts = [];
        }
        renderer.render(scene, camera);
        return;
      }
      if (invuln > 0) {
        invuln -= dt;
        blinkT += dt;
        player.visible = Math.floor(blinkT * 8) % 2 === 0;
        if (invuln <= 0) player.visible = true;
      }
      const base = mode === "bike" ? 13 : 12;
      speed = base + level * 1.2 + Math.min(6, -pz * 0.004);
      pz -= speed * dt;
      const targetX = laneX(lane);
      px += (targetX - px) * Math.min(1, dt * 10);
      player.position.set(px, 0, pz);
      player.rotation.z = -(targetX - px) * 0.1;
      if (mode === "bike") {
        for (const w of spinWheels) w.rotation.x += speed * dt / 0.42;
      } else {
        player.position.y = Math.abs(Math.sin(-pz * 0.35)) * 0.16;
        const a = player.userData;
        if (a && a.armL) {
          a.armL.rotation.z = 0.9 + Math.sin(-pz * 0.5) * 0.5;
          a.armR.rotation.z = -0.9 - Math.sin(-pz * 0.5) * 0.5;
        }
        if (Math.abs(px) > 3.6) edgeFall();
      }
      if (respawnT > 0) { renderer.render(scene, camera); return; }
      if (mode === "carrot") {
        while (-pz > -nextFlagZ && -nextFlagZ < levelLen - 20) {
          spawnFlag(nextFlagZ - 5);
          nextFlagZ -= 150;
        }
      }
      while (spawnZ > pz - 170) { spawnRow(spawnZ); spawnZ -= 13 + rng() * 8; }
      for (const s of spinSaws) s.rotation.z += dt * 7;
      for (let i = ents.length - 1; i >= 0; i--) {
        const e = ents[i];
        if (e.z > pz + 14) {
          modeGroup.remove(e.g);
          ents.splice(i, 1);
          continue;
        }
        if (e.done) continue;
        if (e.kind === "wheel" || e.kind === "gem" || e.kind === "carrot") {
          e.g.rotation.y += dt * 3;
          if (Math.abs(e.z - pz) < 1.3 && e.lane === lane) {
            e.done = true;
            modeGroup.remove(e.g);
            if (e.kind === "wheel") wheels++;
            else if (e.kind === "gem") gems++;
            else carrots++;
            updateHUD();
          }
        } else if (e.kind === "wall") {
          if (pz <= e.z) hitWall(e);
        } else if (e.kind === "gate") {
          if (pz <= e.z) { e.done = true; mult = e.val; updateHUD(); }
        } else if (e.kind === "saw") {
          if (Math.abs(e.z - pz) < 1.3 && e.lane === lane && invuln <= 0) {
            e.done = true;
            modeGroup.remove(e.g);
            sawHit();
          }
        } else if (e.kind === "flag") {
          if (pz <= e.z) { e.done = true; checkpoint = e.z; }
        }
      }
      if (pz <= -levelLen) finishRun();
      progFill.style.width = Math.max(0, Math.min(100, Math.round(-pz / levelLen * 100))) + "%";
      camTarget.set(px * 0.55, 5.2, pz + 9.5);
      camera.position.lerp(camTarget, 1 - Math.pow(0.001, dt));
      camera.lookAt(px * 0.8, 1.0, pz - 8);
      renderer.render(scene, camera);
    };
    // --- input: keyboard + swipe + touch buttons ---
    const KEYS = { ArrowLeft: -1, KeyA: -1, ArrowRight: 1, KeyD: 1 };
    const onKeyDown = (e) => {
      const d = KEYS[e.code];
      if (d === undefined) return;
      if (e.preventDefault) e.preventDefault();
      shiftLane(d);
    };
    window.addEventListener("keydown", onKeyDown);
    let tsX = 0, tsY = 0;
    const onTouchStart = (e) => {
      const t = e.touches && e.touches[0];
      if (!t) return;
      tsX = t.clientX; tsY = t.clientY;
    };
    const onTouchEnd = (e) => {
      const t = e.changedTouches && e.changedTouches[0];
      if (!t) return;
      const dx = t.clientX - tsX, dy = t.clientY - tsY;
      if (Math.max(Math.abs(dx), Math.abs(dy)) < 24) return;
      if (Math.abs(dx) > Math.abs(dy)) shiftLane(Math.sign(dx));
    };
    cv.addEventListener("touchstart", onTouchStart, { passive: true });
    cv.addEventListener("touchend", onTouchEnd, { passive: true });
    const sizeRenderer = () => {
      const w = wrap.clientWidth || 360;
      // Phase 197: same immersive fill as Forest Drive — the
      // canvas fills the wrap instead of a fixed 3:2 box.
      const _vg197 = (typeof document !== "undefined" && document.getElementById)
        ? document.getElementById("view-game") : null;
      const _imm197 = !!(_vg197 && _vg197.classList && _vg197.classList.contains("immersive"));
      const h = (_imm197 && wrap.clientHeight > 0)
        ? wrap.clientHeight : Math.round(w * 2 / 3);
      renderer.setSize(w, h, false);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
    };
    sizeRenderer();
    const onResize = () => sizeRenderer();
    window.addEventListener("resize", onResize);
    let raf = 0, dead = false, paused = false, last = 0;
    const loop = (t) => {
      if (dead || paused) return;
      const dt = Math.min(0.05, Math.max(0, last ? (t - last) / 1000 : 0.016));
      last = t;
      step(dt);
      if (status === "picker" || !modeGroup) renderer.render(scene, camera);
      raf = requestAnimationFrame(loop);
    };
    const onVis = () => {
      if (document.hidden) { paused = true; cancelAnimationFrame(raf); }
      else if (!dead) { paused = false; last = 0; raf = requestAnimationFrame(loop); }
    };
    document.addEventListener("visibilitychange", onVis);
    raf = requestAnimationFrame(loop);
    setScore("🏁 Pick your ride — Bike Run or Carrot Run. Best Lv " + best);
    const cleanup = () => {
      dead = true;
      cancelAnimationFrame(raf);
      document.removeEventListener("visibilitychange", onVis);
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("resize", onResize);
      cv.removeEventListener("touchstart", onTouchStart);
      cv.removeEventListener("touchend", onTouchEnd);
      renderer.dispose();
      scene.traverse((o) => {
        if (o.geometry && o.geometry.dispose) o.geometry.dispose();
        if (o.material) {
          const ms = Array.isArray(o.material) ? o.material : [o.material];
          ms.forEach((m) => { if (m.map && m.map.dispose) m.map.dispose(); if (m.dispose) m.dispose(); });
        }
      });
    };
    // Test hook: read-only state + driving controls for the harness.
    cleanup._rr = {
      mode: () => mode,
      state: () => ({
        mode: mode, status: status, lane: lane, x: px, z: pz,
        speed: speed, level: level, wheels: wheels, gems: gems,
        carrots: carrots, mult: mult, score: lastScore, best: best,
        checkpoint: checkpoint, invuln: invuln, dist: -pz,
        finishZ: -levelLen,
        nextWall: nextEnt("wall"), nextSaw: nextEnt("saw"),
        nextGate: nextEnt("gate"), nextFlag: nextEnt("flag"),
      }),
      setInput: (k, v) => {
        input[k] = v;
        if (v && k === "left") shiftLane(-1);
        if (v && k === "right") shiftLane(1);
      },
      teleport: (z, laneIdx) => {
        pz = z;
        if (typeof laneIdx === "number") { lane = laneIdx; px = laneX(laneIdx); }
      },
      collect: (n, kind) => {
        if (mode === "carrot") carrots += n;
        else if (kind === "gem") gems += n;
        else wheels += n;
        updateHUD();
      },
      setCount: (kind, n) => {
        if (kind === "wheel") wheels = n;
        else if (kind === "gem") gems = n;
        else if (kind === "carrot") carrots = n;
        else if (kind === "mult") mult = n;
        updateHUD();
      },
      hitObstacle: () => {
        if (status !== "running") return;
        if (mode === "bike") {
          const w = nextEnt("wall");
          if (w) {
            const cost = w.costs[lane];
            if (wheels >= cost) { wheels -= cost; updateHUD(); }
            else crash("The tide gate needed " + cost + " wheels — you only had " + wheels + ".");
          }
        } else {
          sawHit();
        }
      },
      finish: () => { if (status === "running") finishRun(); },
      toPicker: () => toPicker(),
    };
    return cleanup;
  }
});


// --------------------------------------------- Phase 209: Island Plane Landing --
// Owner (Nov 27, 23:14 Dhaka): "এই গেমটি এড করবা" — the "Crazy Plane
// Landing" video's jet game, rebuilt in our stack (vanilla JS +
// vendored Three.js r149, no React, no CDN): a teal-and-gold jet on
// a tropical island runway — taxi, take off, thread five golden
// rings over the lagoon and the palms, then land gently back on the
// runway. Yoke bottom-left (drag to steer, ← → keys), throttle
// slider bottom-right (drag, ↑ ↓ keys). The video's look (white jet
// with a red tail, hands on the controls, "Crazy Plane Landing"
// title) is NOT copied: our jet wears a teal + gold livery, the
// island is deep emerald green to match the Games section, the HUD
// is dark-green glass, and the loop adds rings + a scored landing
// (centreline + gentle touchdown) with a crash on a hard or
// off-runway touchdown. Best score is stored per account
// (nxGet/nxSet), like Forest Drive's best — games award no points.
// The loop pauses on visibilitychange; cleanup cancels rAF, removes
// listeners and disposes the renderer.
// Phase 228 (owner Dec 1, 03:52 + 03:53 Dhaka): make Island Plane
// Landing more attractive — all six improvements + moving clouds:
// (1) synthesized Web Audio (engine, wind, ring chime, touchdown /
// crash thud) with a mute toggle that persists per device;
// (2) landing rating Perfect / Good / Rough with confetti on
// Perfect; (3) five rings — two bob, one smaller; (4) wind gusts,
// telegraphed by the HUD + faster clouds, bounded so landings
// stay fair; (5) a livelier island — lighthouse + runway lights
// (palms and the beach ring already existed); (6) a server
// leaderboard of every member's best score; (7) clouds that drift
// with plane speed, so the motion reads. The pure helpers below
// are unit-tested by the Node harness in test_phase228.
const PL_RINGS = [
  { x: 0, y: 20, z: -112, r: 6, bob: 0, bobSpeed: 0 },
  { x: -30, y: 28, z: -78, r: 6, bob: 3, bobSpeed: 0.9 },
  { x: -55, y: 26, z: -45, r: 6, bob: 0, bobSpeed: 0 },
  { x: 48, y: 22, z: 35, r: 4.5, bob: 0, bobSpeed: 0 },
  { x: 0, y: 20, z: 72, r: 6, bob: 2.5, bobSpeed: 1.2 },
];
const PL_GUST = { minWait: 6, maxWait: 11, minDur: 1.5, maxDur: 2.2,
  minStr: 1.0, maxStr: 1.6, minAlt: 6 };
function plLandingRating(offX, vy) {
  const ax = Math.abs(offX), av = Math.abs(vy);
  const base = Math.max(100, Math.round(500 - ax * 45 - av * 55));
  if (ax <= 1.5 && av <= 2.5) return { rating: "Perfect", bonus: 500 };
  if (ax <= 3 && av <= 4) return { rating: "Good", bonus: base };
  return { rating: "Rough", bonus: base };
}
registerGame({
  id: "plane-landing", icon: '<svg viewBox="0 0 64 64"><rect x="2" y="2" width="60" height="60" rx="14" fill="#BFE3F2"/><circle cx="50" cy="14" r="6" fill="#FFD93D"/><path d="M2 44 Q32 38 62 44 L62 62 L2 62z" fill="#1E7A46"/><rect x="28" y="40" width="8" height="22" fill="#0C2115"/><line x1="32" y1="44" x2="32" y2="60" stroke="#F9FAFB" stroke-width="1.6" stroke-dasharray="3 3"/><path d="M32 8 l3 6 -3 22 -3-22z" fill="#0D9488"/><path d="M29 20 h6 l1 4 h-8z" fill="#F59E0B"/><path d="M20 26 l12-4 12 4 -12 3z" fill="#0D9488"/><circle cx="32" cy="14" r="2.4" fill="#F8FAFC"/></svg>', name: "Island Plane Landing",
  title: "Island Plane Landing",
  desc: "Fly the teal jet down the centreline — thread five golden rings, land smooth.",
  help: "Throttle: drag the slider or hold ↑ / ↓. Steer: drag the yoke or use ← →. Take off, fly the 5 rings, then land gently on the runway.",
  start(stage, setScore) {
    if (typeof THREE === "undefined" || !window.WebGLRenderingContext) {
      const p = document.createElement("p");
      p.className = "hint";
      p.textContent = "3D is not available on this device — try another phone or browser.";
      stage.appendChild(p);
      return () => {};
    }
    // --- deterministic world: the same island on every load ---
    let seed = 209209;
    const rng = () => {
      seed |= 0; seed = seed + 0x6D2B79F5 | 0;
      let t = Math.imul(seed ^ seed >>> 15, 1 | seed);
      t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
      return ((t ^ t >>> 14) >>> 0) / 4294967296;
    };
    const WORLD = 260, ISLAND_R = 122;
    const RW = { z0: -85, z1: 85, half: 4.5 };
    const RINGS = PL_RINGS.map((r) => ({ ...r, y0: r.y, done: false }));
    const MOUNTAIN = { x: -75, z: -75, r: 14, h: 20 };
    const LAGOON = { x: 55, z: -55, r: 16 };
    // --- ground: emerald grass + sand ring + the runway ---
    const groundTex = (() => {
      const c = document.createElement("canvas");
      c.width = 1024; c.height = 1024;
      const g = c.getContext("2d");
      g.fillStyle = "#1E7A46"; g.fillRect(0, 0, 1024, 1024);
      const leaf = ["#17663A", "#2A9155", "#14522D", "#35995E"];
      for (let i = 0; i < 1600; i++) {
        g.fillStyle = leaf[(rng() * leaf.length) | 0];
        g.beginPath();
        g.arc(rng() * 1024, rng() * 1024, 1 + rng() * 3, 0, 6.2832);
        g.fill();
      }
      const S = 1024 / WORLD;
      g.strokeStyle = "#E8D9A8"; g.lineWidth = 9 * S;
      g.beginPath();
      g.arc(512, 512, ISLAND_R * S, 0, 6.2832);
      g.stroke();
      const rx = 512, rz0 = (RW.z0 + 130) * S, rz1 = (RW.z1 + 130) * S;
      g.fillStyle = "#3A3F45";
      g.fillRect(rx - RW.half * S - 3, rz0, RW.half * 2 * S + 6, rz1 - rz0);
      g.fillStyle = "#F5F5F5";
      for (let z = RW.z0 + 6; z < RW.z1 - 4; z += 12) {
        g.fillRect(rx - 1, (z + 130) * S, 2, 7 * S);
      }
      g.fillRect(rx - RW.half * S, rz0 + 2, RW.half * 2 * S, 3);
      g.fillRect(rx - RW.half * S, rz1 - 5, RW.half * 2 * S, 3);
      const tex = new THREE.CanvasTexture(c);
      tex.encoding = THREE.sRGBEncoding;
      return tex;
    })();
    // --- palms (seeded, clear of runway / lagoon / mountain / start) ---
    const palms = [];
    let guard = 0;
    while (palms.length < 42 && guard++ < 1500) {
      const x = (rng() * 2 - 1) * 112, z = (rng() * 2 - 1) * 112;
      if (Math.hypot(x, z) > 114) continue;
      if (Math.abs(x) < 9 && z > RW.z0 - 8 && z < RW.z1 + 8) continue;
      if (Math.hypot(x - LAGOON.x, z - LAGOON.z) < LAGOON.r + 5) continue;
      if (Math.hypot(x - MOUNTAIN.x, z - MOUNTAIN.z) < MOUNTAIN.r + 5) continue;
      if (Math.hypot(x, z - 70) < 8) continue;
      let near = false;
      for (const t of palms) if (Math.hypot(t.x - x, t.z - z) < 6) { near = true; break; }
      if (near) continue;
      palms.push({ x, z, s: 0.8 + rng() * 0.7, lean: (rng() - 0.5) * 0.3 });
    }

    // --- DOM: canvas + HUD (panel, phase, speed, minimap, yoke, throttle, overlay) ---
    const wrap = document.createElement("div");
    wrap.className = "pl-wrap";
    stage.appendChild(wrap);
    const cv = document.createElement("canvas");
    cv.className = "pl-canvas";
    wrap.appendChild(cv);
    const panel = document.createElement("div");
    panel.className = "pl-panel";
    const pTitle = document.createElement("b");
    pTitle.textContent = "Controls";
    const pClose = document.createElement("button");
    pClose.className = "pl-x";
    pClose.textContent = "×";
    pClose.onclick = () => { panel.hidden = true; };
    panel.append(pTitle, pClose);
    [["↑ / ↓", "Throttle"], ["← →", "Steer (yoke)"],
     ["Drag yoke", "steer on touch"], ["Drag slider", "throttle on touch"]].forEach((r) => {
      const row = document.createElement("div");
      row.className = "pl-row";
      const k = document.createElement("span");
      k.className = "pl-key";
      k.textContent = r[0];
      const v = document.createElement("span");
      v.textContent = r[1];
      row.append(k, v);
      panel.appendChild(row);
    });
    wrap.appendChild(panel);
    const phaseEl = document.createElement("div");
    phaseEl.className = "pl-phase";
    const phaseMain = document.createElement("b");
    const phaseSub = document.createElement("span");
    phaseEl.append(phaseMain, phaseSub);
    wrap.appendChild(phaseEl);
    const speedEl = document.createElement("div");
    speedEl.className = "pl-speed";
    const speedNum = document.createElement("b");
    speedNum.textContent = "0";
    const speedUnit = document.createElement("span");
    speedUnit.textContent = "kt";
    const altEl = document.createElement("div");
    altEl.className = "pl-alt";
    altEl.textContent = "ALT 0 m · RINGS 0/" + RINGS.length;
    speedEl.append(speedNum, speedUnit, altEl);
    wrap.appendChild(speedEl);
    const mapCv = document.createElement("canvas");
    mapCv.className = "pl-map";
    mapCv.width = 104; mapCv.height = 104;
    wrap.appendChild(mapCv);
    const mapCtx = mapCv.getContext("2d");
    const touch = document.createElement("div");
    touch.className = "pl-touch";
    const yoke = document.createElement("div");
    yoke.className = "pl-yoke";
    yoke.innerHTML = '<svg viewBox="0 0 100 100"><circle cx="50" cy="50" r="44" fill="none" stroke="#E2E8F0" stroke-width="7"/><line x1="50" y1="50" x2="50" y2="8" stroke="#CBD5E1" stroke-width="6" stroke-linecap="round"/><line x1="50" y1="50" x2="14" y2="71" stroke="#CBD5E1" stroke-width="6" stroke-linecap="round"/><line x1="50" y1="50" x2="86" y2="71" stroke="#CBD5E1" stroke-width="6" stroke-linecap="round"/><circle cx="50" cy="50" r="12" fill="#94A3B8"/><circle cx="50" cy="50" r="6" fill="#0D9488"/></svg>';
    const thr = document.createElement("div");
    thr.className = "pl-throttle";
    const thrTrack = document.createElement("div");
    thrTrack.className = "pl-thr-track";
    const thrHandle = document.createElement("div");
    thrHandle.className = "pl-thr-handle";
    thrTrack.appendChild(thrHandle);
    const thrLabel = document.createElement("div");
    thrLabel.className = "pl-thr-label";
    thrLabel.textContent = "THROTTLE";
    thr.append(thrTrack, thrLabel);
    touch.append(yoke, thr);
    wrap.appendChild(touch);
    const over = document.createElement("div");
    over.className = "pl-over";
    over.hidden = true;
    const overTitle = document.createElement("b");
    const overDetail = document.createElement("div");
    overDetail.className = "pl-over-detail";
    const overScore = document.createElement("div");
    overScore.className = "pl-over-score";
    const retryBtn = document.createElement("button");
    retryBtn.className = "pl-retry";
    retryBtn.textContent = "Retry";
    const boardEl = document.createElement("div");
    boardEl.className = "pl-board";
    boardEl.hidden = true;
    over.append(overTitle, overDetail, overScore, boardEl, retryBtn);
    wrap.appendChild(over);
    // Sound state (Phase 228) lives here, before setMuted and the
    // buttons that read it — declaring it later would hit the TDZ.
    let muted = false;
    try { muted = localStorage.getItem("pl_muted") === "1"; } catch (e) {}
    let audio = null;
    let muteBtn = null;
    const setMuted = (m) => {
      muted = !!m;
      try { localStorage.setItem("pl_muted", muted ? "1" : "0"); } catch (e) {}
      if (muteBtn) {
        if (muted) muteBtn.classList.add("muted");
        else muteBtn.classList.remove("muted");
        muteBtn.setAttribute("aria-label", muted ? "Sound off — tap to turn on" : "Sound on — tap to mute");
      }
      if (audio) audio.master.gain.value = muted ? 0 : 0.5;
    };
    muteBtn = document.createElement("button");
    muteBtn.className = "pl-mute";
    muteBtn.type = "button";
    muteBtn.setAttribute("aria-label", muted ? "Sound off — tap to turn on" : "Sound on — tap to mute");
    muteBtn.innerHTML = '<svg viewBox="0 0 24 24"><path d="M4 9v6h4l5 4V5L8 9H4z" fill="currentColor"/><path class="pl-spk-waves" d="M16.5 8.5c1.5 1.5 1.5 5.5 0 7M18.5 6c2.5 2.5 2.5 9.5 0 12" stroke="currentColor" fill="none" stroke-width="2" stroke-linecap="round"/><line class="pl-spk-slash" x1="4" y1="4" x2="20" y2="20" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>';
    if (muted) muteBtn.classList.add("muted");
    muteBtn.onclick = () => { if (!muted) plSoundInit(); setMuted(!muted); };
    wrap.appendChild(muteBtn);
    const topBtn = document.createElement("button");
    topBtn.className = "pl-topbtn";
    topBtn.type = "button";
    topBtn.setAttribute("aria-label", "Top pilots leaderboard");
    topBtn.innerHTML = '<svg viewBox="0 0 24 24"><path d="M7 4h10v5a5 5 0 0 1-10 0V4z" fill="currentColor"/><path d="M7 5H4a3 3 0 0 0 3 3M17 5h3a3 3 0 0 1-3 3" stroke="currentColor" fill="none" stroke-width="2" stroke-linecap="round"/><path d="M12 14v3M8.5 20h7M10 17h4" stroke="currentColor" stroke-width="2" stroke-linecap="round" fill="none"/></svg>';
    topBtn.onclick = () => { showBoardOnly(); };
    wrap.appendChild(topBtn);
    let boardOnly = false;
    const renderBoard = (data) => {
      while (boardEl.children.length) boardEl.children[0].remove();
      const h = document.createElement("b");
      h.className = "pl-board-title";
      h.textContent = "Top pilots";
      boardEl.appendChild(h);
      const rows = (data && data.leaders) || [];
      if (!rows.length) {
        const p = document.createElement("div");
        p.className = "pl-board-empty";
        p.textContent = "No scores yet — be the first to land!";
        boardEl.appendChild(p);
      }
      const meId = nxUid();
      rows.forEach((r) => {
        const row = document.createElement("div");
        row.className = "pl-board-row" + (String(r.telegram_id) === meId ? " pl-board-me" : "");
        const rk = document.createElement("span");
        rk.className = "pl-board-rank";
        rk.textContent = String(r.rank);
        const nm = document.createElement("span");
        nm.className = "pl-board-name";
        nm.textContent = r.first_name || "Pilot";
        const sc = document.createElement("span");
        sc.className = "pl-board-score";
        sc.textContent = String(r.score);
        row.append(rk, nm, sc);
        boardEl.appendChild(row);
      });
      if (data && data.me && data.me.score > 0 &&
          !rows.some((r) => String(r.telegram_id) === meId)) {
        const row = document.createElement("div");
        row.className = "pl-board-row pl-board-me";
        const rk = document.createElement("span");
        rk.className = "pl-board-rank";
        rk.textContent = String(data.me.rank);
        const nm = document.createElement("span");
        nm.className = "pl-board-name";
        nm.textContent = "You";
        const sc = document.createElement("span");
        sc.className = "pl-board-score";
        sc.textContent = String(data.me.score);
        row.append(rk, nm, sc);
        boardEl.appendChild(row);
      }
      boardEl.hidden = false;
    };
    const loadBoard = () => {
      if (typeof api !== "function") { boardEl.hidden = true; return; }
      api("/games/plane-landing/leaderboard").then((d) => {
        renderBoard(d);
      }).catch(() => { boardEl.hidden = true; });
    };
    const showBoardOnly = () => {
      boardOnly = true;
      over.hidden = false;
      overTitle.textContent = "Top pilots";
      overDetail.textContent = "Best Island Plane Landing scores";
      overScore.textContent = "Your best: " + best;
      retryBtn.textContent = "Close";
      loadBoard();
    };
    // --- input: yoke drag (steer), throttle drag, keyboard ---
    const input = { left: false, right: false, thrUp: false, thrDown: false, yoke: 0 };
    let throttle = 0;
    let yokeStartX = null, yokeStart = 0;
    yoke.addEventListener("pointerdown", (e) => {
      if (e) e.preventDefault();
      plSoundInit();
      yokeStartX = e.clientX; yokeStart = input.yoke;
      try { yoke.setPointerCapture(e.pointerId); } catch (err) {}
    });
    yoke.addEventListener("pointermove", (e) => {
      if (yokeStartX === null) return;
      input.yoke = Math.max(-1, Math.min(1, yokeStart + (e.clientX - yokeStartX) / 70));
    });
    const yokeEnd = () => { yokeStartX = null; input.yoke = 0; };
    yoke.addEventListener("pointerup", yokeEnd);
    yoke.addEventListener("pointercancel", yokeEnd);
    let thrDrag = false;
    const thrSet = (e) => {
      const r = thrTrack.getBoundingClientRect ? thrTrack.getBoundingClientRect() : { top: 0, height: 148 };
      const h = r.height || 148;
      throttle = Math.max(0, Math.min(1, 1 - (e.clientY - r.top) / h));
    };
    thrTrack.addEventListener("pointerdown", (e) => {
      if (e) e.preventDefault();
      plSoundInit();
      thrDrag = true; thrSet(e);
      try { thrTrack.setPointerCapture(e.pointerId); } catch (err) {}
    });
    thrTrack.addEventListener("pointermove", (e) => { if (thrDrag) thrSet(e); });
    const thrEnd = () => { thrDrag = false; };
    thrTrack.addEventListener("pointerup", thrEnd);
    thrTrack.addEventListener("pointercancel", thrEnd);
    // --- sound (Phase 228): synthesized Web Audio, no asset files.
    // Created only after a user gesture (pointerdown / keydown /
    // the mute button) — never autoplay on view open. In the Node
    // harness there is no AudioContext, so every helper no-ops.
    const plSoundInit = () => {
      if (audio) {
        if (audio.ctx.state === "suspended") {
          try { audio.ctx.resume(); } catch (e) {}
        }
        return;
      }
      const AC = (typeof window !== "undefined" &&
        (window.AudioContext || window.webkitAudioContext)) ||
        (typeof AudioContext !== "undefined" ? AudioContext : null);
      if (!AC) return;
      try {
        const ctx = new AC();
        const master = ctx.createGain();
        master.gain.value = muted ? 0 : 0.5;
        master.connect(ctx.destination);
        const engFilter = ctx.createBiquadFilter();
        engFilter.type = "lowpass"; engFilter.frequency.value = 400;
        const engGain = ctx.createGain(); engGain.gain.value = 0;
        const engOsc = ctx.createOscillator();
        engOsc.type = "sawtooth"; engOsc.frequency.value = 50;
        const engOsc2 = ctx.createOscillator();
        engOsc2.type = "sawtooth"; engOsc2.frequency.value = 75;
        engOsc.connect(engFilter); engOsc2.connect(engFilter);
        engFilter.connect(engGain); engGain.connect(master);
        engOsc.start(); engOsc2.start();
        const nb = ctx.createBuffer(1, ctx.sampleRate, ctx.sampleRate);
        const nd = nb.getChannelData(0);
        for (let i = 0; i < nd.length; i++) nd[i] = Math.random() * 2 - 1;
        const windSrc = ctx.createBufferSource();
        windSrc.buffer = nb; windSrc.loop = true;
        const windFilter = ctx.createBiquadFilter();
        windFilter.type = "bandpass"; windFilter.frequency.value = 500;
        windFilter.Q.value = 0.6;
        const windGain = ctx.createGain(); windGain.gain.value = 0;
        windSrc.connect(windFilter); windFilter.connect(windGain);
        windGain.connect(master);
        windSrc.start();
        audio = { ctx, master, engOsc, engOsc2, engGain, windFilter, windGain };
      } catch (e) { audio = null; }
    };
    const plTone = (freq, dur, type, vol, delay) => {
      if (!audio || muted) return;
      try {
        const t0 = audio.ctx.currentTime + (delay || 0);
        const o = audio.ctx.createOscillator();
        const g = audio.ctx.createGain();
        o.type = type || "sine";
        o.frequency.value = freq;
        g.gain.setValueAtTime(0.0001, t0);
        g.gain.exponentialRampToValueAtTime(vol || 0.2, t0 + 0.02);
        g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
        o.connect(g); g.connect(audio.master);
        o.start(t0); o.stop(t0 + dur + 0.05);
      } catch (e) {}
    };
    const plChime = () => {
      plTone(880, 0.18, "sine", 0.25, 0);
      plTone(1318, 0.28, "sine", 0.22, 0.09);
    };
    const plThud = (hard) => {
      if (!audio || muted) return;
      try {
        const t0 = audio.ctx.currentTime;
        const o = audio.ctx.createOscillator();
        const g = audio.ctx.createGain();
        o.type = "sine";
        o.frequency.setValueAtTime(hard ? 70 : 95, t0);
        o.frequency.exponentialRampToValueAtTime(38, t0 + (hard ? 0.35 : 0.25));
        g.gain.setValueAtTime(hard ? 0.5 : 0.35, t0);
        g.gain.exponentialRampToValueAtTime(0.0001, t0 + (hard ? 0.4 : 0.3));
        o.connect(g); g.connect(audio.master);
        o.start(t0); o.stop(t0 + 0.45);
      } catch (e) {}
    };
    const plConfetti = () => {
      const cols = ["#F59E0B", "#EF4444", "#22C55E", "#3B82F6", "#A855F7", "#FACC15"];
      for (let i = 0; i < 30; i++) {
        const d = document.createElement("div");
        d.className = "pl-confetti";
        d.style.left = (rng() * 100).toFixed(1) + "%";
        d.style.background = cols[i % cols.length];
        d.style.animationDelay = (rng() * 0.35).toFixed(2) + "s";
        wrap.appendChild(d);
        setTimeout(() => { if (d.remove) d.remove(); }, 1800);
      }
    };
    const onWrapDown = () => { plSoundInit(); };
    wrap.addEventListener("pointerdown", onWrapDown);
    // --- Three.js scene ---
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x8ED6F2);
    scene.fog = new THREE.Fog(0x8ED6F2, 90, 260);
    const camera = new THREE.PerspectiveCamera(62, 3 / 2, 0.1, 500);
    const renderer = new THREE.WebGLRenderer({ canvas: cv, antialias: true, powerPreference: "low-power" });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.outputEncoding = THREE.sRGBEncoding; if(globalThis.gfx393) gfx393.grade(renderer);
    scene.add(new THREE.HemisphereLight(0xBFE3F2, 0x1E7A46, 0.95));
    const sun = new THREE.DirectionalLight(0xFFF2CC, 0.9);
    sun.position.set(60, 80, 40);
    scene.add(sun);
    const ground = new THREE.Mesh(
      new THREE.CircleGeometry(ISLAND_R, 48),
      new THREE.MeshLambertMaterial({ map: groundTex }));
    ground.rotation.x = -Math.PI / 2;
    scene.add(ground);
    const sea = new THREE.Mesh(
      new THREE.CircleGeometry(400, 48),
      new THREE.MeshLambertMaterial({ color: 0x35B5C9, emissive: 0x0E5A66 }));
    sea.rotation.x = -Math.PI / 2;
    sea.position.y = -0.15;
    scene.add(sea);
    const lagoon = new THREE.Mesh(
      new THREE.CircleGeometry(LAGOON.r, 28),
      new THREE.MeshLambertMaterial({ color: 0x3EC6C6, emissive: 0x0E5A66 }));
    lagoon.rotation.x = -Math.PI / 2;
    lagoon.position.set(LAGOON.x, 0.05, LAGOON.z);
    scene.add(lagoon);
    const mountain = new THREE.Mesh(
      new THREE.ConeGeometry(MOUNTAIN.r, MOUNTAIN.h, 9),
      new THREE.MeshLambertMaterial({ color: 0x5B7A4A, flatShading: true }));
    mountain.position.set(MOUNTAIN.x, MOUNTAIN.h / 2, MOUNTAIN.z);
    scene.add(mountain);
    const trunkGeo = new THREE.CylinderGeometry(0.22, 0.34, 3.6, 6);
    const trunkMat = new THREE.MeshLambertMaterial({ color: 0x6B4226 });
    const frondGeo = new THREE.ConeGeometry(0.55, 3.2, 4);
    const frondMat = new THREE.MeshLambertMaterial({ color: 0x2F8F4E, flatShading: true });
    for (const t of palms) {
      const trunk = new THREE.Mesh(trunkGeo, trunkMat);
      trunk.position.set(t.x, 1.8 * t.s, t.z);
      trunk.scale.setScalar(t.s);
      trunk.rotation.z = t.lean;
      scene.add(trunk);
      for (let i = 0; i < 4; i++) {
        const frond = new THREE.Mesh(frondGeo, frondMat);
        const a = i * Math.PI / 2 + 0.4;
        frond.position.set(t.x + Math.cos(a) * 1.1 * t.s, 4.0 * t.s, t.z + Math.sin(a) * 1.1 * t.s);
        frond.scale.setScalar(t.s);
        frond.rotation.z = Math.cos(a) * 1.1;
        frond.rotation.x = -Math.sin(a) * 1.1;
        scene.add(frond);
      }
    }
    const cloudMat = new THREE.MeshLambertMaterial({ color: 0xFFFFFF, emissive: 0x888888 });
    const clouds = [];
    const mkCloud = (cx, cy, cz) => {
      const c1 = new THREE.Mesh(new THREE.SphereGeometry(4 + rng() * 3, 8, 6), cloudMat);
      c1.position.set(cx, cy, cz); c1.scale.y = 0.45;
      const c2 = new THREE.Mesh(new THREE.SphereGeometry(3 + rng() * 2, 8, 6), cloudMat);
      c2.position.set(cx + 5, cy + 0.5, cz + 1); c2.scale.y = 0.45;
      scene.add(c1, c2);
      clouds.push({ m1: c1, m2: c2, f: 0.7 + rng() * 0.6 });
    };
    for (let i = 0; i < 8; i++) {
      mkCloud((rng() * 2 - 1) * 120, 42 + rng() * 16, (rng() * 2 - 1) * 120);
    }
    // Phase 228: six lower clouds — they drift past at flight
    // level, which is what makes the motion read.
    for (let i = 0; i < 6; i++) {
      mkCloud((rng() * 2 - 1) * 120, 20 + rng() * 12, (rng() * 2 - 1) * 120);
    }
    // --- Phase 228: lighthouse on the south-east coast + amber
    // runway edge lights (clear of the wheels at |x| = 6.5). ---
    const LH = { x: 105, z: 55 };
    const lhWhite = new THREE.MeshLambertMaterial({ color: 0xF8FAFC });
    const lhRed = new THREE.MeshLambertMaterial({ color: 0xDC2626 });
    const lhDark = new THREE.MeshLambertMaterial({ color: 0x1F2937 });
    const lhLampMat = new THREE.MeshLambertMaterial({ color: 0xFDE68A, emissive: 0xB45309 });
    const lhBase = new THREE.Mesh(new THREE.CylinderGeometry(2.2, 2.6, 1.2, 10), lhDark);
    lhBase.position.set(LH.x, 0.6, LH.z);
    const lhT1 = new THREE.Mesh(new THREE.CylinderGeometry(1.5, 1.9, 4, 10), lhWhite);
    lhT1.position.set(LH.x, 3.2, LH.z);
    const lhT2 = new THREE.Mesh(new THREE.CylinderGeometry(1.2, 1.5, 4, 10), lhRed);
    lhT2.position.set(LH.x, 7.2, LH.z);
    const lhT3 = new THREE.Mesh(new THREE.CylinderGeometry(1.0, 1.2, 3, 10), lhWhite);
    lhT3.position.set(LH.x, 10.7, LH.z);
    const lhGal = new THREE.Mesh(new THREE.CylinderGeometry(1.6, 1.6, 0.6, 10), lhDark);
    lhGal.position.set(LH.x, 12.5, LH.z);
    const lhLamp = new THREE.Mesh(new THREE.SphereGeometry(0.9, 10, 8), lhLampMat);
    lhLamp.position.set(LH.x, 13.6, LH.z);
    scene.add(lhBase, lhT1, lhT2, lhT3, lhGal, lhLamp);
    const rlGeo = new THREE.SphereGeometry(0.35, 8, 6);
    const rlMat = new THREE.MeshLambertMaterial({ color: 0xFDE68A, emissive: 0xB45309 });
    for (let z = -80; z <= 80; z += 20) {
      for (const sx of [-6.5, 6.5]) {
        const l = new THREE.Mesh(rlGeo, rlMat);
        l.position.set(sx, 0.4, z);
        scene.add(l);
      }
    }
    // --- the teal-and-gold jet (primitives, nose faces +Z) ---
    const jet = new THREE.Group();
    const tealMat = new THREE.MeshLambertMaterial({ color: 0x0D9488 });
    const goldMat = new THREE.MeshLambertMaterial({ color: 0xF59E0B });
    const whiteMat = new THREE.MeshLambertMaterial({ color: 0xF8FAFC });
    const darkMat = new THREE.MeshLambertMaterial({ color: 0x1F2937 });
    const engineMat = new THREE.MeshLambertMaterial({ color: 0x334155 });
    const add = (geo, mat, x, y, z) => {
      const m = new THREE.Mesh(geo, mat);
      m.position.set(x, y, z);
      jet.add(m);
      return m;
    };
    const fus = add(new THREE.CylinderGeometry(0.55, 0.75, 5.2, 10), tealMat, 0, 1.0, 0);
    fus.rotation.x = Math.PI / 2;
    const nose = add(new THREE.ConeGeometry(0.55, 1.6, 10), tealMat, 0, 1.0, 3.4);
    nose.rotation.x = Math.PI / 2;
    const tailCone = add(new THREE.ConeGeometry(0.75, 1.2, 10), tealMat, 0, 1.0, -3.0);
    tailCone.rotation.x = -Math.PI / 2;
    add(new THREE.BoxGeometry(0.9, 0.5, 1.2), darkMat, 0, 1.45, 2.2);
    add(new THREE.BoxGeometry(7.6, 0.18, 1.5), whiteMat, 0, 0.85, 0.4);
    add(new THREE.BoxGeometry(3.0, 0.14, 0.9), whiteMat, 0, 1.0, -2.6);
    add(new THREE.BoxGeometry(0.16, 1.6, 1.2), goldMat, 0, 1.9, -2.7);
    add(new THREE.BoxGeometry(0.3, 0.2, 1.5), goldMat, -3.7, 0.85, 0.4);
    add(new THREE.BoxGeometry(0.3, 0.2, 1.5), goldMat, 3.7, 0.85, 0.4);
    [[-1.6, 0.6], [1.6, 0.6]].forEach((e) => {
      const eng = add(new THREE.CylinderGeometry(0.42, 0.42, 1.6, 10), engineMat, e[0], 0.55, e[1]);
      eng.rotation.x = Math.PI / 2;
    });
    const wheelGeo = new THREE.CylinderGeometry(0.28, 0.28, 0.2, 10);
    [[0, 2.2], [-0.8, -0.6], [0.8, -0.6]].forEach((w) => {
      const wh = add(wheelGeo, darkMat, w[0], 0.28, w[1]);
      wh.rotation.z = Math.PI / 2;
    });
    scene.add(jet);
    // --- the five golden rings (Phase 228: two bob, one smaller) ---
    const ringMeshes = RINGS.map((r) => {
      const mat = new THREE.MeshLambertMaterial({ color: 0xF59E0B, emissive: 0x7A4A00 });
      const mesh = new THREE.Mesh(new THREE.TorusGeometry(r.r, 0.5, 8, 24), mat);
      mesh.position.set(r.x, r.y, r.z);
      scene.add(mesh);
      return mesh;
    });

    // --- arcade flight model + chase camera + HUD ---
    let best = +(nxGet("nx_planelanding_best") || 0);
    setScore("✈️ Score: 0 · Best: " + best);
    const pos = { x: 0, z: 70 };
    let y = 0, heading = Math.PI, speed = 0, vy = 0;
    let airborne = false, phase = "TAXI", score = 0, ringsGot = 0, steerVis = 0;
    let flightT = 0, lastRating = null, lastLand = null, bestStart = best;
    let gust = { active: false, dir: 1, strength: 0, t: 0, next: 6 };
    let gustCount = 0;
    const camTarget = new THREE.Vector3(0, 4.5, 81);
    camera.position.set(0, 4.5, 81);
    camera.lookAt(0, 1, 62);
    const addScore = (n) => {
      score += n;
      if (score > best) { best = score; nxSet("nx_planelanding_best", best); }
      setScore("✈️ Score: " + score + " · Best: " + best);
    };
    const submitBest = () => {
      if (typeof api !== "function") return;
      if (best <= bestStart || best <= 0) return;
      api("/games/plane-landing/score", {
        method: "POST", body: JSON.stringify({ score: best }),
      }).then(() => { loadBoard(); }).catch(() => {});
    };
    const showOver = (title, detail) => {
      boardOnly = false;
      retryBtn.textContent = "Retry";
      over.hidden = false;
      overTitle.textContent = title;
      overDetail.textContent = detail;
      overScore.textContent = "Score: " + score + " · Best: " + best;
      loadBoard();
    };
    const crash = (reason) => {
      if (phase === "CRASH" || phase === "DONE") return;
      phase = "CRASH";
      plThud(true);
      if (audio) { audio.engGain.gain.value = 0; audio.windGain.gain.value = 0; }
      submitBest();
      showOver("Crashed!", reason);
    };
    const finish = () => {
      if (phase === "DONE") return;
      phase = "DONE";
      if (audio) { audio.engGain.gain.value = 0; audio.windGain.gain.value = 0; }
      submitBest();
      const r = lastRating || "Good";
      const ld = lastLand || { off: 0, sink: 0, bonus: 0 };
      showOver("Landed! · " + r,
        "Centreline " + ld.off.toFixed(1) + " m · sink " + ld.sink.toFixed(1) +
        " m/s · +" + ld.bonus + " bonus — welcome to the island!");
    };
    const reset = () => {
      pos.x = 0; pos.z = 70; y = 0; heading = Math.PI; speed = 0; vy = 0;
      throttle = 0; input.yoke = 0;
      score = 0; ringsGot = 0; airborne = false; phase = "TAXI";
      lastRating = null; lastLand = null; bestStart = best;
      gust.active = false; gust.next = 6;
      for (let i = 0; i < RINGS.length; i++) {
        RINGS[i].done = false;
        RINGS[i].y = RINGS[i].y0;
        ringMeshes[i].position.y = RINGS[i].y0;
        ringMeshes[i].material.color.set(0xF59E0B);
      }
      over.hidden = true;
      boardEl.hidden = true;
      setScore("✈️ Score: 0 · Best: " + best);
    };
    retryBtn.onclick = () => {
      if (boardOnly) { boardOnly = false; over.hidden = true; retryBtn.textContent = "Retry"; return; }
      reset();
    };
    const PHASE_TEXT = {
      TAXI: ["Taxi", "Throttle up — roll down the runway"],
      TAKEOFF: ["Takeoff!", "Keep her straight"],
      FLY: ["Fly the rings", ""],
      LAND: ["Land now", "Gentle — on the centreline"],
      ROLLOUT: ["Rolling out…", ""],
      DONE: ["Landed!", ""],
      CRASH: ["Crashed!", ""],
    };
    const ARROWS = ["↑", "↗", "→", "↘", "↓", "↙", "←", "↖"];
    const nextTarget = () => {
      for (let i = 0; i < RINGS.length; i++) {
        if (!RINGS[i].done) return { x: RINGS[i].x, z: RINGS[i].z, label: "Ring " + (i + 1) };
      }
      return { x: 0, z: 0, label: "Runway" };
    };
    let lastKt = -1, lastAlt = "", lastPhaseMain = "", lastPhaseSub = "";
    const syncHud = () => {
      const kt = Math.round(speed * 1.94);
      if (kt !== lastKt) { lastKt = kt; speedNum.textContent = String(kt); }
      const altTxt = "ALT " + Math.round(y) + " m · RINGS " + ringsGot + "/" + RINGS.length + (gust.active ? " · WIND " + (gust.dir > 0 ? "→" : "←") + " " + gust.strength.toFixed(1) : "");
      if (altTxt !== lastAlt) { lastAlt = altTxt; altEl.textContent = altTxt; }
      const ph = PHASE_TEXT[phase] || PHASE_TEXT.TAXI;
      const tgt = nextTarget();
      const bearing = Math.atan2(tgt.x - pos.x, tgt.z - pos.z);
      let rel = heading - bearing;
      while (rel > Math.PI) rel -= 2 * Math.PI;
      while (rel < -Math.PI) rel += 2 * Math.PI;
      const ai = ((Math.round(rel / (Math.PI / 4)) % 8) + 8) % 8;
      const sub = gust.active
        ? "Gust " + (gust.dir > 0 ? "→" : "←") + " — hold her steady"
        : (phase === "FLY" || phase === "LAND")
          ? ARROWS[ai] + " " + tgt.label + " · " + Math.round(Math.hypot(tgt.x - pos.x, tgt.z - pos.z)) + " m"
          : ph[1];
      const main = ph[0] + (phase === "FLY" ? " " + ringsGot + "/" + RINGS.length : "");
      if (main !== lastPhaseMain) { lastPhaseMain = main; phaseMain.textContent = main; }
      if (sub !== lastPhaseSub) { lastPhaseSub = sub; phaseSub.textContent = sub; }
      yoke.style.transform = "rotate(" + Math.round(steerVis * 65) + "deg)";
      const th = thrTrack.clientHeight || 148;
      thrHandle.style.top = Math.round((1 - throttle) * (th - 34)) + "px";
    };
    const drawMinimap = () => {
      const S = 104 / WORLD;
      mapCtx.clearRect(0, 0, 104, 104);
      mapCtx.fillStyle = "rgba(6, 26, 17, 0.78)";
      mapCtx.fillRect(0, 0, 104, 104);
      mapCtx.fillStyle = "#1E7A46";
      mapCtx.beginPath();
      mapCtx.arc(52, 52, ISLAND_R * S, 0, 6.2832);
      mapCtx.fill();
      mapCtx.fillStyle = "#3EC6C6";
      mapCtx.beginPath();
      mapCtx.arc((LAGOON.x + 130) * S, (LAGOON.z + 130) * S, LAGOON.r * S, 0, 6.2832);
      mapCtx.fill();
      mapCtx.fillStyle = "#3A3F45";
      mapCtx.fillRect((0 + 130) * S - 2, (RW.z0 + 130) * S, 4, (RW.z1 - RW.z0) * S);
      mapCtx.fillStyle = "#2F8F4E";
      for (const t of palms) mapCtx.fillRect((t.x + 130) * S - 1, (t.z + 130) * S - 1, 2, 2);
      mapCtx.fillStyle = "#F8FAFC";
      mapCtx.beginPath();
      mapCtx.arc((LH.x + 130) * S, (LH.z + 130) * S, 2.5, 0, 6.2832);
      mapCtx.fill();
      for (let i = 0; i < RINGS.length; i++) {
        const r = RINGS[i];
        mapCtx.fillStyle = r.done ? "#22C55E" : "#F59E0B";
        mapCtx.beginPath();
        mapCtx.arc((r.x + 130) * S, (r.z + 130) * S, 3.5, 0, 6.2832);
        mapCtx.fill();
      }
      const jx = (pos.x + 130) * S, jz = (pos.z + 130) * S;
      mapCtx.strokeStyle = "#FFFFFF";
      mapCtx.lineWidth = 1.5;
      mapCtx.beginPath();
      mapCtx.moveTo(jx, jz);
      mapCtx.lineTo(jx + Math.sin(heading) * 7, jz + Math.cos(heading) * 7);
      mapCtx.stroke();
      mapCtx.fillStyle = "#F8FAFC";
      mapCtx.beginPath();
      mapCtx.arc(jx, jz, 3, 0, 6.2832);
      mapCtx.fill();
    };
    const step = (dt) => {
      if (phase === "CRASH" || phase === "DONE") {
        renderer.render(scene, camera);
        return;
      }
      flightT += dt;
      // --- Phase 228: bobbing rings ride their sine; clouds drift
      // past so the motion reads — faster in a gust. ---
      for (let i = 0; i < RINGS.length; i++) {
        const r = RINGS[i];
        if (r.bob > 0) {
          r.y = r.y0 + Math.sin(flightT * r.bobSpeed + i * 1.7) * r.bob;
          ringMeshes[i].position.y = r.y;
        }
      }
      const drift = (1.5 + speed * 0.06) * (gust.active ? 2.5 : 1);
      for (const c of clouds) {
        const dx = drift * c.f * dt;
        c.m1.position.x += dx; c.m2.position.x += dx;
        if (c.m1.position.x > 135) { c.m1.position.x -= 270; c.m2.position.x -= 270; }
      }
      // --- Phase 228: wind gusts — telegraphed, bounded, fair.
      // Only in FLY/LAND above 6 m, so the final metres of a
      // descent are never gusted; 1.0-1.6 m/s for 1.5-2.2 s moves
      // the plane at most ~3.5 m, and steering corrects it.
      if (airborne && (phase === "FLY" || phase === "LAND")) {
        if (y > PL_GUST.minAlt) {
          gust.next -= dt;
          if (!gust.active && gust.next <= 0) {
            gust.active = true;
            gust.t = PL_GUST.minDur + rng() * (PL_GUST.maxDur - PL_GUST.minDur);
            gust.dir = rng() < 0.5 ? -1 : 1;
            gust.strength = PL_GUST.minStr + rng() * (PL_GUST.maxStr - PL_GUST.minStr);
            gustCount++;
          }
          if (gust.active) {
            const px = Math.cos(heading), pz = -Math.sin(heading);
            pos.x += px * gust.dir * gust.strength * dt;
            pos.z += pz * gust.dir * gust.strength * dt;
            gust.t -= dt;
            if (gust.t <= 0) {
              gust.active = false;
              gust.next = PL_GUST.minWait + rng() * (PL_GUST.maxWait - PL_GUST.minWait);
            }
          }
        } else if (gust.active) {
          gust.active = false;
          gust.next = PL_GUST.minWait + rng() * (PL_GUST.maxWait - PL_GUST.minWait);
        }
      }
      const steerKey = (input.right ? 1 : 0) - (input.left ? 1 : 0);
      const steer = Math.max(-1, Math.min(1, steerKey + input.yoke));
      steerVis = steer;
      if (input.thrUp) throttle = Math.min(1, throttle + 0.7 * dt);
      if (input.thrDown) throttle = Math.max(0, throttle - 0.7 * dt);
      const turn = airborne
        ? 0.55 * (0.45 + Math.min(1, speed / 42))
        : 0.5 * (0.35 + Math.min(1, speed / 30));
      heading -= steer * turn * dt;
      const fx = Math.sin(heading), fz = Math.cos(heading);
      if (!airborne) {
        if (phase === "ROLLOUT") {
          speed = Math.max(0, speed - 14 * dt);
          if (speed < 0.5) finish();
        } else {
          speed += throttle * 18 * dt;
          speed -= speed * 0.22 * dt;
          if (speed > 30) speed = 30;
          if (speed < 0) speed = 0;
          if (speed >= 26 && throttle >= 0.55) {
            airborne = true; vy = 2.5; phase = "FLY";
          }
        }
      } else {
        const target = 12 + throttle * 30;
        speed += Math.max(-10 * dt, Math.min(10 * dt, target - speed));
        const vyT = Math.max(-8, Math.min(8, (throttle - 0.52) * 16));
        vy += Math.max(-6 * dt, Math.min(6 * dt, vyT - vy));
        if (y > 60 && vy > 0) vy = 0;
        y += vy * dt;
      }
      pos.x += fx * speed * dt;
      pos.z += fz * speed * dt;
      if (phase === "TAXI" && speed > 5) phase = "TAKEOFF";
      if (airborne) {
        for (let i = 0; i < RINGS.length; i++) {
          const r = RINGS[i];
          if (!r.done) {
            const d = Math.hypot(pos.x - r.x, y - r.y, pos.z - r.z);
            if (d < r.r + 1) {
              r.done = true;
              ringMeshes[i].material.color.set(0x22C55E);
              addScore(100);
              plChime();
              ringsGot++;
              if (ringsGot === RINGS.length) phase = "LAND";
            }
          }
        }
        if (y < 7) {
          for (const t of palms) {
            if (Math.hypot(pos.x - t.x, pos.z - t.z) < 2.4) {
              crash("You hit a palm tree!");
              break;
            }
          }
        }
        if (phase !== "CRASH" && y < 20 &&
            Math.hypot(pos.x - MOUNTAIN.x, pos.z - MOUNTAIN.z) < MOUNTAIN.r) {
          crash("You hit the mountain!");
        }
        if (phase !== "CRASH" && y <= 0 && vy < 0) {
          y = 0;
          const overSea = Math.hypot(pos.x, pos.z) > ISLAND_R + 4;
          const onRunway = Math.abs(pos.x) <= RW.half && pos.z >= RW.z0 && pos.z <= RW.z1;
          if (overSea) crash("Ditched in the sea!");
          else if (!onRunway) crash("Off the runway!");
          else if (vy < -5) crash("Too hard — the landing gear gave way!");
          else {
            const lr = plLandingRating(pos.x, vy);
            addScore(lr.bonus);
            lastRating = lr.rating;
            lastLand = { off: Math.abs(pos.x), sink: Math.abs(vy), bonus: lr.bonus };
            if (lr.rating === "Perfect") plConfetti();
            plThud(false);
            airborne = false; vy = 0; phase = "ROLLOUT";
          }
        }
      }
      jet.position.set(pos.x, y, pos.z);
      jet.rotation.y = heading;
      jet.rotation.z = steerVis * 0.45;
      jet.rotation.x = -vy * 0.02;
      camTarget.set(pos.x - fx * 11, 4.5 + y * 0.55, pos.z - fz * 11);
      camera.position.lerp(camTarget, 1 - Math.pow(0.001, dt));
      camera.lookAt(pos.x + fx * 8, 1 + y * 0.8, pos.z + fz * 8);
      if (audio && !muted) {
        const eg = airborne ? 0.04 + throttle * 0.10 : throttle * 0.05;
        audio.engGain.gain.value = eg;
        const ef = 45 + throttle * 55 + speed * 0.8;
        audio.engOsc.frequency.value = ef;
        audio.engOsc2.frequency.value = ef * 1.5;
        audio.windGain.gain.value = airborne ? Math.min(0.14, speed * 0.003) : 0;
        audio.windFilter.frequency.value = 400 + speed * 15;
      }
      syncHud();
      drawMinimap();
      renderer.render(scene, camera);
    };
    const KEYS = { KeyW: "thrUp", ArrowUp: "thrUp", KeyS: "thrDown", ArrowDown: "thrDown",
                   KeyA: "left", ArrowLeft: "left", KeyD: "right", ArrowRight: "right" };
    const onKeyDown = (e) => {
      const k = KEYS[e.code];
      if (!k) return;
      plSoundInit();
      e.preventDefault();
      input[k] = true;
    };
    const onKeyUp = (e) => {
      const k = KEYS[e.code];
      if (k) input[k] = false;
    };
    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("keyup", onKeyUp);
    const sizeRenderer = () => {
      const w = wrap.clientWidth || 360;
      // Phase 197: in the immersive game view the wrap fills
      // the screen, so the canvas fills the wrap instead of a
      // fixed 3:2 box. The node harness has no getElementById
      // — guard it — and fall back to 3:2 whenever the wrap
      // has no laid-out height yet.
      const _vg209 = (typeof document !== "undefined" && document.getElementById)
        ? document.getElementById("view-game") : null;
      const _imm209 = !!(_vg209 && _vg209.classList && _vg209.classList.contains("immersive"));
      const h = (_imm209 && wrap.clientHeight > 0)
        ? wrap.clientHeight : Math.round(w * 2 / 3);
      renderer.setSize(w, h, false);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
    };
    sizeRenderer();
    const onResize = () => sizeRenderer();
    window.addEventListener("resize", onResize);
    let raf = 0, dead = false, paused = false, last = 0;
    const loop = (t) => {
      if (dead || paused) return;
      const dt = Math.min(0.05, Math.max(0, last ? (t - last) / 1000 : 0.016));
      last = t;
      step(dt);
      raf = requestAnimationFrame(loop);
    };
    const onVis = () => {
      if (document.hidden) { paused = true; cancelAnimationFrame(raf); }
      else if (!dead) { paused = false; last = 0; raf = requestAnimationFrame(loop); }
    };
    document.addEventListener("visibilitychange", onVis);
    raf = requestAnimationFrame(loop);
    const cleanup = () => {
      dead = true;
      cancelAnimationFrame(raf);
      if (audio) { try { audio.ctx.close(); } catch (e) {} audio = null; }
      wrap.removeEventListener("pointerdown", onWrapDown);
      document.removeEventListener("visibilitychange", onVis);
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("keyup", onKeyUp);
      window.removeEventListener("resize", onResize);
      renderer.dispose();
      scene.traverse((o) => {
        if (o.geometry && o.geometry.dispose) o.geometry.dispose();
        if (o.material) {
          const ms = Array.isArray(o.material) ? o.material : [o.material];
          ms.forEach((m) => { if (m.map && m.map.dispose) m.map.dispose(); if (m.dispose) m.dispose(); });
        }
      });
    };
    // Test hook (handy while tuning too): read-only state + teleport.
    cleanup._pl = {
      state: () => ({ x: pos.x, y, z: pos.z, speed, vy, throttle, heading, airborne, phase, rings: ringsGot, score, best, gust: gust.active, gusts: gustCount, rating: lastRating }),
      setInput: (k, v) => { input[k] = v; },
      setThrottle: (v) => { throttle = v; },
      teleport: (x, yy, z, h) => { pos.x = x; y = yy; pos.z = z; if (typeof h === "number") heading = h; speed = 0; vy = 0; if (yy > 0) airborne = true; },
      palms: () => palms.map((t) => ({ x: t.x, z: t.z, s: t.s })),
      rings: () => RINGS.map((r) => ({ x: r.x, y: r.y, z: r.z, done: r.done })),
      clouds: () => clouds.length,
      cloudX: () => (clouds.length ? clouds[0].m1.position.x : 0),
      lighthouse: () => ({ x: LH.x, z: LH.z }),
      gust: () => ({ active: gust.active, dir: gust.dir, strength: gust.strength }),
      rating: () => lastRating,
      muted: () => muted,
      toggleMute: () => setMuted(!muted),
    };
    return cleanup;
  }
});

// --------------------------------------------- Phase 301: Highway Drive --
// Owner Dec 14, 2026: a NEW separate game from his reference
// screenshot. Phase 303 redesign (owner-picked mockup H "Future
// EV 2040" after 301 "was not good"): minimalist white cockpit,
// yoke wheel, curved holographic dash (live speed, in-game charge
// bar — visual only, nav mini-map), glowing cyan lane lines,
// solar-panel canopy arches, green smart-city towers, white
// autonomous pod traffic, future-district cycle with gradual
// blends. No brand logos; HUD fiction is game-only, never real
// device data. Endless pooled segments + traffic, WebAudio EV
// hum/wind + music choice (304). Phase 306: distinct EV models
// with stats, Kawasaki inline-4 sound, 300 km/h, coin chip fixed
// (cam button covered it), roadside people, near-miss/nitro/
// daily mission. Phase 305 expert premium
// redesign (owner screenshot: giant holo, invisible wheel, pale
// towers): portrait-proportioned cockpit (slim holo band low on
// the dash, road/sky take the top ~75%), visible yoke, shaped
// white dash, detailed glass towers, chase-camera toggle with a
// sleek player EV, compact HUD. SEPARATE POINTS (owner Dec 14
// 21:18): Highway Drive has its OWN coin wallet + shop; the old
// shared balance stays in Forest Drive. Best distance/speed per
// account; coins only from driving, separate from Nexora points.
registerGame({
  id: "highway-drive", icon: '<svg viewBox="0 0 64 64"><rect x="2" y="2" width="60" height="60" rx="14" fill="#DFF4FC"/><path d="M6 22 Q32 8 58 22" fill="none" stroke="#0E7490" stroke-width="3"/><path d="M10 26 Q32 14 54 26" fill="none" stroke="#22D3EE" stroke-width="2.4"/><path d="M24 62 L30 34 h4 L40 62z" fill="#334155"/><line x1="32" y1="40" x2="32" y2="46" stroke="#22D3EE" stroke-width="2.2"/><line x1="32" y1="50" x2="32" y2="58" stroke="#22D3EE" stroke-width="2.6"/><path d="M18 44 a14 14 0 1 0 28 0" fill="none" stroke="#F8FAFC" stroke-width="4.4" stroke-linecap="round"/><path d="M20 46 h24" stroke="#F8FAFC" stroke-width="3.4" stroke-linecap="round"/><circle cx="32" cy="46" r="3.2" fill="#0E7490"/></svg>', name: "Highway Drive",
  title: "Highway Drive",
  desc: "Future EV 2040 — holographic cockpit, solar canopy highway, pod traffic.",
  help: "WASD or arrow keys to drive. On your phone use the ◀ ▶ steer and GAS / BRAKE buttons. Overtake the pods, cars and big buses — solar canopy city, green towers and neon districts roll past for thousands of km.",
  start(stage, setScore) {
    if (typeof THREE === "undefined" || !window.WebGLRenderingContext) {
      const p = document.createElement("p");
      p.className = "hint";
      p.textContent = "3D is not available on this device — try another phone or browser.";
      stage.appendChild(p);
      return () => {};
    }
    // --- endless highway maths (pure; harness runs this slice) ---
    const HW_BIOMES = [
      { name: "solar",   km: 2.6, ground: 0xA8C69A, sky: 0x8FD8F8, fog: 0xD6F0FA,
        objs: [["tower", .42], ["tree", .28], ["lamp", .16], ["sign", .14]],
        traffic: 8, canopy: 1 },
      { name: "green",   km: 2.4, ground: 0x7FB069, sky: 0x9FE0F2, fog: 0xDFF6EC,
        objs: [["tower", .5], ["tree", .34], ["lamp", .16]],
        traffic: 7, canopy: 0.45 },
      { name: "coastal", km: 2.2, ground: 0xE8DDB0, sky: 0x6FCBF5, fog: 0xCDEFFA,
        objs: [["palm", .34], ["dome", .26], ["tower", .22], ["lamp", .18]],
        traffic: 6, canopy: 0.35 },
      { name: "desert",  km: 2.2, ground: 0xEAD29A, sky: 0xF2DFA8, fog: 0xF7ECD2,
        objs: [["panel", .55], ["sign", .2], ["lamp", .15], ["tree", .1]],
        traffic: 4, canopy: 0.85 },
      { name: "neon",    km: 2.4, ground: 0x2A3444, sky: 0x101E38, fog: 0x1C2C48,
        objs: [["tower", .52], ["sign", .26], ["lamp", .22]],
        traffic: 10, canopy: 0.3 },
    ];
    const HW_CYCLE_KM = HW_BIOMES.reduce((a, b) => a + b.km, 0);
    const HW_BLEND_KM = 0.7;
    const hwBiomeAt = (km) => {
      let d = ((km % HW_CYCLE_KM) + HW_CYCLE_KM) % HW_CYCLE_KM;
      for (let i = 0; i < HW_BIOMES.length; i++) {
        const b = HW_BIOMES[i];
        if (d < b.km) {
          const left = b.km - d;
          const t = left < HW_BLEND_KM
            ? (() => { const u = 1 - left / HW_BLEND_KM; return u * u * (3 - 2 * u); })()
            : 0;
          return { a: b, b: HW_BIOMES[(i + 1) % HW_BIOMES.length], t };
        }
        d -= b.km;
      }
      return { a: HW_BIOMES[0], b: HW_BIOMES[1], t: 0 };
    };
    const hwLerpCol = (c1, c2, t) => {
      const r = Math.round(((c1 >> 16) & 255) + (((c2 >> 16) & 255) - ((c1 >> 16) & 255)) * t);
      const g = Math.round(((c1 >> 8) & 255) + (((c2 >> 8) & 255) - ((c1 >> 8) & 255)) * t);
      const b = Math.round((c1 & 255) + ((c2 & 255) - (c1 & 255)) * t);
      return (r << 16) | (g << 8) | b;
    };
    const hwBiomeCol = (km, key) => {
      const m = hwBiomeAt(km);
      return hwLerpCol(m.a[key], m.b[key], m.t);
    };
    const hwTrafficCap = (km) => {
      const m = hwBiomeAt(km);
      return Math.round(m.a.traffic + (m.b.traffic - m.a.traffic) * m.t);
    };
    const hwBiomeNum = (km, key) => {
      const m = hwBiomeAt(km);
      return m.a[key] + (m.b[key] - m.a[key]) * m.t;
    };
    const hwHash = (n) => {
      let t = (n * 2654435761) >>> 0;
      t = Math.imul(t ^ t >>> 15, 2246822519) >>> 0;
      return ((t ^ t >>> 13) >>> 0) / 4294967296;
    };
    // Collision: player vs traffic box (lateral + length overlap).
    const hwCollide = (pLat, pZ, tLat, tZ, tLen) =>
      Math.abs(pLat - tLat) < (tLen > 8 ? 2.25 : 1.95) &&
      Math.abs(pZ - tZ) < tLen / 2 + 2.3;
    // --- Phase 305: expert premium cockpit frame (pure) ---
    // Portrait phone proportions (mockup H): the old cockpit was
    // sized for landscape and cropped giant on a phone. Slim holo
    // band low on the dash; road + sky own the top of the frame.
    const HW_COCKPIT = { fov: 68, aspect: 0.46,
      holoW: 0.52, holoH: 0.105, holoY: -0.335, holoZ: -0.85,
      wheelR: 0.12, wheelY: -0.36, wheelZ: -0.60, dashTopY: -0.30 };
    const hwFrame = () => {
      const halfH = Math.tan(HW_COCKPIT.fov * Math.PI / 360);
      const frac = (y, z) => 0.5 - (y / Math.abs(z)) / (2 * halfH);
      const holoTop = frac(HW_COCKPIT.holoY + HW_COCKPIT.holoH / 2,
                           HW_COCKPIT.holoZ);
      return {
        holoHeightFrac: (HW_COCKPIT.holoH / Math.abs(HW_COCKPIT.holoZ)) / (2 * halfH),
        roadFrac: holoTop,
        wheelCentreFrac: frac(HW_COCKPIT.wheelY, HW_COCKPIT.wheelZ),
        wheelTopFrac: frac(HW_COCKPIT.wheelY + HW_COCKPIT.wheelR,
                           HW_COCKPIT.wheelZ),
        holoWidthFrac: (HW_COCKPIT.holoW / Math.abs(HW_COCKPIT.holoZ)) /
                       (2 * halfH * HW_COCKPIT.aspect),
      };
    };
    // --- Phase 305: Highway Drive OWN shop (separate points) ---
    // Phase 306: EV models visibly distinct + real performance
    // stats (top speed / acceleration / handling), best = 300 km/h.
    const HW_SHOP = {
      models: [
        { id: "cityev", name: "City EV", price: 0, topKmh: 220, accel: 0.62, handling: 0.66 },
        { id: "aeroev", name: "Aero EV", price: 1500, topKmh: 260, accel: 0.84, handling: 0.86 },
        { id: "hyperev", name: "Hyper EV 2040", price: 3000, topKmh: 300, accel: 1, handling: 1, isNew: true },
      ],
      colors: [
        { id: "pearl", name: "Pearl White", price: 0, hex: 0xF4F7F9 },
        { id: "cyan", name: "Cyan Surge", price: 150, hex: 0x06B6D4 },
        { id: "mint", name: "Mint Fresh", price: 150, hex: 0x34D399 },
        { id: "sunset", name: "Sunset Orange", price: 250, hex: 0xF97316 },
        { id: "violet", name: "Violet Volt", price: 350, hex: 0x8B5CF6 },
        { id: "graphite", name: "Graphite", price: 450, hex: 0x334155 },
        { id: "gold", name: "Solar Gold", price: 700, hex: 0xEAB308 },
      ],
      dash: [
        { id: "white", name: "White Dash", price: 0, hex: 0xF4F7F9 },
        { id: "ocean", name: "Ocean Dash", price: 200, hex: 0xBAE6FD },
        { id: "mintdash", name: "Mint Dash", price: 200, hex: 0xBBF7D0 },
        { id: "graphitedash", name: "Graphite Dash", price: 400, hex: 0x475569 },
      ],
      glow: [
        { id: "cyanglow", name: "Cyan Glow", price: 0, hex: 0x22D3EE },
        { id: "violetglow", name: "Violet Glow", price: 250, hex: 0xA78BFA },
        { id: "goldglow", name: "Gold Glow", price: 350, hex: 0xFACC15 },
        { id: "mintglow", name: "Mint Glow", price: 250, hex: 0x34D399 },
      ],
    };
    const hwWalletDefaults = () => ({
      coins: 0,
      owned: ["pearl", "white", "cyanglow", "cityev"],
      equip: { colors: "pearl", dash: "white", glow: "cyanglow", models: "cityev" },
    });
    const hwSanitizeWallet = (raw) => {
      const d = hwWalletDefaults();
      if (!raw || typeof raw !== "object") return d;
      const allIds = [].concat(...Object.values(HW_SHOP).map((a) => a.map((i) => i.id)));
      if (Number.isFinite(raw.coins) && raw.coins >= 0)
        d.coins = Math.floor(raw.coins);
      if (Array.isArray(raw.owned))
        d.owned = [...new Set(d.owned.concat(
          raw.owned.filter((id) => allIds.includes(id))))];
      if (raw.equip && typeof raw.equip === "object")
        for (const cat of Object.keys(d.equip)) {
          const id = raw.equip[cat];
          if (HW_SHOP[cat].some((i) => i.id === id) && d.owned.includes(id))
            d.equip[cat] = id;
        }
      return d;
    };
    const ROAD_HALF = 5.6, SEG_LEN = 30, SEG_N = 18, LANES = [-3.6, 0, 3.6];
    const roadX = (z) => 14 * Math.sin(z * 0.0035) + 7 * Math.sin(z * 0.009 + 1.3);
    const roadY = (z) => 1.6 * Math.sin(z * 0.006) + 0.8 * Math.sin(z * 0.017 + 0.6);
    // --- DOM: canvas + HUD ---
    const wrap = document.createElement("div");
    wrap.className = "hw-wrap";
    stage.appendChild(wrap);
    const cv = document.createElement("canvas");
    cv.className = "hw-canvas";
    wrap.appendChild(cv);
    const loadEl = document.createElement("div");
    loadEl.className = "hw-load";
    loadEl.textContent = "Loading Future EV…";
    wrap.appendChild(loadEl);
    const panel = document.createElement("div");
    panel.className = "hw-panel";
    const pTitle = document.createElement("b");
    pTitle.textContent = "Controls";
    const pClose = document.createElement("button");
    pClose.className = "hw-x";
    pClose.textContent = "×";
    pClose.onclick = () => { panel.hidden = true; nxSet("nx_highway_help_seen", "1"); };
    panel.append(pTitle, pClose);
    [["W / ↑", "Gas"], ["S / ↓", "Brake / Reverse"], ["A D / ← →", "Steer"],
     ["🚌 Pods, cars & big buses", "overtake, don't bump"],
     ["📷 Camera", "cockpit / chase view"],
     ["🔥 Nitro", "Shift key or NITRO button"],
     ["💨 Near miss", "close overtake = +10 🪙"],
     ["🪙 Every 5 km", "bonus coins for the Highway Shop"]].forEach((r) => {
      const row = document.createElement("div");
      row.className = "hw-row";
      const k = document.createElement("span");
      k.className = "hw-key";
      k.textContent = r[0];
      const v = document.createElement("span");
      v.textContent = r[1];
      row.append(k, v);
      panel.appendChild(row);
    });
    if (nxGet("nx_highway_help_seen")) panel.hidden = true;
    wrap.appendChild(panel);
    const helpBtn = document.createElement("button");
    helpBtn.className = "hw-help-btn";
    helpBtn.textContent = "?";
    helpBtn.onclick = () => { panel.hidden = !panel.hidden; };
    wrap.appendChild(helpBtn);
    const hwDriveAudio = createDriveAudio("ev");
    const soundBtn = document.createElement("button");
    soundBtn.className = "hw-sound-btn";
    wrap.appendChild(soundBtn);
    hwDriveAudio.menu(wrap, soundBtn);
    const distEl = document.createElement("div");
    distEl.className = "hw-dist";
    distEl.textContent = "0.0 km";
    wrap.appendChild(distEl);
    const coinEl = document.createElement("div");
    coinEl.className = "fd-coin hw-coin";
    // Phase 305 separate points: Highway Drive OWN wallet. The
    // old shared balance stays in Forest Drive; this starts fresh.
    const hwWallet = (() => {
      try {
        return hwSanitizeWallet(JSON.parse(nxGet("nx_highway_garage") || "null"));
      } catch (e) { return hwWalletDefaults(); }
    })();
    const hwSaveWallet = () =>
      nxSet("nx_highway_garage", JSON.stringify(hwWallet));
    const hwUpdateCoins = () => { coinEl.textContent = "🪙 " + hwWallet.coins; };
    hwUpdateCoins();
    wrap.appendChild(coinEl);
    const hwItem = (cat, id) =>
      HW_SHOP[cat].find((i) => i.id === id) || HW_SHOP[cat][0];
    const bannerEl = document.createElement("div");
    bannerEl.className = "fd-banner";
    bannerEl.hidden = true;
    wrap.appendChild(bannerEl);
    let bannerTimer = 0;
    const showBanner = (text, sub, big) => {
      bannerEl.textContent = "";
      const t = document.createElement("div");
      t.className = "fd-banner-title";
      t.textContent = text;
      bannerEl.appendChild(t);
      if (sub) {
        const s = document.createElement("div");
        s.className = "fd-banner-sub";
        s.textContent = sub;
        bannerEl.appendChild(s);
      }
      bannerEl.className = "fd-banner" + (big ? " fd-banner-big" : "");
      bannerEl.hidden = false;
      clearTimeout(bannerTimer);
      bannerTimer = setTimeout(() => { bannerEl.hidden = true; }, big ? 3400 : 2400);
    };
    const speedEl = document.createElement("div");
    speedEl.className = "hw-speed";
    const speedNum = document.createElement("b");
    speedNum.textContent = "0";
    const speedUnit = document.createElement("span");
    speedUnit.textContent = "km/h";
    speedEl.append(speedNum, speedUnit);
    wrap.appendChild(speedEl);
    // Phase 305: chase-camera toggle (premium outside view of
    // your EV) + Highway Shop (own coins, own items).
    let camMode = nxGet("nx_highway_cam") === "chase" ? "chase" : "cockpit";
    const camBtn = document.createElement("button");
    camBtn.className = "hw-cam-btn";
    const camLabel = () => {
      camBtn.textContent = camMode === "chase" ? "📷 Cockpit" : "📷 Chase";
    };
    camLabel();
    camBtn.onclick = () => {
      camMode = camMode === "chase" ? "cockpit" : "chase";
      nxSet("nx_highway_cam", camMode);
      camLabel();
    };
    wrap.appendChild(camBtn);
    let shopOpen = false;
    const shopEl = document.createElement("div");
    shopEl.className = "fd-garage";
    shopEl.hidden = true;
    const sHead = document.createElement("div");
    sHead.className = "fd-garage-head";
    const sTitle = document.createElement("b");
    sTitle.textContent = "🛒 Highway Shop";
    const sCoins = document.createElement("span");
    sCoins.className = "fd-garage-coins";
    const sClose = document.createElement("button");
    sClose.className = "fd-garage-x";
    sClose.textContent = "×";
    sClose.onclick = () => { shopEl.hidden = true; shopOpen = false; };
    sHead.append(sTitle, sCoins, sClose);
    const sMsg = document.createElement("div");
    sMsg.className = "fd-garage-msg";
    const sList = document.createElement("div");
    sList.className = "fd-garage-list";
    shopEl.append(sHead, sMsg, sList);
    wrap.appendChild(shopEl);
    const shopBtn = document.createElement("button");
    shopBtn.className = "hw-shop-btn";
    shopBtn.textContent = "🛒 Shop";
    shopBtn.onclick = () => {
      shopOpen = true;
      shopEl.hidden = false;
      renderShop();
    };
    wrap.appendChild(shopBtn);
    // Phase 306: daily mission chip + nitro + near-miss popup.
    const hwMission = driveMissionLoad("nx_highway_mission", 1);
    const missionEl = document.createElement("div");
    missionEl.className = "drv-mission hw-mission";
    const updateMission = () => { missionEl.textContent = hwMission.text(); };
    updateMission();
    wrap.appendChild(missionEl);
    const popupEl = document.createElement("div");
    popupEl.className = "drv-popup";
    popupEl.hidden = true;
    wrap.appendChild(popupEl);
    let popupTimer = 0;
    const showPopup = (text) => {
      popupEl.textContent = text;
      popupEl.hidden = false;
      clearTimeout(popupTimer);
      popupTimer = setTimeout(() => { popupEl.hidden = true; }, 1400);
    };
    let nitro = 60;
    const nitroBtn = document.createElement("button");
    nitroBtn.className = "drv-nitro-btn";
    nitroBtn.textContent = "🔥 NITRO";
    wrap.appendChild(nitroBtn);
    const nitroMeter = document.createElement("div");
    nitroMeter.className = "drv-nitro-meter";
    const nitroFill = document.createElement("div");
    nitroFill.className = "drv-nitro-fill";
    nitroMeter.appendChild(nitroFill);
    wrap.appendChild(nitroMeter);
    // Phase 307: horn (traffic gives side) + drift buttons.
    // Drift is the Highway Drive priority (owner reference:
    // BMW drift video).
    const hornBtn = document.createElement("button");
    hornBtn.className = "drv-horn-btn";
    hornBtn.textContent = "📯 HORN";
    wrap.appendChild(hornBtn);
    const driftBtn = document.createElement("button");
    driftBtn.className = "drv-drift-btn";
    driftBtn.textContent = "🌀 DRIFT";
    wrap.appendChild(driftBtn);
    function renderShop() {
      sCoins.textContent = "🪙 " + hwWallet.coins;
      sList.textContent = "";
      const cats = [["models", "🚗 EV Model"], ["colors", "🎨 EV Colour"],
                    ["dash", "🖥️ Dash Theme"], ["glow", "✨ Road Glow"]];
      for (const [cat, label] of cats) {
        const h = document.createElement("div");
        h.className = "fd-garage-cat";
        h.textContent = label;
        sList.appendChild(h);
        for (const item of HW_SHOP[cat]) {
          const row = document.createElement("div");
          row.className = "fd-garage-row";
          const nm = document.createElement("span");
          nm.className = "fd-garage-name";
          nm.textContent = (item.hex !== undefined ? "⬤ " : "") + item.name +
            (item.isNew ? "  🆕 NEW" : "");
          if (item.hex !== undefined)
            nm.style.color = "#" + item.hex.toString(16).padStart(6, "0");
          const btn = document.createElement("button");
          btn.className = "fd-garage-buy";
          const owned = hwWallet.owned.includes(item.id);
          const equipped = hwWallet.equip[cat] === item.id;
          btn.textContent = equipped ? "Equipped ✓"
            : owned ? "Equip" : "🪙 " + item.price;
          btn.disabled = equipped;
          btn.onclick = () => buyHwItem(cat, item);
          if (cat === "models") {
            row.classList.add("fd-garage-row-car");
            const left = document.createElement("div");
            left.className = "fd-garage-carinfo";
            const pv = document.createElement("canvas");
            pv.className = "fd-garage-preview";
            pv.width = 140; pv.height = 72;
            drawCarPreview(pv, item.id,
              hwItem("colors", hwWallet.equip.colors).hex);
            left.append(nm, pv);
            [["Speed " + item.topKmh + " km/h", item.topKmh / 300],
             ["Acceleration", item.accel],
             ["Handling", item.handling]].forEach(([label, frac]) => {
              const sr = document.createElement("div");
              sr.className = "fd-stat-row";
              const sl = document.createElement("span");
              sl.className = "fd-stat-label";
              sl.textContent = label;
              const bar = document.createElement("div");
              bar.className = "fd-stat-bar";
              const fill = document.createElement("div");
              fill.className = "fd-stat-fill";
              fill.style.width = Math.round(frac * 100) + "%";
              bar.appendChild(fill);
              sr.append(sl, bar);
              left.appendChild(sr);
            });
            row.append(left, btn);
          } else {
            row.append(nm, btn);
          }
          sList.appendChild(row);
        }
      }
    }
    function buyHwItem(cat, item) {
      if (!hwWallet.owned.includes(item.id)) {
        if (hwWallet.coins < item.price) {
          sMsg.textContent = "Not enough coins — drive more milestones!";
          return;
        }
        hwWallet.coins -= item.price;
        hwWallet.owned.push(item.id);
        sMsg.textContent = "Bought " + item.name + "!";
      } else {
        sMsg.textContent = "";
      }
      hwWallet.equip[cat] = item.id;
      hwSaveWallet();
      hwUpdateCoins();
      applyHwEquip();
      renderShop();
    }
    const input = { gas: false, brake: false, left: false, right: false, nitro: false, drift: false };
    const touch = document.createElement("div");
    touch.className = "hw-touch";
    const mkBtn = (parent, label, key, cls) => {
      const b = document.createElement("button");
      b.className = "hw-btn " + cls;
      b.textContent = label;
      const on = (e) => { if (e) e.preventDefault(); input[key] = true; hwDriveAudio.ensure(); };
      const off = (e) => { if (e) e.preventDefault(); input[key] = false; };
      b.addEventListener("pointerdown", on);
      b.addEventListener("pointerup", off);
      b.addEventListener("pointercancel", off);
      b.addEventListener("pointerleave", off);
      parent.appendChild(b);
      return b;
    };
    const steerBox = document.createElement("div");
    steerBox.className = "hw-steer";
    mkBtn(steerBox, "◀", "left", "hw-left");
    mkBtn(steerBox, "▶", "right", "hw-right");
    const pedalBox = document.createElement("div");
    pedalBox.className = "hw-pedals";
    mkBtn(pedalBox, "BRAKE", "brake", "hw-brake");
    mkBtn(pedalBox, "GAS", "gas", "hw-gas");
    touch.append(steerBox, pedalBox);
    wrap.appendChild(touch);
    const nitroOn = (e) => { if (e) e.preventDefault(); input.nitro = true; hwDriveAudio.ensure(); };
    const nitroOff = (e) => { if (e) e.preventDefault(); input.nitro = false; };
    nitroBtn.addEventListener("pointerdown", nitroOn);
    nitroBtn.addEventListener("pointerup", nitroOff);
    nitroBtn.addEventListener("pointercancel", nitroOff);
    nitroBtn.addEventListener("pointerleave", nitroOff);
    const driftOn = (e) => { if (e) e.preventDefault(); input.drift = true; hwDriveAudio.ensure(); };
    const driftOff = (e) => { if (e) e.preventDefault(); input.drift = false; };
    driftBtn.addEventListener("pointerdown", driftOn);
    driftBtn.addEventListener("pointerup", driftOff);
    driftBtn.addEventListener("pointercancel", driftOff);
    driftBtn.addEventListener("pointerleave", driftOff);
    hornBtn.addEventListener("pointerdown", (e) => {
      if (e) e.preventDefault();
      hwDriveAudio.ensure();
      honk();
    });
    // --- renderer / scene: premium light, soft shadows, ACES tone ---
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x8FD8F8);
    scene.fog = new THREE.Fog(0xD6F0FA, 70, 310);
    const camera = new THREE.PerspectiveCamera(HW_COCKPIT.fov, 3 / 2, 0.05, 700);
    scene.add(camera);
    let renderer;
    try {
      renderer = new THREE.WebGLRenderer({ canvas: cv, antialias: true, powerPreference: "high-performance" });
    } catch (e) {
      loadEl.textContent = "⚠️ 3D could not start on this phone. Tap to retry.";
      loadEl.onclick = () => { stopGame(); openGame("highway-drive"); };
      return () => { loadEl.onclick = null; };
    }
    let hwFrames = 0;
    const veilWatch = setTimeout(() => {
      if (veilAction(hwFrames, 6001) === "retry" && loadEl.parentNode) {
        loadEl.textContent = "⚠️ Still loading… tap to retry.";
        loadEl.onclick = () => { stopGame(); openGame("highway-drive"); };
      }
    }, 6000);
    if (cv.addEventListener) cv.addEventListener("webglcontextlost", (e) => {
      if (e && e.preventDefault) e.preventDefault();
      loadEl.textContent = "⚠️ Graphics context lost. Tap to retry.";
      if (!loadEl.parentNode) wrap.appendChild(loadEl);
      loadEl.onclick = () => { stopGame(); openGame("highway-drive"); };
    });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.outputEncoding = THREE.sRGBEncoding; if(globalThis.gfx393) gfx393.grade(renderer);
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.18;
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    const hemi = new THREE.HemisphereLight(0xEAF6FC, 0x7A9A6B, 0.95);
    scene.add(hemi);
    const sun = new THREE.DirectionalLight(0xFFF0D0, 1.35);
    sun.castShadow = true;
    sun.shadow.mapSize.set(1024, 1024);
    sun.shadow.camera.left = -45; sun.shadow.camera.right = 45;
    sun.shadow.camera.top = 60; sun.shadow.camera.bottom = -30;
    sun.shadow.camera.near = 5; sun.shadow.camera.far = 220;
    sun.shadow.bias = -0.0006;
    scene.add(sun);
    scene.add(sun.target);
    // Phase 363: procedural PBR environment + shared FX rig
    // (neon-night stars/moon, string lights, glow sprites,
    // headlight cones, wet streaks, rain, blur, FPS governor).
    const hwEnvTex = gfx363Env(renderer, true);
    if (hwEnvTex) scene.environment = hwEnvTex;
    const hwFx = gfx363MakeFx({ scene, wrap, renderer, roadX, roadY,
      half: ROAD_HALF + 1.2, segLen: SEG_LEN,
      baseRatio: Math.min(window.devicePixelRatio || 1, 2),
      onRatio: () => sizeRenderer() });
    // Gradient sky dome + sun disc glow (canvas texture, fog-free).
    const skyTex = (() => {
      const c = document.createElement("canvas");
      c.width = 64; c.height = 256;
      const g = c.getContext("2d");
      const gr = g.createLinearGradient(0, 0, 0, 256);
      gr.addColorStop(0, "#2E7FC4"); gr.addColorStop(0.4, "#6FC4EE");
      gr.addColorStop(0.68, "#C4ECFA"); gr.addColorStop(0.88, "#EFFAFF");
      gr.addColorStop(1, "#FFFFFF");
      g.fillStyle = gr; g.fillRect(0, 0, 64, 256);
      const tex = new THREE.CanvasTexture(c);
      tex.encoding = THREE.sRGBEncoding;
      return tex;
    })();
    const skyDome = new THREE.Mesh(
      new THREE.SphereGeometry(420, 20, 12),
      new THREE.MeshBasicMaterial({ map: skyTex, side: THREE.BackSide, fog: false, depthWrite: false }));
    scene.add(skyDome);
    // Shared geometry + material cache (bounded, recycled).
    const GEO = {
      trunk: new THREE.CylinderGeometry(0.22, 0.36, 1.7, 6),
      blob: new THREE.IcosahedronGeometry(2.1, 1),
      pine: new THREE.ConeGeometry(1.8, 3.8, 8),
      box: new THREE.BoxGeometry(1, 1, 1),
      roof: new THREE.ConeGeometry(1, 1, 4),
      pole: new THREE.CylinderGeometry(0.09, 0.12, 5.4, 6),
      lampHead: new THREE.IcosahedronGeometry(0.36, 0),
      cactus: new THREE.CylinderGeometry(0.36, 0.44, 2.8, 7),
      ground: new THREE.PlaneGeometry(340, SEG_LEN + 0.6),
      road: new THREE.PlaneGeometry(ROAD_HALF * 2 + 1.6, SEG_LEN + 0.6),
      rail: new THREE.BoxGeometry(0.14, 0.34, SEG_LEN + 0.6),
      post: new THREE.BoxGeometry(0.16, 0.72, 0.16),
      hill: new THREE.SphereGeometry(1, 12, 8),
      cloud: new THREE.IcosahedronGeometry(1, 1),
      wheel: new THREE.CylinderGeometry(0.42, 0.42, 0.3, 20),
      hub: new THREE.CylinderGeometry(0.19, 0.19, 0.32, 14),
    };
    const matCache = {};
    const mat = (c, rough, metal) => {
      const k = c + "/" + (rough || 0.9) + "/" + (metal || 0);
      if (!matCache[k]) matCache[k] = new THREE.MeshStandardMaterial(
        { color: c, roughness: rough === undefined ? 0.9 : rough, metalness: metal || 0 });
      return matCache[k];
    };
    const setMatCol = (m, hex) => {
      if (m.color && m.color.setHex) m.color.setHex(hex);
      else if (m.params) m.params.color = hex;
    };
    // Sleek future asphalt: dark blue-grey, glowing cyan lane
    // lines, thin white edge lines (mockup H).
    const asphaltTex = (() => {
      const c = document.createElement("canvas");
      c.width = 256; c.height = 256;
      const g = c.getContext("2d");
      g.fillStyle = "#2E3742"; g.fillRect(0, 0, 256, 256);
      for (let i = 0; i < 1600; i++) {
        const v = 44 + Math.random() * 26;
        g.fillStyle = "rgb(" + v + "," + (v + 6) + "," + (v + 14) + ")";
        g.fillRect(Math.random() * 256, Math.random() * 256, 2, 2);
      }
      g.fillStyle = "rgba(240,248,252,.9)";
      g.fillRect(8, 0, 4, 256); g.fillRect(244, 0, 4, 256);
      g.shadowColor = "#22D3EE"; g.shadowBlur = 13;
      g.fillStyle = "#67E8F9";
      g.fillRect(82, 14, 6, 104); g.fillRect(168, 14, 6, 104);
      g.fillRect(82, 150, 6, 60); g.fillRect(168, 150, 6, 60);
      g.shadowBlur = 0;
      // Phase 363 item 2: cracks + tar patches on the asphalt.
      g.strokeStyle = "rgba(12,16,22,.85)";
      for (let i = 0; i < 8; i++) {
        let x = Math.random() * 256, y = Math.random() * 256;
        g.lineWidth = 1 + Math.random() * 1.6;
        g.beginPath(); g.moveTo(x, y);
        for (let s = 0; s < 12; s++) {
          x += (Math.random() - 0.5) * 42;
          y += (Math.random() - 0.35) * 32;
          g.lineTo(x, y);
        }
        g.stroke();
      }
      g.fillStyle = "rgba(18,24,32,.5)";
      for (let i = 0; i < 5; i++)
        g.fillRect(Math.random() * 200, Math.random() * 200,
                   26 + Math.random() * 52, 18 + Math.random() * 36);
      g.fillStyle = "rgba(34,211,238,.5)";
      g.fillRect(16, 0, 3, 256); g.fillRect(237, 0, 3, 256);
      const tex = new THREE.CanvasTexture(c);
      tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
      tex.repeat.set(1, SEG_LEN / 12);
      tex.encoding = THREE.sRGBEncoding;
      tex.anisotropy = 4;
      return tex;
    })();
    const roadMat = new THREE.MeshStandardMaterial(
      { map: asphaltTex, roughness: 0.48, metalness: 0.06,
        envMapIntensity: 0.35 });
    const winTex = (() => {
      // Phase 305: deep glass facade — dark reflective windows,
      // warm lit rooms, cyan sky reflections, floor lines.
      const c = document.createElement("canvas");
      c.width = 128; c.height = 256;
      const g = c.getContext("2d");
      const bg = g.createLinearGradient(0, 0, 128, 256);
      bg.addColorStop(0, "#8FC6DE"); bg.addColorStop(0.5, "#6FAECB");
      bg.addColorStop(1, "#5B97B8");
      g.fillStyle = bg; g.fillRect(0, 0, 128, 256);
      for (let y = 8; y < 244; y += 21) {
        g.fillStyle = "rgba(240,250,253,.75)";
        g.fillRect(0, y + 15, 128, 3);
        for (let x = 7; x < 116; x += 21) {
          const hsh = ((x * 31 + y * 17) % 11) / 11;
          g.fillStyle = hsh < 0.16 ? "#FFE9A8"
            : hsh < 0.42 ? "#DFF4FC"
            : hsh < 0.72 ? "#2A5A78" : "#1D4059";
          g.fillRect(x, y, 15, 14);
          g.fillStyle = "rgba(255,255,255,.35)";
          g.fillRect(x, y, 15, 3);
        }
      }
      const tex = new THREE.CanvasTexture(c);
      tex.encoding = THREE.sRGBEncoding;
      tex.anisotropy = 4;
      return tex;
    })();
    // Phase 363 items 5/6: glass PBR + neon emissive windows
    // (emissiveIntensity follows the neon-night factor).
    const buildingMats = [0xB9DCEC, 0x9CC8DE, 0xCFE8F2, 0xA8D2E4].map((c) =>
      new THREE.MeshStandardMaterial({ color: c, map: winTex,
        roughness: 0.16, metalness: 0.5, envMapIntensity: 1.1,
        emissive: 0xFFFFFF, emissiveMap: gfx363WindowsTex(true),
        emissiveIntensity: 0 }));
    const neonPink = new THREE.MeshStandardMaterial(
      { color: 0x3B0A2A, emissive: 0xEC4899, emissiveIntensity: 0.7,
        roughness: 0.35 });
    const neonAmber = new THREE.MeshStandardMaterial(
      { color: 0x3A2A08, emissive: 0xF59E0B, emissiveIntensity: 0.7,
        roughness: 0.35 });
    // Solar panel texture: dark blue cells, cyan grid lines.
    const solarTex = (() => {
      const c = document.createElement("canvas");
      c.width = 256; c.height = 128;
      const g = c.getContext("2d");
      g.fillStyle = "#12365E"; g.fillRect(0, 0, 256, 128);
      for (let y = 0; y < 128; y += 16)
        for (let x = 0; x < 256; x += 32) {
          g.fillStyle = (x / 32 + y / 16) % 2 ? "#17497C" : "#103257";
          g.fillRect(x + 1, y + 1, 30, 14);
        }
      g.strokeStyle = "rgba(103,232,249,.55)"; g.lineWidth = 1;
      for (let x = 0; x <= 256; x += 32) {
        g.beginPath(); g.moveTo(x, 0); g.lineTo(x, 128); g.stroke();
      }
      for (let y = 0; y <= 128; y += 16) {
        g.beginPath(); g.moveTo(0, y); g.lineTo(256, y); g.stroke();
      }
      const tex = new THREE.CanvasTexture(c);
      tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
      tex.repeat.set(3, 1.4);
      tex.encoding = THREE.sRGBEncoding;
      return tex;
    })();
    const solarMat = new THREE.MeshStandardMaterial(
      { map: solarTex, roughness: 0.3, metalness: 0.45 });
    const solarMatD = solarMat.clone();
    solarMatD.side = THREE.DoubleSide;
    const whiteMat = mat(0xF2F6F8, 0.5, 0.1);
    const cyanGlow = new THREE.MeshStandardMaterial(
      { color: 0x164E63, emissive: 0x22D3EE, emissiveIntensity: 1.15, roughness: 0.35 });
    const CANOPY = [0x2F8C46, 0x3FA653, 0x57B84F, 0x2F7A3E, 0x6FC25E];
    const mesh = (geo, material, x, y, z, sx, sy, sz, ry) => {
      const m = new THREE.Mesh(geo, material);
      m.position.set(x, y, z);
      m.scale.set(sx || 1, sy || 1, sz || 1);
      if (ry) m.rotation.y = ry;
      m.castShadow = true;
      m.receiveShadow = true;
      return m;
    };
    const buildObject = (type, h) => {
      const g = new THREE.Group();
      const pick = (arr) => arr[Math.floor(h * arr.length) % arr.length];
      if (type === "tree") {
        const s = 0.9 + h * 0.9;
        g.add(mesh(GEO.trunk, mat(0x8A97A3, 0.8), 0, 0.85 * s, 0, s, s, s));
        g.add(mesh(GEO.blob, mat(pick(CANOPY), 0.95), 0, 3.2 * s, 0, s, s * 1.1, s, h * 6.28));
        g.add(mesh(GEO.blob, mat(pick(CANOPY), 0.95), 0.9 * s, 2.5 * s, 0.4, s * 0.62, s * 0.62, s * 0.62));
        return g;
      }
      if (type === "palm") {
        const s = 1 + h * 0.7;
        const trunk = mesh(GEO.trunk, mat(0x9A7B5A, 0.9), 0, 2.2 * s, 0, s * 0.8, s * 2.6, s * 0.8);
        trunk.rotation.z = 0.14;
        g.add(trunk);
        for (let i = 0; i < 6; i++) {
          const a = (i / 6) * Math.PI * 2 + h * 3;
          const frond = mesh(GEO.box, mat(pick(CANOPY), 0.95),
            Math.cos(a) * 1.5 * s, 4.7 * s, Math.sin(a) * 1.5 * s,
            3.1 * s, 0.09, 0.55 * s, -a);
          frond.rotation.z = Math.cos(a) * -0.38;
          g.add(frond);
        }
        return g;
      }
      if (type === "lamp") {
        g.add(mesh(GEO.pole, whiteMat, 0, 2.7, 0));
        const arm = mesh(GEO.box, whiteMat, 0, 5.35, 0.9, 0.1, 0.1, 1.9);
        g.add(arm);
        g.add(mesh(GEO.box, cyanGlow, 0, 5.28, 1.8, 0.16, 0.09, 0.7));
        return g;
      }
      if (type === "sign") {
        // Holographic direction sign: translucent cyan panel.
        g.add(mesh(GEO.pole, whiteMat, -1.2, 1.9, 0, 0.8, 0.85, 0.8));
        g.add(mesh(GEO.pole, whiteMat, 1.2, 1.9, 0, 0.8, 0.85, 0.8));
        const holo = new THREE.Mesh(GEO.box, new THREE.MeshBasicMaterial(
          { color: 0x22D3EE, transparent: true, opacity: 0.34, depthWrite: false }));
        holo.position.set(0, 4.1, 0);
        holo.scale.set(3.8, 1.7, 0.06);
        g.add(holo);
        g.add(mesh(GEO.box, cyanGlow, -0.75, 4.42, 0.06, 1.9, 0.16, 0.03));
        g.add(mesh(GEO.box, cyanGlow, -1.0, 3.95, 0.06, 1.4, 0.16, 0.03));
        g.add(mesh(GEO.box, cyanGlow, 1.3, 4.18, 0.06, 0.16, 0.85, 0.03));
        g.add(mesh(GEO.box, cyanGlow, 1.3, 4.62, 0.06, 0.55, 0.16, 0.03));
        return g;
      }
      if (type === "panel") {
        // Ground solar array (desert solar farm).
        g.add(mesh(GEO.pole, whiteMat, -1.6, 0.8, 0, 0.8, 0.4, 0.8));
        g.add(mesh(GEO.pole, whiteMat, 1.6, 0.8, 0, 0.8, 0.4, 0.8));
        const arr = mesh(GEO.box, solarMat, 0, 1.75, 0, 5.6, 0.14, 3.4);
        arr.rotation.x = -0.42;
        g.add(arr);
        g.add(mesh(GEO.box, whiteMat, 0, 1.62, 0.1, 5.8, 0.1, 3.6));
        return g;
      }
      if (type === "dome") {
        const r = 3.6 + h * 1.6;
        g.add(mesh(GEO.box, whiteMat, 0, 0.5, 0, r * 2.1, 1, r * 2.1));
        const dome = new THREE.Mesh(
          new THREE.SphereGeometry(r, 18, 10, 0, Math.PI * 2, 0, Math.PI / 2),
          new THREE.MeshStandardMaterial({ color: 0xBFE6F5, roughness: 0.15,
            metalness: 0.3, transparent: true, opacity: 0.82 }));
        dome.position.y = 1;
        dome.castShadow = true;
        g.add(dome);
        g.add(mesh(GEO.box, cyanGlow, 0, 1.05, r * 1.02, r * 1.1, 0.14, 0.08));
        return g;
      }
      // tower: glass smart-city tower with vegetation + balconies
      const w = 6 + h * 3.5, d = 6 + h * 3, ht = 15 + h * 20;
      g.add(mesh(GEO.box, pick(buildingMats), 0, ht / 2, 0, w, ht, d));
      g.add(mesh(GEO.box, whiteMat, 0, ht + 0.35, 0, w + 0.5, 0.7, d + 0.5));
      g.add(mesh(GEO.blob, mat(pick(CANOPY), 0.95), 0, ht + 1.1, 0,
                 w * 0.34, 0.85, d * 0.34, h * 6.28));
      const roofPanel = mesh(GEO.box, solarMat, w * 0.22, ht + 0.85, 0,
                             w * 0.52, 0.12, d * 0.62);
      roofPanel.rotation.z = 0.16;
      g.add(roofPanel);
      for (let i = 1; i <= 3; i++)
        g.add(mesh(GEO.box, whiteMat, 0, (ht / 4) * i, 0, w + 0.7, 0.32, d + 0.7));
      for (let i = 0; i < 3; i++) {
        const vy = ht * (0.3 + i * 0.24), vs = 0.85 + ((h * 7 + i) % 1) * 0.6;
        g.add(mesh(GEO.blob, mat(pick(CANOPY), 0.95),
          (i % 2 ? 1 : -1) * (w / 2 + 0.3), vy, (h - 0.5) * d * 0.5,
          vs, vs * 1.25, vs, h * 6.28 + i));
      }
      g.add(mesh(GEO.box, cyanGlow, 0, 2.6, d / 2 + 0.12, w * 0.78, 0.2, 0.08));
      // Phase 363 item 6: neon sign bars on towers.
      g.add(mesh(GEO.box, neonPink, -w * 0.22, ht * 0.62, d / 2 + 0.1,
                 w * 0.34, 0.34, 0.08));
      g.add(mesh(GEO.box, neonAmber, w * 0.18, ht * 0.5, d / 2 + 0.1,
                 w * 0.42, 0.26, 0.08));
      g.add(mesh(GEO.box, mat(0x9FD8F0, 0.18, 0.45), 0, 1.2, d / 2 + 0.05, w * 0.7, 2.2, 0.08));
      return g;
    };
    // --- recycled highway segments ---
    let origin = 0;
    const segments = new Map();
    const segPool = [];
    const pickType = (mix, h) => {
      const b = h < mix.t ? mix.b : mix.a;
      let u = hwHash(h * 7919 + 13), acc = 0;
      for (const [type, w] of b.objs) { acc += w; if (u <= acc) return type; }
      return b.objs[b.objs.length - 1][0];
    };
    const railMat = mat(0xEDF3F6, 0.45, 0.2);
    const postMat = mat(0xC9D6DE, 0.5, 0.4);
    const buildSegment = (idx) => {
      const seg = segPool.pop() || {
        group: new THREE.Group(),
        groundMat: new THREE.MeshStandardMaterial({ color: 0x6FA04C, roughness: 1 }),
      };
      while (seg.group.children.length) seg.group.remove(seg.group.children[0]);
      const z0 = idx * SEG_LEN, z1 = z0 + SEG_LEN, zm = z0 + SEG_LEN / 2;
      const km = zm / 1000;
      setMatCol(seg.groundMat, hwBiomeCol(km, "ground"));
      const pitch = -Math.atan2(roadY(z1) - roadY(z0), SEG_LEN);
      const ground = new THREE.Mesh(GEO.ground, seg.groundMat);
      ground.rotation.x = -Math.PI / 2;
      ground.position.set(roadX(zm), roadY(zm) - 0.08, zm);
      ground.receiveShadow = true;
      seg.group.add(ground);
      const roadG = new THREE.Group();
      roadG.position.set(roadX(zm), roadY(zm) + 0.02, zm);
      roadG.rotation.y = Math.atan2(roadX(z1) - roadX(z0), SEG_LEN);
      roadG.rotation.x = pitch;
      const road = new THREE.Mesh(GEO.road, roadMat);
      road.rotation.x = -Math.PI / 2;
      road.receiveShadow = true;
      roadG.add(road);
      for (const side of [-1, 1]) {
        const rail = new THREE.Mesh(GEO.rail, railMat);
        rail.scale.y = 1.7;
        rail.position.set(side * (ROAD_HALF + 0.85), 0.42, 0);
        rail.castShadow = true;
        rail.receiveShadow = true;
        roadG.add(rail);
        const pavement = new THREE.Mesh(GEO.box, mat(0xD8E2E8, 0.95));
        pavement.scale.set(2.6, 0.09, SEG_LEN + 0.6);
        pavement.position.set(side * (ROAD_HALF + 2.2), 0.045, 0);
        pavement.receiveShadow = true;
        roadG.add(pavement);
        const strip = new THREE.Mesh(GEO.rail, cyanGlow);
        strip.scale.set(0.5, 0.22, 1);
        strip.position.set(side * (ROAD_HALF + 0.72), 0.74, 0);
        roadG.add(strip);
        for (let pI = 0; pI < 5; pI++) {
          const post = new THREE.Mesh(GEO.post, postMat);
          post.position.set(side * (ROAD_HALF + 0.85), 0.36, -SEG_LEN / 2 + 3 + pI * 6);
          roadG.add(post);
        }
      }
      // Solar-panel canopy arch over the road (mockup H), recurring
      // by district density; white curved pillars + panel roof.
      if (hwHash(idx * 911 + 5) < hwBiomeNum(km, "canopy")) {
        const arch = new THREE.Group();
        for (const side of [-1, 1]) {
          const leg = new THREE.Mesh(GEO.box, whiteMat);
          leg.scale.set(0.55, 7.4, 0.8);
          leg.position.set(side * (ROAD_HALF + 2.3), 3.7, 0);
          leg.rotation.z = side * 0.1;
          leg.castShadow = true;
          arch.add(leg);
          const brace = new THREE.Mesh(GEO.box, whiteMat);
          brace.scale.set(0.4, 3.6, 0.6);
          brace.position.set(side * (ROAD_HALF + 1.15), 6.6, 0);
          brace.rotation.z = side * 0.72;
          arch.add(brace);
        }
        // Phase 363 item 1: curved canopy sheet (cylinder arc)
        // instead of a flat slab.
        const roof = new THREE.Mesh(
          new THREE.CylinderGeometry(30, 30, 8.5, 28, 1, true,
            Math.PI - 0.298, 0.596), solarMatD);
        roof.rotation.x = Math.PI / 2;
        roof.position.set(0, -21.55, 0);
        roof.castShadow = true;
        arch.add(roof);
        const lip = new THREE.Mesh(GEO.box, whiteMat);
        lip.scale.set(ROAD_HALF * 2 + 6.6, 0.3, 0.35);
        lip.position.set(0, 7.72, 4.3);
        arch.add(lip);
        const lipGlow = new THREE.Mesh(GEO.box, cyanGlow);
        lipGlow.scale.set(ROAD_HALF * 2 + 6.6, 0.09, 0.1);
        lipGlow.position.set(0, 7.55, 4.32);
        arch.add(lipGlow);
        roadG.add(arch);
      }
      seg.group.add(roadG);
      const mix = hwBiomeAt(km);
      const settled = mix.a.name !== "desert" && mix.b.name !== "desert";
      for (let s = 0; s < 8; s++) {
        const h1 = hwHash(idx * 131 + s * 17 + 3);
        const h2 = hwHash(idx * 197 + s * 29 + 7);
        const h3 = hwHash(idx * 251 + s * 41 + 11);
        const side = s % 2 === 0 ? -1 : 1;
        const oz = z0 + (s + 0.5) * (SEG_LEN / 8) + (h1 - 0.5) * 3;
        const type = pickType(mix, h3);
        const lateral = type === "lamp" || type === "sign"
          ? ROAD_HALF + 2.1
          : (settled ? 11 + h2 * 7 : 10.5 + h2 * 24);
        const ox = roadX(oz) + side * lateral;
        const built = buildObject(type, h1);
        built.position.set(ox, roadY(oz), oz);
        built.rotation.y = type === "lamp"
          ? (side < 0 ? Math.PI / 2 : -Math.PI / 2)
          : (side < 0 ? Math.PI / 2 : -Math.PI / 2);
        seg.group.add(built);
      }
      // Distant hills for depth (one per segment, alternating side).
      const hh = hwHash(idx * 337 + 19);
      if (hh > 0.35) {
        const hill = new THREE.Mesh(GEO.hill, seg.groundMat);
        const hSide = idx % 2 === 0 ? -1 : 1;
        hill.position.set(roadX(zm) + hSide * (75 + hh * 55), roadY(zm) - 6, zm + (hh - 0.5) * 20);
        hill.scale.set(46 + hh * 40, 15 + hh * 13, 40 + hh * 30);
        seg.group.add(hill);
      }
      seg.group.position.z = -origin;
      seg.idx = idx;
      scene.add(seg.group);
      segments.set(idx, seg);
    };
    const refreshSegments = (absZ) => {
      const centre = Math.floor(absZ / SEG_LEN);
      const lo = centre - 4, hi = centre + (SEG_N - 5);
      for (const [idx, seg] of [...segments]) {
        if (idx < lo || idx > hi) {
          scene.remove(seg.group);
          segments.delete(idx);
          segPool.push(seg);
        }
      }
      for (let idx = lo; idx <= hi; idx++)
        if (!segments.has(idx)) buildSegment(idx);
    };
    // Clouds: pooled soft blobs drifting overhead.
    const clouds = [];
    const cloudMat = new THREE.MeshStandardMaterial(
      { color: 0xFFFFFF, roughness: 1, transparent: true, opacity: 0.92 });
    for (let i = 0; i < 10; i++) {
      const cl = new THREE.Group();
      for (let j = 0; j < 3; j++) {
        const puff = new THREE.Mesh(GEO.cloud, cloudMat);
        puff.position.set(j * 4.5 - 4.5, j % 2, j * 1.6);
        puff.scale.set(5.5, 1.7, 3.4);
        cl.add(puff);
      }
      cl.position.set((hwHash(i * 71) - 0.5) * 260, 46 + hwHash(i * 97) * 26, i * 55);
      scene.add(cl);
      clouds.push(cl);
    }
    // --- traffic: pooled cars / trucks / buses ---
    const TRAFFIC_MAX = 12;
    const traffic = [];
    const trafficPool = [];
    const CAR_COLS = [0xF4F7F9, 0xE8EEF2, 0xDCE8EE, 0xF8FAFC, 0xCFE3EC, 0xE2E8F0];
    const glassMat = mat(0x16222E, 0.15, 0.6);
    const tyreMat = mat(0x14161A, 0.95);
    const hubMat = mat(0xC8D2DC, 0.3, 0.9);
    const headMat = new THREE.MeshStandardMaterial(
      { color: 0xFFF3C4, emissive: 0xFFDD88, emissiveIntensity: 1.9, roughness: 0.3 });
    const tailMat = () => new THREE.MeshStandardMaterial(
      { color: 0x7A1414, emissive: 0xCC2222, emissiveIntensity: 0.9, roughness: 0.3 });
    const addWheels = (g, xs, zs, r) => {
      const wheels = [];
      for (const x of xs) for (const z of zs) {
        const pivot = new THREE.Group();
        pivot.position.set(x, r, z);
        const tyre = new THREE.Mesh(GEO.wheel, tyreMat);
        tyre.rotation.z = Math.PI / 2;
        tyre.scale.set(r / 0.42, 1, r / 0.42);
        tyre.castShadow = true;
        const hub = new THREE.Mesh(GEO.hub, hubMat);
        hub.rotation.z = Math.PI / 2;
        hub.scale.set(r / 0.42, 1, r / 0.42);
        pivot.add(tyre, hub);
        g.add(pivot);
        wheels.push(pivot);
      }
      return wheels;
    };
    // Phase 343 (owner): big buses in several colours join the
    // Highway traffic. Generic bus (no brand logos), shared
    // GEO.box/wheel geometry + cached materials, pooled like
    // the pods/cars; 10.6 long vs ~4.6 cars, slower cruise.
    // Owner pick Dec 21: all 8 colours — sky, coral, sun,
    // mint double-decker, royal purple, orange, luxury
    // white-navy, pink.
    const BUS_STYLES = [
      { name: "sky", col: 0x38BDF8 },
      { name: "coral", col: 0xF2604C },
      { name: "sun", col: 0xFACC15 },
      { name: "double", col: 0x34D399, double: true },
      { name: "royal", col: 0x7C3AED },
      { name: "orange", col: 0xF97316 },
      { name: "luxury", col: 0xF8FAFC, navy: true },
      { name: "pink", col: 0xEC4899 },
    ];
    const BUS_COLS = BUS_STYLES.map((s) => s.col);
    const buildBus = (h) => {
      const style = BUS_STYLES[Math.floor(h * BUS_STYLES.length) %
                               BUS_STYLES.length];
      const col = style.col;
      const paint = mat(col, 0.32, 0.3);
      const white = mat(style.navy ? 0x1E3A8A : 0xF8FAFC, 0.4, 0.15);
      const dark = mat(0x232A32, 0.65, 0.2);
      const tm = tailMat();
      const indMat = new THREE.MeshStandardMaterial(
        { color: 0x7A4A08, emissive: 0xB45309,
          emissiveIntensity: 0.25, roughness: 0.4 });
      const grp = new THREE.Group();
      const part = (material, x, y, z, sx, sy, sz) => {
        const m = new THREE.Mesh(GEO.box, material);
        m.position.set(x, y, z);
        m.scale.set(sx, sy, sz);
        grp.add(m);
        return m;
      };
      const body = part(paint, 0, 1.78, 0, 2.55, 2.5, 10.6);
      body.castShadow = true;
      part(white, 0, 3.12, 0, 2.32, 0.26, 10.15);      // roof
      part(dark, 0, 0.52, 0, 2.46, 0.6, 10.35);        // skirt
      part(white, 0, 1.28, 0, 2.58, 0.22, 10.62);      // stripe
      for (const s of [-1, 1]) {
        part(glassMat, s * 1.285, 2.38, -0.25, 0.05, 0.95, 9.3);
        for (let i = 0; i < 6; i++)                    // pillars
          part(paint, s * 1.3, 2.38, -4.35 + i * 1.72,
               0.06, 0.98, 0.18);
        part(dark, s * 1.29, 0.62, 3.4, 0.06, 0.95, 1.5);
        part(dark, s * 1.29, 0.62, -3.4, 0.06, 0.95, 1.5);
        part(paint, s * 1.42, 2.62, 5.05, 0.08, 0.42, 0.3);
        part(headMat, s * 0.82, 0.98, 5.32, 0.62, 0.3, 0.08);
        part(indMat, s * 1.12, 0.98, 5.32, 0.24, 0.3, 0.08);
        part(tm, s * 0.95, 1.05, -5.32, 0.42, 0.62, 0.08);
        part(indMat, s * 1.18, 1.05, -5.32, 0.2, 0.62, 0.08);
      }
      part(glassMat, 0, 2.42, 5.31, 2.24, 1.02, 0.07); // windshield
      part(glassMat, 0, 2.42, -5.31, 2.0, 0.9, 0.07);  // rear glass
      part(cyanGlow, 0, 3.02, 5.32, 1.5, 0.24, 0.06);  // sign
      part(dark, 0, 0.62, 5.33, 2.2, 0.42, 0.1);       // grille
      part(dark, 0, 0.34, 5.3, 2.5, 0.3, 0.22);        // bumpers
      part(dark, 0, 0.34, -5.3, 2.5, 0.3, 0.22);
      part(white, 0, 0.78, -5.34, 0.72, 0.24, 0.05);   // plate
      part(glassMat, 1.29, 1.55, 4.35, 0.05, 1.85, 0.95); // door
      if (style.double) {  // mint double-decker upper deck
        const upper = part(paint, 0, 3.62, -0.1, 2.5, 1.18, 10.25);
        upper.castShadow = true;
        part(white, 0, 4.32, -0.1, 2.3, 0.24, 9.9);
        for (const s of [-1, 1]) {
          part(glassMat, s * 1.265, 3.78, -0.35, 0.05, 0.72, 9.0);
          for (let i = 0; i < 6; i++)
            part(paint, s * 1.28, 3.78, -4.5 + i * 1.72,
                 0.06, 0.74, 0.18);
        }
        part(glassMat, 0, 3.78, 5.04, 2.15, 0.74, 0.07);
        part(glassMat, 0, 3.78, -5.24, 1.95, 0.7, 0.07);
        part(cyanGlow, 0, 4.18, 5.05, 1.5, 0.2, 0.06);
      }
      const wheels = addWheels(grp, [-1.08, 1.08], [3.4, -3.4], 0.54);
      return { group: grp, len: 10.6, wheels, tailMat: tm,
               indMat, kind: "bus", col, style: style.name,
               double: !!style.double, yieldLat: null,
               yieldT: 0, baseSpeed: 20 };
    };
    const buildVehicle = (kind, h) => {
      if (kind === "bus") return buildBus(h);
      const col = CAR_COLS[Math.floor(h * CAR_COLS.length) % CAR_COLS.length];
      const tm = tailMat();
      const built = buildRealCar({
        model: kind === "pod" ? "pod" : "aeroev",
        paint: mat(col, 0.17, 0.68), glass: glassMat, chrome: hubMat,
        black: mat(0x232A32, 0.65, 0.2), tyre: tyreMat, light: headMat,
        tail: tm, accent: cyanGlow, detail: false });
      return { group: built.group, len: built.len, wheels: built.wheels,
               tailMat: tm, indMat: built.indMat, kind,
               yieldLat: null, yieldT: 0, baseSpeed: 24 };
    };
    let spawnSeq = 0;
    const spawnTraffic = (absZ, far) => {
      spawnSeq++;
      const h = hwHash(spawnSeq * 613 + 7);
      const kind = spawnSeq % 4 === 0 ? "bus"
        : h < 0.62 ? "pod" : "car";
      let v = trafficPool.pop();
      if (!v || v.kind !== kind) {
        if (v) scene.remove(v.group);
        v = buildVehicle(kind, h);
      }
      const lane = LANES[Math.floor(hwHash(spawnSeq * 389) * 3) % 3];
      const ahead = far ? 190 + hwHash(spawnSeq * 271) * 130
                        : 65 + hwHash(spawnSeq * 271) * 190;
      v.lat = lane;
      v.z = absZ + ahead;
      v.speed = kind === "bus" ? 19 + hwHash(spawnSeq * 173) * 6
        : (kind === "car" ? 27 : 23) + hwHash(spawnSeq * 173) * 10;
      v.baseSpeed = v.speed;
      v.yieldLat = null;
      v.yieldT = 0;
      v.prevDz = 999;
      v.passed = false;
      v.wander = hwHash(spawnSeq * 101) * 6.28;
      scene.add(v.group);
      traffic.push(v);
      return v;
    };
    // --- Future EV cockpit (attached to camera; forward is -Z) --
    // Mockup H: minimalist white dash, yoke wheel, curved
    // holographic glass display (live speed, in-game charge bar —
    // visual only, nav mini-map). No brand logos, no ETA/device
    // claims: the charge readout is game fiction, labelled CHARGE.
    const cockpit = new THREE.Group();
    camera.add(cockpit);
    const dashWhite = mat(0xF4F7F9, 0.55, 0.08);
    const dashWhite2 = mat(0xE4ECF1, 0.6, 0.08);
    const trimDark = mat(0x232A32, 0.65, 0.2);
    const chrome = mat(0xC8D2DC, 0.22, 0.95);
    const cMesh = (geo, material, x, y, z, sx, sy, sz) => {
      const m = new THREE.Mesh(geo, material);
      m.position.set(x, y, z);
      m.scale.set(sx || 1, sy || 1, sz || 1);
      cockpit.add(m);
      return m;
    };
    // Phase 305: portrait cockpit, mockup H proportions.
    // Shaped white dash low in frame, slim holo band, visible
    // yoke, slim A-pillars — road + sky own the top ~75%.
    const dashBody = cMesh(GEO.box, dashWhite, 0, -0.47, -0.85, 0.78, 0.34, 0.34);
    dashBody.rotation.x = 0.06;
    const dashTop = cMesh(GEO.box, dashWhite2, 0, HW_COCKPIT.dashTopY, -0.88, 0.78, 0.035, 0.42);
    dashTop.rotation.x = 0.1;
    cMesh(GEO.box, cyanGlow, 0, -0.365, -0.695, 0.62, 0.008, 0.012);
    cMesh(GEO.box, dashWhite2, 0, -0.55, -0.7, 0.66, 0.03, 0.02);
    for (const side of [-1, 1]) {
      cMesh(GEO.box, trimDark, side * 0.24, -0.42, -0.69, 0.09, 0.028, 0.012);
      cMesh(GEO.box, chrome, side * 0.24, -0.405, -0.69, 0.09, 0.006, 0.012);
    }
    // Slim holographic band: live speed + charge + district/nav.
    const holoCanvas = document.createElement("canvas");
    holoCanvas.width = 640; holoCanvas.height = 128;
    const holoCtx = holoCanvas.getContext("2d");
    const holoTex = new THREE.CanvasTexture(holoCanvas);
    holoTex.encoding = THREE.sRGBEncoding;
    let holoKmh = -1, holoCharge = -1, holoDistrict = "";
    const drawHolo = (kmh, charge, district) => {
      const g2 = holoCtx;
      g2.clearRect(0, 0, 640, 128);
      g2.fillStyle = "rgba(6,32,48,.58)";
      g2.beginPath();
      if (g2.roundRect) g2.roundRect(3, 3, 634, 122, 20); else g2.rect(3, 3, 634, 122);
      g2.fill();
      g2.strokeStyle = "rgba(103,232,249,.9)"; g2.lineWidth = 2.5;
      g2.stroke();
      g2.textAlign = "left"; g2.textBaseline = "middle";
      g2.fillStyle = "#A5F3FC";
      g2.font = "600 72px sans-serif";
      g2.fillText(String(kmh).padStart(3, "0"), 26, 58);
      g2.font = "600 24px sans-serif";
      g2.fillStyle = "#67E8F9";
      g2.fillText("KM/H", 196, 72);
      g2.font = "600 17px sans-serif";
      g2.fillStyle = "#7DD3FC";
      g2.fillText("EV · AUTO DRIVE", 28, 108);
      g2.font = "600 18px sans-serif";
      g2.fillText("CHARGE " + Math.round(charge) + "%", 300, 34);
      g2.strokeStyle = "rgba(165,243,252,.85)"; g2.lineWidth = 2;
      g2.strokeRect(300, 52, 170, 20);
      g2.fillStyle = "#22D3EE";
      g2.fillRect(303, 55, 164 * Math.max(0, Math.min(1, charge / 100)), 14);
      g2.fillStyle = "#7DD3FC";
      g2.font = "600 17px sans-serif";
      g2.fillText(district, 300, 100);
      g2.strokeStyle = "#22D3EE"; g2.lineWidth = 6; g2.lineCap = "round";
      g2.beginPath(); g2.moveTo(566, 122);
      g2.bezierCurveTo(556, 84, 578, 52, 570, 16); g2.stroke();
      g2.fillStyle = "#F0FDFA";
      g2.beginPath();
      g2.moveTo(566, 86); g2.lineTo(553, 110); g2.lineTo(579, 110);
      g2.closePath(); g2.fill();
      holoTex.needsUpdate = true;
    };
    drawHolo(0, 87, "Solar Canopy City");
    const holoGeo = new THREE.PlaneGeometry(HW_COCKPIT.holoW, HW_COCKPIT.holoH, 24, 1);
    {
      const pos = holoGeo.attributes.position;
      for (let i = 0; i < pos.count; i++) {
        const x = pos.getX(i);
        pos.setZ(i, -0.05 * Math.pow(Math.abs(x) / (HW_COCKPIT.holoW / 2), 2));
      }
      holoGeo.computeVertexNormals();
    }
    const holoDisplay = new THREE.Mesh(holoGeo, new THREE.MeshBasicMaterial(
      { map: holoTex, transparent: true, side: THREE.DoubleSide, depthWrite: false }));
    holoDisplay.position.set(0, HW_COCKPIT.holoY, HW_COCKPIT.holoZ);
    holoDisplay.rotation.x = -0.06;
    cockpit.add(holoDisplay);
    // Yoke steering wheel, clearly in frame bottom-centre.
    const wheelTilt = new THREE.Group();
    wheelTilt.position.set(0, HW_COCKPIT.wheelY, HW_COCKPIT.wheelZ);
    wheelTilt.rotation.x = -0.28;
    wheelTilt.scale.set(0.58, 0.58, 0.58);
    cockpit.add(wheelTilt);
    const wheel = new THREE.Group();
    wheelTilt.add(wheel);
    const yokeRim = new THREE.Mesh(
      new THREE.TorusGeometry(0.205, 0.027, 12, 44, Math.PI * 1.62), dashWhite);
    yokeRim.rotation.z = Math.PI * 0.69;
    wheel.add(yokeRim);
    for (const side of [-1, 1]) {
      const grip = new THREE.Mesh(new THREE.CylinderGeometry(0.03, 0.034, 0.15, 12), trimDark);
      grip.position.set(side * 0.185, 0.115, 0);
      grip.rotation.z = side * -0.32;
      wheel.add(grip);
      const spoke = new THREE.Mesh(GEO.box, dashWhite2);
      spoke.scale.set(0.17, 0.05, 0.035);
      spoke.position.set(side * 0.115, -0.01, -0.008);
      spoke.rotation.z = side * 0.1;
      wheel.add(spoke);
      const btn = new THREE.Mesh(GEO.box, trimDark);
      btn.scale.set(0.055, 0.035, 0.02);
      btn.position.set(side * 0.145, 0.005, 0.02);
      wheel.add(btn);
    }
    const hubCap = new THREE.Mesh(new THREE.CylinderGeometry(0.075, 0.082, 0.055, 22), trimDark);
    hubCap.rotation.x = Math.PI / 2;
    wheel.add(hubCap);
    const hubGlow = new THREE.Mesh(new THREE.TorusGeometry(0.038, 0.006, 8, 26), cyanGlow);
    hubGlow.position.z = 0.03;
    wheel.add(hubGlow);
    const column = new THREE.Mesh(new THREE.CylinderGeometry(0.024, 0.03, 0.2, 10), dashWhite2);
    column.rotation.x = Math.PI / 2 - 0.28;
    column.position.set(0, -0.4, -0.72);
    cockpit.add(column);
    // Slim A-pillars + header framing the view (mockup H).
    for (const side of [-1, 1]) {
      const pillar = cMesh(GEO.box, dashWhite, side * 0.315, 0.02, -0.85, 0.045, 0.85, 0.06);
      pillar.rotation.z = side * -0.18;
      const door = cMesh(GEO.box, dashWhite2, side * 0.34, -0.52, -0.62, 0.07, 0.42, 0.5);
      door.rotation.y = side * 0.1;
      cMesh(GEO.box, cyanGlow, side * 0.325, -0.42, -0.62, 0.012, 0.016, 0.4);
    }
    cMesh(GEO.box, dashWhite, 0, 0.44, -0.85, 0.78, 0.13, 0.2);
    cMesh(GEO.box, cyanGlow, 0, 0.375, -0.8, 0.6, 0.008, 0.012);
    const mirrorTex = (() => {
      const c = document.createElement("canvas");
      c.width = 128; c.height = 48;
      const g2 = c.getContext("2d");
      const gr = g2.createLinearGradient(0, 0, 0, 48);
      gr.addColorStop(0, "#A8DFF2"); gr.addColorStop(0.55, "#E2F4FA");
      gr.addColorStop(0.56, "#5A6A74"); gr.addColorStop(1, "#38434C");
      g2.fillStyle = gr; g2.fillRect(0, 0, 128, 48);
      g2.fillStyle = "rgba(103,232,249,.9)";
      g2.fillRect(58, 30, 4, 14); g2.fillRect(68, 30, 4, 14);
      const tex = new THREE.CanvasTexture(c);
      tex.encoding = THREE.sRGBEncoding;
      return tex;
    })();
    const mirrorMat = new THREE.MeshBasicMaterial({ map: mirrorTex });
    cMesh(GEO.box, dashWhite2, 0, 0.345, -0.82, 0.025, 0.05, 0.025);
    cMesh(GEO.box, dashWhite, 0, 0.3, -0.81, 0.22, 0.07, 0.02);
    const rearMirror = new THREE.Mesh(new THREE.PlaneGeometry(0.2, 0.055), mirrorMat);
    rearMirror.position.set(0, 0.3, -0.798);
    cockpit.add(rearMirror);
    for (const side of [-1, 1]) {
      cMesh(GEO.box, dashWhite, side * 0.315, 0.14, -0.82, 0.055, 0.17, 0.1);
      const glass = new THREE.Mesh(new THREE.PlaneGeometry(0.045, 0.15), mirrorMat);
      glass.position.set(side * 0.315, 0.14, -0.768);
      cockpit.add(glass);
    }
    for (const side of [-1, 1]) {
      const wiper = cMesh(GEO.box, trimDark, side * 0.14, -0.265, -0.92, 0.26, 0.008, 0.014);
      wiper.rotation.z = side * 0.05;
    }
    cMesh(GEO.box, dashWhite2, 0.17, -0.62, -0.55, 0.2, 0.18, 0.34);
    const touchBtn = new THREE.Mesh(new THREE.CylinderGeometry(0.02, 0.02, 0.01, 18), cyanGlow);
    touchBtn.position.set(0.17, -0.52, -0.58);
    cockpit.add(touchBtn);
    const cabinLight = new THREE.PointLight(0xF2FBFF, 0.55, 3);
    cabinLight.position.set(0, 0.3, 0.1);
    cockpit.add(cabinLight);
    // --- Phase 305: player EV for chase camera + shop equip ---
    const hwPaintMat = new THREE.MeshStandardMaterial(
      { color: hwItem("colors", hwWallet.equip.colors).hex, roughness: 0.15, metalness: 0.72, envMapIntensity: 1.1 });
    const playerCar = new THREE.Group();
    // Phase 306: each EV model a distinct silhouette in chase view.
    function buildPlayerCar() {
      while (playerCar.children.length)
        playerCar.remove(playerCar.children[0]);
      const model = hwWallet.equip.models;
      const built = buildRealCar({ model, paint: hwPaintMat,
        glass: glassMat, chrome: hubMat, black: trimDark,
        tyre: tyreMat, light: headMat, accent: cyanGlow, detail: true });
      playerCar.add(built.group);
      const flame = new THREE.Mesh(new THREE.ConeGeometry(0.3, 1.8, 10),
        mat(0x38BDF8, 0.5));
      flame.rotation.x = -Math.PI / 2;
      flame.position.set(0, 0.5, -3.2);
      flame.visible = false;
      playerCar.add(flame);
      playerCar.userData = playerCar.userData || {};
      playerCar.userData.flame = flame;
      playerCar.userData.wheels = built.wheels;
      playerCar.userData.parts = built.parts;
    }
    buildPlayerCar();
    playerCar.visible = false;
    scene.add(playerCar);
    // --- Phase 306: roadside people on the pavements ---
    const people = [];
    for (let i = 0; i < 16; i++) {
      const p = makePerson((c) => mat(c, 0.9), hwHash(i * 733 + 11) + i / 16);
      p.z = 30 + i * 21;
      p.side = i % 2 ? 1 : -1;
      p.dir = hwHash(i * 419) < 0.5 ? 1 : -1;
      p.standing = hwHash(i * 521) > 0.62;
      scene.add(p.group);
      people.push(p);
    }
    let peopleSeq = 300;
    const PEOPLE_DENSITY = { solar: 0.9, green: 1, coastal: 0.65,
      desert: 0.18, neon: 1 };
    const respawnPerson = (p, absZ2) => {
      peopleSeq++;
      p.z = absZ2 + 110 + hwHash(peopleSeq * 613) * 170;
      p.side = hwHash(peopleSeq * 389) < 0.5 ? -1 : 1;
      p.dir = hwHash(peopleSeq * 419) < 0.5 ? 1 : -1;
      p.standing = hwHash(peopleSeq * 521) > 0.62;
    };
    function applyHwEquip() {
      if (hwPaintMat.color && hwPaintMat.color.setHex)
        hwPaintMat.color.setHex(hwItem("colors", hwWallet.equip.colors).hex);
      if (dashWhite.color && dashWhite.color.setHex)
        dashWhite.color.setHex(hwItem("dash", hwWallet.equip.dash).hex);
      const glowHex = hwItem("glow", hwWallet.equip.glow).hex;
      if (cyanGlow.emissive && cyanGlow.emissive.setHex)
        cyanGlow.emissive.setHex(glowHex);
      buildPlayerCar();
    }
    applyHwEquip();
    // Phase 304: EV hum + wind + music via shared drive audio.
    const thud = () => hwDriveAudio.event("thud");
    // --- drive state ---
    let best = +(nxGet("nx_highway_best") || 0);
    let bestDist = +(nxGet("nx_highway_bestdist") || 0);
    let distKm = 0, lastDistShown = -1, lastKmh = -1;
    let absZ = 0, lateral = 0, speed = 0, steerVis = 0, bump = 0, elapsed = 0;
    let lastMile = 0, curBiome = "solar", charge = 87;
    const HW_LABELS = { solar: "Solar Canopy City", green: "Green Towers",
      coastal: "Coastal Smart City", desert: "Desert Solar Farm",
      neon: "Night Neon District" };
    const hwBonusFor = (km) => km % 100 === 0 ? 2500
      : km % 50 === 0 ? 1000 : km % 25 === 0 ? 500 : 100;
    // Phase 307: horn — pod traffic gives side, people step back.
    let lastHonkMs = 0, honkCount = 0;
    const hwSmoke = makeTyreSmoke();
    scene.add(hwSmoke.points);
    let driftPts = 0, drifting = false, driftAngle = 0;
    function honk() {
      const now = Date.now();
      if (!hornReady(lastHonkMs, now)) return false;
      lastHonkMs = now;
      honkCount++;
      hwDriveAudio.event("horn");
      let yielded = 0;
      for (const v of traffic) {
        const dz = v.z - absZ;
        if (hornShouldYield(dz, v.lat - lateral)) {
          const yMax = v.kind === "bus" ? 4.1 : 5.3;
          v.yieldLat = hornYieldTarget(lateral, v.lat, -yMax, yMax);
          v.yieldT = 4.5;
          yielded++;
        }
      }
      for (const p of people) {
        const dz = p.z - absZ;
        if (dz > 0 && dz < 36) p.startle = 1.4;
      }
      if (yielded) showPopup("📯 Side please!");
      return true;
    }
    const scoreText = (kmh) => "⚡ " + kmh + " km/h · " + distKm.toFixed(1) +
      " km · Best " + Math.max(bestDist, distKm).toFixed(1) + " km";
    setScore(scoreText(0));
    distEl.textContent = "0.0 km · Solar Canopy City · Best " + bestDist.toFixed(1) + " km";
    refreshSegments(0);
    for (let i = 0; i < 6; i++) spawnTraffic(i * 38, false);
    const step = (dt) => {
      elapsed += dt;
      const onRoad = Math.abs(lateral) < ROAD_HALF;
      // Phase 306: per-model performance, top speed up to
      // 300 km/h (83.33 u/s) on the Hyper EV; nitro boosts.
      const carStats = hwItem("models", hwWallet.equip.models);
      const topU = carStats.topKmh / 3.6;
      const distBefore = distKm;
      const nStep = nitroStep(nitro, input.nitro && input.gas, dt, 0);
      nitro = nStep.level;
      const boosting = nStep.boosting;
      const maxF = onRoad ? Math.min(300 / 3.6, topU + (boosting ? 9 : 0)) : 20;
      if (input.gas)
        speed += (19 * carStats.accel *
          Math.max(0.14, 1 - speed / (topU * 1.16)) +
          (boosting ? 15 : 0)) * dt;
      else if (input.brake) speed -= (speed > 0.5 ? 30 : 6) * dt;
      else speed -= Math.sign(speed) * Math.min(Math.abs(speed), 2.6 * dt);
      if (speed > maxF) speed = Math.max(maxF, speed - 16 * dt);
      if (speed < -6) speed = -6;
      if (Math.abs(speed) < 0.04 && !input.gas && !input.brake) speed = 0;
      const steerIn = (input.right ? 1 : 0) - (input.left ? 1 : 0);
      steerVis += (steerIn - steerVis) * Math.min(1, dt * 7);
      // Phase 307 drift (owner reference: BMW drift video):
      // hold DRIFT while steering at speed — rear slides out,
      // tyre smoke, points bank into coins when it ends.
      const rate = driftRate(Math.abs(speed) * 3.6, Math.abs(steerIn),
        input.drift && onRoad);
      const wasDrifting = drifting;
      drifting = rate > 0 && speed > 15;
      if (drifting) {
        driftPts += rate * dt;
        driftAngle += (steerIn * 0.62 - driftAngle) * Math.min(1, dt * 5);
        lateral += steerIn * Math.abs(speed) * 0.16 * dt;
        speed = Math.max(15, speed - 3.6 * dt);
        const bx = roadX(absZ) + lateral;
        hwSmoke.puff(bx - 0.8, roadY(absZ) + 0.25, absZ - origin - 1.8, -1, -3);
        hwSmoke.puff(bx + 0.8, roadY(absZ) + 0.25, absZ - origin - 1.8, 1, -3);
      } else {
        driftAngle += (0 - driftAngle) * Math.min(1, dt * 6);
        if (wasDrifting && driftPts > 0) {
          const coins = driftCoinsFor(driftPts);
          if (coins > 0) {
            hwWallet.coins += coins;
            hwSaveWallet(); hwUpdateCoins();
            showPopup("🌀 Drift +" + coins + " 🪙");
            hwDriveAudio.event("milestone");
          }
          driftPts = 0;
        }
      }
      if (driftBtn.classList && driftBtn.classList.toggle)
        driftBtn.classList.toggle("on", drifting);
      // Curve push: the highway bends, the car wants to go straight.
      const curve = (roadX(absZ + 26) - 2 * roadX(absZ + 13) + roadX(absZ)) / 169;
      lateral += (steerVis * (2.6 + Math.abs(speed) * 0.20) *
                    (0.72 + carStats.handling * 0.45) -
                  curve * speed * Math.abs(speed) * 0.34) * dt;
      if (lateral > 7.6) lateral = 7.6;
      if (lateral < -7.6) lateral = -7.6;
      absZ += speed * dt;
      distKm += Math.abs(speed) * dt / 1000;
      if (!boosting)
        nitro = nitroStep(nitro, false, dt, distKm - distBefore).level;
      nitroFill.style.width = Math.round(nitro) + "%";
      if (nitroBtn.classList && nitroBtn.classList.toggle) nitroBtn.classList.toggle("on", boosting);
      if (playerCar.userData && playerCar.userData.flame) {
        playerCar.userData.flame.visible = boosting && camMode === "chase";
        if (boosting) playerCar.userData.flame.scale.set(1, 0.8 + Math.random() * 0.55, 1);
      }
      const missionReward = hwMission.add("dist", distKm - distBefore);
      if (missionReward) {
        hwWallet.coins += missionReward;
        hwSaveWallet(); hwUpdateCoins();
        showBanner("🎯 Daily mission done!", "+" + missionReward + " 🪙 bonus", true);
        hwDriveAudio.event("big");
      }
      updateMission();
      const mileIdx = Math.floor(distKm / 5);
      let mileFired = false;
      if (mileIdx > lastMile) {
        lastMile = mileIdx;
        const mileKm = mileIdx * 5;
        const bonus = hwBonusFor(mileKm);
        hwWallet.coins += bonus;
        hwSaveWallet();
        hwUpdateCoins();
        showBanner("🎉 " + mileKm + " km!",
          "+" + bonus + " 🪙 bonus — spend it in the Highway Shop",
          mileKm % 25 === 0);
        hwDriveAudio.event(mileKm % 25 === 0 ? "big" : "milestone");
        mileFired = true;
      }
      const nowBiome = hwBiomeAt(absZ / 1000).a.name;
      if (nowBiome !== curBiome) {
        curBiome = nowBiome;
        if (distKm > 0.05 && !mileFired)
          showBanner("Welcome to " + (HW_LABELS[nowBiome] || nowBiome) + "!", "", false);
      }
      // Traffic flow + collision (slow + bump, never crash-out).
      const cap = Math.min(TRAFFIC_MAX, hwTrafficCap(absZ / 1000));
      for (let i = traffic.length - 1; i >= 0; i--) {
        const v = traffic[i];
        // Phase 307: honked traffic moves aside, indicator on.
        if (v.yieldT > 0) {
          v.yieldT -= dt;
          v.lat += (v.yieldLat - v.lat) * Math.min(1, dt * 1.8);
          v.speed += (v.baseSpeed * 0.8 - v.speed) * Math.min(1, dt * 2);
          if (v.indMat && v.indMat.emissiveIntensity !== undefined)
            v.indMat.emissiveIntensity =
              Math.sin(performance.now() * 0.012) > 0 ? 2.8 : 0.25;
          if (v.yieldT <= 0 && v.indMat)
            v.indMat.emissiveIntensity = 0.25;
        } else {
          v.speed += (v.baseSpeed - v.speed) * Math.min(1, dt * 0.8);
        }
        v.z += v.speed * dt;
        v.wander += dt * 0.7;
        const vLat = v.lat + (v.yieldT > 0 ? 0 : Math.sin(v.wander) * 0.14);
        if (hwCollide(lateral, absZ, vLat, v.z, v.len)) {
          if (speed > v.speed * 0.92) {
            speed = v.speed * 0.92;
            bump = 1;
            thud();
          }
          lateral += (lateral < vLat ? -1 : 1) * dt * 2.4;
        }
        const dz = v.z - absZ;
        // Phase 306 near miss: close overtake at speed pays coins.
        if (!v.passed && v.prevDz > 0 && dz <= 0) {
          v.passed = true;
          if (driveNearMiss(Math.abs(lateral - vLat), (speed - v.speed) * 3.6)) {
            hwWallet.coins += 10;
            hwSaveWallet(); hwUpdateCoins();
            nitro = Math.min(100, nitro + 18);
            showPopup("💨 Near miss +10 🪙");
            hwDriveAudio.event("milestone");
            const mr = hwMission.add("near", 1);
            if (mr) {
              hwWallet.coins += mr;
              hwSaveWallet(); hwUpdateCoins();
              showBanner("🎯 Daily mission done!", "+" + mr + " 🪙 bonus", true);
              hwDriveAudio.event("big");
            }
            updateMission();
          }
        }
        v.prevDz = dz;
        const braking = dz > 0 && dz < 30 && Math.abs(lateral - vLat) < 2.2 && speed > v.speed;
        if (v.tailMat && v.tailMat.emissiveIntensity !== undefined)
          v.tailMat.emissiveIntensity = braking ? 2.4 : 0.5;
        if (dz < -45 || dz > 390) {
          scene.remove(v.group);
          traffic.splice(i, 1);
          trafficPool.push(v);
        } else {
          v.group.position.set(roadX(v.z) + vLat, roadY(v.z), v.z - origin);
          v.group.rotation.y = Math.atan2(roadX(v.z + 8) - roadX(v.z - 8), 16);
          const spin = v.speed * dt / 0.42;
          for (const w of v.wheels) w.rotation.x += spin;
        }
      }
      while (traffic.length < cap) spawnTraffic(absZ, true);
      // Phase 306 people: pavements only (lat 7.8, clear of the
      // rail at 6.45 and the driving line), density by district.
      const pDensity = PEOPLE_DENSITY[hwBiomeAt(absZ / 1000).a.name] || 0.6;
      people.forEach((p, pi) => {
        const active = pi / people.length < pDensity;
        p.group.visible = active;
        if (!active) return;
        if (!p.standing) p.z += p.dir * p.speed * dt;
        const pdz = p.z - absZ;
        if (pdz < -40 || pdz > 340) respawnPerson(p, absZ);
        animatePerson(p, dt, !p.standing);
        if (p.startle > 0) p.startle -= dt;
        p.group.position.set(roadX(p.z) +
          p.side * (ROAD_HALF + 2.2 + (p.startle > 0 ? 0.85 : 0)),
          roadY(p.z) + (p.bob || 0), p.z - origin);
        p.group.rotation.y = p.standing
          ? (p.side < 0 ? Math.PI / 2 : -Math.PI / 2)
          : Math.atan2(roadX(p.z + 8) - roadX(p.z - 8), 16) +
            (p.dir < 0 ? Math.PI : 0);
      });
      // Floating origin: render coords stay small for thousands of km.
      if (absZ - origin > 2400 || absZ - origin < -2400) {
        origin += absZ - origin > 0 ? 2400 : -2400;
        for (const seg of segments.values()) seg.group.position.z = -origin;
      }
      refreshSegments(absZ);
      // Camera: cockpit driver eye or premium chase view.
      const px = roadX(absZ) + lateral, py = roadY(absZ) + 2.55, pz = absZ - origin;
      const speedRatio = Math.min(1, Math.abs(speed) / (300 / 3.6));
      bump = Math.max(0, bump - dt * 2.6);
      const vib = Math.sin(elapsed * 43) * 0.006 * speedRatio +
                  Math.sin(elapsed * 91) * 0.02 * bump +
                  (!onRoad && Math.abs(speed) > 2 ? Math.sin(elapsed * 67) * 0.012 : 0);
      const heading = Math.atan2(roadX(absZ + 10) - roadX(absZ - 10), 20);
      if (camMode === "chase") {
        cockpit.visible = false;
        playerCar.visible = true;
        playerCar.position.set(px, roadY(absZ), pz);
        playerCar.rotation.y = heading + steerVis * 0.16 + driftAngle;
        playerCar.rotation.z = -steerVis * 0.045;
        for (const w of (playerCar.userData && playerCar.userData.wheels) || []) w.rotation.x += speed * dt / 0.37;
        const back = 8.6 + speedRatio * 1.6;
        camera.position.set(px - Math.sin(heading) * back - steerVis * 0.7,
                            roadY(absZ) + 3.4 + vib, pz - Math.cos(heading) * back);
        camera.lookAt(roadX(absZ + 26) + lateral * 0.8,
                      roadY(absZ + 26) + 1.7, pz + 26);
        camera.rotateZ(-steerVis * 0.018);
      } else {
        cockpit.visible = true;
        playerCar.visible = false;
        camera.position.set(px, py + vib, pz);
        const lookX = roadX(absZ + 34) + lateral * 0.72;
        camera.lookAt(lookX, roadY(absZ + 34) + 2.3, pz + 34);
        camera.rotateZ(-steerVis * 0.022 - driftAngle * 0.05 +
          Math.sin(elapsed * 1.7) * 0.0022 * speedRatio);
      }
      const targetFov = HW_COCKPIT.fov + speedRatio * 9 + (boosting ? 5 : 0);
      if (Math.abs(camera.fov - targetFov) > 0.08) {
        camera.fov += (targetFov - camera.fov) * Math.min(1, dt * 3);
        camera.updateProjectionMatrix();
      }
      skyDome.position.set(px, 0, pz);
      sun.position.set(px + 55, py + 85, pz + 35);
      sun.target.position.set(px, py, pz + 30);
      for (const cl of clouds) {
        cl.position.x += dt * 1.1;
        if (cl.position.z < pz - 90) cl.position.z += 560;
        if (cl.position.z > pz + 480) cl.position.z -= 560;
        if (cl.position.x > px + 190) cl.position.x -= 380;
      }
      // Biome sky/fog blend.
      const km = absZ / 1000;
      const skyHex = hwBiomeCol(km, "sky"), fogHex = hwBiomeCol(km, "fog");
      if (scene.background && scene.background.setHex) scene.background.setHex(skyHex);
      if (scene.fog && scene.fog.color && scene.fog.color.setHex) scene.fog.color.setHex(fogHex);
      const lum = ((skyHex >> 16) & 255) * 0.4 + ((skyHex >> 8) & 255) * 0.45 +
                  (skyHex & 255) * 0.15;
      if (skyDome.material.color && skyDome.material.color.setHex)
        skyDome.material.color.setHex(hwLerpCol(0xFFFFFF, 0x35486E,
          Math.max(0, Math.min(1, 1 - lum / 165))));
      sun.intensity = 0.4 + (lum / 255) * 1.05;
      hemi.intensity = 0.42 + (lum / 255) * 0.62;
      // Yoke + holographic dash follow the drive. Charge is a
      // visual-only in-game readout: drains under power, regens
      // on brake/coast, clamped so it never stops the car.
      wheel.rotation.z = -steerVis * 2.35;
      const kmh = Math.round(Math.abs(speed) * 3.6);
      const speedReward = hwMission.add("speed", kmh);
      if (speedReward) {
        hwWallet.coins += speedReward;
        hwSaveWallet(); hwUpdateCoins(); updateMission();
        showBanner("🎯 Daily mission done!", "+" + speedReward + " 🪙 bonus", true);
        hwDriveAudio.event("big");
      }
      if (input.brake && speed > 0.5) charge += 2.2 * dt;
      else if (input.gas) charge -= (0.35 + speedRatio * 0.75) * dt;
      else charge += 0.3 * dt;
      charge = Math.max(12, Math.min(98, charge));
      const district = HW_LABELS[hwBiomeAt(km).a.name] || hwBiomeAt(km).a.name;
      if (kmh !== holoKmh || Math.round(charge) !== holoCharge ||
          district !== holoDistrict) {
        holoKmh = kmh;
        holoCharge = Math.round(charge);
        holoDistrict = district;
        drawHolo(kmh, charge, district);
      }
      // Kawasaki inline-4 follows speed (Phase 306 shared audio).
      hwDriveAudio.setSpeed(speedRatio, input.gas);
      { const hs = hwFx.state();
        hwDriveAudio.setScene && hwDriveAudio.setScene({ drift: drifting, rain: hs.rain,
          night: hs.night, fps: hs.fps,
          steer: (input.right ? 1 : 0) - (input.left ? 1 : 0) }); }
      const distShown = Math.round(distKm * 10);
      if (kmh !== lastKmh || distShown !== lastDistShown) {
        lastKmh = kmh;
        lastDistShown = distShown;
        speedNum.textContent = String(kmh);
        if (kmh > best) { best = kmh; nxSet("nx_highway_best", best); }
        if (distKm > bestDist) {
          bestDist = Math.round(distKm * 10) / 10;
          nxSet("nx_highway_bestdist", bestDist);
        }
        setScore(scoreText(kmh));
        distEl.textContent = distKm.toFixed(1) + " km · " +
          district + " · Best " + bestDist.toFixed(1) + " km";
      }
      hwSmoke.update(dt);
      // Phase 363 FX: neon-night factor drives stars/moon,
      // string lights, emissive windows/signs, glow sprites,
      // headlight cones, wet streaks, rain and blur; the FPS
      // governor auto-offs beams/wet/blur (items 7/8/10).
      {
        const mix363 = hwBiomeAt(km);
        const night363 = gfx363Neon(mix363.a.name, mix363.b.name,
                                    mix363.t);
        for (const bm of buildingMats)
          bm.emissiveIntensity = night363 * 1.55;
        cyanGlow.emissiveIntensity = 1.15 + night363 * 1.7;
        neonPink.emissiveIntensity = 0.7 + night363 * 2.4;
        neonAmber.emissiveIntensity = 0.7 + night363 * 2.0;
        const glows363 = [], wet363 = [];
        for (const v of traffic) {
          const dz = v.z - absZ;
          if (dz < -16 || dz > 150) continue;
          const vx = roadX(v.z) +
            (v.lat + (v.yieldT > 0 ? 0 : Math.sin(v.wander) * 0.14));
          const vz = v.z - origin, vy = roadY(v.z);
          const tailZ = vz - v.len / 2, headZ = vz + v.len / 2;
          glows363.push({ x: vx, y: vy + 0.95, z: tailZ,
            c: 0xFF3B30, s: 2.6, o: 0.16 + night363 * 0.62 });
          glows363.push({ x: vx, y: vy + 0.85, z: headZ,
            c: 0xFFE9B8, s: 2.3, o: 0.1 + night363 * 0.55 });
          wet363.push({ x: vx, y: vy + 0.05, z: tailZ - 2.6,
            c: 0xFF5040, s: 1.05 });
          wet363.push({ x: vx, y: vy + 0.05, z: headZ + 2.2,
            c: 0xFFD98A, s: 0.9 });
        }
        for (let i = 1; i <= 9; i++) {
          const lz = absZ + i * 15;
          wet363.push({ x: roadX(lz) - (ROAD_HALF - 0.4),
            y: roadY(lz) + 0.05, z: lz - origin, c: 0x22D3EE, s: 0.8 });
          wet363.push({ x: roadX(lz) + (ROAD_HALF - 0.4),
            y: roadY(lz) + 0.05, z: lz - origin, c: 0xEC4899, s: 0.8 });
        }
        if (camMode === "chase")
          glows363.push({ x: px, y: roadY(absZ) + 0.85, z: pz - 2.3,
            c: 0xFF3B30, s: 2.6, o: 0.16 + night363 * 0.62 });
        hwFx.update(dt, { px, py: roadY(absZ), pz, absZ, origin,
          heading, kmh, night: night363, rain: night363 * 0.75,
          lights: night363, beamAmt: 0.14 + night363 * 0.86,
          glows: glows363, wet: wet363 });
      }
      renderer.render(scene, camera);
      hwFrames++;
      if (veilAction(hwFrames, 0) === "lift" && loadEl.parentNode) {
        clearTimeout(veilWatch);
        loadEl.remove();
      }
    };
    const KEYS = { KeyW: "gas", ArrowUp: "gas", KeyS: "brake", ArrowDown: "brake",
                   KeyA: "left", ArrowLeft: "left", KeyD: "right", ArrowRight: "right",
                   ShiftLeft: "nitro", ShiftRight: "nitro", KeyN: "nitro",
                   Space: "drift", KeyB: "drift" };
    const onKeyDown = (e) => {
      if (e.code === "KeyH") {
        e.preventDefault();
        if (!e.repeat) { hwDriveAudio.ensure(); honk(); }
        return;
      }
      const k = KEYS[e.code];
      if (!k) return;
      e.preventDefault();
      input[k] = true;
      hwDriveAudio.ensure();
    };
    const onKeyUp = (e) => {
      const k = KEYS[e.code];
      if (k) input[k] = false;
    };
    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("keyup", onKeyUp);
    const sizeRenderer = () => {
      const w = wrap.clientWidth || 360;
      const _vg = (typeof document !== "undefined" && document.getElementById)
        ? document.getElementById("view-game") : null;
      const _imm = !!(_vg && _vg.classList && _vg.classList.contains("immersive"));
      const h = (_imm && wrap.clientHeight > 0)
        ? wrap.clientHeight : Math.round(w * 2 / 3);
      renderer.setSize(w, h, false);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
    };
    sizeRenderer();
    const onResize = () => sizeRenderer();
    window.addEventListener("resize", onResize);
    let raf = 0, dead = false, paused = false, last = 0;
    const loop = (t) => {
      if (dead || paused) return;
      const rawMs = last ? t - last : 16.7;
      const dt = Math.min(0.05, Math.max(0, last ? (t - last) / 1000 : 0.016));
      last = t;
      hwFx.frame(rawMs);
      try {
        if (!shopOpen) step(dt);
      } catch (e) {
        // Never hang behind the loading veil (Phase 307).
        loadEl.textContent = "⚠️ Something went wrong. Tap to retry.";
        if (!loadEl.parentNode) wrap.appendChild(loadEl);
        loadEl.onclick = () => { stopGame(); openGame("highway-drive"); };
        return;
      }
      raf = requestAnimationFrame(loop);
    };
    const onVis = () => {
      if (document.hidden) { paused = true; cancelAnimationFrame(raf); hwDriveAudio.suspend(); }
      else if (!dead) { paused = false; last = 0; hwDriveAudio.resume(); raf = requestAnimationFrame(loop); }
    };
    document.addEventListener("visibilitychange", onVis);
    raf = requestAnimationFrame(loop);
    const cleanup = () => {
      dead = true;
      clearTimeout(veilWatch);
      hwFx.dispose();
      if (hwEnvTex && hwEnvTex.dispose) hwEnvTex.dispose();
      hwDriveAudio.stop();
      clearTimeout(popupTimer);
      clearTimeout(bannerTimer);
      cancelAnimationFrame(raf);
      document.removeEventListener("visibilitychange", onVis);
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("keyup", onKeyUp);
      window.removeEventListener("resize", onResize);
      renderer.dispose();
      scene.traverse((o) => {
        if (o.geometry && o.geometry.dispose) o.geometry.dispose();
        if (o.material) {
          const ms = Array.isArray(o.material) ? o.material : [o.material];
          ms.forEach((m) => { if (m.map && m.map.dispose) m.map.dispose(); if (m.dispose) m.dispose(); });
        }
      });
    };
    // Test hook (handy while tuning too): read-only state + teleport.
    cleanup._hw = {
      state: () => ({ z: absZ, lateral, speed, steerVis, best, distKm, bestDist,
                      biome: hwBiomeAt(absZ / 1000).a.name,
                      traffic: traffic.length, wheel: wheel.rotation.z,
                      charge, district: HW_LABELS[hwBiomeAt(absZ / 1000).a.name] }),
      teleport: (z, lat) => {
        absZ = z;
        if (typeof lat === "number") lateral = lat;
        speed = 0;
        refreshSegments(z);
      },
      setInput: (k, v) => { input[k] = v; },
      hwBiomeAt, hwTrafficCap, hwCollide,
      segments: () => segments.size,
      trafficCap: () => Math.min(TRAFFIC_MAX, hwTrafficCap(absZ / 1000)),
      camMode: () => camMode,
      wallet: () => JSON.parse(JSON.stringify(hwWallet)),
      frame: () => hwFrame(),
      muted: () => hwDriveAudio.pref().mode === "off",
      audioPref: () => hwDriveAudio.pref(),
      people: () => people.filter((p) => p.group.visible).length,
      peoplePool: () => people.length,
      nitro: () => nitro,
      mission: () => ({ def: hwMission.def, st: { ...hwMission.st } }),
      carStats: () => hwItem("models", hwWallet.equip.models),
      coins: () => hwWallet.coins,
      honk, honks: () => honkCount,
      trafficState: () => traffic.map((v) => ({ lat: v.lat, z: v.z,
        yieldT: v.yieldT, yieldLat: v.yieldLat })),
      drift: () => ({ drifting, points: driftPts, angle: driftAngle }),
      carParts: () => playerCar.userData.parts || 0,
      frames: () => hwFrames,
      gfx: () => hwFx.state(),
      veil: () => !!loadEl.parentNode,
    };
    return cleanup;
  }
});

// Built last: every game above must be registered first.
// Phase 283: Games Quest Path — scenes are tiny inline SVG
// (no raster art), reusing each game's own palette from its 64px
// icon: archery range + target, forest road + red jeep, lagoon
// track + bicycle, island runway + teal jet + five golden rings.
const GQP_SCENES = {
  archery: '<svg viewBox="0 0 120 64"><rect x="2" y="2" width="116" height="60" rx="12" fill="#FDE8E8"/><circle cx="100" cy="14" r="6" fill="#FFD93D"/><path d="M4 56 Q40 48 116 56 L116 62 L4 62 Z" fill="#8FAE6B"/><circle cx="42" cy="32" r="17" fill="#fff" stroke="#E5E7EB" stroke-width="2"/><circle cx="42" cy="32" r="12" fill="#E5484D"/><circle cx="42" cy="32" r="8" fill="#fff"/><circle cx="42" cy="32" r="4" fill="#E5484D"/><line x1="42" y1="32" x2="96" y2="10" stroke="#8B5E34" stroke-width="3" stroke-linecap="round"/><path d="M96 10 l-8 1 M96 10 l-1 8" stroke="#8B5E34" stroke-width="2.5" fill="none" stroke-linecap="round"/></svg>',
  "forest-drive": '<svg viewBox="0 0 120 64"><rect x="2" y="2" width="116" height="60" rx="12" fill="#BFE3F2"/><circle cx="104" cy="12" r="6" fill="#FFD93D"/><path d="M14 26 l5-10 h4 l5 10z" fill="#2FA84F"/><rect x="18" y="26" width="2" height="6" fill="#8B5E34"/><path d="M96 24 l5-8 h4 l5 8z" fill="#2FA84F"/><rect x="100" y="24" width="2" height="8" fill="#8B5E34"/><rect x="4" y="40" width="112" height="14" rx="7" fill="#6B7280"/><line x1="8" y1="47" x2="112" y2="47" stroke="#F9FAFB" stroke-width="2" stroke-dasharray="6 6"/><path d="M38 40 v-6 h12 l4-6 h10 l4 6 h8 v6z" fill="#E5484D"/><circle cx="46" cy="41" r="4" fill="#1F2937"/><circle cx="46" cy="41" r="1.6" fill="#D1D5DB"/><circle cx="66" cy="41" r="4" fill="#1F2937"/><circle cx="66" cy="41" r="1.6" fill="#D1D5DB"/></svg>',
  "runner-rush": '<svg viewBox="0 0 120 64"><rect x="2" y="2" width="116" height="60" rx="12" fill="#D9F2EC"/><path d="M2 46 Q30 40 60 46 T118 46 L118 62 L2 62 Z" fill="#7CB8E8"/><circle cx="34" cy="38" r="8" fill="none" stroke="#1F2937" stroke-width="2.5"/><circle cx="62" cy="38" r="8" fill="none" stroke="#1F2937" stroke-width="2.5"/><path d="M34 38 L44 24 L62 38 M44 24 L54 24 M54 24 L58 17 M44 24 L40 17" stroke="#1F2937" stroke-width="2.5" fill="none" stroke-linecap="round" stroke-linejoin="round"/><path d="M92 10 h12 l-3 16 -3 6 -3-6 -3-16z" fill="#F97316"/><path d="M98 10 q-4-6 -8-6 M98 10 q0-7 2-8 M98 10 q4-6 8-5" stroke="#2FA84F" stroke-width="2.5" fill="none" stroke-linecap="round"/></svg>',
  "plane-landing": '<svg viewBox="0 0 120 64"><rect x="2" y="2" width="116" height="60" rx="12" fill="#BFE3F2"/><circle cx="104" cy="12" r="6" fill="#FFD93D"/><path d="M2 44 Q30 38 60 44 T118 44 L118 62 L2 62 Z" fill="#1E7A46"/><rect x="52" y="40" width="16" height="22" fill="#0C2115"/><line x1="60" y1="44" x2="60" y2="60" stroke="#F9FAFB" stroke-width="1.6" stroke-dasharray="3 3"/><g fill="none" stroke="#F5B942" stroke-width="2"><circle cx="14" cy="18" r="4"/><circle cx="30" cy="12" r="4"/><circle cx="46" cy="16" r="4"/><circle cx="78" cy="14" r="4"/><circle cx="92" cy="20" r="4"/></g><path d="M60 8 l3 6 -3 22 -3-22z" fill="#0D9488"/><path d="M57 20 h6 l1 4 h-8z" fill="#F59E0B"/><path d="M48 26 l12-4 12 4 -12 3z" fill="#0D9488"/><circle cx="60" cy="14" r="2.4" fill="#F8FAFC"/></svg>',
  "highway-drive": '<svg viewBox="0 0 120 64"><rect x="2" y="2" width="116" height="60" rx="12" fill="#DFF4FC"/><path d="M14 20 Q60 4 106 20" fill="none" stroke="#0E7490" stroke-width="3.4"/><path d="M22 25 Q60 12 98 25" fill="none" stroke="#22D3EE" stroke-width="2.6"/><path d="M2 62 L44 32 h32 L118 62z" fill="#334155"/><line x1="60" y1="38" x2="60" y2="44" stroke="#22D3EE" stroke-width="2.6"/><line x1="60" y1="50" x2="60" y2="60" stroke="#22D3EE" stroke-width="3.2"/><ellipse cx="60" cy="27" rx="9" ry="6" fill="#F8FAFC"/><ellipse cx="60" cy="25" rx="6" ry="3.6" fill="#164E63"/><path d="M44 54 a16 16 0 1 0 32 0" fill="none" stroke="#F8FAFC" stroke-width="4.4" stroke-linecap="round"/><path d="M46 56 h28" stroke="#F8FAFC" stroke-width="3.4" stroke-linecap="round"/><circle cx="60" cy="56" r="3" fill="#0E7490"/></svg>',
  "nexora-hole": '<svg viewBox="0 0 120 64"><rect x="2" y="2" width="116" height="60" rx="12" fill="#DFF4FC"/><rect x="2" y="40" width="116" height="22" fill="#94A3B8"/><line x1="4" y1="51" x2="116" y2="51" stroke="#F8FAFC" stroke-width="2" stroke-dasharray="7 6"/><rect x="10" y="14" width="14" height="28" fill="#F59E0B"/><rect x="96" y="8" width="14" height="34" fill="#38BDF8"/><ellipse cx="60" cy="46" rx="20" ry="10" fill="#1E1B4B"/><ellipse cx="60" cy="44" rx="20" ry="10" fill="none" stroke="#A855F7" stroke-width="3.4"/><path d="M40 30 l4-9 4 9z" fill="#F97316"/><circle cx="82" cy="32" r="5" fill="#22C55E"/></svg>',
  botixa: '<svg viewBox="0 0 120 64"><rect x="2" y="2" width="116" height="60" rx="12" fill="#FFF6E9"/><circle cx="60" cy="34" r="24" fill="none" stroke="#7FC8F8" stroke-width="4" stroke-dasharray="9 6"/><rect x="46" y="22" width="28" height="24" rx="8" fill="#0B3C8C"/><path d="M53 28 l14 12 M67 28 l-14 12" stroke="#7FC8F8" stroke-width="4" stroke-linecap="round"/><rect x="10" y="40" width="14" height="14" fill="#0B3C8C"/><rect x="96" y="38" width="14" height="16" fill="#F59E0B"/></svg>',
};
// --------------------------------------------------- Phase 337: Nexora Hole --
// Owner picked HOLE from the future-games mockup (Dec 19): a
// hungry hole in a pastel city. Drag it, swallow everything
// smaller than you (cones, benches, trees, cars, then whole
// buildings), grow, beat the rival holes in 90 seconds.
// Original name/art, no borrowed branding. Own coin wallet
// (nx_hole_wallet), separate from every other game.
const HOLE_TIME = 90;
function holeCanSwallow(holeR, objR) { return objR < holeR; }
function holeGrow(r, objR) {
  return Math.sqrt(r * r + objR * objR * 0.16);
}
function holeComboTier(chain) {
  return chain >= 8 ? 4 : chain >= 5 ? 3 : chain >= 3 ? 2 : 1;
}
function holeCoinsFor(score) {
  return Math.floor(Math.max(0, Number(score) || 0) / 50);
}
registerGame({
  id: "nexora-hole", icon: '<svg viewBox="0 0 64 64"><rect x="2" y="2" width="60" height="60" rx="14" fill="#DFF4FC"/><rect x="2" y="42" width="60" height="20" fill="#94A3B8"/><line x1="4" y1="52" x2="60" y2="52" stroke="#F8FAFC" stroke-width="2" stroke-dasharray="6 5"/><rect x="6" y="18" width="10" height="24" fill="#F59E0B"/><rect x="48" y="12" width="10" height="30" fill="#38BDF8"/><ellipse cx="32" cy="46" rx="15" ry="8" fill="#1E1B4B"/><ellipse cx="32" cy="44" rx="15" ry="8" fill="none" stroke="#A855F7" stroke-width="3"/><path d="M24 30 l3-7 3 7z" fill="#F97316"/><circle cx="44" cy="34" r="4" fill="#22C55E"/></svg>', name: "Nexora Hole",
  title: "Nexora Hole",
  desc: "Drag the hungry hole, swallow the city, grow biggest in 90 seconds.",
  help: "Drag to move the hole. Swallow anything smaller than you — cones and benches first, then trees, cars and buildings as you grow. Chain quick swallows for combo points. Beat the rival holes before the 90 seconds run out!",
  start(stage, setScore) {
    const WORLD = 1800;
    const TYPES = [
      { k: "cone", r: 7, s: 5, w: 26 }, { k: "hydrant", r: 8, s: 8, w: 12 },
      { k: "bench", r: 11, s: 12, w: 16 }, { k: "tree", r: 13, s: 16, w: 18 },
      { k: "bike", r: 15, s: 22, w: 10 }, { k: "car", r: 24, s: 45, w: 14 },
      { k: "van", r: 30, s: 70, w: 8 }, { k: "bus", r: 38, s: 110, w: 5 },
      { k: "shop", r: 52, s: 180, w: 6 }, { k: "tower", r: 72, s: 320, w: 3 },
    ];
    const CAR_COLS = ["#E5484D", "#F59E0B", "#38BDF8", "#22C55E",
                      "#A855F7", "#F8FAFC", "#FB7185"];
    let seed = 337337;
    const rng = () => {
      seed |= 0; seed = seed + 0x6D2B79F5 | 0;
      let t = Math.imul(seed ^ seed >>> 15, 1 | seed);
      t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
      return ((t ^ t >>> 14) >>> 0) / 4294967296;
    };
    // --- DOM ---
    const wrap = document.createElement("div");
    wrap.className = "hole-wrap";
    stage.appendChild(wrap);
    const cv = document.createElement("canvas");
    cv.className = "hole-canvas";
    wrap.appendChild(cv);
    const ctx = cv.getContext("2d");
    const hud = document.createElement("div");
    hud.className = "hole-hud";
    const hudTime = document.createElement("span");
    hudTime.className = "hole-chip hole-time";
    const hudScore = document.createElement("span");
    hudScore.className = "hole-chip";
    const hudCoins = document.createElement("span");
    hudCoins.className = "hole-chip";
    const pauseBtn = document.createElement("button");
    pauseBtn.className = "hole-btn hole-pause";
    pauseBtn.textContent = "⏸";
    pauseBtn.setAttribute("aria-label", "Pause");
    const soundBtn = document.createElement("button");
    soundBtn.className = "hole-btn hole-sound";
    soundBtn.setAttribute("aria-label", "Sound on or off");
    hud.append(hudTime, hudScore, hudCoins, pauseBtn, soundBtn);
    wrap.appendChild(hud);
    const rank = document.createElement("div");
    rank.className = "hole-rank";
    wrap.appendChild(rank);
    const toast = document.createElement("div");
    toast.className = "hole-toast";
    toast.hidden = true;
    wrap.appendChild(toast);
    const overlay = document.createElement("div");
    overlay.className = "hole-overlay";
    const ovTitle = document.createElement("div");
    ovTitle.className = "hole-ov-title";
    const ovBody = document.createElement("div");
    ovBody.className = "hole-ov-body";
    const playBtn = document.createElement("button");
    playBtn.className = "hole-btn hole-play";
    overlay.append(ovTitle, ovBody, playBtn);
    wrap.appendChild(overlay);
    // --- state ---
    let wallet = +(nxGet("nx_hole_wallet") || 0);
    let best = +(nxGet("nx_hole_best") || 0);
    let muted = nxGet("nx_hole_muted") === "1";
    let objs = [], bots = [], falls = [], parts = [];
    let hole = null, score = 0, eaten = 0, chain = 0, chainT = 0;
    let timeLeft = HOLE_TIME, status = "intro"; // intro|run|pause|over
    let banked = false, raf = 0, lastTs = 0, dead = false;
    let drag = null, keys = {}, toastT = 0, bumpT = 0, actx = null;
    function pickType() {
      let tot = 0; TYPES.forEach(t => { tot += t.w; });
      let x = rng() * tot;
      for (const t of TYPES) { x -= t.w; if (x <= 0) return t; }
      return TYPES[0];
    }
    function buildWorld() {
      seed = 337337; objs = [];
      for (let i = 0; i < 460; i++) {
        const t = pickType();
        objs.push({ k: t.k, r: t.r, s: t.s, gone: false,
          x: 60 + rng() * (WORLD - 120), y: 60 + rng() * (WORLD - 120),
          a: rng() * Math.PI * 2,
          c: CAR_COLS[Math.floor(rng() * CAR_COLS.length)] });
      }
    }
    function reset() {
      buildWorld(); falls = []; parts = [];
      hole = { x: WORLD / 2, y: WORLD / 2, r: 18 };
      const cols = ["#F97316", "#22C55E", "#38BDF8", "#FB7185"];
      bots = cols.map((c, i) => ({
        x: 300 + (i % 2) * 1200, y: 300 + Math.floor(i / 2) * 1200,
        r: 16 + i * 2, score: 0, c, tx: 0, ty: 0, retarget: 0 }));
      score = 0; eaten = 0; chain = 0; chainT = 0;
      timeLeft = HOLE_TIME; banked = false; drag = null;
    }
    function blip(combo) {
      if (muted) return;
      try {
        if (!actx) actx = new (window.AudioContext ||
          window.webkitAudioContext)();
        const o = actx.createOscillator(), g = actx.createGain();
        o.type = "sine";
        o.frequency.value = 320 + Math.min(combo, 12) * 45;
        g.gain.setValueAtTime(0.12, actx.currentTime);
        g.gain.exponentialRampToValueAtTime(0.001,
          actx.currentTime + 0.16);
        o.connect(g); g.connect(actx.destination);
        o.start(); o.stop(actx.currentTime + 0.17);
      } catch (e) { /* no audio */ }
    }
    function showToast(msg) {
      toast.textContent = msg; toast.hidden = false; toastT = 1.6;
    }
    function hudSync() {
      hudTime.textContent = "⏱ " + Math.ceil(Math.max(0, timeLeft));
      hudScore.textContent = "Score " + score +
        (holeComboTier(chain) > 1 ? " ×" + holeComboTier(chain) : "");
      hudCoins.textContent = "🪙 " + wallet;
      soundBtn.textContent = muted ? "🔇" : "🔊";
      pauseBtn.textContent = status === "pause" ? "▶" : "⏸";
      const rows = [{ n: "You", s: score, c: "#A855F7" }]
        .concat(bots.map((b, i) => ({ n: "Rival " + (i + 1),
          s: b.score, c: b.c })))
        .sort((a, b) => b.s - a.s);
      rank.innerHTML = rows.map((r, i) =>
        '<span class="hole-rank-row' + (r.n === "You" ? " me" : "") +
        '"><i style="background:' + r.c + '"></i>' + (i + 1) +
        ". " + r.n + " " + r.s + "</span>").join("");
      setScore("Score " + score + " · ⏱ " +
        Math.ceil(Math.max(0, timeLeft)));
    }
    function intro() {
      status = "intro";
      ovTitle.textContent = "🕳️ Nexora Hole";
      ovBody.textContent = "Drag to move. Swallow everything " +
        "smaller than you and grow — cones first, buildings " +
        "last. 90 seconds, beat the rival holes! Best: " + best +
        " · 🪙 " + wallet;
      playBtn.textContent = "Play";
      overlay.hidden = false; hudSync();
    }
    function finish() {
      if (banked) return;
      banked = true; status = "over";
      const coins = holeCoinsFor(score);
      wallet += coins; nxSet("nx_hole_wallet", String(wallet));
      if (score > best) { best = score; nxSet("nx_hole_best", String(best)); }
      const place = 1 + bots.filter(b => b.score > score).length;
      ovTitle.textContent = place === 1 ? "🏆 Biggest hole!" :
        "Time up — #" + place + " of 5";
      ovBody.textContent = "Score " + score + " · swallowed " +
        eaten + " · best " + best + " · +" + coins +
        " 🪙 (wallet " + wallet + ")";
      if (window.nxHaptic) window.nxHaptic("win");  // Phase 340
      playBtn.textContent = "↻ Play again";
      overlay.hidden = false; hudSync();
    }
    function play() {
      reset(); status = "run"; overlay.hidden = true;
      blip(0); hudSync();
    }
    playBtn.onclick = () => play();
    pauseBtn.onclick = () => {
      if (status === "run") { status = "pause"; showToast("Paused"); }
      else if (status === "pause") { status = "run"; toast.hidden = true; }
      hudSync();
    };
    soundBtn.onclick = () => {
      muted = !muted; nxSet("nx_hole_muted", muted ? "1" : "0");
      hudSync(); if (!muted) blip(2);
    };
    function swallow(h, o, isPlayer) {
      o.gone = true;
      falls.push({ o, x: o.x, y: o.y, t: 0, hx: h.x, hy: h.y });
      h.r = Math.min(150, holeGrow(h.r, o.r));
      if (isPlayer) {
        chain = chainT > 0 ? chain + 1 : 1; chainT = 2.5;
        const gain = o.s * holeComboTier(chain);
        score += gain; eaten++;
        if (holeComboTier(chain) > 1 && chain % 3 === 0)
          showToast("Combo ×" + holeComboTier(chain) + "!");
        for (let i = 0; i < 6; i++)
          parts.push({ x: o.x, y: o.y, vx: (rng() - 0.5) * 160,
            vy: (rng() - 0.5) * 160, t: 0.5, c: o.c });
        blip(chain);
      } else h.score += o.s;
    }
    function step(dt) {
      if (status !== "run") return;
      timeLeft -= dt;
      if (timeLeft <= 0) { timeLeft = 0; finish(); return; }
      if (chainT > 0) { chainT -= dt; if (chainT <= 0) chain = 0; }
      if (toastT > 0) { toastT -= dt; if (toastT <= 0) toast.hidden = true; }
      // player move: drag vector or keys
      let mx = 0, my = 0;
      if (drag) { mx = drag.dx; my = drag.dy; }
      if (keys.ArrowLeft) mx -= 1; if (keys.ArrowRight) mx += 1;
      if (keys.ArrowUp) my -= 1; if (keys.ArrowDown) my += 1;
      const m = Math.hypot(mx, my);
      if (m > 0.05) {
        const sp = Math.max(150, 300 - hole.r * 1.1);
        hole.x += mx / m * sp * dt; hole.y += my / m * sp * dt;
      }
      hole.x = Math.max(hole.r, Math.min(WORLD - hole.r, hole.x));
      hole.y = Math.max(hole.r, Math.min(WORLD - hole.r, hole.y));
      // bots hunt the nearest thing they can swallow
      bots.forEach(b => {
        b.retarget -= dt;
        if (b.retarget <= 0) {
          b.retarget = 0.6; let bd = 1e18;
          objs.forEach(o => {
            if (o.gone || !holeCanSwallow(b.r, o.r)) return;
            const d = (o.x - b.x) ** 2 + (o.y - b.y) ** 2;
            if (d < bd) { bd = d; b.tx = o.x; b.ty = o.y; }
          });
        }
        const dx = b.tx - b.x, dy = b.ty - b.y, d = Math.hypot(dx, dy);
        if (d > 4) {
          const sp = Math.max(110, 215 - b.r);
          b.x += dx / d * sp * dt; b.y += dy / d * sp * dt;
        }
        b.x = Math.max(b.r, Math.min(WORLD - b.r, b.x));
        b.y = Math.max(b.r, Math.min(WORLD - b.r, b.y));
      });
      // swallowing
      bumpT -= dt;
      objs.forEach(o => {
        if (o.gone) return;
        const d = Math.hypot(o.x - hole.x, o.y - hole.y);
        if (d < hole.r * 0.9) {
          if (holeCanSwallow(hole.r, o.r)) swallow(hole, o, true);
          else if (bumpT <= 0) {
            bumpT = 2; showToast("Too big — grow first!");
          }
        }
        if (!o.gone) bots.forEach(b => {
          if (!o.gone && holeCanSwallow(b.r, o.r) &&
              Math.hypot(o.x - b.x, o.y - b.y) < b.r * 0.9)
            swallow(b, o, false);
        });
      });
      falls = falls.filter(f => (f.t += dt * 3.2) < 1);
      parts = parts.filter(p => {
        p.t -= dt; p.x += p.vx * dt; p.y += p.vy * dt; return p.t > 0;
      });
      hudSync();
    }
    // --- drawing (original pastel city, top-down) ---
    function drawObj(o, x, y, sc) {
      const r = o.r * sc;
      ctx.save(); ctx.translate(x, y);
      ctx.fillStyle = "rgba(30,27,75,.18)";
      ctx.beginPath(); ctx.ellipse(2, r * 0.55, r * 0.9, r * 0.35,
        0, 0, 7); ctx.fill();
      if (o.k === "cone") {
        ctx.fillStyle = "#F97316";
        ctx.beginPath(); ctx.moveTo(0, -r); ctx.lineTo(r * 0.8, r);
        ctx.lineTo(-r * 0.8, r); ctx.closePath(); ctx.fill();
        ctx.fillStyle = "#fff"; ctx.fillRect(-r * 0.45, 0, r * 0.9, r * 0.35);
      } else if (o.k === "hydrant") {
        ctx.fillStyle = "#E5484D";
        ctx.beginPath(); ctx.arc(0, 0, r * 0.75, 0, 7); ctx.fill();
        ctx.fillStyle = "#F8FAFC";
        ctx.beginPath(); ctx.arc(0, 0, r * 0.32, 0, 7); ctx.fill();
      } else if (o.k === "bench") {
        ctx.rotate(o.a); ctx.fillStyle = "#B45309";
        ctx.fillRect(-r, -r * 0.4, r * 2, r * 0.32);
        ctx.fillRect(-r, r * 0.05, r * 2, r * 0.32);
      } else if (o.k === "tree") {
        ctx.fillStyle = "#8B5E34"; ctx.fillRect(-r * 0.14, 0, r * 0.28, r * 0.7);
        ctx.fillStyle = "#22C55E";
        ctx.beginPath(); ctx.arc(0, -r * 0.25, r * 0.85, 0, 7); ctx.fill();
        ctx.fillStyle = "#16A34A";
        ctx.beginPath(); ctx.arc(-r * 0.35, -r * 0.5, r * 0.45, 0, 7); ctx.fill();
      } else if (o.k === "bike") {
        ctx.rotate(o.a); ctx.strokeStyle = "#1F2937"; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.arc(-r * 0.6, 0, r * 0.42, 0, 7);
        ctx.arc(r * 0.6, 0, r * 0.42, 0, 7); ctx.stroke();
        ctx.strokeStyle = o.c;
        ctx.beginPath(); ctx.moveTo(-r * 0.6, 0); ctx.lineTo(0, -r * 0.5);
        ctx.lineTo(r * 0.6, 0); ctx.stroke();
      } else if (o.k === "car" || o.k === "van" || o.k === "bus") {
        ctx.rotate(o.a); ctx.fillStyle = o.c;
        const L = r * 2, Wd = r * (o.k === "bus" ? 1.15 : 1.0);
        ctx.beginPath(); ctx.roundRect(-L / 2, -Wd / 2, L, Wd, r * 0.35);
        ctx.fill();
        ctx.fillStyle = "rgba(15,23,42,.75)";
        ctx.beginPath(); ctx.roundRect(-L * 0.22, -Wd * 0.38,
          L * 0.42, Wd * 0.76, r * 0.25); ctx.fill();
        ctx.fillStyle = "#FEF9C3";
        ctx.fillRect(L / 2 - 3, -Wd * 0.38, 3, Wd * 0.22);
        ctx.fillRect(L / 2 - 3, Wd * 0.16, 3, Wd * 0.22);
      } else { // shop / tower
        ctx.fillStyle = o.k === "tower" ? "#C7D2FE" : "#FDE68A";
        ctx.beginPath(); ctx.roundRect(-r, -r, r * 2, r * 2, r * 0.18);
        ctx.fill();
        ctx.fillStyle = o.k === "tower" ? "#818CF8" : "#F59E0B";
        ctx.beginPath(); ctx.roundRect(-r * 0.78, -r * 0.78,
          r * 1.56, r * 1.56, r * 0.14); ctx.fill();
        ctx.fillStyle = "rgba(255,255,255,.85)";
        const n = o.k === "tower" ? 4 : 3;
        for (let i = 0; i < n; i++) for (let j = 0; j < n; j++)
          ctx.fillRect(-r * 0.6 + i * r * 0.36, -r * 0.6 + j * r * 0.36,
            r * 0.2, r * 0.2);
      }
      ctx.restore();
    }
    function drawHole(h, x, y, sc, rim) {
      const r = h.r * sc;
      ctx.save(); ctx.translate(x, y);
      ctx.strokeStyle = rim; ctx.lineWidth = Math.max(3, r * 0.14);
      ctx.shadowColor = rim; ctx.shadowBlur = 18;
      ctx.beginPath(); ctx.ellipse(0, 0, r, r * 0.82, 0, 0, 7); ctx.stroke();
      ctx.shadowBlur = 0;
      const g = ctx.createRadialGradient(0, 0, r * 0.1, 0, 0, r);
      g.addColorStop(0, "#000"); g.addColorStop(0.75, "#1E1B4B");
      g.addColorStop(1, "#4C1D95");
      ctx.fillStyle = g;
      ctx.beginPath(); ctx.ellipse(0, 0, r, r * 0.82, 0, 0, 7); ctx.fill();
      ctx.restore();
    }
    function draw() {
      const W = cv.width, H = cv.height;
      if (!W || !H || !hole) return;
      const view = 540 + hole.r * 4.2; // zoom out as you grow
      const sc = W / view;
      const camX = Math.max(view / 2, Math.min(WORLD - view / 2, hole.x));
      const camY = Math.max(H / sc / 2,
        Math.min(WORLD - H / sc / 2, hole.y));
      const sx = wx => (wx - camX) * sc + W / 2;
      const sy = wy => (wy - camY) * sc + H / 2;
      ctx.fillStyle = "#D9EAD3"; ctx.fillRect(0, 0, W, H);
      // city blocks + roads every 300 units
      ctx.fillStyle = "#CBD5E1";
      for (let gx = 0; gx <= WORLD; gx += 300)
        ctx.fillRect(sx(gx - 42), sy(0), 84 * sc, WORLD * sc);
      for (let gy = 0; gy <= WORLD; gy += 300)
        ctx.fillRect(sx(0), sy(gy - 42), WORLD * sc, 84 * sc);
      ctx.fillStyle = "#94A3B8";
      for (let gx = 0; gx <= WORLD; gx += 300)
        ctx.fillRect(sx(gx - 34), sy(0), 68 * sc, WORLD * sc);
      for (let gy = 0; gy <= WORLD; gy += 300)
        ctx.fillRect(sx(0), sy(gy - 34), WORLD * sc, 68 * sc);
      ctx.strokeStyle = "rgba(248,250,252,.9)";
      ctx.lineWidth = Math.max(1.5, 3 * sc);
      ctx.setLineDash([18 * sc, 16 * sc]);
      for (let gx = 0; gx <= WORLD; gx += 300) {
        ctx.beginPath(); ctx.moveTo(sx(gx), sy(0));
        ctx.lineTo(sx(gx), sy(WORLD)); ctx.stroke();
      }
      for (let gy = 0; gy <= WORLD; gy += 300) {
        ctx.beginPath(); ctx.moveTo(sx(0), sy(gy));
        ctx.lineTo(sx(WORLD), sy(gy)); ctx.stroke();
      }
      ctx.setLineDash([]);
      ctx.strokeStyle = "#64748B"; ctx.lineWidth = 4;
      ctx.strokeRect(sx(0), sy(0), WORLD * sc, WORLD * sc);
      const sorted = objs.filter(o => !o.gone &&
        Math.abs(o.x - camX) < view && Math.abs(o.y - camY) < H / sc)
        .sort((a, b) => b.r - a.r);
      sorted.forEach(o => drawObj(o, sx(o.x), sy(o.y), sc));
      bots.forEach(b => drawHole(b, sx(b.x), sy(b.y), sc, b.c));
      falls.forEach(f => {
        const t = f.t, x = f.x + (f.hx - f.x) * t,
              y = f.y + (f.hy - f.y) * t;
        ctx.save(); ctx.globalAlpha = 1 - t;
        drawObj(f.o, sx(x), sy(y), sc * (1 - t * 0.85));
        ctx.restore();
      });
      drawHole(hole, sx(hole.x), sy(hole.y), sc, "#A855F7");
      parts.forEach(p => {
        ctx.fillStyle = p.c; ctx.globalAlpha = Math.max(0, p.t * 2);
        ctx.beginPath(); ctx.arc(sx(p.x), sy(p.y), 3.5, 0, 7); ctx.fill();
        ctx.globalAlpha = 1;
      });
    }
    function resize() {
      const w = wrap.clientWidth || 360, h = wrap.clientHeight || 560;
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr);
    }
    function frame(ts) {
      if (dead) return;
      const dt = Math.min(0.05, lastTs ? (ts - lastTs) / 1000 : 0.016);
      lastTs = ts;
      step(dt); draw();
      raf = requestAnimationFrame(frame);
    }
    // --- input: drag anywhere on the canvas ---
    let dragStart = null;
    function onDown(e) {
      dragStart = { x: e.clientX, y: e.clientY };
      drag = { dx: 0, dy: 0 };
      try { cv.setPointerCapture(e.pointerId); } catch (err) {}
      if (e.preventDefault) e.preventDefault();
    }
    function onMove(e) {
      if (!dragStart) return;
      drag = { dx: (e.clientX - dragStart.x) / 46,
               dy: (e.clientY - dragStart.y) / 46 };
      const m = Math.hypot(drag.dx, drag.dy);
      if (m > 1) { drag.dx /= m; drag.dy /= m; }
    }
    function onUp() { dragStart = null; drag = null; }
    function onKey(down) {
      return e => { if (e.key in keys || e.key.startsWith("Arrow"))
        keys[e.key] = down; };
    }
    const kd = onKey(true), ku = onKey(false);
    function onVis() {
      if (document.hidden && status === "run") {
        status = "pause"; hudSync();
      }
    }
    cv.addEventListener("pointerdown", onDown);
    cv.addEventListener("pointermove", onMove);
    cv.addEventListener("pointerup", onUp);
    cv.addEventListener("pointercancel", onUp);
    window.addEventListener("keydown", kd);
    window.addEventListener("keyup", ku);
    window.addEventListener("resize", resize);
    document.addEventListener("visibilitychange", onVis);
    reset(); resize(); intro();
    raf = requestAnimationFrame(frame);
    const cleanup = () => {
      dead = true; cancelAnimationFrame(raf);
      cv.removeEventListener("pointerdown", onDown);
      cv.removeEventListener("pointermove", onMove);
      cv.removeEventListener("pointerup", onUp);
      cv.removeEventListener("pointercancel", onUp);
      window.removeEventListener("keydown", kd);
      window.removeEventListener("keyup", ku);
      window.removeEventListener("resize", resize);
      document.removeEventListener("visibilitychange", onVis);
    };
    cleanup._hole = {
      state: () => ({ status, score, eaten, timeLeft,
        r: hole ? hole.r : 0, x: hole ? hole.x : 0,
        y: hole ? hole.y : 0, wallet, best,
        bots: bots.map(b => b.score),
        left: objs.filter(o => !o.gone).length }),
      els: { playBtn, pauseBtn, soundBtn, overlay, ovBody, cv },
      setTime: s => { timeLeft = s; },
      teleport: (x, y) => { if (hole) { hole.x = x; hole.y = y; } },
      nearest: () => {
        let bo = null, bd = 1e18;
        objs.forEach(o => {
          if (o.gone || !holeCanSwallow(hole.r, o.r)) return;
          const d = (o.x - hole.x) ** 2 + (o.y - hole.y) ** 2;
          if (d < bd) { bd = d; bo = o; }
        });
        return bo;
      },
    };
    return cleanup;
  }
});

// ------------------------------------------------ Phase 399: BOTIXA --
// Phase 401: BOTIXA lobby/progression/economy (server-validated),
// Solo/Duo/Squad BOT-team modes (no fake human multiplayer),
// armor+heal loot, ally bots, remaining graphics words:
// Planar Reflection, Subsurface Scattering, Particles,
// Volumetric Light (+400 pack = all 12 words), UI animations:
// growing card, shrinking headline, drawn underline, button to
// tick, gallery stretch, soft shake, tab glide, grey shapes,
// page slide, curtain.
// Phase 400: BOTIXA graphics pack — HDRI-style sky env
// (gfx393.sky), procedural noise + normal + roughness maps,
// baked AO blobs, PCF soft shadows, env reflection, speed
// motion-blur overlay, ACES color grade, FPS governor tiers.
// Owner approved Jan 1: Arena Clash fighting game. Third-person
// arena, bot enemies hunt in waves, loot weapons, shrinking
// zone ("the Ring"). Phone: touch joystick + FIRE. PC: WASD +
// mouse drag look + click fire. Bot theme cream/sky/navy.
// Own points wallet (nx_botixa_points), separate from all games.
const BOTIXA_WEAPONS = {
  pistol:  { name: "Pistol",  dmg: 18, rate: 320, range: 55, pellets: 1, spread: 0.012, mag: 12 },
  rifle:   { name: "Rifle",   dmg: 13, rate: 115, range: 70, pellets: 1, spread: 0.03,  mag: 30 },
  shotgun: { name: "Shotgun", dmg: 11, rate: 780, range: 26, pellets: 6, spread: 0.09,  mag: 6 },
  sniper:  { name: "Sniper",  dmg: 85, rate: 1350, range: 120, pellets: 1, spread: 0.001, mag: 5 },
};
function botixaZoneR(elapsed) {
  return Math.max(12, 60 - Math.max(0, elapsed) * 0.16);
}
function botixaWaveCount(wave) { return 2 + wave * 2; }
function botixaPoints(kills, wave, won) {
  return kills * 25 + Math.max(0, wave - 1) * 40 + (won ? 200 : 0);
}
registerGame({
  id: "botixa", icon: '<svg viewBox="0 0 64 64"><rect x="2" y="2" width="60" height="60" rx="14" fill="#FFF6E9"/><circle cx="32" cy="32" r="21" fill="none" stroke="#7FC8F8" stroke-width="4" stroke-dasharray="10 6"/><rect x="20" y="22" width="24" height="20" rx="7" fill="#0B3C8C"/><path d="M26 27 l12 10 M38 27 l-12 10" stroke="#7FC8F8" stroke-width="4" stroke-linecap="round"/></svg>', name: "BOTIXA",
  title: "BOTIXA — Arena Clash",
  desc: "Drop. Loot. Outlast the zone. Bot waves, 4 weapons, shrinking Ring.",
  help: "Phone: left joystick to move, drag right side to look, FIRE to shoot. PC: WASD move, mouse drag look, click fire, 1-4 weapons, R reload. Loot crates for Rifle, Shotgun, Sniper, health and ammo. Stay inside the shrinking Ring and clear 5 waves!",
  start(stage, setScore) {
    if (typeof THREE === "undefined" || !window.WebGLRenderingContext) {
      const p = document.createElement("p"); p.className = "hint";
      p.textContent = "3D is not available on this device — try another phone or browser.";
      stage.appendChild(p); return () => {};
    }
    const wrap = document.createElement("div"); wrap.className = "botixa-wrap";
    stage.appendChild(wrap);
    const hud = document.createElement("div"); hud.className = "botixa-hud";
    hud.innerHTML = '<span class="botixa-chip" data-b="wave"></span>' +
      '<span class="botixa-chip" data-b="hp"></span>' +
      '<span class="botixa-chip" data-b="gun"></span>' +
      '<span class="botixa-chip" data-b="pts"></span>' +
      '<span class="botixa-hpbar403"><i data-b="hpfill"></i></span>';
    wrap.appendChild(hud);
    const compass403 = document.createElement("div");
    compass403.className = "botixa-compass403";
    compass403.innerHTML = "<span>N&nbsp;&nbsp;·&nbsp;&nbsp;NE&nbsp;&nbsp;·&nbsp;&nbsp;E&nbsp;&nbsp;·&nbsp;&nbsp;SE&nbsp;&nbsp;·&nbsp;&nbsp;S&nbsp;&nbsp;·&nbsp;&nbsp;SW&nbsp;&nbsp;·&nbsp;&nbsp;W&nbsp;&nbsp;·&nbsp;&nbsp;NW&nbsp;&nbsp;·&nbsp;&nbsp;N</span>";
    wrap.appendChild(compass403);
    const feed403 = document.createElement("div");
    feed403.className = "botixa-feed403"; wrap.appendChild(feed403);
    const vignette403 = document.createElement("div");
    vignette403.className = "botixa-vignette403"; wrap.appendChild(vignette403);
    const map403 = document.createElement("canvas");
    map403.className = "botixa-map403"; map403.width = map403.height = 96;
    wrap.appendChild(map403);
    const blur400 = document.createElement("div");
    blur400.className = "botixa-blur400"; wrap.appendChild(blur400);
    const cross = document.createElement("div"); cross.className = "botixa-cross";
    cross.textContent = "+"; wrap.appendChild(cross);
    const joy = document.createElement("div"); joy.className = "botixa-joy";
    joy.innerHTML = '<div class="botixa-stick"></div>'; wrap.appendChild(joy);
    const fireBtn = document.createElement("button");
    fireBtn.className = "botixa-fire"; fireBtn.textContent = "FIRE";
    wrap.appendChild(fireBtn);
    const swapBtn = document.createElement("button");
    swapBtn.className = "botixa-swap"; swapBtn.textContent = "⇄ Gun";
    wrap.appendChild(swapBtn);
    const overlay = document.createElement("div"); overlay.className = "botixa-ov";
    overlay.innerHTML = '<div class="botixa-card botixa-lobby401 growing-card401 tilt-card401 film-grain401 colour-shift401 cursor-label401">' +
      '<div class="botixa-curtain401"></div>' +
      '<h3 class="shrinking-headline401 text-mask401">BOTIXA</h3>' +
      '<p class="drawn-underline401">Drop. Loot. Outlast the zone.</p>' +
      '<div class="botixa-hero401"><div class="botixa-avatar401">🤖</div>' +
      '<div class="botixa-prof401">Loading lobby…</div></div>' +
      '<div class="botixa-modes401 tab-glide401">' +
      '<button data-mode="solo" class="on">Solo</button>' +
      '<button data-mode="duo">Duo · bot ally</button>' +
      '<button data-mode="squad">Squad · 3 bot allies</button></div>' +
      '<p class="botixa-small">Bot-team modes — real human PvP needs a game server (planned, not faked).</p>' +
      '<div class="botixa-marquee401"><span>SOLO · DUO · SQUAD · LOOT · RING · VICTORY · </span></div>' +
      '<div class="botixa-sideways401 sticky-stack401"><span>🏆 Ranks</span><span>🎁 Daily</span><span>🎯 Missions</span><span>🛒 Skins</span><span>⚔ Battle Pass</span></div>' +
      '<div class="botixa-panels401 gallery-stretch401"></div>' +
      '<button class="botixa-play">Play</button>' +
      '<div class="botixa-row401"><button data-act="daily">🎁 Daily</button>' +
      '<button data-act="missions">🎯 Missions</button>' +
      '<button data-act="shop">🛒 Skins</button>' +
      '<button data-act="board">🏆 Ranks</button>' +
      '<button data-act="invite">👥 Invite</button>' +
      '<button data-act="settings">⚙ Settings</button></div></div>';
    wrap.appendChild(overlay);
    const q = s => hud.querySelector('[data-b="' + s + '"]');

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x63B8F0); // visual403 saturated sky
    scene.fog = new THREE.Fog(0xA8D8F5, 70, 165);
    const camera = new THREE.PerspectiveCamera(58, 1, 0.1, 300);
    const renderer = new THREE.WebGLRenderer({ antialias: true });
    renderer.setPixelRatio(Math.min(1.5, window.devicePixelRatio || 1));
    // Phase 400 color grade + soft shadow (ACES + PCFSoft).
    if (THREE.sRGBEncoding !== undefined)
      renderer.outputEncoding = THREE.sRGBEncoding;
    if (globalThis.gfx393) gfx393.grade(renderer);
    renderer.toneMappingExposure = 0.92; // visual403: no washed-out grade
    // HDRI-style sky env: image-based light + reflections.
    const env400 = globalThis.gfx393 ? gfx393.sky(renderer, false) : null;
    if (env400) scene.environment = env400;
    renderer.domElement.className = "botixa-canvas";
    wrap.insertBefore(renderer.domElement, hud);
    scene.add(new THREE.HemisphereLight(0xDFF3FF, 0x3E7A3A, 0.55));
    const sun = new THREE.DirectionalLight(0xFFE8B8, 1.05);
    sun.position.set(30, 50, 20); scene.add(sun);
    sun.castShadow = true;  // soft shadow (PCFSoft via grade)
    sun.shadow.mapSize.set(1024, 1024);
    sun.shadow.camera.left = -65; sun.shadow.camera.right = 65;
    sun.shadow.camera.top = 65; sun.shadow.camera.bottom = -65;
    sun.shadow.camera.far = 160; sun.shadow.radius = 4;
    sun.shadow.bias = -0.0006;
    // Procedural noise / normal / roughness maps (seeded, no files).
    const noise400 = globalThis.gfx393 ? gfx393.noise(256, 400, "#4E9A45", 72) : null;
    const normal400 = globalThis.gfx393 ? gfx393.normal(256, 401) : null;
    const rough400 = globalThis.gfx393 ? gfx393.rough(256, 402) : null;
    [noise400, normal400, rough400].forEach(t => { if (t) t.repeat.set(10, 10); });
    // PBR material: normal detail, roughness variation, env
    // reflection (envMapIntensity), honest partials — no HDRI
    // file / true SSAO / post-process motion blur in browser.
    const M = (c, rough, metal) => new THREE.MeshStandardMaterial({
      color: c, roughness: rough === undefined ? 0.82 : rough,
      metalness: metal || 0, normalMap: normal400,
      normalScale: new THREE.Vector2(0.55, 0.55),
      roughnessMap: rough400, envMapIntensity: 0.85 });
    const groundMat400 = M(0xFFFFFF, 0.96, 0);
    if (noise400) groundMat400.map = noise400;
    const ground = new THREE.Mesh(new THREE.CircleGeometry(62, 48), groundMat400);
    ground.rotation.x = -Math.PI / 2; ground.receiveShadow = true;
    scene.add(ground);
    // visual403 vertex-coloured terrain ring + glossy pond.
    { const tg = new THREE.PlaneGeometry(124, 124, 56, 56);
      const tp = tg.attributes.position, tc = [];
      const cGrass = new THREE.Color(0x4E9A45), cDry = new THREE.Color(0x8FA653),
        cDirt = new THREE.Color(0xA67C52);
      for (let i = 0; i < tp.count; i++) { const x = tp.getX(i), y = tp.getY(i);
        const r = Math.hypot(x, y);
        let c = cGrass.clone().lerp(cDry, Math.min(1, r / 62));
        if (Math.abs(x) < 1.5 || Math.abs(y) < 1.5) c = cDirt.clone();
        tc.push(c.r, c.g, c.b); }
      tg.setAttribute("color", new THREE.Float32BufferAttribute(tc, 3));
      const terrain403 = new THREE.Mesh(tg, new THREE.MeshStandardMaterial({
        vertexColors: true, roughness: .96,
        normalMap: normal400, normalScale: new THREE.Vector2(.35, .35) }));
      terrain403.rotation.x = -Math.PI / 2; terrain403.position.y = .015;
      terrain403.receiveShadow = true; scene.add(terrain403);
      const pond403 = new THREE.Mesh(new THREE.CircleGeometry(7, 28),
        new THREE.MeshStandardMaterial({ color: 0x2E9BD6, roughness: .08,
          metalness: .35, transparent: true, opacity: .88,
          envMapIntensity: 1.2 }));
      pond403.rotation.x = -Math.PI / 2; pond403.position.set(-34, .05, 34);
      scene.add(pond403); }
    // Planar Reflection (401): mirrored glossy disc under arena.
    const planar401 = new THREE.Mesh(new THREE.CircleGeometry(62,48),
      new THREE.MeshStandardMaterial({color:0x7FC8F8,roughness:0.08,metalness:0.65,transparent:true,opacity:0.18,envMapIntensity:1.6}));
    planar401.rotation.x=-Math.PI/2; planar401.position.y=0.02; scene.add(planar401);
    // visual403 environment: gradient sky dome, clouds, mountains,
    // dirt paths and instanced grass so the arena reads premium.
    const sky403 = new THREE.Mesh(new THREE.SphereGeometry(180, 24, 14),
      new THREE.MeshBasicMaterial({ side: THREE.BackSide, fog: false,
        vertexColors: true }));
    { const pos = sky403.geometry.attributes.position, cols = [];
      const top = new THREE.Color(0x2E8FE8), mid = new THREE.Color(0x8FD0F8),
        low = new THREE.Color(0xFFF0D0);
      for (let i = 0; i < pos.count; i++) { const y = pos.getY(i) / 180;
        const c = y > 0.25 ? mid.clone().lerp(top, (y - .25) / .75)
          : low.clone().lerp(mid, Math.max(0, y + .2) / .45);
        cols.push(c.r, c.g, c.b); }
      sky403.geometry.setAttribute("color",
        new THREE.Float32BufferAttribute(cols, 3)); }
    scene.add(sky403);
    for (let i = 0; i < 14; i++) { const cl = new THREE.Group();
      const cm = new THREE.MeshStandardMaterial({ color: 0xFFFFFF,
        roughness: 1, emissive: 0x8899AA, emissiveIntensity: .12 });
      for (let j = 0; j < 4; j++) { const b = new THREE.Mesh(
        new THREE.SphereGeometry(2.2 + j * .7, 10, 8), cm);
        b.position.set(j * 2.6 - 4, (j % 2) * .8, 0); b.scale.y = .45; cl.add(b); }
      const a = i / 14 * Math.PI * 2;
      cl.position.set(Math.cos(a) * 105, 34 + (i % 4) * 5, Math.sin(a) * 105);
      scene.add(cl); }
    for (let i = 0; i < 10; i++) { const a = i / 10 * Math.PI * 2 + .3;
      const mt = new THREE.Mesh(new THREE.ConeGeometry(26, 24 + (i % 3) * 7, 5),
        M(i % 2 ? 0x4A7A9E : 0x5E8A6E, .95));
      mt.position.set(Math.cos(a) * 128, 9, Math.sin(a) * 128); scene.add(mt);
      const cap = new THREE.Mesh(new THREE.ConeGeometry(7, 7, 5), M(0xFFFFFF, .8));
      cap.position.set(mt.position.x, 9 + (24 + (i % 3) * 7) / 2 - 3, mt.position.z);
      scene.add(cap); }
    { const grass403 = new THREE.InstancedMesh(
        new THREE.ConeGeometry(.13, .45, 5), M(0x2E7D32, .95), 420);
      const m4 = new THREE.Matrix4(); let seed403 = 403;
      const rnd403 = () => (seed403 = (seed403 * 1103515245 + 12345) & 0x7fffffff) / 0x7fffffff;
      for (let i = 0; i < 420; i++) { const a = rnd403() * 6.283, r = 4 + rnd403() * 55;
        m4.makeRotationY(rnd403() * 3); m4.setPosition(Math.cos(a) * r, .2, Math.sin(a) * r);
        grass403.setMatrixAt(i, m4); }
      scene.add(grass403); }
    // Volumetric Light (401): translucent sun shafts.
    for(let i=0;i<5;i++){const shaft=new THREE.Mesh(new THREE.ConeGeometry(3.5,42,12,1,true),
      new THREE.MeshBasicMaterial({color:0xFFF2D8,transparent:true,opacity:0.07,depthWrite:false,side:THREE.DoubleSide}));
      shaft.position.set(-30+i*15,20,-18+i*7);shaft.rotation.z=0.5;scene.add(shaft);}
    // Particles (401): drifting dust motes.
    const pGeo401=new THREE.BufferGeometry();const pPos401=[];
    for(let i=0;i<260;i++)pPos401.push((Math.random()-0.5)*110,Math.random()*14+0.5,(Math.random()-0.5)*110);
    pGeo401.setAttribute("position",new THREE.Float32BufferAttribute(pPos401,3));
    const particles401=new THREE.Points(pGeo401,new THREE.PointsMaterial({color:0xFFF6E9,size:0.22,transparent:true,opacity:0.75}));
    scene.add(particles401);

    // Baked AO: soft dark gradient blobs under objects/bots.
    const aoTex400 = (() => { try {
      const cv = document.createElement("canvas"); cv.width = cv.height = 128;
      const ctx = cv.getContext("2d");
      const gr = ctx.createRadialGradient(64, 64, 6, 64, 64, 62);
      gr.addColorStop(0, "rgba(11,32,64,.42)");
      gr.addColorStop(1, "rgba(11,32,64,0)");
      ctx.fillStyle = gr; ctx.fillRect(0, 0, 128, 128);
      return new THREE.CanvasTexture(cv); } catch (e) { return null; } })();
    const aoBlob400 = (parent, r, y) => {
      if (!aoTex400) return;
      const b = new THREE.Mesh(new THREE.PlaneGeometry(r * 2, r * 2),
        new THREE.MeshBasicMaterial({ map: aoTex400, transparent: true,
          depthWrite: false }));
      b.rotation.x = -Math.PI / 2; b.position.y = y || 0.03;
      parent.add(b); return b;
    };
    const ring = new THREE.Mesh(
      new THREE.CylinderGeometry(60, 60, 14, 48, 1, true),
      new THREE.MeshBasicMaterial({ color: 0x7FC8F8, transparent: true,
        opacity: 0.28, side: THREE.DoubleSide, depthWrite: false }));
    ring.position.y = 7; scene.add(ring);
    // Cover: navy crates + cream houses with sky roofs.
    const covers = [];
    const coverAt = (x, z, w, h, d, c) => {
      const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d),
        M(c, c === 0x0B3C8C ? 0.38 : 0.8, c === 0x0B3C8C ? 0.35 : 0.02));
      m.position.set(x, h / 2, z); m.castShadow = true;
      m.receiveShadow = true; scene.add(m);
      const ao = aoBlob400(scene, Math.max(w, d) * 0.85);
      if (ao) ao.position.set(x, 0.03, z);
      covers.push({ x, z, r: Math.max(w, d) / 2 + 0.7 });
      return m;
    };
    // visual403 detailed houses: saturated walls, roofs, doors,
    // glowing windows, trim; wood crates with cross braces.
    const house403 = (x, z, wall, roofC, rot) => {
      const g = new THREE.Group(); g.position.set(x, 0, z); g.rotation.y = rot;
      const base = new THREE.Mesh(new THREE.BoxGeometry(7, 4.6, 7), M(wall, .8));
      base.position.y = 2.3; g.add(base);
      const roof = new THREE.Mesh(new THREE.ConeGeometry(5.9, 3, 4), M(roofC, .55, .05));
      roof.position.y = 6.1; roof.rotation.y = Math.PI / 4; g.add(roof);
      const door = new THREE.Mesh(new THREE.BoxGeometry(1.3, 2.5, .16), M(0x5A3A22, .7));
      door.position.set(0, 1.25, -3.56); g.add(door);
      [-2, 2].forEach(wx => { const win = new THREE.Mesh(
        new THREE.BoxGeometry(1.25, 1.25, .14),
        new THREE.MeshStandardMaterial({ color: 0xBFE6FA, roughness: .12,
          metalness: .4, emissive: 0xFFD98A, emissiveIntensity: .55 }));
        win.position.set(wx, 2.9, -3.56); g.add(win);
        const frame = new THREE.Mesh(new THREE.BoxGeometry(1.45, .16, .18), M(0xFFFFFF, .6));
        frame.position.set(wx, 3.6, -3.57); g.add(frame); });
      const trim = new THREE.Mesh(new THREE.BoxGeometry(7.3, .35, 7.3), M(0xFFFFFF, .65));
      trim.position.y = 4.65; g.add(trim);
      g.traverse(o => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });
      scene.add(g); covers.push({ x, z, r: 5.2 });
      const ao = aoBlob400(scene, 6.2); if (ao) ao.position.set(x, .03, z);
    };
    const crate403 = (x, z, s2, rot) => {
      const g = new THREE.Group(); g.position.set(x, 0, z); g.rotation.y = rot;
      const box = new THREE.Mesh(new THREE.BoxGeometry(s2, s2, s2), M(0xB07A3E, .85));
      box.position.y = s2 / 2; g.add(box);
      [-1, 1].forEach(k => { const brace = new THREE.Mesh(
        new THREE.BoxGeometry(s2 * 1.02, s2 * .16, .1), M(0x7A4E24, .85));
        brace.position.set(0, s2 / 2, -s2 / 2 - .04); brace.rotation.z = k * .7; g.add(brace); });
      const lid = new THREE.Mesh(new THREE.BoxGeometry(s2 * 1.06, .18, s2 * 1.06), M(0x8A5A2E, .85));
      lid.position.y = s2 + .09; g.add(lid);
      g.traverse(o => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });
      scene.add(g); covers.push({ x, z, r: s2 * .75 + .7 });
      const ao = aoBlob400(scene, s2); if (ao) ao.position.set(x, .03, z);
    };
    house403(-16, -12, 0xF5C97A, 0xC0392B, .3);
    house403(17, -19, 0xF2E3C6, 0x0B3C8C, -.25);
    house403(-25, 10, 0xA8D8EA, 0xC0392B, .9);
    house403(23, 15, 0xF5C97A, 0x2E7D6E, -.7);
    house403(-4, -34, 0xF2E3C6, 0xC0392B, .1);
    house403(34, -6, 0xF0B8A0, 0x0B3C8C, 1.2);
    crate403(-7, -18, 3.2, .4); crate403(9, -8, 2.6, -.3);
    crate403(-13, 20, 3, .8); crate403(14, 26, 2.8, .2);
    crate403(0, 8, 2.4, .5); crate403(-30, -24, 3.4, -.5);
    // visual403 trees inside arena: trunk + layered foliage.
    const tree403 = (x, z, sc) => { const g = new THREE.Group();
      g.position.set(x, 0, z); g.scale.setScalar(sc);
      const trunk = new THREE.Mesh(new THREE.CylinderGeometry(.32, .48, 2.6, 7), M(0x6B4226, .95));
      trunk.position.y = 1.3; g.add(trunk);
      [[0, 4.1, 0, 2.1, 0x2E8B47], [-1, 3.3, .4, 1.45, 0x37A852],
       [1, 3.4, -.3, 1.5, 0x27803F], [0, 5.2, 0, 1.35, 0x43B75E]]
        .forEach(([tx, ty, tz, r, c]) => { const f = new THREE.Mesh(
          new THREE.SphereGeometry(r, 10, 8), M(c, .95));
          f.position.set(tx, ty, tz); g.add(f); });
      g.traverse(o => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });
      scene.add(g); covers.push({ x, z, r: 1.5 * sc }); };
    [[-11,-26,1.15],[12,-30,1.3],[-28,-6,1.2],[28,4,1.1],[-20,26,1.25],
     [20,32,1.15],[6,-16,.95],[-6,14,.9],[38,-22,1.35],[-40,18,1.3],
     [44,20,1.2],[-44,-30,1.25],[10,44,1.2],[-16,-44,1.3]]
      .forEach(([x,z,sc]) => tree403(x,z,sc));
    for (let i = 0; i < 22; i++) { const a = i / 22 * Math.PI * 2;
      tree403(Math.cos(a) * 55, Math.sin(a) * 55, 1.25 + (i % 3) * .18); }
    for (let i = 0; i < 16; i++) { const a = i * 2.4, r = 18 + (i % 5) * 8;
      const rock = new THREE.Mesh(new THREE.DodecahedronGeometry(.8 + (i % 3) * .45),
        M(0x8A9299, .95)); rock.position.set(Math.cos(a) * r, .5, Math.sin(a) * r);
      rock.rotation.set(i, i * 2, 0); rock.castShadow = true;
      rock.receiveShadow = true; scene.add(rock); }
    // visual403 detailed bot: helmet, visor, chest plate, backpack,
    // shoulder pads, angled arms holding a modelled weapon, boots.
    function makeBot(bodyC, visorC) {
      const g = new THREE.Group(); aoBlob400(g, 1.15);
      const suit = M(bodyC, .45, .22), dark = M(0x16283F, .4, .45),
        accent = M(0xF59E0B, .35, .3);
      const hips = new THREE.Mesh(new THREE.BoxGeometry(.82, .42, .55), dark);
      hips.position.y = .78; g.add(hips);
      const torso = new THREE.Mesh(new THREE.CylinderGeometry(.46, .58, .95, 10), suit);
      torso.position.y = 1.42; torso.scale.z = .72; g.add(torso);
      const chest = new THREE.Mesh(new THREE.BoxGeometry(.78, .62, .18), M(0xFFF6E9, .35, .25));
      chest.position.set(0, 1.52, -.34); g.add(chest);
      const core = new THREE.Mesh(new THREE.CylinderGeometry(.15, .15, .08, 14),
        new THREE.MeshStandardMaterial({ color: visorC, emissive: visorC,
          emissiveIntensity: .9, roughness: .2 }));
      core.rotation.x = Math.PI / 2; core.position.set(0, 1.55, -.46); g.add(core);
      const pack = new THREE.Mesh(new THREE.BoxGeometry(.72, .9, .34), dark);
      pack.position.set(0, 1.45, .42); g.add(pack);
      const packStripe = new THREE.Mesh(new THREE.BoxGeometry(.74, .16, .36), accent);
      packStripe.position.set(0, 1.72, .42); g.add(packStripe);
      const helmet = new THREE.Mesh(new THREE.SphereGeometry(.46, 16, 12), M(0xFFF6E9, .3, .3));
      helmet.position.y = 2.28; helmet.scale.y = 1.08; g.add(helmet);
      const crest = new THREE.Mesh(new THREE.BoxGeometry(.14, .3, .72), suit);
      crest.position.set(0, 2.72, .02); g.add(crest);
      const visor = new THREE.Mesh(new THREE.BoxGeometry(.62, .24, .1),
        new THREE.MeshStandardMaterial({ color: 0x0B2A4A, roughness: .08,
          metalness: .8, emissive: visorC, emissiveIntensity: .75 }));
      visor.position.set(0, 2.3, -.4); g.add(visor);
      [-.3, .3].forEach(x => { const ear = new THREE.Mesh(
        new THREE.CylinderGeometry(.13, .13, .12, 10), accent);
        ear.rotation.z = Math.PI / 2; ear.position.set(x * 1.55, 2.28, 0); g.add(ear); });
      const ant = new THREE.Mesh(new THREE.CylinderGeometry(.025, .025, .55, 6), dark);
      ant.position.set(.34, 2.85, .1); ant.rotation.z = -.25; g.add(ant);
      const antTip = new THREE.Mesh(new THREE.SphereGeometry(.07, 8, 8),
        new THREE.MeshStandardMaterial({ color: 0xE5484D, emissive: 0xE5484D,
          emissiveIntensity: 1 }));
      antTip.position.set(.41, 3.12, .1); g.add(antTip);
      [-1, 1].forEach(side => {
        const pad = new THREE.Mesh(new THREE.SphereGeometry(.3, 12, 9), suit);
        pad.position.set(side * .62, 1.82, 0); pad.scale.y = .8; g.add(pad);
        const arm = new THREE.Mesh(new THREE.CylinderGeometry(.16, .14, .82, 9), suit);
        arm.position.set(side * .58, 1.38, -.28);
        arm.rotation.x = -1.05; arm.rotation.z = side * .22; g.add(arm);
        const glove = new THREE.Mesh(new THREE.SphereGeometry(.17, 10, 8), dark);
        glove.position.set(side * .42, 1.22, -.68); g.add(glove);
        const leg = new THREE.Mesh(new THREE.CylinderGeometry(.2, .17, .72, 9), dark);
        leg.position.set(side * .28, .42, 0); g.add(leg);
        const boot = new THREE.Mesh(new THREE.BoxGeometry(.34, .2, .58), M(0x0B3C8C, .4, .3));
        boot.position.set(side * .28, .1, -.1); g.add(boot);
        const stripe = new THREE.Mesh(new THREE.BoxGeometry(.36, .08, .6), accent);
        stripe.position.set(side * .28, .22, -.1); g.add(stripe);
      });
      // Modelled weapon (visual403): receiver, barrel, mag, stock, sight.
      const gun403 = new THREE.Group(); gun403.name = "gun403";
      const recv = new THREE.Mesh(new THREE.BoxGeometry(.17, .24, 1.05), dark); gun403.add(recv);
      const barrel = new THREE.Mesh(new THREE.CylinderGeometry(.045, .045, .62, 8), M(0x333333, .25, .85));
      barrel.rotation.x = Math.PI / 2; barrel.position.z = -.8; gun403.add(barrel);
      const muzzle = new THREE.Mesh(new THREE.CylinderGeometry(.08, .08, .16, 8), accent);
      muzzle.rotation.x = Math.PI / 2; muzzle.position.z = -1.12; gun403.add(muzzle);
      const mag = new THREE.Mesh(new THREE.BoxGeometry(.13, .42, .2), M(0x24344A, .4, .5));
      mag.position.set(0, -.3, -.18); mag.rotation.x = .25; gun403.add(mag);
      const stock = new THREE.Mesh(new THREE.BoxGeometry(.15, .3, .42), suit);
      stock.position.set(0, -.02, .68); gun403.add(stock);
      const sight = new THREE.Mesh(new THREE.BoxGeometry(.07, .18, .3), dark);
      sight.position.set(0, .22, -.1); gun403.add(sight);
      const dot = new THREE.Mesh(new THREE.SphereGeometry(.045, 8, 8),
        new THREE.MeshStandardMaterial({ color: 0xE5484D, emissive: 0xE5484D,
          emissiveIntensity: 1.2 }));
      dot.position.set(0, .3, -.24); gun403.add(dot);
      gun403.position.set(.34, 1.3, -.72); g.add(gun403); g.userData.gun403 = gun403;
      g.traverse(o => { if (o.isMesh && o.geometry &&
        o.geometry.type !== "PlaneGeometry") {
        o.castShadow = true; o.receiveShadow = true; } });
      return g;
    }
    // visual403 rigged CC0 KayKit character (Knight player/ally,
    // Rogue enemy) with Idle/Walk/Run/Ranged clips; procedural bot
    // above is the instant fallback while the GLB lazy-loads.
    const rigCache403 = {};
    function loadRig403(kind) {
      if (!THREE.GLTFLoader) return Promise.reject(new Error("no loader"));
      if (!rigCache403[kind]) rigCache403[kind] = new Promise((res, rej) =>
        new THREE.GLTFLoader().load(
          "assets/botixa/" + kind + ".glb?v=403", res, undefined, rej));
      return rigCache403[kind];
    }
    function attachRig403(group, kind) {
      loadRig403(kind).then(gltf => {
        const model = THREE.SkeletonUtils
          ? THREE.SkeletonUtils.clone(gltf.scene) : gltf.scene.clone(true);
        model.scale.setScalar(1.5);
        model.traverse(o => { if (o.isMesh) { o.castShadow = true;
          o.receiveShadow = true; o.frustumCulled = false; } });
        const gun = group.userData.gun403;
        group.children.slice().forEach(c => {
          if (c !== gun && c.geometry &&
              c.geometry.type !== "PlaneGeometry") c.visible = false; });
        group.add(model);
        const hand = model.getObjectByName("handslot.r");
        if (hand && gun) { hand.add(gun);
          gun.position.set(0, 0, 0); gun.rotation.set(0, Math.PI, 0);
          gun.scale.setScalar(.62); }
        const mixer = new THREE.AnimationMixer(model);
        const actions = {};
        gltf.animations.forEach(clip => {
          actions[clip.name] = mixer.clipAction(clip); });
        group.userData.anim403 = { mixer, actions, state: "" };
        setAnim403(group, "Idle");
      }).catch(() => { /* fallback bot stays */ });
    }
    function setAnim403(group, name) {
      const a = group.userData.anim403;
      if (!a || a.state === name || !a.actions[name]) return;
      const prev = a.actions[a.state], next = a.actions[name];
      next.reset().setEffectiveWeight(1).fadeIn(.18).play();
      if (prev) prev.fadeOut(.18);
      a.state = name;
    }
    const player = makeBot(0x0B3C8C, 0x7FC8F8); scene.add(player);
    attachRig403(player, "knight");
    const tracers = [];
    function tracer(from, to, color) {
      const geo = new THREE.BufferGeometry().setFromPoints([from, to]);
      const line = new THREE.Line(geo,
        new THREE.LineBasicMaterial({ color, transparent: true, opacity: 0.95 }));
      scene.add(line); tracers.push({ line, t: 0.09 });
    }

    let playing = false, dead = false, raf = 0, last = 0, elapsed = 0;
    let hp = 100, wave = 1, kills = 0, yaw = 0, pitch = 0.32;
    let px = 0, pz = 24, firing = false, lastShot = 0, reloading = 0;
    let owned = ["pistol"], gunId = "pistol";
    let ammo = { pistol: 12 }, reserve = { pistol: 60 };
    let enemies = [], pickups = [], allies = [], armor401 = 0, mode401 = "solo", matchToken401 = null, prof401 = null, sound401 = nxGet("nx_botixa_sound") !== "off";
    let wallet = +(nxGet("nx_botixa_points") || 0);
    let best = +(nxGet("nx_botixa_best") || 0);
    const keys = {}, joyVec = { x: 0, y: 0 };
    let fpsT = 0, fpsN = 0, gfxTier400 = 0, lastYaw400 = 0;
    const reduced400 = window.matchMedia &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    function spawnPickup(kind, x, z) {
      const cols = { rifle: 0x7FC8F8, shotgun: 0xF59E0B, sniper: 0x0B3C8C,
                     health: 0x22C55E, ammo: 0xE5484D, armor: 0x38BDF8 };
      const m = new THREE.Mesh(new THREE.BoxGeometry(1.1, 1.1, 1.1), M(cols[kind], 0.3, 0.45));
      m.position.set(x, 0.8, z); m.castShadow = true; scene.add(m);
      const beam403 = new THREE.Mesh(
        new THREE.CylinderGeometry(.55, .85, 7, 12, 1, true),
        new THREE.MeshBasicMaterial({ color: cols[kind], transparent: true,
          opacity: .32, side: THREE.DoubleSide, depthWrite: false,
          blending: THREE.AdditiveBlending }));
      beam403.position.set(x, 3.5, z); scene.add(beam403);
      m.userData.beam403 = beam403;
      pickups.push({ kind, mesh: m, x, z });
    }
    function lootScatter() {
      pickups.forEach(p => { scene.remove(p.mesh); if (p.mesh.userData.beam403) scene.remove(p.mesh.userData.beam403); }); pickups = [];
      const kinds = ["rifle", "shotgun", "sniper", "health", "ammo", "armor", "health", "ammo"];
      kinds.forEach((k, i) => {
        const a = i / kinds.length * Math.PI * 2 + wave;
        const r = 14 + (i % 3) * 11;
        spawnPickup(k, Math.cos(a) * r, Math.sin(a) * r);
      });
    }
    function spawnWave() {
      const n = botixaWaveCount(wave);
      for (let i = 0; i < n; i++) {
        const a = i / n * Math.PI * 2 + wave * 0.7;
        const r = Math.min(48, botixaZoneR(elapsed) - 4);
        const mesh = makeBot(0xE5484D, 0xFFF6E9); attachRig403(mesh, "rogue");
        const e = { mesh, x: Math.cos(a) * r, z: Math.sin(a) * r,
          hp: 55 + wave * 18, speed: 3.1 + wave * 0.35,
          shootT: 1 + Math.random() * 1.6, strafe: Math.random() > 0.5 ? 1 : -1 };
        mesh.position.set(e.x, 0, e.z); scene.add(mesh); enemies.push(e);
      }
      lootScatter(); showHud();
    }
    function showHud() {
      const g = BOTIXA_WEAPONS[gunId];
      q("wave").textContent = "Wave " + wave + "/5 · Bots " + enemies.length;
      q("hp").textContent = "❤ " + Math.max(0, Math.ceil(hp)) + (armor401>0?" 🛡"+Math.ceil(armor401):"");
      q("gun").textContent = g.name + " " + ammo[gunId] + "/" + (reserve[gunId] || 0) +
        (reloading > 0 ? " …" : "");
      q("pts").textContent = "★ " + botixaPoints(kills, wave, false) +
        " · Bank " + wallet;
      const hf = q("hpfill"); if (hf) hf.style.width =
        Math.max(0, Math.min(100, hp)) + "%";
      const pg = player.userData.gun403;
      if (pg) pg.scale.set(1, 1, { pistol: .55, rifle: 1,
        shotgun: .85, sniper: 1.45 }[gunId] || 1);
      setScore("BOTIXA · Wave " + wave + " · Kills " + kills +
        " · Best " + best);
    }
    const esc401=s=>String(s==null?"":s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
    function renderLobby401(msg){
      const prof=overlay.querySelector(".botixa-prof401");
      const panels=overlay.querySelector(".botixa-panels401");
      if(!prof) return;
      if(prof401){prof.innerHTML="<b>"+esc401(prof401.name)+"</b> Lv "+prof401.level+
        "<br>XP "+prof401.xp+"/"+prof401.xp_next+" · 🪙 "+prof401.gold+" · 💎 "+prof401.gems+
        "<br>Wins "+prof401.wins+" · Kills "+prof401.kills+" · Best "+prof401.best+
        "<br>Battle Pass Tier "+prof401.battle_pass.tier+"/10 · Skin "+esc401(prof401.equipped);}
      if(panels&&msg)panels.innerHTML=msg;
    }
    async function loadLobby401(){
      try{prof401=await api("/games/botixa/profile");renderLobby401(
        prof401.daily_ready?'<p class="botixa-small">🎁 Daily reward ready!</p>':"");}
      catch(e){renderLobby401('<p class="botixa-small grey-shapes401">Offline lobby — rewards sync when online.</p>');}
    }
    overlay.querySelectorAll("[data-mode]").forEach(b=>b.onclick=()=>{
      mode401=b.dataset.mode;
      overlay.querySelectorAll("[data-mode]").forEach(x=>x.classList.toggle("on",x===b));});
    overlay.querySelectorAll("[data-act]").forEach(b=>b.onclick=async()=>{
      const act=b.dataset.act;b.classList.add("button-to-tick401");
      try{
        if(act==="daily"){prof401=await api("/games/botixa/daily",{method:"POST"});
          renderLobby401('<p class="botixa-small">✓ Daily +'+prof401.reward_gold+" gold</p>");}
        else if(act==="missions"&&prof401){renderLobby401(prof401.missions.map(m=>
          '<div class="botixa-line401">'+m.id+" "+m.progress+"/"+m.goal+
          (m.claimed?" ✓":m.progress>=m.goal?' <button data-claim="'+m.id+'">Claim</button>':"")+"</div>").join(""));
          overlay.querySelectorAll("[data-claim]").forEach(c=>c.onclick=async()=>{
            prof401=await api("/games/botixa/mission/claim",{method:"POST",body:{mission:c.dataset.claim}});
            renderLobby401('<p class="botixa-small">✓ Mission reward claimed</p>');});}
        else if(act==="shop"&&prof401){renderLobby401(prof401.skins.map(s=>
          '<div class="botixa-line401">'+s.id+" · "+s.price+" "+s.currency+
          (s.owned?' <button data-equip="'+s.id+'">Equip</button>'
                  :' <button data-buy="'+s.id+'">Buy</button>')+"</div>").join(""));
          overlay.querySelectorAll("[data-buy]").forEach(c=>c.onclick=async()=>{
            prof401=await api("/games/botixa/shop/buy",{method:"POST",body:{skin:c.dataset.buy}});
            applySkin401();renderLobby401('<p class="botixa-small">✓ Skin bought & equipped</p>');});
          overlay.querySelectorAll("[data-equip]").forEach(c=>c.onclick=async()=>{
            prof401=await api("/games/botixa/equip",{method:"POST",body:{skin:c.dataset.equip}});
            applySkin401();renderLobby401('<p class="botixa-small">✓ Skin equipped</p>');});}
        else if(act==="board"){const d=await api("/games/botixa/leaderboard");
          renderLobby401(d.leaders.length?d.leaders.map(l=>'<div class="botixa-line401">#'+l.rank+" "+esc401(l.name)+" · Lv "+l.level+" · "+l.xp+" XP</div>").join(""):'<p class="botixa-small">No ranked players yet — be first!</p>');}
        else if(act==="invite"){const url="https://t.me/NexoraSocial_bot/Nexorasocial";
          if(navigator.share)await navigator.share({title:"BOTIXA",text:"Play BOTIXA in Nexora Social!",url});
          else renderLobby401('<p class="botixa-small">Share: '+url+"</p>");}
        else if(act==="settings"){sound401=!sound401;nxSet("nx_botixa_sound",sound401?"on":"off");
          renderLobby401('<p class="botixa-small">Sound '+(sound401?"ON":"OFF")+" · Quality auto (FPS governor)</p>");}
      }catch(e){overlay.querySelector(".botixa-card").classList.add("soft-shake401");
        renderLobby401('<p class="botixa-small">'+esc401(e.message||"Try again")+"</p>");}
      setTimeout(()=>b.classList.remove("button-to-tick401"),700);});
    function applySkin401(){
      const cols={classic:0x0B3C8C,sky:0x7FC8F8,gold:0xF59E0B,royal:0x7C3AED};
      const c=cols[prof401&&prof401.equipped]||cols.classic;
      if(!player.userData.anim403)player.traverse(o=>{if(o.isMesh&&o.material&&o.material.emissive)o.material.color.setHex(c);});
    }
    loadLobby401().then(applySkin401);
    function endGame(won) {
      playing = false;
      const pts = botixaPoints(kills, wave, won);
      wallet += pts; nxSet("nx_botixa_points", wallet);
      if (pts > best) { best = pts; nxSet("nx_botixa_best", best); }
      overlay.hidden = false;
      const card=overlay.querySelector(".botixa-card");
      card.classList.add("page-slide401");
      card.innerHTML =
        "<h3>" + (won ? "🏆 VICTORY!" : "💥 Bot down") + "</h3>" +
        "<p>"+mode401.toUpperCase()+" · Kills " + kills + " · Wave " + wave + " · +" + pts + " points</p>" +
        '<p class="botixa-small">Syncing rewards…</p>' +
        '<button class="botixa-play">Play again</button> ' +
        '<button class="botixa-play botixa-lobbybtn401">Lobby</button>';
      card.querySelector(".botixa-play").onclick = startRun;
      card.querySelector(".botixa-lobbybtn401").onclick = () => location.reload();
      if(matchToken401){const tok=matchToken401;matchToken401=null;
        api("/games/botixa/match/finish",{method:"POST",body:{token:tok,kills,wave,won,seconds:Math.floor(elapsed)}})
        .then(d=>{prof401=d;const s=card.querySelector(".botixa-small");
          if(s)s.textContent="✓ Rewards synced · 🪙 "+d.gold+" · 💎 "+d.gems+" · Lv "+d.level;})
        .catch(()=>{const s=card.querySelector(".botixa-small");
          if(s)s.textContent="Rewards will sync next online match.";});}
      showHud();
    }
    async function startRun() {
      enemies.forEach(e => scene.remove(e.mesh)); enemies = [];
      allies.forEach(a => scene.remove(a.mesh)); allies = [];
      hp = 100; armor401 = 0; wave = 1; kills = 0; elapsed = 0; px = 0; pz = 24; yaw = 0;
      try{const s=await api("/games/botixa/match/start",{method:"POST",body:{mode:mode401}});
        matchToken401=s.token;}catch(e){matchToken401=null;}
      const allyN={solo:0,duo:1,squad:3}[mode401]||0;
      for(let i=0;i<allyN;i++){const mesh=makeBot(0x22C55E,0xFFF6E9); attachRig403(mesh,"knight");
        const a={mesh,x:px+2+i*2,z:pz+2,hp:100,shootT:1+i*0.4,off:i};
        mesh.position.set(a.x,0,a.z);scene.add(mesh);allies.push(a);}
      owned = ["pistol"]; gunId = "pistol";
      ammo = { pistol: 12 }; reserve = { pistol: 60 }; reloading = 0;
      overlay.hidden = true; playing = true;
      spawnWave();
    }
    overlay.querySelector(".botixa-play").onclick = startRun;

    function reload() {
      const g = BOTIXA_WEAPONS[gunId];
      if (reloading > 0 || ammo[gunId] >= g.mag || !(reserve[gunId] > 0)) return;
      reloading = 1.1;
    }
    function shoot(now) {
      const g = BOTIXA_WEAPONS[gunId];
      if (now - lastShot < g.rate || reloading > 0) return;
      if (ammo[gunId] <= 0) { reload(); return; }
      lastShot = now; ammo[gunId]--;
      const fx = -Math.sin(yaw), fz = -Math.cos(yaw);
      for (let p = 0; p < g.pellets; p++) {
        const spread = (Math.random() - 0.5) * 2 * g.spread * 8;
        const dx = fx + spread * -fz, dz = fz + spread * fx;
        let bestE = null, bestD = g.range;
        enemies.forEach(e => {
          const ex = e.x - px, ez = e.z - pz;
          const d = Math.hypot(ex, ez);
          if (d > g.range || d < 0.5) return;
          const dot = (ex * dx + ez * dz) / d;
          if (dot > 0.985 && d < bestD) { bestD = d; bestE = e; }
        });
        const from = new THREE.Vector3(px, 1.5, pz);
        const to = bestE ? new THREE.Vector3(bestE.x, 1.4, bestE.z)
          : new THREE.Vector3(px + dx * g.range, 1.4, pz + dz * g.range);
        tracer(from, to, 0xFFE08A);
        { const flash403 = new THREE.Mesh(new THREE.SphereGeometry(.34, 8, 8),
            new THREE.MeshBasicMaterial({ color: 0xFFD166, transparent: true,
              opacity: .95, blending: THREE.AdditiveBlending, depthWrite: false }));
          flash403.position.set(px - Math.sin(yaw) * 1.1, 1.45,
            pz - Math.cos(yaw) * 1.1); scene.add(flash403);
          tracers.push({ line: flash403, t: .06 }); }
        if (bestE) { cross.classList.add("hit403");
          setTimeout(() => cross.classList.remove("hit403"), 140); }
        if (bestE) {
          bestE.hp -= g.dmg;
          bestE.mesh.position.y = 0.18;
          if (bestE.hp <= 0) {
            scene.remove(bestE.mesh);
            enemies = enemies.filter(e => e !== bestE);
            kills++;
            feed403.textContent = "☠ Bot down · Kills " + kills;
            feed403.classList.add("show403");
            setTimeout(() => feed403.classList.remove("show403"), 1800);
            if (kills % 3 === 0) spawnPickup(
              ["health", "ammo"][kills % 2], bestE.x, bestE.z);
          }
        }
      }
      if (ammo[gunId] <= 0) reload();
      showHud();
    }
    function swapGun() {
      const i = owned.indexOf(gunId);
      gunId = owned[(i + 1) % owned.length]; reloading = 0; showHud();
    }
    swapBtn.onclick = swapGun;

    // Input: unified move vector from joystick or WASD.
    let bxJoy = null;
    const stick = joy.querySelector(".botixa-stick");
    joy.addEventListener("pointerdown", e => { bxJoy = e.pointerId;
      joy.setPointerCapture(e.pointerId); joyMove(e); e.preventDefault(); });
    joy.addEventListener("pointermove", e => { if (e.pointerId === bxJoy) joyMove(e); });
    const joyEnd = e => { if (e.pointerId === bxJoy) { bxJoy = null;
      joyVec.x = joyVec.y = 0; stick.style.transform = ""; } };
    joy.addEventListener("pointerup", joyEnd);
    joy.addEventListener("pointercancel", joyEnd);
    function joyMove(e) {
      const r = joy.getBoundingClientRect();
      let dx = (e.clientX - (r.left + r.width / 2)) / (r.width / 2);
      let dy = (e.clientY - (r.top + r.height / 2)) / (r.height / 2);
      const m = Math.hypot(dx, dy); if (m > 1) { dx /= m; dy /= m; }
      joyVec.x = dx; joyVec.y = dy;
      stick.style.transform = "translate(" + dx * 30 + "px," + dy * 30 + "px)";
    }
    fireBtn.addEventListener("pointerdown", e => { firing = true; e.preventDefault(); });
    ["pointerup", "pointercancel", "pointerleave"].forEach(ev =>
      fireBtn.addEventListener(ev, () => { firing = false; }));
    let lookId = null, lookX = 0, lookY = 0, lookMoved = 0;
    const cv = renderer.domElement;
    cv.addEventListener("pointerdown", e => { lookId = e.pointerId;
      lookX = e.clientX; lookY = e.clientY; lookMoved = 0; });
    cv.addEventListener("pointermove", e => {
      if (e.pointerId !== lookId) return;
      const dx = e.clientX - lookX, dy = e.clientY - lookY;
      lookMoved += Math.abs(dx) + Math.abs(dy);
      yaw -= dx * 0.005; pitch = Math.max(0.08, Math.min(0.85, pitch + dy * 0.003));
      lookX = e.clientX; lookY = e.clientY;
    });
    cv.addEventListener("pointerup", e => {
      if (e.pointerId === lookId && lookMoved < 6 && e.pointerType === "mouse")
        firing = true, setTimeout(() => { firing = false; }, 90);
      lookId = null;
    });
    const onKey = down => e => {
      keys[e.key.toLowerCase()] = down;
      if (down && e.key.toLowerCase() === "r") reload();
      if (down && ["1","2","3","4"].includes(e.key)) {
        const id = ["pistol","rifle","shotgun","sniper"][+e.key - 1];
        if (owned.includes(id)) { gunId = id; showHud(); }
      }
    };
    const kd = onKey(true), ku = onKey(false);
    window.addEventListener("keydown", kd);
    window.addEventListener("keyup", ku);

    function resize() {
      const w = wrap.clientWidth || 360, h = wrap.clientHeight || 520;
      renderer.setSize(w, h); camera.aspect = w / h;
      camera.updateProjectionMatrix();
    }
    resize(); window.addEventListener("resize", resize);
    showHud();

    function step(ts) {
      if (dead) return;
      raf = requestAnimationFrame(step);
      const dt = Math.min(0.05, last ? (ts - last) / 1000 : 0.016); last = ts;
      // FPS governor tiers: <45 drop pixel ratio + blur,
      // <30 also drop soft shadows (AO blobs remain).
      fpsT += dt; fpsN++;
      if (fpsT > 2) { const fps = fpsN / fpsT;
        if (fps < 30 && gfxTier400 < 2) { gfxTier400 = 2;
          renderer.setPixelRatio(1); sun.castShadow = false;
          blur400.style.opacity = "0"; }
        else if (fps < 45 && gfxTier400 < 1) { gfxTier400 = 1;
          renderer.setPixelRatio(1); }
        fpsT = 0; fpsN = 0; }
      // Motion blur: radial speed overlay from look velocity.
      const yawVel400 = dt > 0 ? Math.abs(yaw - lastYaw400) / dt : 0;
      lastYaw400 = yaw;
      if (!reduced400 && gfxTier400 < 1)
        blur400.style.opacity =
          String(Math.min(0.55, Math.max(0, yawVel400 - 1.2) * 0.16));
      if (playing) {
        elapsed += dt;
        if (reloading > 0) { reloading -= dt;
          if (reloading <= 0) { const g = BOTIXA_WEAPONS[gunId];
            const take = Math.min(g.mag - ammo[gunId], reserve[gunId] || 0);
            ammo[gunId] += take; reserve[gunId] -= take; showHud(); } }
        let mx = joyVec.x, mz = joyVec.y;
        if (keys["w"] || keys["arrowup"]) mz -= 1;
        if (keys["s"] || keys["arrowdown"]) mz += 1;
        if (keys["a"] || keys["arrowleft"]) mx -= 1;
        if (keys["d"] || keys["arrowright"]) mx += 1;
        const mm = Math.hypot(mx, mz);
        if (mm > 0.05) {
          const sp = 9 * dt / Math.max(1, mm);
          const fx = -Math.sin(yaw), fz = -Math.cos(yaw);
          const rx = Math.cos(yaw), rz = -Math.sin(yaw);
          px += (rx * mx - fx * mz) * sp;
          pz += (rz * mx - fz * mz) * sp;
          const d = Math.hypot(px, pz);
          if (d > 59) { px *= 59 / d; pz *= 59 / d; }
          covers.forEach(c => {
            const dx = px - c.x, dz = pz - c.z, dd = Math.hypot(dx, dz);
            if (dd < c.r && dd > 0.01) { px = c.x + dx / dd * c.r;
              pz = c.z + dz / dd * c.r; }
          });
        }
        const zr = botixaZoneR(elapsed);
        ring.scale.set(zr / 60, 1, zr / 60);
        compass403.firstChild.style.transform =
          "translateX(" + (-((yaw * 180 / Math.PI) % 360) * .9) + "px)";
        vignette403.style.opacity = hp < 35
          ? String(.45 + Math.sin(elapsed * 6) * .2) : "0";
        { const mc = map403.getContext("2d");
          mc.clearRect(0, 0, 96, 96);
          mc.fillStyle = "rgba(46,139,71,.85)";
          mc.beginPath(); mc.arc(48, 48, 46, 0, 7); mc.fill();
          mc.strokeStyle = "#7FC8F8"; mc.lineWidth = 3;
          mc.beginPath(); mc.arc(48, 48, zr / 60 * 46, 0, 7); mc.stroke();
          const dot403 = (x, z, c, r) => { mc.fillStyle = c;
            mc.beginPath(); mc.arc(48 + x / 60 * 46, 48 + z / 60 * 46, r, 0, 7);
            mc.fill(); };
          pickups.forEach(pk => dot403(pk.x, pk.z, "#F59E0B", 2.5));
          enemies.forEach(e => dot403(e.x, e.z, "#E5484D", 3.5));
          allies.forEach(a => dot403(a.x, a.z, "#22C55E", 3));
          dot403(px, pz, "#FFFFFF", 4.5); dot403(px, pz, "#0B3C8C", 2.5); }
        if (Math.hypot(px, pz) > zr) { hp -= 7 * dt; if (hp <= 0) endGame(false); }
        if (firing) shoot(ts);
        // Enemies hunt the player, strafe at range, shoot.
        enemies.forEach(e => {
          const dx = px - e.x, dz = pz - e.z, d = Math.hypot(dx, dz) || 1;
          const want = d > 13 ? 1 : d < 7 ? -0.6 : 0;
          e.x += (dx / d * want + -dz / d * e.strafe * 0.35) * e.speed * dt;
          e.z += (dz / d * want + dx / d * e.strafe * 0.35) * e.speed * dt;
          const ed = Math.hypot(e.x, e.z), zr2 = botixaZoneR(elapsed);
          if (ed > zr2 - 1) { e.x *= (zr2 - 1) / ed; e.z *= (zr2 - 1) / ed; }
          e.mesh.position.set(e.x, Math.max(0, e.mesh.position.y - dt), e.z);
          e.mesh.rotation.y = Math.atan2(dx, dz) + Math.PI;
          e.shootT -= dt;
          if (e.shootT <= 0 && d < 30) {
            e.shootT = 1.3 + Math.random() * 1.4 - Math.min(0.5, wave * 0.06);
            tracer(new THREE.Vector3(e.x, 1.5, e.z),
                   new THREE.Vector3(px, 1.4, pz), 0xE5484D);
            if (Math.random() < 0.62 - d * 0.008) {
              {let dmg401=5+wave*1.6;const ab=Math.min(armor401,dmg401*0.6);armor401-=ab;hp-=dmg401-ab;} showHud();
              if (hp <= 0) endGame(false);
            }
          }
        });
        // Ally bots (Duo/Squad): follow + shoot nearest enemy.
        allies.forEach(a=>{
          const tx=px+Math.sin(elapsed+a.off*2)*4, tz=pz+Math.cos(elapsed+a.off*2)*4;
          a.x+=(tx-a.x)*Math.min(1,dt*1.6); a.z+=(tz-a.z)*Math.min(1,dt*1.6);
          a.mesh.position.set(a.x,Math.abs(Math.sin(elapsed*6+a.off))*0.12,a.z);
          a.shootT-=dt;
          if(a.shootT<=0&&enemies.length){a.shootT=1.1;
            let ne=null,nd=1e9;enemies.forEach(e=>{const d=Math.hypot(e.x-a.x,e.z-a.z);
              if(d<nd){nd=d;ne=e;}});
            if(ne&&nd<34){tracer(new THREE.Vector3(a.x,1.5,a.z),
              new THREE.Vector3(ne.x,1.4,ne.z),0x22C55E);ne.hp-=9;
              if(ne.hp<=0){scene.remove(ne.mesh);
                enemies=enemies.filter(e=>e!==ne);kills++;showHud();}}}
        });
        particles401.rotation.y+=dt*0.02;
        // Loot pickup.
        pickups = pickups.filter(p => {
          p.mesh.rotation.y += dt * 2;
          p.mesh.position.y = 0.8 + Math.sin(elapsed * 3 + p.x) * 0.18;
          if (Math.hypot(px - p.x, pz - p.z) > 1.7) return true;
          scene.remove(p.mesh);
          if (p.mesh.userData.beam403) scene.remove(p.mesh.userData.beam403);
          feed403.textContent = "Loot: " + p.kind; feed403.classList.add("show403");
          setTimeout(() => feed403.classList.remove("show403"), 1600);
          if (p.kind === "health") hp = Math.min(100, hp + 40);
          else if (p.kind === "armor") armor401 = Math.min(75, armor401 + 50);
          else if (p.kind === "ammo") {
            owned.forEach(id => { reserve[id] = (reserve[id] || 0) +
              BOTIXA_WEAPONS[id].mag; });
          } else {
            if (!owned.includes(p.kind)) owned.push(p.kind);
            ammo[p.kind] = BOTIXA_WEAPONS[p.kind].mag;
            reserve[p.kind] = (reserve[p.kind] || 0) +
              BOTIXA_WEAPONS[p.kind].mag * 2;
            gunId = p.kind;
          }
          showHud(); return false;
        });
        if (playing && enemies.length === 0) {
          if (wave >= 5) endGame(true);
          else { wave++; hp = Math.min(100, hp + 25); spawnWave(); }
        }
        if (playing && Math.floor(elapsed * 2) !== Math.floor((elapsed - dt) * 2))
          showHud();
      }
      for (let i = tracers.length - 1; i >= 0; i--) {
        tracers[i].t -= dt;
        if (tracers[i].t <= 0) { scene.remove(tracers[i].line);
          tracers.splice(i, 1); }
      }
      { const moving403 = playing && (Math.abs(joyVec.x) + Math.abs(joyVec.y) > .12 ||
          keys["w"] || keys["a"] || keys["s"] || keys["d"]);
        setAnim403(player, firing ? "1H_Ranged_Shooting"
          : moving403 ? "Running_A" : playing ? "1H_Ranged_Aiming" : "Idle");
        if (player.userData.anim403) player.userData.anim403.mixer.update(dt);
        enemies.forEach(e => { setAnim403(e.mesh, "Running_A");
          if (e.mesh.userData.anim403) e.mesh.userData.anim403.mixer.update(dt); });
        allies.forEach(a => { setAnim403(a.mesh, "Running_A");
          if (a.mesh.userData.anim403) a.mesh.userData.anim403.mixer.update(dt); }); }
      player.position.set(px, 0, pz);
      player.rotation.y = yaw + Math.PI;
      const camD = 8.8; // visual403 closer premium framing
      camera.position.set(
        px + Math.sin(yaw) * camD * Math.cos(pitch),
        2.2 + Math.sin(pitch) * camD,
        pz + Math.cos(yaw) * camD * Math.cos(pitch));
      camera.lookAt(px - Math.sin(yaw) * 6, 1.6, pz - Math.cos(yaw) * 6);
      renderer.render(scene, camera);
    }
    raf = requestAnimationFrame(step);
    const cleanup = () => {
      dead = true; cancelAnimationFrame(raf);
      window.removeEventListener("keydown", kd);
      window.removeEventListener("keyup", ku);
      window.removeEventListener("resize", resize);
      renderer.dispose();
      if (wrap.parentNode) wrap.parentNode.removeChild(wrap);
    };
    cleanup._botixa = { state: () => ({ playing, hp, wave, kills,
      enemies: enemies.length, gunId, owned: owned.slice(), wallet,
      zone: botixaZoneR(elapsed), gfxTier: gfxTier400, mode: mode401, allies: allies.length, armor: armor401,
      gfx400: ["hdri-sky","noise","normal","roughness","ao",
        "soft-shadow","reflection","motion-blur","color-grade"] }),
      startRun, shoot: () => shoot(performance.now()) };
    return cleanup;
  }
});


(function buildGrid() {
  const grid = $("game-grid");
  GameRegistry.forEach(g => {
    const card = document.createElement("button");
    card.className = "game-card";
    const ic = document.createElement("div");
    ic.className = "g-icon";
    ic.innerHTML = g.icon;
    const nm = document.createElement("div");
    nm.className = "g-name";
    nm.textContent = g.name;
    const ds = document.createElement("div");
    ds.className = "g-desc";
    ds.textContent = g.desc;
    const pl = document.createElement("span");
    pl.className = "g-play";
    pl.innerHTML = '<svg class="ic" aria-hidden="true"><use href="#ic-play"/></svg> Play';
    const sc = document.createElement("div");
    sc.className = "gqp-scene";
    sc.innerHTML = GQP_SCENES[g.id] || "";
    card.append(ic, nm, ds, pl, sc);
    card.onclick = () => openGame(g.id);
    grid.appendChild(card);
  });
  $("game-back").onclick = () => showView("games");
})();

// --------------------------------------------- Phase 37: the Games lamp --
// Owner: the Games section opens in darkness with only a lamp
// visible and a rope hanging beside it — pull the rope, the light
// comes on, and only then do the games appear. Once lit it stays
// lit for the rest of the session; a fresh app launch starts
// dark again.
(function () {
  const dark = document.getElementById("games-dark");
  if (!dark) return;
  const grid = document.getElementById("game-grid");
  if (sessionStorage.getItem("nx_games_lit") === "1") {
    dark.hidden = true;
    return;
  }
  if (grid) grid.style.visibility = "hidden";
  const rope = document.getElementById("pull-rope");
  let startY = null;
  let dy = 0;
  function lightOn() {
    if (dark.classList.contains("lit")) return;
    dark.classList.add("lit");
    sessionStorage.setItem("nx_games_lit", "1");
    setTimeout(() => { dark.style.opacity = "0"; }, 600);
    setTimeout(() => {
      dark.hidden = true;
      if (grid) grid.style.visibility = "";
    }, 950);
  }
  rope.addEventListener("pointerdown", e => {
    startY = e.clientY;
    dy = 0;
    rope.style.transition = "none";
    try { rope.setPointerCapture(e.pointerId); } catch (err) {}
    e.preventDefault();
  });
  rope.addEventListener("pointermove", e => {
    if (startY === null) return;
    dy = Math.max(0, Math.min(64, e.clientY - startY));
    rope.style.transform = "translateY(" + dy + "px)";
  });
  function release() {
    if (startY === null) return;
    const pulled = dy;
    startY = null;
    rope.style.transition =
      "transform .35s cubic-bezier(.2, 2.2, .4, 1)";
    rope.style.transform = "";
    if (pulled > 30) lightOn();
  }
  rope.addEventListener("pointerup", release);
  rope.addEventListener("pointercancel", release);
  rope.addEventListener("click", lightOn);
})();

/* Phase 393 games graphics pack (ONE phase): HDRI-style
   procedural equirect sky env, seeded procedural noise,
   normal + roughness maps, baked AO gradient, PCF soft
   shadow, env reflection, speed motion-blur overlay,
   cinematic ACES tone grade. Governor: FPS tier in
   gfx363MakeFx already drops effects; all helpers fail
   soft to null so games always run. */
function gfx393NoiseTex(size, seed, base, vary) {
  try {
    let s = seed || 393;
    const rnd = () => (s = (s * 1103515245 + 12345) & 0x7fffffff) / 0x7fffffff;
    const cv = document.createElement("canvas");
    cv.width = cv.height = size || 256;
    const g = cv.getContext("2d");
    g.fillStyle = base || "#808080"; g.fillRect(0, 0, cv.width, cv.height);
    for (let o = 0; o < 4; o++) {
      const cell = Math.max(4, cv.width >> (o + 2));
      for (let y = 0; y < cv.height; y += cell)
        for (let x = 0; x < cv.width; x += cell) {
          const v = Math.floor((rnd() - .5) * (vary || 60));
          g.fillStyle = "rgba(" + (128 + v) + "," + (128 + v) + "," + (128 + v) + ",.35)";
          g.fillRect(x, y, cell, cell);
        }
    }
    const t = new THREE.CanvasTexture(cv);
    t.wrapS = t.wrapT = THREE.RepeatWrapping;
    return t;
  } catch (e) { return null; }
}
function gfx393NormalTex(size, seed) {
  try {
    const h = gfx393NoiseTex(size, seed, "#808080", 90);
    if (!h) return null;
    const src = h.image, cv = document.createElement("canvas");
    cv.width = cv.height = src.width;
    const sg = src.getContext("2d"), dg = cv.getContext("2d");
    const sd = sg.getImageData(0, 0, src.width, src.height);
    const dd = dg.createImageData(src.width, src.height);
    const at = (x, y) => sd.data[(((y + src.height) % src.height) * src.width +
      ((x + src.width) % src.width)) * 4];
    for (let y = 0; y < src.height; y++)
      for (let x = 0; x < src.width; x++) {
        const dx = (at(x + 1, y) - at(x - 1, y)) / 255;
        const dy = (at(x, y + 1) - at(x, y - 1)) / 255;
        const i = (y * src.width + x) * 4;
        dd.data[i] = 128 - dx * 127; dd.data[i + 1] = 128 - dy * 127;
        dd.data[i + 2] = 255; dd.data[i + 3] = 255;
      }
    dg.putImageData(dd, 0, 0);
    const t = new THREE.CanvasTexture(cv);
    t.wrapS = t.wrapT = THREE.RepeatWrapping;
    return t;
  } catch (e) { return null; }
}
function gfx393SkyEnv(renderer, night) {
  try {
    const cv = document.createElement("canvas");
    cv.width = 512; cv.height = 256;
    const g = cv.getContext("2d");
    const gr = g.createLinearGradient(0, 0, 0, 256);
    if (night) { gr.addColorStop(0, "#0B1E3F"); gr.addColorStop(.55, "#274B73"); gr.addColorStop(1, "#101820"); }
    else { gr.addColorStop(0, "#7FC8F8"); gr.addColorStop(.5, "#DFF3FF"); gr.addColorStop(.72, "#FFF6E9"); gr.addColorStop(1, "#6B7A5E"); }
    g.fillStyle = gr; g.fillRect(0, 0, 512, 256);
    const sun = g.createRadialGradient(360, 70, 4, 360, 70, 90);
    sun.addColorStop(0, "rgba(255,255,240,1)");
    sun.addColorStop(1, "rgba(255,240,200,0)");
    g.fillStyle = sun; g.fillRect(0, 0, 512, 256);
    const tex = new THREE.CanvasTexture(cv);
    tex.mapping = THREE.EquirectangularReflectionMapping;
    if (THREE.PMREMGenerator && renderer) {
      const pm = new THREE.PMREMGenerator(renderer);
      const env = pm.fromEquirectangular(tex).texture;
      pm.dispose(); return env;
    }
    return tex;
  } catch (e) { return null; }
}
function gfx393Grade(renderer) {
  try {
    if (THREE.ACESFilmicToneMapping !== undefined)
      renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.08;
    renderer.shadowMap.enabled = true;
    if (THREE.PCFSoftShadowMap !== undefined)
      renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  } catch (e) {}
}
globalThis.gfx393 = { noise: gfx393NoiseTex, normal: gfx393NormalTex,
  sky: gfx393SkyEnv, grade: gfx393Grade,
  rough: (s, seed) => gfx393NoiseTex(s, seed, "#9a9a9a", 70),
  ao: "baked-gradient", reflection: "env-map",
  motionBlur: "speed-overlay-governor" };
