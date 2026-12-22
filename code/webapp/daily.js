// Phase 346: Daily Challenge + Invite Friends (lazy module,
// app.js ceiling-safe). Uses globals from app.js: api, me,
// setStatus, showView, tg, chEl if present.
(function () {
  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }
  function inviteLink() {
    return "https://t.me/" + me.bot_username +
      "?start=ref_" + me.telegram_id;
  }
  function shareInvite() {
    const link = inviteLink();
    const url = "https://t.me/share/url?url=" +
      encodeURIComponent(link) + "&text=" + encodeURIComponent(
        "Join me on Nexora Social — posts, reels, games " +
        "and daily challenges!");
    if (tg && tg.openTelegramLink) tg.openTelegramLink(url);
    else window.open(url, "_blank");
  }
  function invite() {
    // Telegram share sheet with the referral link; copy as
    // the honest fallback path beside it.
    shareInvite();
    setStatus("Pick a friend to invite — you earn 20 points " +
      "when they join and post.");
  }
  function copyInvite() {
    if (navigator.clipboard)
      navigator.clipboard.writeText(inviteLink());
    setStatus("Invite link copied.");
  }
  async function render(box) {
    if (!box) return;
    try {
      const d = await api("/me/daily-challenge");
      box.innerHTML = "";
      const card = el("div", "card daily346-card");
      const top = el("div", "daily346-top");
      top.append(el("span", "daily346-icon", d.icon),
        el("span", "daily346-title",
          "Daily Challenge: " + d.title),
        el("span", "daily346-pts", "+" + d.points + " pts"));
      const bar = el("div", "daily346-bar");
      const fill = el("div", "daily346-fill");
      fill.style.width =
        Math.round(100 * d.progress / d.target) + "%";
      bar.appendChild(fill);
      const meta = el("div", "daily346-meta");
      meta.appendChild(el("span", "daily346-prog",
        d.progress + " / " + d.target +
        " · 🔥 " + d.streak + " day streak" +
        (d.best_streak > d.streak
          ? " · best " + d.best_streak : "")));
      const btn = el("button", "btn daily346-claim");
      btn.type = "button";
      if (d.claimed) {
        btn.textContent = "✓ Done today";
        btn.disabled = true;
      } else if (d.claimable) {
        btn.textContent = "Claim +" + d.points;
        btn.onclick = async () => {
          btn.disabled = true;
          try {
            const r = await api("/me/daily-challenge/claim",
              { method: "POST" });
            setStatus("Daily Challenge done! +" +
              r.points_awarded + " points. Balance: " +
              r.balance);
            render(box);
            if (typeof loadMe === "function")
              loadMe().catch(() => {});
          } catch (e) {
            btn.disabled = false;
            setStatus("Could not claim — try again.");
          }
        };
      } else {
        btn.textContent = d.go === "games"
          ? "Play now" : "Go";
        btn.onclick = () => showView(d.go);
      }
      meta.appendChild(btn);
      const inv = el("button", "btn daily346-invite",
        "Invite friends");
      inv.type = "button";
      inv.onclick = () => invite();
      const cp = el("button", "btn daily346-copy",
        "Copy invite link");
      cp.type = "button";
      cp.onclick = () => copyInvite();
      const acts = el("div", "daily346-meta");
      acts.append(inv, cp);
      card.append(top, bar, meta, acts);
      box.appendChild(card);
    } catch (e) {
      box.innerHTML = "";
      const card = el("div", "card daily346-card",
        "Daily Challenge could not load.");
      const retry = el("button", "btn daily346-claim",
        "Retry");
      retry.type = "button";
      retry.onclick = () => render(box);
      card.appendChild(retry);
      box.appendChild(card);
    }
  }
  window.nxDaily346 = { render, invite, copyInvite,
                        inviteLink };
})();
