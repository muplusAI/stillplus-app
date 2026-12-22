// 업데이트 확인 — 메모+ 와 같은 흐름 (방식 A: 알려 주기만, 설치는 사용자).
// 확인 자체는 파이썬(core/updates.py)이 켜고 30초 뒤 + 24시간마다 한다. 화면은 상태만 가져와 보여 준다.
// 알리는 곳: 상단 바 정보 아이콘의 점 · 정보 창 버전 줄 아래 링크 · 설정 › 일반 · 새 버전마다 한 번 아래 오른쪽 알림.
// 꼭 업데이트(minimumVersion 보다 낮음)면 켤 때마다 안내 창을 한 번 연다.
"use strict";

const Update = (() => {
  let st = null, reqShown = false;
  const isMac = /Mac/i.test(navigator.platform || navigator.userAgent || "");

  function fmtLast(iso) {
    if (!iso) return "";
    const d = new Date(iso); if (isNaN(d)) return iso;
    const p = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
  }

  // ---------------------------------------------------------------- 그리기
  function paint() {
    if (!st) return;
    const a = st.available;
    const b = $("aboutBtn");
    b.classList.toggle("hasupd", !!a); b.classList.toggle("req", !!(a && st.required));
    b.title = a ? T("새 버전 {0}이 있어요", a.version) : T("앱 정보");
    $("abUpd").hidden = !a;
    if (a) $("abUpdBtn").textContent = T("새 버전 {0} 내려받기…", a.version);
    // 설정 › 일반
    $("sUpdAuto").checked = !!st.auto;
    const line = $("sUpdLine"), btn = $("sUpdBtn");
    const parts = [T("버전 {0}", st.version)];
    if (st.last) parts.push(T("마지막 확인: {0}", fmtLast(st.last)));
    line.className = "small"; btn.disabled = false;
    if (st.state === "checking") { parts.push(T("확인하는 중…")); btn.disabled = true; btn.textContent = T("지금 확인"); }
    else if (a) { parts.push(T("새 버전 {0}이 있어요", a.version)); line.className = "small avail"; btn.textContent = T("새 버전 보기"); }
    else if (st.state === "failed") { parts.push(T("확인하지 못했어요. 인터넷 연결을 확인해 주세요.")); line.className = "small bad"; btn.textContent = T("다시 확인"); }
    else if (st.state === "uptodate") { parts.push(T("최신 버전이에요")); btn.textContent = T("지금 확인"); }
    else btn.textContent = T("지금 확인");
    line.textContent = parts.join(" · ");
  }

  async function refresh() {
    try { st = await api("update_state", {}, { quiet: true }); } catch { return; }
    paint();
    const a = st.available;
    if (a && st.required && !reqShown) { reqShown = true; show(); }       // 꼭 업데이트: 켤 때마다 한 번
    else if (a && st.first) toast(a);                                       // 새 버전마다 한 번 알림
  }

  // ---------------------------------------------------------------- 알림 · 안내 창
  function toast(a) {
    $("updToastText").textContent = T("새 버전 {0}이 나왔어요", a.version);
    $("updToast").hidden = false;
  }

  function show() {
    const a = st && st.available; if (!a) return;
    $("updToast").hidden = true;
    const d = $("updDlg");
    d.classList.toggle("req", !!st.required);
    $("updTitle").textContent = st.required ? T("꼭 업데이트해 주세요") : T("새 버전 {0}이 있어요", a.version);
    $("updVer").textContent = T("지금 {0} → 새 버전 {1}", st.version, a.version) + (a.date ? ` · ${a.date}` : "");
    $("updNotes").textContent = a.notes || T("바뀐 점은 릴리스 페이지에서 볼 수 있어요.");
    $("updPage").hidden = !a.page;
    $("updHow").textContent = isMac
      ? T("내려받은 dmg 를 열어 Still+ 를 '응용 프로그램' 폴더로 끌어 놓고 [대치]를 눌러 주세요. 설정 · 프리셋 · 보정 값은 그대로예요.")
      : T("내려받은 zip 을 풀어 예전 StillPlus 폴더와 바꿔 주세요 (앱을 끈 뒤). 설정 · 프리셋 · 보정 값은 그대로예요.");
    if (st.required) $("updHow").textContent = T("이 버전은 더 이상 쓸 수 없어요.") + " " + $("updHow").textContent;
    $("updSkip").hidden = !!st.required;
    modal(d);
  }

  async function check() {
    if (st && st.available) return show();
    st = { ...(st || {}), state: "checking" }; paint();
    try { st = await api("update_check", {}, { quiet: true }); } catch { st = { ...st, state: "failed" }; }
    paint();
    if (st.available) show();
  }

  function init() {
    $("sUpdAuto").onchange = async () => { st = await api("update_auto", { on: $("sUpdAuto").checked }); paint(); };
    $("sUpdBtn").onclick = check;
    $("abUpdBtn").onclick = () => { $("aboutDlg").close(); show(); };
    $("updPage").onclick = () => st?.available?.page && api("open_url", { url: st.available.page });
    $("updGo").onclick = () => { if (st?.available?.download) api("open_url", { url: st.available.download }); $("updDlg").close(); };
    $("updLater").onclick = () => $("updDlg").close();
    $("updSkip").onclick = async () => { st = await api("update_skip"); paint(); $("updDlg").close(); };
    $("updToastGo").onclick = show;
    $("updToastX").onclick = () => ($("updToast").hidden = true);
    refresh();                                   // 지난 상태 (아직 확인 전이면 unknown)
    setTimeout(refresh, 35_000);                 // 파이썬이 30초 뒤 확인한 결과
    setInterval(refresh, 15 * 60_000);
  }

  return { init, refresh, show, check };
})();
App.inits.push(Update.init);
