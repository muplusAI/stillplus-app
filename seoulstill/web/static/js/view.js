// 사진 정보 보기 — 오른쪽 패널의 '사진 정보' 탭과 크게 보기 창이 같이 쓴다. 파일에 들어 있는 EXIF 를 보여 주기만 한다.
// 크게 보기 — 1단계 더블클릭 · 돋보기 · Space. ← → 로 넘기고, 사진을 클릭하면 실제 크기(100%).
"use strict";

const PhotoInfo = {
  /** rows 가 비면 폴더 전체. 아직 파일에 안 쓴 값은 아래 줄에 '→ 새 값' 으로. 돌려주는 값 = 안 쓴 값이 있는 사진 수 */
  async render(box, rows) {
    const my = (box._seq = (box._seq || 0) + 1);
    const j = await api("photo_info", { rows }, { quiet: true });
    if (my !== box._seq || !j.groups) return null;
    box.textContent = "";
    if (j.empty) box.append(el("p", "pinote", rows.length === 1 ? T("이 사진에는 아직 촬영 정보가 없어요") : T("아직 촬영 정보가 없는 사진들이에요")));
    for (const g of j.groups) {
      if (!g.rows.length) continue;
      box.append(el("h3", "isec", g.title));
      const dl = el("dl", "pinfo");
      for (const r of g.rows) {
        const dd = el("dd");
        if (r.stars) for (let i = 0; i < r.stars; i++) dd.append(icon("star", "f sm"));
        else dd.append(el("span", r.val ? (r.multi ? "multi" : "") : "none", r.val || "—"));
        if (r.tip) dd.title = r.tip;
        if (r.new != null) dd.append(el("span", "new", "→ " + r.new));
        dl.append(el("dt", "", r.label), dd);
      }
      box.append(dl);
    }
    if (j.pending) box.append(el("p", "pinote new", T("→ 표시는 넣었지만 아직 파일에 쓰지 않은 값이에요")));
    return j.pending;
  },
};

const Viewer = (() => {
  let i = 0, zoom = false, info = true, drag = null, moved = false;
  try { info = localStorage.getItem("ss.viewinfo") !== "0"; } catch (e) { /* 기본값 */ }
  const E = () => App.pages[0], photos = () => E().photos || [];
  const isOpen = () => $("viewDlg").open;
  const ver = (p) => p.v + p.name;

  function show(k) {
    const ps = photos(); if (!ps.length) return;
    i = (k + ps.length) % ps.length; zoom = false;
    const p = ps[i], img = $("vwImg"), st = $("vwStage");
    st.classList.remove("zoom"); img.style.width = ""; st.scrollTo(0, 0);
    $("vwName").textContent = p.name + (p.ex ? "  " + T("(제외)") : "");
    $("vwCount").textContent = `${i + 1} / ${ps.length}`;
    $("vwErr").hidden = true;
    // 작은 그림을 먼저 보이고, 큰 그림이 준비되면 바꾼다
    const big = new Image(), at = i;
    img.src = thumbUrl(i, 400, ver(p));
    big.onload = () => { if (isOpen() && at === i && !zoom) img.src = big.src; };
    big.onerror = () => { if (at === i) $("vwErr").hidden = false; };
    big.src = thumbUrl(i, 2400, ver(p));
    const nx = ps[(i + 1) % ps.length]; new Image().src = thumbUrl((i + 1) % ps.length, 2400, ver(nx));
    $("vwPrev").disabled = $("vwNext").disabled = ps.length < 2;
    label();
    E().pick(i);                                  // 닫으면 보던 사진이 골라져 있게
    if (info) PhotoInfo.render($("vwInfo"), [i]);
  }
  function label() { $("vwZoom").querySelector(".lb").textContent = zoom ? T("화면에 맞추기") : T("실제 크기"); }
  function toggleZoom(e) {
    const img = $("vwImg"), st = $("vwStage"), r = img.getBoundingClientRect();
    const fx = e ? (e.clientX - r.left) / r.width : 0.5, fy = e ? (e.clientY - r.top) / r.height : 0.5;
    zoom = !zoom; label();
    if (!zoom) { st.classList.remove("zoom"); img.style.width = ""; return; }
    const at = i, full = new Image();
    App.status(T("원본을 불러오는 중…"), "keep");
    full.onload = () => {
      App.status("");
      if (!isOpen() || at !== i || !zoom) return;
      img.src = full.src; img.style.width = full.naturalWidth / (window.devicePixelRatio || 1) + "px"; st.classList.add("zoom");
      const s = st.getBoundingClientRect(), b = img.getBoundingClientRect();
      st.scrollTo(b.width * fx - s.width / 2, b.height * fy - s.height / 2);
    };
    full.onerror = () => { zoom = false; label(); App.status(T("원본을 열지 못했어요"), "bad"); };
    full.src = imgUrl(`/full/${i}`, 0, ver(photos()[i]));
  }
  function setInfo(on) {
    info = on; $("viewDlg").classList.toggle("noinfo", !on); $("vwInfoBtn").setAttribute("aria-pressed", String(on));
    try { localStorage.setItem("ss.viewinfo", on ? "1" : "0"); } catch (e) { /* 저장 못 해도 됨 */ }
    if (on && isOpen()) PhotoInfo.render($("vwInfo"), [i]);
  }
  function open(k) {
    if (!photos().length) return;
    modal($("viewDlg")); setInfo(info); show(k ?? (E().sel || [])[0] ?? 0);
  }
  App.inits.push(() => {
    const d = $("viewDlg"), st = $("vwStage");
    $("vwPrev").onclick = () => show(i - 1); $("vwNext").onclick = () => show(i + 1);
    $("vwZoom").onclick = () => toggleZoom(); $("vwInfoBtn").onclick = () => setInfo(!info);
    $("vwEdit").onclick = () => { d.close(); ValueDlg.open(); };
    d.addEventListener("close", () => { $("vwImg").removeAttribute("src"); const c = $("grid").children[i]; if (c && App.step === 0) c.scrollIntoView({ block: "nearest" }); });
    d.addEventListener("keydown", (e) => {
      const k = e.key;
      if (k === "ArrowLeft") show(i - 1);
      else if (k === "ArrowRight") show(i + 1);
      else if (k === " ") d.close();
      else if (k === "z" && !e.ctrlKey && !e.metaKey) toggleZoom();
      else if (k === "i") setInfo(!info);
      else return;
      e.preventDefault();
    });
    // 클릭 = 100% ↔ 맞추기, 100% 일 때 끌면 움직이기
    st.addEventListener("pointerdown", (e) => { moved = false; if (zoom && e.button === 0) { drag = [e.clientX, e.clientY, st.scrollLeft, st.scrollTop]; st.setPointerCapture(e.pointerId); } });
    st.addEventListener("pointermove", (e) => { if (!drag) return; const dx = e.clientX - drag[0], dy = e.clientY - drag[1]; if (Math.abs(dx) + Math.abs(dy) > 4) moved = true; st.scrollTo(drag[2] - dx, drag[3] - dy); });
    st.addEventListener("pointerup", () => { drag = null; }); st.addEventListener("pointercancel", () => { drag = null; });
    st.addEventListener("click", (e) => { if (moved) { moved = false; return; } if (zoom || e.target === $("vwImg")) toggleZoom(e); });
    $("vwImg").draggable = false;
  });
  return { open, isOpen };
})();
