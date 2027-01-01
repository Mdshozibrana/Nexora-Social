// Phase 375 custom sidebar + groups (lazy).
async function loadSidebar375() {
  const box = $("gb-custom375");
  if (!box) return;
  let items = [];
  try {
    const r = await api("/sidebar-items");
    items = (r && r.items) || [];
  } catch (e) { return; }
  box.innerHTML = "";
  if (!items.length) return;
  const head = document.createElement("div");
  head.className = "gb-sec"; head.textContent = "MORE";
  box.appendChild(head);
  let open = {};
  try { open = JSON.parse(
    localStorage.getItem("nx_sb375_open") || "{}"); } catch (e) {}
  const mk = (it) => {
    const b = document.createElement("button");
    b.className = "gb-item sb375-item";
    b.innerHTML = '<span class="gb-ic"><svg class="ic" '
      + 'aria-hidden="true"><use href="#ic-' + esc375(it.icon)
      + '"/></svg></span><span class="gb-label">'
      + esc375(it.name) + "</span>";
    b.onclick = () => {
      if (it.kind === "link") {
        window.open(it.target, "_blank", "noopener");
      } else if (typeof showView === "function") showView(it.target);
    };
    return b;
  };
  const groups = {};
  items.forEach(it => {
    if (it.group) (groups[it.group] = groups[it.group] || [])
      .push(it);
    else box.appendChild(mk(it));
  });
  Object.keys(groups).forEach(g => {
    const wrap = document.createElement("div");
    wrap.className = "sb375-group";
    const btn = document.createElement("button");
    btn.className = "gb-item sb375-group-btn";
    btn.setAttribute("aria-expanded", open[g] ? "true" : "false");
    btn.innerHTML = '<span class="gb-ic"><svg class="ic" '
      + 'aria-hidden="true"><use href="#ic-folder"/></svg></span>'
      + '<span class="gb-label">' + esc375(g) + "</span>"
      + '<span class="sb375-chev">›</span>';
    const body = document.createElement("div");
    body.className = "sb375-group-body";
    groups[g].forEach(it => body.appendChild(mk(it)));
    const apply = () => {
      body.style.maxHeight = open[g]
        ? body.scrollHeight + "px" : "0px";
      wrap.classList.toggle("open", !!open[g]);
      btn.setAttribute("aria-expanded",
        open[g] ? "true" : "false");
    };
    btn.onclick = () => {
      open[g] = !open[g];
      try { localStorage.setItem("nx_sb375_open",
        JSON.stringify(open)); } catch (e) {}
      apply();
    };
    wrap.appendChild(btn); wrap.appendChild(body);
    box.appendChild(wrap);
    requestAnimationFrame(apply);
  });
}
setTimeout(loadSidebar375, 900);

// Phase 378: Main/Library/Account groups — items hidden
// inside each group; tap group header expands, tap again
// collapses; smooth, remembered. Nothing removed.
function groupSidebar378() {
  const bar = $("glassbar");
  if (!bar || bar.dataset.grouped378) return;
  bar.dataset.grouped378 = "1";
  let open = {};
  try { open = JSON.parse(
    localStorage.getItem("nx_sb378_open") || "{}"); }
  catch (e) {}
  bar.querySelectorAll(":scope > .gb-sec").forEach(sec => {
    const name = (sec.textContent || "").trim();
    const body = document.createElement("div");
    body.className = "gb-group378";
    let n = sec.nextSibling;
    while (n && !(n.nodeType === 1 &&
        (n.classList.contains("gb-sec") ||
         n.classList.contains("gb-foot") ||
         n.id === "gb-custom375"))) {
      const next = n.nextSibling;
      body.appendChild(n); n = next;
    }
    sec.after(body);
    sec.classList.add("gb-group-head378");
    const _icons398 = {MAIN:"⌂", LIBRARY:"▦", ACCOUNT:"◉"};
    const _tile = document.createElement("span");
    _tile.className = "gb-tile398";
    _tile.textContent = _icons398[name] || "▦";
    const _sub = document.createElement("span");
    _sub.className = "gb-sub398";
    _sub.textContent = body.querySelectorAll(".gb-item").length
      + " items hidden";
    sec.prepend(_tile); sec.appendChild(_sub);
    sec.setAttribute("role", "button");
    sec.setAttribute("tabindex", "0");
    const chev = document.createElement("span");
    chev.className = "gb-chev378"; chev.textContent = "›";
    sec.appendChild(chev);
    const set = (v) => {
      sec.setAttribute("aria-expanded", v ? "true" : "false");
      body.style.maxHeight = v ? body.scrollHeight + "px" : "0px";
      body.classList.toggle("open378", !!v);
      open[name] = !!v;
      try { localStorage.setItem("nx_sb378_open",
        JSON.stringify(open)); } catch (e) {}
    };
    set(!!open[name]);
    sec.onclick = () =>
      set(sec.getAttribute("aria-expanded") !== "true");
    sec.onkeydown = (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault(); sec.onclick(); } };
  });
}
window.groupSidebar378 = groupSidebar378;
