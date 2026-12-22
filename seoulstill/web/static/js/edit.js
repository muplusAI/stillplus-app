/* 값 고치기 창 — 선택한 사진의 사진별 값 (v6). 예전 오른쪽 '선택 사진' 탭(#photoBox)을 큰 창으로 옮겨 쓴다.
   입력 · 저장 동작은 step1.js 그대로 (setField 가 선택한 모든 사진에 넣음). */
const ValueDlg = (() => {
  let mounted = false;
  function mount() {
    if (mounted) return;
    mounted = true;
    $("editMid").append($("photoBox")); $("photoBox").hidden = false;
    const info = $("infoBox"); $("editSide").append(info); info.open = true;
  }
  function refresh() {
    if (!$("editDlg").open) return;
    const E = App.pages[0], ps = E.photos || [], sel = E.sel || [];
    $("editN").textContent = T("{0}장 선택", sel.length);
    const box = $("editList"); box.textContent = "";
    ps.forEach((p, i) => {
      const on = sel.includes(i);
      const b = el("button", "eitem" + (on ? " sel" : "") + (p.ex ? " ex" : "")); b.type = "button";
      b.setAttribute("role", "option"); b.setAttribute("aria-selected", String(on));
      const im = el("img"); im.src = thumbUrl(i, 160, p.v + p.name); im.alt = ""; im.loading = "lazy";
      const t = el("span", "et"); t.append(el("b", "", String(i + 1).padStart(2, "0")), el("span", "", p.name));
      b.append(im, t);
      b.onclick = (e) => E.pick(i, e.ctrlKey || e.metaKey || e.shiftKey);
      box.append(b);
    });
    if (!box._seen) { const cur = box.querySelector(".eitem.sel"); if (cur) cur.scrollIntoView({ block: "nearest" }); box._seen = true; }
  }
  function open() {
    if (!(App.pages[0].sel || []).length) return;
    mount(); modal($("editDlg")); refresh();
  }
  App.inits.push(() => {
    $("editBtn").onclick = open;
    $("editDlg").addEventListener("close", () => { $("editList")._seen = false; });
  });
  return { open, refresh, close() { if ($("editDlg").open) $("editDlg").close(); } };
})();
