// 2단계 파일명 · 폴더 (v6) — 가운데 사진 목록(현재 이름 → 새 이름), 오른쪽 패널 = 파일명 템플릿 + 연 · 월 폴더 정리,
// 주 버튼 하나로 '이름 바꾸고 정리' (작업 기록 한 줄, 되돌리기 한 번). 복사는 원본을 그대로 두고 새 이름으로 사본만 만든다.
"use strict";

const Files = (() => {
  let TOKENS = [], tokens = ["date", "frame", "title"], destFor = null, destLoad = null;
  let last = null, done = false, sel = [], anchor = null, before = [], seq = 0, timer = null, dragFrom = null;
  const PICK = "__pick";
  const msg = (t, ok) => { const m = $("msg1"); m.textContent = t || ""; m.style.color = ok ? "var(--ok)" : ""; };
  const name = (k) => (TOKENS.find(([t]) => t === k) || [k, k])[1];
  const segVal = (id) => ($(id).querySelector("[aria-pressed=true]") || {}).dataset?.v || "";
  const orgOn = () => $("orgOn").checked;
  const isCopy = () => orgOn() && segVal("mvSeg") === "copy";
  const req = () => ({ tokens, sep: $("sep").value,
    org: { on: orgOn(), dest: $("dest").value === PICK ? "" : $("dest").value, struct: $("struct").value, basis: segVal("basisSeg"), copy: segVal("mvSeg") === "copy" } });

  /** 새 이름 조각 → 항목 색을 칠한 span */
  function nameEl(parts, rel) {
    const s = el("span", "dst");
    if (rel) s.append(el("span", "rel", rel + " "));
    for (const [x, t] of parts) s.append(t ? el("span", "tk tk-" + t, x) : document.createTextNode(x));
    return s;
  }

  // ------------------------------------------------------------ 템플릿 칩 (끌어서 순서 바꾸기)
  function move(from, to) {
    if (from === to || from < 0 || to < 0 || to >= tokens.length) return;
    const [t] = tokens.splice(from, 1); tokens.splice(to, 0, t); chips();
  }
  function chips() {
    const used = $("usedChips"), avail = $("availChips");
    used.innerHTML = ""; avail.innerHTML = "";
    tokens.forEach((t, i) => {
      const c = el("span", "chip tok"); c.draggable = true; c.tabIndex = 0;
      c.title = T("끌어서 순서를 바꿔요 (Alt + ← → 도 돼요)");
      c.append(el("span", "grip", "⠿"), el("i", "dot tk-" + t), el("span", "", name(t)));
      const x = el("button", "chipx"); x.type = "button"; x.setAttribute("aria-label", T("{0} 빼기", name(t))); x.append(icon("close", "sm"));
      x.onclick = () => { tokens = tokens.filter((y) => y !== t); chips(); };
      c.append(x);
      c.ondragstart = (e) => { dragFrom = i; c.classList.add("drag"); e.dataTransfer.effectAllowed = "move"; };
      c.ondragend = () => { c.classList.remove("drag"); dragFrom = null; };
      c.ondragover = (e) => { e.preventDefault(); c.classList.add("over"); };
      c.ondragleave = () => c.classList.remove("over");
      c.ondrop = (e) => { e.preventDefault(); c.classList.remove("over"); if (dragFrom != null) move(dragFrom, i); };
      c.onkeydown = (e) => {
        if (e.altKey && (e.key === "ArrowLeft" || e.key === "ArrowRight")) { e.preventDefault(); const to = i + (e.key === "ArrowLeft" ? -1 : 1); move(i, to); $("usedChips").children[Math.max(0, Math.min(to, tokens.length - 1))]?.focus(); }
        else if (e.key === "Delete" || e.key === "Backspace") { e.preventDefault(); x.click(); }
      };
      used.append(c);
    });
    if (!tokens.length) used.append(el("span", "faint small", T("항목을 하나 이상 고르세요 (없으면 원래 이름)")));
    for (const [t, n] of TOKENS) {
      if (tokens.includes(t)) continue;
      const b = el("button", "addchip", n); b.prepend(icon("plus", "sm")); b.type = "button";
      b.onclick = () => { tokens.push(t); chips(); };
      avail.append(b);
    }
    plan();
  }

  // ------------------------------------------------------------ 미리보기 (목록 · 트리 · 버튼)
  function sched() { clearTimeout(timer); timer = setTimeout(plan, 120); }
  async function plan() {
    const my = ++seq;
    const j = await api("files_plan", req());
    if (my !== seq || !j.rows) return;
    last = j;
    sel = sel.filter((i) => i < j.rows.length);
    rows();
    const ex = $("example"); ex.textContent = "";
    if (j.example?.length) ex.append(nameEl(j.example)); else ex.textContent = "—";
    const bad = j.conflicts > 0, pill = $("f2Pill");
    pill.className = "pill " + (bad ? "bad" : "ok");
    $("f2PillIc").setAttribute("href", bad ? "#i-warn" : "#i-check");
    $("f2PillT").textContent = bad ? T("이름 충돌 {0}건", j.conflicts) : T("이름 충돌 없음");
    const sum = [T("{0}장 변경", j.changed)];
    if (j.same) sum.push(T("{0}장 그대로", j.same));
    if (j.excluded) sum.push(T("{0}장 제외", j.excluded));
    if (j.nodate) sum.push(T("날짜 없음 {0}장", j.nodate));
    $("f2Sum").textContent = bad ? T("구분자를 바꾸거나 항목을 더해 주세요.") : sum.join(" · ");
    $("tree").textContent = j.on ? j.tree : "";
    $("orgBox").classList.toggle("off", !orgOn());
    const b = $("orgBtn");
    b.textContent = !orgOn() ? T("이름 바꾸기 · {0}장", j.changed) : isCopy() ? T("새 이름으로 복사 · {0}장", j.changed) : T("이름 바꾸고 정리 · {0}장", j.changed);
    $("f2Warn").hidden = !(j.nodate || j.scandate);
    $("f2Warn").textContent = j.nodate ? T("촬영일이 없는 {0}장은 그대로 둬요 — 1단계에서 촬영일을 넣거나, 날짜 기준을 '스캔일'로 바꿔 주세요", j.nodate)
      : j.scandate ? T("촬영일이 없는 {0}장은 이름에 스캔일(파일 날짜)을 써요 — 1단계에서 촬영일을 넣어 주세요", j.scandate) : "";
    $("f2Next").hidden = !(done || (!j.changed && !bad && j.same));   // 정리를 마쳤거나 바꿀 것이 없을 때만
    b.disabled = !j.changed || bad || (orgOn() && !j.on);
    bar();
  }
  function rows() {
    const box = $("renameRows"); box.innerHTML = "";
    for (const r of last.rows) {
      const it = el("div", "f2item " + r.state + (sel.includes(r.row) ? " sel" : ""));
      it.setAttribute("role", "option"); it.setAttribute("aria-selected", String(sel.includes(r.row))); it.dataset.i = r.row;
      const img = el("img"); img.alt = ""; img.loading = "lazy"; const p = App.state?.photos?.[r.row]; img.src = thumbUrl(r.row, 160, p ? p.v + p.name : r.src);
      const dst = r.state === "ex" ? el("span", "dst faint", T("바꾸지 않아요")) : r.state === "nodate" ? el("span", "dst faint", T("날짜가 없어 그대로 둬요")) : nameEl(r.parts, r.rel);
      const badge = { change: [T("변경"), ""], same: [T("그대로"), ""], ex: [T("제외"), "exb"], bad: [T("충돌"), "badb"], nodate: [T("그대로"), ""] }[r.state];
      it.append(img, el("span", "src", r.src), icon("arrow-right"), dst, el("span", "f2b " + badge[1], badge[0]));
      const box2 = el("span", "pick"); box2.append(icon("check")); box2.title = T("여러 장 고르기");
      box2.onclick = (e) => { e.stopPropagation(); if (e.shiftKey) pick(r.row, e); else flip(r.row); };
      it.prepend(box2);
      it.onclick = (e) => {
        if (e.shiftKey || e.ctrlKey || e.metaKey || e.detail < 2) return pick(r.row, e);
        if (e.detail > 2) return;
        sel = before.length > 1 && before.includes(r.row) ? before : [r.row]; rows(); bar(); Viewer.open(r.row);   // 두 번 클릭
      };
      box.append(it);
    }
  }
  function flip(i) { sel = sel.includes(i) ? sel.filter((x) => x !== i) : [...sel, i]; anchor = i; rows(); bar(); }
  function pick(i, e) {
    before = sel;
    if (e.shiftKey && anchor != null) { const [a, b] = [anchor, i].sort((x, y) => x - y); sel = []; for (let k = a; k <= b; k++) sel.push(k); }
    else if (e.ctrlKey || e.metaKey) return flip(i);
    else { sel = sel.length === 1 && sel[0] === i ? [] : [i]; anchor = i; }
    rows(); bar();
  }
  function bar() {
    const st = last?.rows || [], exSel = sel.filter((i) => st[i]?.state === "ex"), inSel = sel.filter((i) => st[i] && st[i].state !== "ex");
    $("f2Excl").disabled = !inSel.length; $("f2Incl").disabled = !exSel.length;
    $("f2All").hidden = !!sel.length; $("f2None").hidden = $("f2View").hidden = !sel.length;
    $("f2Excl").hidden = !inSel.length; $("f2Incl").hidden = !exSel.length;
    $("f2Sub").textContent = sel.length ? T("{0}장 선택", sel.length) : T("{0}장", st.length);
  }
  async function exclude(rowsToFlip, on) {
    if (!rowsToFlip.length) return;
    const r = await api("exclude", { rows: rowsToFlip });
    if (r.rows) { await App.refreshState(); msg(on ? T("{0}장을 이번 작업에서 뺐어요", r.rows.length) : T("{0}장을 다시 넣었어요", r.rows.length), true); plan(); }
  }

  // ------------------------------------------------------------ 대상 폴더 (최근 것 + 다른 폴더 고르기)
  function fillDest(list, cur) {
    const s = $("dest"); s.innerHTML = "";
    const all = [...new Set([cur, ...(list || [])].filter(Boolean))];
    for (const d of all) { const o = el("option", "", d); o.value = d; s.append(o); }
    const o = el("option", "", T("다른 폴더 고르기…")); o.value = PICK; s.append(o);
    s.value = cur || all[0] || PICK; s.dataset.prev = s.value;
  }
  async function destChanged() {
    const s = $("dest");
    if (s.value !== PICK) { s.dataset.prev = s.value; return plan(); }
    const p = await pickFolder(s.dataset.prev || "");
    const keep = [...s.options].map((o) => o.value).filter((v) => v !== PICK);
    fillDest(keep, p || s.dataset.prev); plan();
  }

  // ------------------------------------------------------------ 실행 (확인 창 → 한 번에)
  async function run() {
    const j = last; if (!j || !j.changed) return;
    const ch = j.rows.filter((r) => r.state === "change"), n = ch.length, on = j.on, copy = j.copy;
    const left = ch.slice(0, 4).map((r) => [r.src, (r.rel || "") + r.dst]);
    const more = [n > 4 ? T("… 외 {0}장", n - 4) : "", j.excluded ? T("제외한 {0}장은 그대로 둬요", j.excluded) : ""].filter(Boolean).join(" · ");
    const tree = on ? j.tree + (j.new_dirs.length ? "\n\n" + T("새로 만드는 폴더: {0}", j.new_dirs.map((d) => d.replace(/\//g, " / ")).join(", ")) : "") : (j.src_dir || "");
    const stats = [[T("이름 변경"), T("{0}장", n), "accent"]];
    if (on) stats.push([copy ? T("새 이름으로 복사") : T("폴더 이동"), T("{0}장", n)]);
    if (j.same + j.excluded + j.nodate) stats.push([T("그대로"), T("{0}장", j.same + j.excluded + j.nodate)]);
    stats.push([T("이름 충돌"), T("없음"), "ok"]);
    const ok = await confirmSave({
      title: !on ? T("파일 이름을 바꿀까요?") : copy ? T("새 이름으로 복사할까요?") : T("이름을 바꾸고 폴더로 옮길까요?"),
      sub: !on ? T("{0} 폴더 안에서 이름만 바뀌어요", (App.state && App.state.folder) || "")
        : copy ? T("사진 {0}장을 새 이름으로 {1} 아래에 복사해요.", n, j.dest_dir) : T("사진 {0}장의 이름을 바꾸고 {1} 아래로 옮겨요.", n, j.dest_dir),
      stats, leftTitle: T("앞 {0}장", Math.min(4, n)), rows: left, more,
      rightTitle: T("저장 위치"), tree,
      warn: !on ? T("작업 기록에서 언제든 되돌릴 수 있어요.")
        : copy ? T("원본은 이름도 위치도 그대로 둬요. 작업 기록에서 되돌리면 만든 사본을 지워요.")
          : (j.unwritten ? T("아직 EXIF 에 쓰지 않은 사진이 {0}장 있어요. 옮기면 카메라 · 필름 같은 롤 값은 따라가지 않으니, 1단계에서 먼저 [EXIF 쓰기]를 하는 게 좋아요.", j.unwritten) + " " : "") + T("이동이라 원래 폴더 {0} 에서는 사진이 빠져요. 저장한 뒤에도 상단 작업 기록에서 되돌릴 수 있어요.", j.src_dir),
      ok: $("orgBtn").textContent, skipKey: j.unwritten ? null : on ? (copy ? "files_copy" : "files") : "rename",
    });
    if (!ok) return;
    const r = await api("files_do", req());
    done = !r.error;
    if (r.state) App.setState(r.state);
    if (r.msg) { msg(r.msg, true); App.status(r.msg, "ok"); }
    sel = []; plan();
  }

  return {
    async init() {
      const j = await api("files_init");
      TOKENS = j.tokens || [];
      const st = $("struct"); st.innerHTML = "";
      for (const [k, n] of j.structures || []) { const o = el("option", "", n); o.value = k; st.append(o); }
      $("orgOn").checked = j.org !== false;
      $("sep").onchange = plan; $("struct").onchange = plan; $("orgOn").onchange = plan;
      onSeg($("basisSeg"), "data-v", plan); onSeg($("mvSeg"), "data-v", plan);
      $("dest").onchange = destChanged;
      $("orgBtn").onclick = run;
      $("f2All").onclick = () => { sel = (last?.rows || []).map((r) => r.row); rows(); bar(); };
      $("f2None").onclick = () => { sel = []; rows(); bar(); };
      $("page1").querySelector(".main").addEventListener("click", (e) => {
        if (sel.length && !e.ctrlKey && !e.metaKey && !e.shiftKey && e.target.matches("#renameRows, .main, .main > section")) { sel = []; rows(); bar(); }
      });
      $("f2View").onclick = () => Viewer.open(sel[0]);
      $("f2Excl").onclick = () => exclude(sel.filter((i) => last.rows[i].state !== "ex"), true);
      $("f2Incl").onclick = () => exclude(sel.filter((i) => last.rows[i].state === "ex"), false);
      chips();
    },
    async enter() {
      const st = App.state;
      if (st && (destFor !== st.path || destLoad !== st.load)) {
        const j = await api("files_init");       // 폴더를 새로 불러왔으면 대상 폴더 목록도 다시
        if (destFor !== st.path) fillDest(j.dests, j.dest);
        destFor = st.path; destLoad = st.load; sel = []; done = false;
      }
      plan();
    },
  };
})();
App.pages[1] = Files;
