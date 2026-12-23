// Phase 348: multi-step posting wizard (lazy module,
// app.js ceiling-safe). Owner Dec 23: step 1 select photo/video,
// Next -> step 2 caption (optional), Next -> step 3 category,
// then Post. Staging upload starts the moment media is picked
// (POST /posts/upload-media, no post yet), so by the Post tap
// the media is already uploaded; if it is still running, Post
// shows progress and publishes automatically when staging lands.
// Uses app.js globals (composer state, api, apiFormProgress,
// shrinkForUpload, openStudio), like daily.js/studio.js.
(function () {
  const CATS = ["General", "Nature", "Travel", "Food", "Tech",
    "Games", "Sports", "Music", "Comedy", "Education",
    "Business", "Other"];
  let S = null;      // wizard state for the current pick
  let root = null;   // sheet element while open

  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }
  function isVideo(f) {
    const t = (f.type || "").toLowerCase();
    const ext = (f.name || "").split(".").pop().toLowerCase();
    return t.startsWith("video") ||
      ["mp4", "mov", "webm", "mkv", "3gp", "avi", "m4v"]
        .includes(ext);
  }

  // ---- background staging -------------------------------------
  function startStaging() {
    if (!S || S.stageState === "running" ||
        S.stageState === "done") return S && S.stagePromise;
    S.stageState = "running";
    S.stageError = "";
    S.staged = [];
    paintStage();
    S.stagePromise = (async () => {
      const files = S.files;
      for (let i = 0; i < files.length; i++) {
        const form = new FormData();
        form.append("file", await shrinkForUpload(files[i]));
        const r = await apiFormProgress(
          "/posts/upload-media", form, (pct, stage) => {
            if (!S) return;
            if (stage === "retry")
              S.stageLabel = "Connection cut — retrying…";
            else if (stage === "posting" || pct === null)
              S.stageLabel = files.length > 1
                ? "Uploading photo " + (i + 1) + "/" +
                  files.length + "…"
                : "Finishing upload…";
            else {
              S.stagePct = Math.round(
                (i + pct / 100) / files.length * 100);
              S.stageLabel = "Uploading in background… " +
                S.stagePct + "%";
            }
            paintStage();
          }, S.stageIds[i]);
        S.staged.push(r);
      }
      S.stageState = "done";
      S.stagePct = 100;
      S.stageLabel = "Uploaded ✓ — ready to post";
      paintStage();
      return S.staged;
    })();
    S.stagePromise.catch(e => {
      if (!S) return;
      S.stageState = "failed";
      S.stageError = (e && e.message) ||
        "Upload failed — tap Retry";
      S.stageLabel = "Upload failed";
      paintStage();
    });
    return S.stagePromise;
  }
  function retryStaging() {
    if (!S) return;
    // Phase 349: retry restages the SAME attachment with fresh
    // upload ids (a reused id could poll the old failed state)
    // and clears the shown error.
    S.stageState = "idle"; S.stageError = ""; S.error = "";
    S.stageIds = S.files.map(() => newUploadId());
    S.publishId = newUploadId();
    render();
    startStaging();
  }

  // ---- sheet ---------------------------------------------------
  function close() {
    // Close returns to the composer with attachment + caption
    // intact; staging keeps running in the background.
    if (S && root) {
      const ta = root.querySelector(".nxw-caption");
      if (ta) S.caption = ta.value;
      $("composer-text").value = S.caption;
    }
    if (root) { root.remove(); root = null; }
  }
  function reset() { S = null; if (root) { root.remove(); root = null; } }

  function paintStage() {
    if (!root || !S) return;
    const lab = root.querySelector(".nxw-stage-label");
    const fill = root.querySelector(".nxw-stage-fill");
    const retry = root.querySelector(".nxw-stage-retry");
    if (lab) lab.textContent = S.stageState === "failed"
      ? S.stageError : S.stageLabel;
    if (fill) fill.style.width =
      (S.stageState === "done" ? 100 : S.stagePct || 0) + "%";
    if (retry) retry.hidden = S.stageState !== "failed";
    const post = root.querySelector(".nxw-post");
    if (post && S.publishing)
      post.textContent = S.stageState === "done"
        ? "Posting…" : "Uploading… " + (S.stagePct || 0) + "%";
  }

  function preview(box) {
    box.innerHTML = "";
    S.files.forEach(f => {
      let url = "";
      try { url = URL.createObjectURL(f); } catch (e) {}
      if (isVideo(f)) {
        const v = el("video", "nxw-media");
        v.src = url; v.controls = true; v.playsInline = true;
        v.preload = "metadata";
        box.appendChild(v);
      } else {
        const img = el("img", "nxw-media");
        img.src = url; img.alt = f.name || "Photo";
        box.appendChild(img);
      }
    });
    const meta = el("p", "nxw-meta", S.files.length > 1
      ? S.files.length + " photos"
      : (S.files[0].name || (isVideo(S.files[0])
          ? "Video" : "Photo")));
    box.appendChild(meta);
    if (S.files.length === 1 && !isVideo(S.files[0])) {
      const ed = el("button", "btn nxw-edit", "✏️ Edit photo");
      ed.type = "button";
      ed.onclick = () => openStudio(() => {
        // Edited file replaces the pick: restage from scratch.
        const files = composerFiles;
        S.files = files.slice();
        S.key = composerUploadId;
        S.stageIds = files.map(() => newUploadId());
        S.stageState = "idle"; S.stagePct = 0;
        S.publishId = newUploadId();
        render();
        startStaging();
      });
      box.appendChild(ed);
    }
  }

  function render() {
    if (!root || !S) return;
    root.innerHTML = "";
    const card = el("div", "nxw-card");
    const head = el("div", "nxw-head");
    const titles = ["", "Add photo or video", "Add a caption",
                    "Pick a category"];
    head.appendChild(el("span", "nxw-title", titles[S.step]));
    const x = el("button", "nxw-x", "✕");
    x.type = "button"; x.title = "Close";
    x.setAttribute("aria-label", "Close");
    x.onclick = close;
    head.appendChild(x);
    card.appendChild(head);
    const dots = el("div", "nxw-steps");
    [1, 2, 3].forEach(n => {
      const d = el("span", "nxw-dot" +
        (n === S.step ? " on" : n < S.step ? " done" : ""),
        String(n));
      dots.appendChild(d);
      if (n < 3) dots.appendChild(el("span", "nxw-line"));
    });
    card.appendChild(dots);
    const body = el("div", "nxw-body");
    if (S.step === 1) preview(body);
    if (S.step === 2) {
      const ta = el("textarea", "nxw-caption");
      ta.rows = 4; ta.maxLength = 2000;
      ta.placeholder = "Write a caption… (optional)";
      ta.value = S.caption;
      ta.oninput = () => { S.caption = ta.value; };
      body.appendChild(ta);
      body.appendChild(el("p", "nxw-meta",
        "Caption is optional — you can post without one."));
    }
    if (S.step === 3) {
      const grid = el("div", "nxw-cats");
      CATS.forEach(c => {
        const b = el("button", "nxw-cat" +
          (S.category === c ? " on" : ""), c);
        b.type = "button";
        b.setAttribute("aria-pressed",
                       S.category === c ? "true" : "false");
        b.onclick = () => { S.category = c; render(); };
        grid.appendChild(b);
      });
      body.appendChild(grid);
      body.appendChild(el("p", "nxw-meta",
        "Category: " + S.category));
    }
    card.appendChild(body);
    // Background-upload progress: small, never blocks Next.
    const stage = el("div", "nxw-stage");
    const bar = el("div", "nxw-stage-bar");
    bar.appendChild(el("div", "nxw-stage-fill"));
    stage.appendChild(bar);
    stage.appendChild(el("span", "nxw-stage-label",
                         S.stageLabel));
    const retry = el("button", "nxw-stage-retry", "↻ Retry");
    retry.type = "button";
    retry.hidden = S.stageState !== "failed";
    retry.onclick = retryStaging;
    stage.appendChild(retry);
    card.appendChild(stage);
    // Phase 349: staging failure already shows once in the
    // stage label (with Retry) — never render it twice.
    const err = el("p", "nxw-err",
      (S.error && S.error !== S.stageError) ? S.error : "");
    card.appendChild(err);
    const foot = el("div", "nxw-foot");
    if (S.step > 1) {
      const back = el("button", "btn nxw-back", "Back");
      back.type = "button";
      back.disabled = !!S.publishing;
      back.onclick = () => { S.step--; S.error = ""; render(); };
      foot.appendChild(back);
    }
    if (S.step < 3) {
      const next = el("button", "btn nxw-next", "Next");
      next.type = "button";
      next.onclick = () => { S.step++; S.error = ""; render(); };
      foot.appendChild(next);
    } else {
      const post = el("button", "btn nxw-post", "Post");
      post.type = "button";
      post.disabled = !!S.publishing;
      post.onclick = publish;
      foot.appendChild(post);
    }
    card.appendChild(foot);
    root.appendChild(card);
    paintStage();
  }

  async function publish() {
    if (!S || S.publishing) return;
    S.publishing = true; S.error = ""; render();
    try {
      // No obstacle: wait only for the background upload, with
      // the progress bar showing, then publish automatically.
      await startStaging();
      const poll = composerPoll();
      const body = { caption: (S.caption || "").trim(),
                     category: S.category };
      if (S.files.length > 1) {
        body.type = "photo";
        body.media_file_ids = S.staged.map(r => r.file_id);
      } else {
        body.type = S.staged[0].kind;
        body.media_file_id = S.staged[0].file_id;
      }
      await api("/posts", { method: "POST",
        headers: { "X-Upload-Id": S.publishId },
        body: JSON.stringify(body) });
      const hadPoll = !!poll;
      reset();
      upBar(100, "Posted ✓", "done");
      setTimeout(() => { $("composer-progress").hidden = true; }, 3000);
      composerFile = null; composerFiles = [];
      composerUploadId = null; $("composer-file").value = "";
      $("composer-text").value = ""; paintAttach();
      if (composerPollOn) {
        composerStatus(hadPoll
          ? "Posted without the poll — polls only go with text posts" : "");
        clearComposerPoll();
      }
      setTab("explore"); loadMe().catch(() => {});
    } catch (e) {
      if (S) {
        S.publishing = false;
        // Phase 349: a staging failure is already shown once
        // (stage label + Retry); only other errors go here.
        S.error = (S.stageState === "failed") ? "" :
          ((e && e.message) ||
           "Could not post — tap Post to try again");
        render();
      }
    }
  }

  function open() {
    const files = composerFiles;
    if (!files.length) return;
    const key = composerUploadId;
    if (!S || S.key !== key) {
      S = { key, files: files.slice(), step: 1,
            caption: $("composer-text").value || "", category: "General",
            stageState: "idle", stagePct: 0,
            stageLabel: "Uploading in background… 0%",
            stageError: "", staged: [], error: "",
            publishing: false,
            stageIds: files.map(() => newUploadId()),
            publishId: newUploadId() };
    } else {
      S.files = files.slice();
    }
    if (!root) {
      root = el("div", "nxw-sheet");
      root.setAttribute("role", "dialog");
      root.setAttribute("aria-label", "Create post");
      document.body.appendChild(root);
    }
    render();
    startStaging();
  }

  window.nxWizard348 = { open, reset, cats: CATS.slice() };
})();
