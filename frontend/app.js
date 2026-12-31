/* DocConvert Studio — Responsive PWA Frontend Logic */
const FROM_PDF_FORMATS = [
  { id: "png", title: "그림 (PNG)", desc: "고화질 이미지 / 다중 페이지 ZIP" },
  { id: "jpg", title: "그림 (JPG)", desc: "가벼운 이미지 / 모바일 공유용" },
  { id: "docx", title: "워드 (.docx)", desc: "문단 + 표 자동 인식" },
  { id: "xlsx", title: "엑셀 (.xlsx)", desc: "표 자동 추출 시트 생성" },
  { id: "hwpx_2018", title: "한글 2018", desc: "HWPX · OWPML XML 1.2" },
  { id: "hwpx_2020", title: "한글 2020+", desc: "HWPX · OWPML XML 1.5" },
  { id: "pdf", title: "PDF 최적화", desc: "페이지 선택 · 회전 · 용량 압축" },
];

const TO_PDF_FORMATS = [
  { id: "pdf", title: "PDF 문서로 변환", desc: "한글(.hwpx) · 워드 · 엑셀 · PPT · 그림 · 텍스트" },
  { id: "hwpx_2018_clean", title: "한글 2018 깨짐 방지", desc: "순수 XML 1.2 재구성 · 상위버전 태그 완전 제거 (추천)" },
  { id: "hwpx_2018", title: "한글 2018 서식 유지", desc: "XML 1.2 변환 + 줄 배치 캐시 제거" },
  { id: "hwpx_2020", title: "한글 2020+로 변환", desc: "한글 2018(.hwpx XML 1.2) → 2020+ (XML 1.5)" },
];

const TAB_TITLES = {
  converter: ["문서 변환", "PDF ↔ 그림 · 워드 · 엑셀 · 파워포인트 · 한글(HWPX) · 텍스트"],
  merge: ["PDF 병합 · 편집", "여러 PDF 파일을 원하는 순서로 합치고 최적화합니다"],
  history: ["최근 변환 내역", "최근 변환한 파일 목록을 검색하고 동기화합니다"],
  settings: ["환경 설정", "테마, 기본 형식, 변환 서버 및 보안 설정을 관리합니다"],
  guide: ["설치 · 보안 안내", "PC와 아이폰에서 안전하게 설치하고 사용하는 방법"],
};

const STORAGE = {
  history: "dc_history_v1",
  settings: "dc_settings_v1",
  auth: "dc_auth_v1",
};

let state = {
  mode: "from-pdf",
  targetFormat: "docx",
  files: [],
  mergeFiles: [],
  history: JSON.parse(localStorage.getItem(STORAGE.history) || "[]"),
  settings: Object.assign(
    { theme: "light", defaultFormat: "docx", defaultOcr: false, autoSync: true, serverUrl: "" },
    JSON.parse(localStorage.getItem(STORAGE.settings) || "{}")
  ),
  auth: JSON.parse(localStorage.getItem(STORAGE.auth) || "null"),
  authMode: "login",
  serverOnline: false,
  deferredPrompt: null,
  lastResult: null,
  lastMergeResult: null,
};

const $ = (id) => document.getElementById(id);

function apiBase() {
  const custom = (state.settings.serverUrl || "").trim().replace(/\/$/, "");
  if (custom) return custom;
  if (location.protocol === "file:") return "http://localhost:8000";
  return location.origin;
}

function formatBytes(bytes) {
  if (!bytes && bytes !== 0) return "-";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function showToast(msg) {
  const el = $("toast");
  el.textContent = msg;
  el.hidden = false;
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => { el.hidden = true; }, 3200);
}

function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  $("themeToggleBtn").textContent = theme === "dark" ? "☀️" : "🌙";
  $("setTheme").value = theme;
}

function saveSettings() {
  localStorage.setItem(STORAGE.settings, JSON.stringify(state.settings));
}

function saveHistory() {
  localStorage.setItem(STORAGE.history, JSON.stringify(state.history.slice(0, 200)));
  $("historyCount").textContent = state.history.length;
  renderHistory();
  if (state.auth && state.settings.autoSync) {
    syncDataToServer(true);
  }
}

/* ── Tabs & Navigation ─────────────────────────────────────────── */
function switchTab(tabId) {
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
  document.querySelectorAll(".nav-btn, .m-nav-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.tab === tabId);
  });
  const panel = $(`tab-${tabId}`);
  if (panel) panel.classList.add("active");
  const [title, sub] = TAB_TITLES[tabId] || TAB_TITLES.converter;
  $("pageTitle").textContent = title;
  $("pageSubtitle").textContent = sub;
  $("globalBackBtn").hidden = tabId === "converter";
}

$("globalBackBtn").addEventListener("click", () => {
  switchTab("converter");
  window.scrollTo({ top: 0, behavior: "smooth" });
});

document.querySelectorAll(".nav-btn, .m-nav-btn").forEach((btn) => {
  btn.addEventListener("click", () => switchTab(btn.dataset.tab));
});

/* ── Mode & Formats ────────────────────────────────────────────── */
function renderFormats() {
  const list = state.mode === "from-pdf" ? FROM_PDF_FORMATS : TO_PDF_FORMATS;
  if (!list.some((f) => f.id === state.targetFormat)) {
    state.targetFormat = list[0].id;
  }
  const grid = $("formatGrid");
  grid.innerHTML = list
    .map(
      (f) => `
      <button type="button" class="fmt-btn ${f.id === state.targetFormat ? "active" : ""}" data-fmt="${f.id}">
        <strong>${f.title}</strong>
        <span>${f.desc}</span>
      </button>`
    )
    .join("");
  grid.querySelectorAll(".fmt-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.targetFormat = btn.dataset.fmt;
      if (btn.dataset.fmt === "hwpx_2018" || btn.dataset.fmt === "hwpx_2020") {
        $("optHwpxVersion").value = btn.dataset.fmt;
      }
      renderFormats();
    });
  });
  const hwpxRow = $("hwpxVersionRow");
  if (hwpxRow) hwpxRow.hidden = state.mode !== "from-pdf";
  if (state.targetFormat === "hwpx_2018" || state.targetFormat === "hwpx_2020") {
    $("optHwpxVersion").value = state.targetFormat;
  }
}

$("optHwpxVersion").addEventListener("change", (e) => {
  state.mode = "from-pdf";
  state.targetFormat = e.target.value;
  document.querySelectorAll(".mode-chip[data-mode]").forEach((c) => {
    c.classList.toggle("active", c.dataset.mode === "from-pdf");
  });
  renderFormats();
  showToast(e.target.value === "hwpx_2018" ? "한글 2018 (XML 1.2) 선택됨" : "한글 2020+ (XML 1.5) 선택됨");
});

document.querySelectorAll(".mode-chip[data-mode]").forEach((chip) => {
  chip.addEventListener("click", () => {
    document.querySelectorAll(".mode-chip[data-mode]").forEach((c) => c.classList.remove("active"));
    chip.classList.add("active");
    state.mode = chip.dataset.mode;
    state.targetFormat = state.mode === "from-pdf" ? state.settings.defaultFormat : "pdf";
    renderFormats();
  });
});

/* ── File Upload & Preview ─────────────────────────────────────── */
function handleFiles(fileList) {
  const arr = Array.from(fileList || []);
  if (!arr.length) return;
  state.files.push(...arr);
  renderSelectedFiles();
  renderPreview(arr[0]);

  // Auto-switch mode based on first file extension
  const ext = (arr[0].name.split(".").pop() || "").toLowerCase();
  if (ext === "pdf" && state.mode !== "from-pdf") {
    state.mode = "from-pdf";
    state.targetFormat = state.settings.defaultFormat || "docx";
    document.querySelectorAll(".mode-chip[data-mode]").forEach((c) => {
      c.classList.toggle("active", c.dataset.mode === "from-pdf");
    });
    renderFormats();
  } else if (ext !== "pdf" && state.mode === "from-pdf") {
    state.mode = "to-pdf";
    state.targetFormat = ext === "hwpx" ? "hwpx_2018_clean" : "pdf";
    document.querySelectorAll(".mode-chip[data-mode]").forEach((c) => {
      c.classList.toggle("active", c.dataset.mode === "to-pdf");
    });
    renderFormats();
  }
}

function renderSelectedFiles() {
  const container = $("selectedFileList");
  $("clearFilesBtn").hidden = state.files.length === 0;
  container.innerHTML = state.files
    .map(
      (f, idx) => `
      <div class="file-item">
        <div class="file-meta">
          <div class="file-name">${f.name}</div>
          <div class="file-sub">${formatBytes(f.size)} · ${(f.name.split(".").pop() || "").toUpperCase()}</div>
        </div>
        <div class="item-btns">
          <button class="secondary-btn sm" onclick="previewAt(${idx})">미리보기</button>
          <button class="link-btn danger" onclick="removeFile(${idx})">삭제</button>
        </div>
      </div>`
    )
    .join("");
}

window.removeFile = function (idx) {
  state.files.splice(idx, 1);
  renderSelectedFiles();
  if (state.files.length === 0) $("previewBox").hidden = true;
};

window.previewAt = function (idx) {
  if (state.files[idx]) renderPreview(state.files[idx]);
};

function renderPreview(file) {
  const box = $("previewBox");
  const body = $("previewBody");
  box.hidden = false;
  const ext = (file.name.split(".").pop() || "").toLowerCase();

  if (["png", "jpg", "jpeg", "webp", "bmp"].includes(ext)) {
    const url = URL.createObjectURL(file);
    body.innerHTML = `<img src="${url}" alt="미리보기" />`;
  } else if (["txt", "md", "csv"].includes(ext)) {
    const reader = new FileReader();
    reader.onload = () => {
      body.innerHTML = `<pre>${String(reader.result || "").slice(0, 1200).replace(/</g, "&lt;")}</pre>`;
    };
    reader.readAsText(file);
  } else {
    body.innerHTML = `<div class="file-sub"><strong>${file.name}</strong> (${formatBytes(file.size)})<br/>서버에서 문서 구조와 표를 분석하여 변환합니다.</div>`;
  }
}

const dropzone = $("dropzone");
dropzone.addEventListener("click", () => $("fileInput").click());
$("fileInput").addEventListener("change", (e) => {
  handleFiles(e.target.files);
  e.target.value = "";
});
["dragenter", "dragover"].forEach((ev) =>
  dropzone.addEventListener(ev, (e) => { e.preventDefault(); dropzone.classList.add("dragover"); })
);
["dragleave", "drop"].forEach((ev) =>
  dropzone.addEventListener(ev, (e) => { e.preventDefault(); dropzone.classList.remove("dragover"); })
);
dropzone.addEventListener("drop", (e) => handleFiles(e.dataTransfer.files));

$("clearFilesBtn").addEventListener("click", () => {
  state.files = [];
  renderSelectedFiles();
  $("previewBox").hidden = true;
  $("resultCard").hidden = true;
});

$("optOcr").addEventListener("change", (e) => {
  $("ocrLangRow").hidden = !e.target.checked;
});

$("optAiOcr").addEventListener("change", (e) => {
  $("aiOcrKeyRow").hidden = !e.target.checked;
});

$("optGeminiKey").addEventListener("input", (e) => {
  state.settings.geminiApiKey = e.target.value.trim();
  saveSettings();
});

/* ── Conversion ────────────────────────────────────────────────── */
function setProgress(pct, label) {
  $("progressWrap").hidden = false;
  $("progressFill").style.width = `${pct}%`;
  $("progressPct").textContent = `${pct}%`;
  $("progressLabel").textContent = label;
}

$("startConvertBtn").addEventListener("click", async () => {
  if (!state.files.length) {
    showToast("먼저 변환할 파일을 업로드해 주세요.");
    return;
  }
  const btn = $("startConvertBtn");
  btn.disabled = true;
  $("resultCard").hidden = true;
  setProgress(15, state.files.length > 1 ? `일괄 변환 준비 중 (${state.files.length}개)...` : "서버로 파일 업로드 중...");

  const form = new FormData();
  form.append("target_format", state.targetFormat);
  form.append("page_range", $("optPageRange").value.trim());
  form.append("rotation", $("optRotation").value);
  form.append("optimize", $("optOptimize").value);
  form.append("ocr", $("optOcr").checked ? "true" : "false");
  form.append("ocr_lang", $("optOcrLang").value);
  form.append("detect_tables", $("optTables").checked ? "true" : "false");
  form.append("preserve_layout", $("optPreserveLayout").checked ? "true" : "false");
  form.append("ai_ocr", $("optAiOcr").checked ? "true" : "false");
  form.append("gemini_api_key", ($("optGeminiKey").value || "").trim());

  const isBatch = state.files.length > 1;
  const endpoint = isBatch ? "/api/batch" : "/api/convert";
  if (isBatch) {
    state.files.forEach((f) => form.append("files", f));
  } else {
    form.append("file", state.files[0]);
  }

  try {
    setProgress(45, "문서 변환 및 최적화 처리 중...");
    const res = await fetch(`${apiBase()}${endpoint}`, { method: "POST", body: form });
    const data = await res.json();
    if (!res.ok) {
      throw new Error(typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail));
    }
    setProgress(100, "변환 완료!");
    const downloadUrl = `${apiBase()}${data.download_url}`;
    state.lastResult = { url: downloadUrl, filename: data.output_name };

    $("resultName").textContent = data.output_name;
    $("resultMeta").textContent = isBatch
      ? `${data.count}개 파일 일괄 변환 · ${formatBytes(data.output_size)}`
      : `${formatBytes(data.original_size)} → ${formatBytes(data.output_size)}`;
    $("resultNotes").textContent = (data.notes || []).join(" · ");
    $("downloadBtn").href = downloadUrl;
    $("downloadBtn").download = data.output_name;
    $("resultCard").hidden = false;

    state.history.unshift({
      id: data.job_id,
      name: isBatch ? `${state.files.length}개 파일 일괄` : state.files[0].name,
      outputName: data.output_name,
      format: state.targetFormat.toUpperCase(),
      size: data.output_size,
      url: downloadUrl,
      time: new Date().toLocaleString("ko-KR"),
    });
    saveHistory();
    showToast("변환이 완료되었습니다!");
  } catch (err) {
    setProgress(0, "변환 실패");
    showToast(`오류: ${err.message}`);
  } finally {
    btn.disabled = false;
  }
});

async function shareFile(resultObj) {
  if (!resultObj) return;
  try {
    if (navigator.share) {
      await navigator.share({ title: resultObj.filename, text: "DocConvert Studio 변환 파일", url: resultObj.url });
    } else if (navigator.clipboard) {
      await navigator.clipboard.writeText(resultObj.url);
      showToast("다운로드 링크를 클립보드에 복사했습니다.");
    } else {
      showToast("다운로드 버튼을 눌러 저장하세요.");
    }
  } catch {
    // user cancelled share sheet
  }
}

$("shareBtn").addEventListener("click", () => shareFile(state.lastResult));
$("mergeShareBtn").addEventListener("click", () => shareFile(state.lastMergeResult));

/* ── In-App Document Viewer & Back Buttons (iPhone PWA) ────────── */
function openDocViewer(resultObj) {
  if (!resultObj) return;
  const { url, filename } = resultObj;
  const ext = (filename.split(".").pop() || "").toLowerCase();
  $("viewerTitle").textContent = filename;
  $("viewerDownloadBtn").href = url;
  $("viewerDownloadBtn").download = filename;
  const content = $("viewerContent");

  if (["png", "jpg", "jpeg", "webp", "bmp"].includes(ext)) {
    content.innerHTML = `<img src="${url}" alt="${filename}" />`;
  } else if (ext === "pdf") {
    content.innerHTML = `<iframe src="${url}" title="${filename}"></iframe>`;
  } else {
    content.innerHTML = `
      <div class="viewer-fallback">
        <p><strong>${filename}</strong></p>
        <p class="hint">이 형식(.${ext})은 브라우저에서 직접 미리보기가 지원되지 않습니다. 상단 또는 아래 <strong>저장</strong> 버튼으로 내려받아 앱에서 확인한 뒤, <strong>← 뒤로가기</strong>로 돌아오세요.</p>
        <a class="primary-btn mt-16" href="${url}" download="${filename}">파일 저장하기</a>
      </div>`;
  }
  $("viewerModal").hidden = false;
  history.pushState({ viewerOpen: true }, "");
}

function closeDocViewer() {
  $("viewerModal").hidden = true;
  $("viewerContent").innerHTML = "";
}

$("viewerBackBtn").addEventListener("click", () => {
  closeDocViewer();
});

window.addEventListener("popstate", () => {
  if (!$("viewerModal").hidden) {
    closeDocViewer();
  }
});

$("previewResultBtn").addEventListener("click", () => openDocViewer(state.lastResult));
$("mergePreviewBtn").addEventListener("click", () => openDocViewer(state.lastMergeResult));

$("resultBackBtn").addEventListener("click", () => {
  $("resultCard").hidden = true;
  $("progressWrap").hidden = true;
  $("progressFill").style.width = "0%";
  window.scrollTo({ top: 0, behavior: "smooth" });
  showToast("변환 화면으로 돌아왔습니다.");
});

$("mergeBackBtn").addEventListener("click", () => {
  $("mergeResultCard").hidden = true;
  window.scrollTo({ top: 0, behavior: "smooth" });
  showToast("PDF 병합 화면으로 돌아왔습니다.");
});

/* ── PDF Merge ─────────────────────────────────────────────────── */
const mergeDrop = $("mergeDropzone");
mergeDrop.addEventListener("click", () => $("mergeFileInput").click());
$("mergeFileInput").addEventListener("change", (e) => {
  state.mergeFiles.push(...Array.from(e.target.files || []));
  renderMergeList();
  e.target.value = "";
});
$("clearMergeBtn").addEventListener("click", () => {
  state.mergeFiles = [];
  renderMergeList();
  $("mergeResultCard").hidden = true;
});

function renderMergeList() {
  $("mergeList").innerHTML = state.mergeFiles
    .map(
      (f, idx) => `
      <div class="file-item">
        <div class="file-meta">
          <div class="file-name">${idx + 1}. ${f.name}</div>
          <div class="file-sub">${formatBytes(f.size)}</div>
        </div>
        <div class="item-btns">
          <button class="secondary-btn sm" onclick="moveMerge(${idx}, -1)" ${idx === 0 ? "disabled" : ""}>↑</button>
          <button class="secondary-btn sm" onclick="moveMerge(${idx}, 1)" ${idx === state.mergeFiles.length - 1 ? "disabled" : ""}>↓</button>
          <button class="link-btn danger" onclick="removeMerge(${idx})">삭제</button>
        </div>
      </div>`
    )
    .join("");
}

window.moveMerge = function (idx, delta) {
  const target = idx + delta;
  if (target < 0 || target >= state.mergeFiles.length) return;
  const tmp = state.mergeFiles[idx];
  state.mergeFiles[idx] = state.mergeFiles[target];
  state.mergeFiles[target] = tmp;
  renderMergeList();
};
window.removeMerge = function (idx) {
  state.mergeFiles.splice(idx, 1);
  renderMergeList();
};

$("startMergeBtn").addEventListener("click", async () => {
  if (state.mergeFiles.length < 2) {
    showToast("PDF 파일을 2개 이상 추가해 주세요.");
    return;
  }
  const btn = $("startMergeBtn");
  btn.disabled = true;
  const form = new FormData();
  state.mergeFiles.forEach((f) => form.append("files", f));
  form.append("optimize", $("mergeOptimize").value);
  form.append("output_name", $("mergeOutputName").value.trim() || "병합문서.pdf");
  try {
    const res = await fetch(`${apiBase()}/api/merge`, { method: "POST", body: form });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "병합 실패");
    const url = `${apiBase()}${data.download_url}`;
    state.lastMergeResult = { url, filename: data.output_name };
    $("mergeResultName").textContent = data.output_name;
    $("mergeResultMeta").textContent = `총 ${data.pages}페이지 · ${formatBytes(data.output_size)}`;
    $("mergeDownloadBtn").href = url;
    $("mergeDownloadBtn").download = data.output_name;
    $("mergeResultCard").hidden = false;
    state.history.unshift({
      id: data.job_id,
      name: `${state.mergeFiles.length}개 PDF 병합`,
      outputName: data.output_name,
      format: "MERGE→PDF",
      size: data.output_size,
      url,
      time: new Date().toLocaleString("ko-KR"),
    });
    saveHistory();
    showToast("PDF 병합이 완료되었습니다!");
  } catch (err) {
    showToast(`오류: ${err.message}`);
  } finally {
    btn.disabled = false;
  }
});

/* ── History ───────────────────────────────────────────────────── */
function renderHistory() {
  const q = ($("historySearch").value || "").toLowerCase().trim();
  const rows = state.history.filter(
    (h) => !q || h.name.toLowerCase().includes(q) || h.outputName.toLowerCase().includes(q) || h.format.toLowerCase().includes(q)
  );
  if (!rows.length) {
    $("historyList").innerHTML = `<div class="empty-state">변환 내역이 없습니다.</div>`;
    return;
  }
  $("historyList").innerHTML = rows
    .map(
      (h) => `
      <div class="file-item">
        <div class="file-meta">
          <div class="file-name">${h.outputName}</div>
          <div class="file-sub">${h.format} · ${formatBytes(h.size)} · ${h.time}</div>
        </div>
        <div class="item-btns">
          ${h.url ? `<a class="secondary-btn sm" href="${h.url}" download="${h.outputName}">저장</a>` : ""}
        </div>
      </div>`
    )
    .join("");
}
$("historySearch").addEventListener("input", renderHistory);
$("clearHistoryBtn").addEventListener("click", () => {
  state.history = [];
  saveHistory();
  showToast("변환 내역을 비웠습니다.");
});

/* ── Settings & Server Health ──────────────────────────────────── */
async function checkServerHealth() {
  try {
    const res = await fetch(`${apiBase()}/api/health`);
    if (!res.ok) throw new Error();
    const info = await res.json();
    state.serverOnline = true;
    $("serverDot").className = "dot online";
    $("serverStatusText").textContent = "변환 서버 연결됨";
    $("mobileUrlDisplay").textContent = info.mobile_url;
    $("serverInfoText").textContent = `아이폰 접속 주소: ${info.mobile_url} · 자동 삭제: ${info.retention_minutes}분 · 최대 ${info.max_file_mb}MB`;
  } catch {
    state.serverOnline = false;
    $("serverDot").className = "dot offline";
    $("serverStatusText").textContent = "오프라인 (HTML 단독 모드)";
    $("serverInfoText").textContent = "start_server.bat 을 실행하면 모든 변환 엔진과 동기화가 활성화됩니다.";
  }
}

$("themeToggleBtn").addEventListener("click", () => {
  state.settings.theme = state.settings.theme === "dark" ? "light" : "dark";
  applyTheme(state.settings.theme);
  saveSettings();
});

$("saveSettingsBtn").addEventListener("click", () => {
  state.settings.theme = $("setTheme").value;
  state.settings.defaultFormat = $("setDefaultFormat").value;
  state.settings.defaultOcr = $("setDefaultOcr").checked;
  state.settings.autoSync = $("setAutoSync").checked;
  state.settings.serverUrl = $("setServerUrl").value.trim();
  applyTheme(state.settings.theme);
  saveSettings();
  checkServerHealth();
  showToast("설정이 저장되었습니다.");
});

$("testServerBtn").addEventListener("click", () => checkServerHealth().then(() => showToast(state.serverOnline ? "서버 연결 정상!" : "서버에 연결할 수 없습니다.")));

$("cleanupServerBtn").addEventListener("click", async () => {
  try {
    const res = await fetch(`${apiBase()}/api/cleanup`, { method: "DELETE" });
    const data = await res.json();
    showToast(`임시 파일 ${data.removed}개를 삭제했습니다.`);
  } catch {
    showToast("서버 연결이 필요합니다.");
  }
});

/* ── Auth & Data Sync ──────────────────────────────────────────── */
function updateAuthUI() {
  if (state.auth && state.auth.user) {
    $("accountLabel").textContent = `${state.auth.user.name} (동기화 중)`;
    $("loggedOutView").hidden = true;
    $("loggedInView").hidden = false;
    $("loggedUserText").textContent = `${state.auth.user.name} (${state.auth.user.email})`;
  } else {
    $("accountLabel").textContent = "로그인 · 동기화";
    $("loggedOutView").hidden = false;
    $("loggedInView").hidden = true;
  }
}

function openAuthModal() { updateAuthUI(); $("authModal").hidden = false; }
$("openAuthBtn").addEventListener("click", openAuthModal);
$("mobileAuthBtn").addEventListener("click", openAuthModal);
$("closeAuthBtn").addEventListener("click", () => { $("authModal").hidden = true; });

document.querySelectorAll(".mode-chip[data-auth]").forEach((chip) => {
  chip.addEventListener("click", () => {
    document.querySelectorAll(".mode-chip[data-auth]").forEach((c) => c.classList.remove("active"));
    chip.classList.add("active");
    state.authMode = chip.dataset.auth;
    $("authNameRow").hidden = state.authMode !== "register";
    $("submitAuthBtn").textContent = state.authMode === "register" ? "회원가입" : "로그인";
  });
});

$("submitAuthBtn").addEventListener("click", async () => {
  const email = $("authEmail").value.trim();
  const password = $("authPassword").value;
  const name = $("authName").value.trim();
  $("authError").textContent = "";
  try {
    const ep = state.authMode === "register" ? "/api/auth/register" : "/api/auth/login";
    const res = await fetch(`${apiBase()}${ep}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password, name }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "인증 실패");
    state.auth = { token: data.token, user: data.user };
    localStorage.setItem(STORAGE.auth, JSON.stringify(state.auth));
    if (Array.isArray(data.history) && data.history.length) {
      state.history = data.history;
      localStorage.setItem(STORAGE.history, JSON.stringify(state.history));
    }
    updateAuthUI();
    renderHistory();
    $("historyCount").textContent = state.history.length;
    showToast(`${data.user.name}님 환영합니다!`);
    $("authModal").hidden = true;
  } catch (err) {
    $("authError").textContent = err.message;
  }
});

async function syncDataToServer(silent = false) {
  if (!state.auth) {
    if (!silent) openAuthModal();
    return;
  }
  try {
    const res = await fetch(`${apiBase()}/api/sync`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${state.auth.token}`,
      },
      body: JSON.stringify({ history: state.history, settings: state.settings }),
    });
    if (!res.ok) throw new Error("동기화 실패");
    if (!silent) showToast("변환 내역과 설정이 동기화되었습니다.");
  } catch (err) {
    if (!silent) showToast(`동기화 오류: ${err.message}`);
  }
}

$("syncNowBtn").addEventListener("click", () => syncDataToServer(false));
$("modalSyncBtn").addEventListener("click", () => syncDataToServer(false));
$("logoutBtn").addEventListener("click", () => {
  state.auth = null;
  localStorage.removeItem(STORAGE.auth);
  updateAuthUI();
  showToast("로그아웃되었습니다.");
});

/* ── PWA Install & Service Worker ──────────────────────────────── */
window.addEventListener("beforeinstallprompt", (e) => {
  e.preventDefault();
  state.deferredPrompt = e;
  $("installPwaBtn").hidden = false;
});
$("installPwaBtn").addEventListener("click", async () => {
  if (!state.deferredPrompt) return;
  state.deferredPrompt.prompt();
  await state.deferredPrompt.userChoice;
  state.deferredPrompt = null;
  $("installPwaBtn").hidden = true;
});

if ("serviceWorker" in navigator && location.protocol.startsWith("http")) {
  navigator.serviceWorker.register("/sw.js").catch(() => {});
}

/* ── Init ──────────────────────────────────────────────────────── */
function init() {
  applyTheme(state.settings.theme);
  $("setDefaultFormat").value = state.settings.defaultFormat;
  $("setDefaultOcr").checked = !!state.settings.defaultOcr;
  $("setAutoSync").checked = state.settings.autoSync !== false;
  $("setServerUrl").value = state.settings.serverUrl || "";
  $("optOcr").checked = !!state.settings.defaultOcr;
  $("ocrLangRow").hidden = !state.settings.defaultOcr;
  if (state.settings.geminiApiKey) {
    $("optGeminiKey").value = state.settings.geminiApiKey;
  }
  state.targetFormat = state.settings.defaultFormat || "docx";
  $("historyCount").textContent = state.history.length;
  renderFormats();
  renderHistory();
  updateAuthUI();
  checkServerHealth();
}
init();
