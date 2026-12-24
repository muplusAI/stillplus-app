/* 값 고치기 창 — 선택한 사진의 사진별 값 (v6). 예전 오른쪽 '선택 사진' 탭(#photoBox)을 큰 창으로 옮겨 쓴다.
   입력 · 저장 동작은 step1.js 그대로 (setField 가 선택한 모든 사진에 넣음). */
const ValueDlg = (() => {
  let mounted = false, anchor = 0;
  function mount() {
    if (mounted) return;
    mounted = true;
    $("editMid").append($("photoBox")); $("photoBox").hidden = false;
  }
  function refresh() {
    if (!$("editDlg").open) return;
    const E = App.pages[0], ps = E.photos || [], sel = E.sel || [];
    $("editN").textContent = T("{0}장 선택", sel.length);
    $("editPrev").hidden = $("editNext").hidden = sel.length !== 1 || ps.length < 2;
    const box = $("editList"); box.textContent = "";
    ps.forEach((p, i) => {
      const on = sel.includes(i);
      const b = el("button", "eitem" + (on ? " sel" : "") + (p.ex ? " ex" : "")); b.type = "button";
      b.setAttribute("role", "option"); b.setAttribute("aria-selected", String(on));
      const im = el("img"); im.src = thumbUrl(i, 160, p.v + p.name); im.alt = ""; im.loading = "lazy";
      const t = el("span", "et"); t.append(el("b", "", String(i + 1).padStart(2, "0")), el("span", "", p.name));
      b.append(im, t);
      b.onclick = (e) => {
        if (e.shiftKey) { const [a, z] = [Math.min(anchor, i), Math.max(anchor, i)]; E.select(Array.from({ length: z - a + 1 }, (_, k) => a + k)); return; }
        anchor = i;
        if ((e.ctrlKey || e.metaKey) && E.sel.length === 1 && E.sel[0] === i) return;      // 마지막 한 장은 남긴다 (창이 닫히지 않게)
        E.pick(i, e.ctrlKey || e.metaKey);
      };
      box.append(b);
    });
    if (!box._seen) { const cur = box.querySelector(".eitem.sel"); if (cur) cur.scrollIntoView({ block: "nearest" }); box._seen = true; }
  }
  // 이전 · 다음 사진 — 넣던 칸에 그대로 머문다 (조리개만 36장 연달아 넣을 때)
  function step(d) {
    const E = App.pages[0], n = (E.photos || []).length, sel = E.sel || [];
    if (sel.length !== 1 || n < 2) return;
    const act = document.activeElement, keep = act && act.closest("#photoBox") && /^(INPUT|TEXTAREA)$/.test(act.tagName) ? act : null;
    if (keep) keep.blur();                     // 넣던 값을 먼저 저장
    E.pick((sel[0] + d + n) % n);
    const cur = $("editList").querySelector(".eitem.sel"); if (cur) cur.scrollIntoView({ block: "nearest" });
    if (keep) { keep.focus(); keep.select(); }
  }
  function onKey(e) {
    if (e.isComposing) return;
    if (e.altKey && (e.key === "ArrowLeft" || e.key === "ArrowRight")) { e.preventDefault(); step(e.key === "ArrowLeft" ? -1 : 1); }
    else if (e.key === "Enter" && e.target.tagName === "INPUT") { e.preventDefault(); step(e.shiftKey ? -1 : 1); }
  }
  function open() {
    if (!(App.pages[0].sel || []).length) return;
    Viewer.close(true); mount(); anchor = App.pages[0].sel[0]; modal($("editDlg")); refresh(); PhotoInfo.render($("editSide"), App.pages[0].sel);
  }
  App.inits.push(() => {
    $("editBtn").onclick = open;
    $("pv").onclick = () => Viewer.open(null, null, true); $("pv").title = T("크게 보기");
    $("editPrev").onclick = () => step(-1); $("editNext").onclick = () => step(1);
    $("editDlg").addEventListener("keydown", onKey);
    $("editDlg").addEventListener("close", () => { $("editList")._seen = false; });
  });
  return { open, refresh, close() { if ($("editDlg").open) $("editDlg").close(); } };
})();
