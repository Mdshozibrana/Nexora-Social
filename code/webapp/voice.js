// Phase 351: DM voice-note preview (lazy module, app.js
// ceiling-safe). Stopping a recording no longer auto-sends it:
// the member hears it first, then taps Send voice message or
// Cancel. Uses app.js globals (fmtDur, sendVoiceNote, setStatus),
// like daily.js/wizard.js. If this file fails to load, app.js
// falls back to the old direct send so the message still lands.
(function () {
  let root = null;   // sheet element while open
  let url = null;    // object URL of the recording

  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }
  function close() {
    if (url) { try { URL.revokeObjectURL(url); } catch (e) {} }
    url = null;
    if (root) root.remove();
    root = null;
  }

  function preview(chunks, mime, secs) {
    close();
    const blob = new Blob(chunks, { type: mime || "audio/webm" });
    url = URL.createObjectURL(blob);
    root = el("div", "nxv-back");
    root.setAttribute("role", "dialog");
    root.setAttribute("aria-label", "Voice message preview");
    const sheet = el("div", "nxv-sheet");
    sheet.appendChild(el("div", "nxv-title", "Voice message"));
    sheet.appendChild(el("p", "nxv-hint",
      "Listen first — send it, or cancel and record again."));

    const row = el("div", "nxv-row");
    const play = el("button", "nxv-play", "▶");
    play.type = "button";
    play.title = "Play preview";
    play.setAttribute("aria-label", "Play preview");
    const track = el("div", "nxv-track");
    const fill = el("div", "nxv-fill");
    track.appendChild(fill);
    const dur = el("span", "nxv-dur", fmtDur(secs));
    const audio = document.createElement("audio");
    audio.src = url;
    audio.preload = "metadata";
    play.onclick = () => {
      if (audio.paused) {
        audio.play().catch(() =>
          setStatus("Could not play this recording."));
      } else audio.pause();
    };
    audio.addEventListener("play", () => {
      play.textContent = "⏸";
      play.setAttribute("aria-label", "Pause preview");
    });
    audio.addEventListener("pause", () => {
      play.textContent = "▶";
      play.setAttribute("aria-label", "Play preview");
    });
    audio.addEventListener("ended", () => {
      play.textContent = "▶";
      fill.style.width = "0%";
      dur.textContent = fmtDur(secs);
    });
    audio.addEventListener("timeupdate", () => {
      const total = audio.duration && isFinite(audio.duration)
        ? audio.duration : secs;
      if (total) {
        fill.style.width =
          Math.min(100, audio.currentTime / total * 100) + "%";
        dur.textContent = fmtDur(audio.currentTime) +
          " / " + fmtDur(total);
      }
    });
    row.append(play, track, dur);
    sheet.appendChild(row);

    const foot = el("div", "nxv-foot");
    const cancel = el("button", "nxv-cancel", "Cancel");
    cancel.type = "button";
    cancel.onclick = () => {
      audio.pause();
      close();
      setStatus("Voice message cancelled.");
    };
    const send = el("button", "nxv-send", "Send voice message");
    send.type = "button";
    send.onclick = () => {
      audio.pause();
      close();
      sendVoiceNote(chunks, mime, secs);
    };
    foot.append(cancel, send);
    sheet.appendChild(foot);
    root.appendChild(sheet);
    // Tap outside the sheet = cancel, same as the Cancel button.
    root.onclick = e => { if (e.target === root) cancel.onclick(); };
    document.body.appendChild(root);
    send.focus();
  }

  window.nxVoice351 = { preview };
})();
