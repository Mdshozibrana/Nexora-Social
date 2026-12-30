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
