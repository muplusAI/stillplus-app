// 도움말 — 메모+ 와 같은 짜임: 창 하나, 왼쪽 탭(시작하기 · 단계별 사용법 · 단축키 · 파일 · 백업 · 문제 해결 · 개인정보),
// 아래 줄 '찾는 내용이 없으면 알려 주세요' + 메일 + [정보 복사]. 내용은 앱 안에 있어 인터넷 없이 보이고, 앱 언어를 따른다.
// 여는 곳: F1 (어느 화면에서나) · 상단 바 ? 아이콘. 처음 탭: 작업 화면에서 F1 → 그 단계 설명, 그 밖에는 마지막에 본 탭.
"use strict";

const Help = (() => {
  const KEY = "ss.help";
  let info = null;

  function show(tab) {
    pressSeg($("helpNav"), "data-hp", tab);
    $$("#helpDlg [data-help]").forEach((d) => (d.hidden = d.dataset.help !== tab));
    try { localStorage.setItem(KEY, tab); } catch (e) { /* 무시 */ }
    $("helpDlg").querySelector(".setbody").scrollTop = 0;
  }

  async function open(tab) {
    if (!info) {
      try { info = await api("help_info", {}, { quiet: true }); } catch { info = {}; }
      $("helpCfgPath").textContent = info.config || "";
      $("helpPrivCfg").textContent = info.config || "";
      $("helpPrivLog").textContent = info.log || "";
      $("helpMail").textContent = info.contact || "";
    }
    let step = null;
    if (!tab) {
      const working = App.state && App.state.folder && $("empty").hidden;   // 홈이 아니라 작업 화면
      if (working && typeof App.step === "number") { tab = "steps"; step = App.step; }
      else { try { tab = localStorage.getItem(KEY) || "start"; } catch { tab = "start"; } }
    }
    $("helpMsg").textContent = "";
    show(tab);
    modal($("helpDlg"));
    if (step != null) {
      const h = $("hs" + step);
      if (h) { h.scrollIntoView({ block: "start" }); h.classList.add("flash"); setTimeout(() => h.classList.remove("flash"), 1600); }
    }
  }

  async function copyInfo() {
    const j = await api("about");
    try { await navigator.clipboard.writeText(j.info); }
    catch { const ta = el("textarea"); ta.value = j.info; document.body.append(ta); ta.select(); document.execCommand("copy"); ta.remove(); }
    $("helpMsg").textContent = T("복사했어요");
    setTimeout(() => ($("helpMsg").textContent = ""), 2000);
  }

  function init() {
    $("helpBtn").onclick = () => open();
    onSeg($("helpNav"), "data-hp", show);
    $$("#helpDlg [data-hp-go]").forEach((b) => (b.onclick = () => show(b.dataset.hpGo)));
    $("helpCopy").onclick = copyInfo;
    $("helpMail").onclick = () => info && info.contact &&
      api("open_url", { url: `mailto:${info.contact}?subject=${encodeURIComponent(info.mail_subject || "Still+")}` });
    $("helpCfgOpen").onclick = () => info && info.config && api("open_path", { path: info.config });
    $("helpReleases").onclick = () => info && info.releases && api("open_url", { url: info.releases });
    $("helpUpdOff").onclick = () => { $("helpDlg").close(); Dialogs.settings("general"); };
  }

  return { init, open, show };
})();
App.inits.push(Help.init);
