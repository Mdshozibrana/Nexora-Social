
// Phase 376: Facebook import card in Settings (bot theme).
(function () {
  function build() {
    const box = document.getElementById("settings-box");
    if (!box || document.getElementById("fb376-card")) return;
    const card = document.createElement("div");
    card.id = "fb376-card"; card.className = "card fb376";
    card.innerHTML =
      "<h3>Import from Facebook</h3>"
      + "<p class='hint'>Upload your Facebook download exactly "
      + "as-is — the ZIP, or a JSON/HTML file from it. No "
      + "conversion or rename needed. Preview first, choose "
      + "what to import. Friends' names are preview only: "
      + "nobody is created or contacted.</p>"
      + "<input id='fb376-file' type='file' "
      + "accept='.zip,.json,.html,.htm'>"
      + "<button id='fb376-preview' type='button' class='wide'>"
      + "Preview what was found</button>"
      + "<div id='fb376-found'></div>"
      + "<label><input type='checkbox' id='fb376-cat-profile'> "
      + "Profile (bio/location, only if empty)</label>"
      + "<label><input type='checkbox' id='fb376-cat-posts' "
      + "checked> Posts (max 200, duplicates skipped)</label>"
      + "<label><input type='checkbox' id='fb376-cat-photos'> "
      + "Photos (max 20)</label>"
      + "<label><input type='checkbox' id='fb376-consent'> "
      + "This is my own Facebook data and I agree to import "
      + "the chosen parts into Nexora.</label>"
      + "<button id='fb376-import' type='button' class='wide'>"
      + "Import chosen</button>"
      + "<p class='hint' id='fb376-status'></p>";
    box.appendChild(card);
    const st = () => document.getElementById("fb376-status");
    const file = () => document.getElementById("fb376-file")
      .files[0];
    async function send(path, extra) {
      const fd = new FormData();
      fd.append("file", file());
      Object.keys(extra || {}).forEach(k => fd.append(k, extra[k]));
      const r = await fetch(path, { method: "POST",
        headers: { "X-Init-Data": initData }, body: fd });
      const j = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(j.detail || "Failed");
      return j;
    }
    document.getElementById("fb376-preview").onclick =
      async () => {
        if (!file()) { st().textContent = "Choose the file first."; return; }
        st().textContent = "Reading your Facebook download…";
        try {
          const j = await send("/me/facebook-import/preview");
          document.getElementById("fb376-found").innerHTML =
            "<p>Profile: " + esc375(j.profile.name || "—")
            + "</p><p>Posts found: " + j.posts_found
            + "</p><p>Photos found: " + j.photos_found
            + "</p><p>Friends (preview only): "
            + j.friends_found + "</p>"
            + (j.posts_sample || []).map(t =>
              "<p class='hint'>" + esc375(t) + "</p>").join("");
          st().textContent = j.note || "";
        } catch (e) { st().textContent = e.message; }
      };
    document.getElementById("fb376-import").onclick =
      async () => {
        if (!file()) { st().textContent = "Choose the file first."; return; }
        const cats = ["profile", "posts", "photos"].filter(c =>
          document.getElementById("fb376-cat-" + c).checked);
        st().textContent = "Importing…";
        try {
          const j = await send("/me/facebook-import", {
            categories: cats.join(","),
            consent: document.getElementById("fb376-consent")
              .checked ? "yes" : "" });
          st().textContent = "Done. Posts imported: "
            + j.posts_imported + ", duplicates skipped: "
            + j.posts_skipped_duplicate + ", photos: "
            + j.photos_imported + " (skipped "
            + j.photos_skipped + "), profile: "
            + (j.profile_updated.join(", ") || "unchanged") + ".";
        } catch (e) { st().textContent = e.message; }
      };
  }
  setInterval(build, 1500); build();
})();
