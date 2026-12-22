/* 홈 — 폴더 불러오기 + 최근 폴더 (카드 / 목록). 서버: api_recent · api_recent_remove (core/recent.py) */
const Home = (() => {
  let items = [], mode = "cards";
  try { mode = localStorage.getItem("ss.recent") || "cards"; } catch (e) { /* 기본값 */ }

  function ago(iso) {
    if (!iso) return "";
    const d = new Date(iso), now = new Date();
    const day = (x) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
    const n = Math.round((day(now) - day(d)) / 86400000);
    if (n <= 0) return T("오늘");
    if (n === 1) return T("어제");
    if (n < 7) return T("{0}일 전", n);
    return T("{0}월 {1}일", d.getMonth() + 1, d.getDate());
  }
  const summary = (it, keys) => keys.map((k) => it[k]).filter(Boolean).join(" · ");

  function thumbs(it) {
    const box = el("div", "rth");
    const src = it.thumbs || [];
    for (let k = 0; k < 3; k++) {
      if (src[k]) { const im = el("img"); im.src = src[k]; im.alt = ""; im.loading = "lazy"; box.append(im); }
      else box.append(el("i", "ph"));
    }
    box.append(el("span", "cnt", T("{0}장", it.count || 0)));
    return box;
  }
  function card(it) {
    const b = el("button", "rcard" + (it.missing ? " missing" : "")); b.type = "button"; b.title = it.path;
    const m = el("div", "m"); m.append(el("span", "", summary(it, ["camera", "film"]) || T("카메라 · 필름 정보 없음")), el("span", "faint", ago(it.when)));
    b.append(thumbs(it), el("b", "", it.name), el("span", "p", it.path), m);
    b.onclick = () => open(it);
    return b;
  }
  function row(it) {
    const b = el("button", "rrow" + (it.missing ? " missing" : "")); b.type = "button"; b.title = it.path;
    const im = el("span", "rimg"); if (it.thumbs && it.thumbs[0]) { const i = el("img"); i.src = it.thumbs[0]; i.alt = ""; im.append(i); }
    const nm = el("span", "nm"); nm.append(el("b", "", it.name), el("span", "p", it.path));
    b.append(im, nm, el("span", "mono", T("{0}장", it.count || 0)), el("span", "", summary(it, ["camera", "lens"])),
      el("span", "", it.film || ""), el("span", "faint", ago(it.when)), icon("chevron-right"));
    b.onclick = () => open(it);
    return b;
  }
  function render() {
    $("recentN").textContent = items.length ? String(items.length) : "";
    $("recentEmpty").hidden = !!items.length;
    $("recentCards").setAttribute("aria-pressed", String(mode === "cards"));
    $("recentList").setAttribute("aria-pressed", String(mode === "list"));
    const box = $("recent"); box.className = "recent " + mode; box.textContent = "";
    box.hidden = !items.length;
    if (mode === "list" && items.length) {
      const h = el("div", "rhead");
      for (const t of ["", T("이름 · 경로"), T("사진"), T("카메라 · 렌즈"), T("필름"), T("마지막 작업"), ""]) h.append(el("span", "", t));
      box.append(h);
    }
    for (const it of items) box.append(mode === "cards" ? card(it) : row(it));
  }
  async function open(it) {
    if (it.missing) {
      const j = await api("recent_remove", { path: it.path });
      items = j.items || []; render();
      App.status(T("폴더를 찾을 수 없어요 — 목록에서 뺐어요: {0}", it.path), "bad");
      return;
    }
    await App.openFolder(it.path);
  }
  function setMode(m) { mode = m; try { localStorage.setItem("ss.recent", m); } catch (e) { /* 저장 못 해도 됨 */ } render(); }

  App.inits.push(() => { $("recentCards").onclick = () => setMode("cards"); $("recentList").onclick = () => setMode("list"); });
  return {
    async load() { const j = await api("recent", {}, { quiet: true }); items = j.items || []; render(); },
    show() { App.go(0); $("work").hidden = true; $("empty").hidden = false; this.load(); },
    hide() { if (App.state && App.state.folder && !$("empty").hidden) { $("work").hidden = false; $("empty").hidden = true; } },
  };
})();
