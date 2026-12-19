/* MuseAgent 前端工作台：单块录音座 / 钢琴卷帘 / 歌词 / 教练 / 预览确认闸 */

const $ = (id) => document.getElementById(id);

const statusEl = $("status");
const statusLed = $("statusLed");
const projectShort = $("projectShort");
const masterBadge = $("masterBadge");
const melodyVersionEl = $("melodyVersion");
const lyricsVersionEl = $("lyricsVersion");
const newProjectBtn = $("newProjectBtn");

const startBtn = $("startBtn");
const stopBtn = $("stopBtn");
const recTimer = $("recTimer");
const timerBox = recTimer.parentElement;
const micGuide = $("micGuide");
const ledMeter = $("ledMeter");
const scope = $("scope");
const originalPlayer = $("originalPlayer");
const lockBadge = $("lockBadge");
const demoRiffBtn = $("demoRiffBtn");

const analyzeBtn = $("analyzeBtn");
const playMidiBtn = $("playMidiBtn");
const downloadMidi = $("downloadMidi");
const noteCountEl = $("noteCount");
const rollScroll = $("rollScroll");
const rollCanvas = $("pianoRoll");
const rollEmpty = $("rollEmpty");
const selectedInfo = $("selectedInfo");
const warningsEl = $("warnings");
const noteBody = $("noteBody");
const previewNotesBtn = $("previewNotesBtn");

const lyricsBox = $("lyricsBox");
const lyricsVersionTag = $("lyricsVersionTag");
const lyricsCount = $("lyricsCount");
const lyricsToCoachBtn = $("lyricsToCoachBtn");

const coachBox = $("coachBox");
const coachBtn = $("coachBtn");
const coachReply = $("coachReply");

const previewBox = $("previewBox");
const previewKind = $("previewKind");
const previewSummary = $("previewSummary");
const previewText = $("previewText");
const auditionPreviewBtn = $("auditionPreviewBtn");
const commitBtn = $("commitBtn");
const discardPreviewBtn = $("discardPreviewBtn");

const LED_SEGMENTS = 24;
const KEY_GUTTER = 56;
const ROLL_HEIGHT = 260;
const AXIS_HEIGHT = 18;
const PX_PER_SEC = 120;
const NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];

let projectId = localStorage.getItem("museProjectId");
let project = null;
let currentNotes = [];
let baseNotes = []; // 正式版本里的音符，用来和预览做对比
let currentLyrics = "";
let isDemo = false;
let selectedIndex = -1;
let currentPreview = null;
let noteRects = [];

// 录音
let mediaRecorder = null;
let chunks = [];
let recordStream = null;
let meterContext = null;
let analyser = null;
let meterRaf = 0;
let recordStartAt = 0;
let timerTimer = 0;

// 回放
let playContext = null;
let playRaf = 0;
let playingNotes = null;
let playStartAt = 0;
let playDuration = 0;
let currentTimbre = "clean";

/* ───────── 状态与提示 ───────── */

function setStatus(text, state) {
  statusEl.textContent = text;
  if (state) statusLed.dataset.state = state;
}

function setLed(state) {
  statusLed.dataset.state = state;
}

function friendlyError(error) {
  const code = error && error.status;
  if (code === 403) return "没有拿到你的同意，所以不会保存这段录音。";
  if (code === 409) return "这段作品的原始母带已经锁存，不能覆盖。想重录一段，请点右上角「新建作品」。";
  if (code === 400) return "还没有保存录音，先录一段哼唱再转 MIDI。";
  if (code === 404) return "这个作品找不到了，我给你新建一个。";
  return (error && error.message) || "出了点问题";
}

async function api(path, options) {
  const response = await fetch(path, options);
  if (!response.ok) {
    let detail = "";
    try {
      const data = await response.json();
      detail = data && data.detail ? data.detail : "";
    } catch (_) {
      detail = "";
    }
    const error = new Error(detail || ("请求没成功（" + response.status + "）"));
    error.status = response.status;
    throw error;
  }
  const type = response.headers.get("content-type") || "";
  if (type.includes("application/json")) return response.json();
  return response;
}

/* ───────── 工程 ───────── */

async function ensureProject() {
  if (projectId) {
    const existing = await fetch("/api/projects/" + projectId);
    if (existing.ok) return projectId;
  }
  const created = await api("/api/projects", { method: "POST" });
  projectId = created.id;
  localStorage.setItem("museProjectId", projectId);
  return projectId;
}

function shortId(id) {
  return id ? String(id).replace(/[^a-zA-Z0-9]/g, "").slice(0, 6).toUpperCase() : "——";
}

function flash(el) {
  el.classList.remove("flash");
  void el.offsetWidth;
  el.classList.add("flash");
}

function updateBadges() {
  const hasAudio = !!(project && project.originalAudio);
  masterBadge.textContent = hasAudio ? "母带：已锁存" : "母带：未录";
  masterBadge.dataset.state = hasAudio ? "locked" : "empty";
  lockBadge.textContent = hasAudio ? "原始母带已受保护，绝不覆盖" : "尚未录音";
  lockBadge.dataset.state = hasAudio ? "locked" : "empty";

  const melodyV = project && project.melody ? project.melody.version || 0 : 0;
  const lyricsV = project && project.lyrics ? project.lyrics.version || 0 : 0;
  melodyVersionEl.textContent = "旋律 v" + melodyV;
  lyricsVersionEl.textContent = "歌词 v" + lyricsV;
  lyricsVersionTag.textContent = "v" + lyricsV;
}

function resetUi() {
  stopPlayback();
  isDemo = false;
  currentNotes = [];
  baseNotes = [];
  selectedIndex = -1;
  currentPreview = null;
  currentLyrics = "";
  lyricsBox.value = "";
  warningsEl.hidden = true;
  warningsEl.textContent = "";
  previewBox.hidden = true;
  originalPlayer.removeAttribute("src");
  coachReply.textContent = "教练在待机。你先录一段，或者直接问我。";
  renderNotes([]);
  updateLyricsCount();
}

async function refresh() {
  await ensureProject();
  project = await api("/api/projects/" + projectId);
  projectShort.textContent = shortId(project.id);

  if (project.originalAudio) {
    if (!originalPlayer.getAttribute("src")) {
      originalPlayer.src = "/api/projects/" + projectId + "/audio";
    }
  }

  isDemo = false;
  baseNotes = (project.melody && project.melody.notes) || [];
  renderNotes(baseNotes);

  if (baseNotes.length && !downloadMidi.dataset.ready) {
    downloadMidi.href = "/api/projects/" + projectId + "/midi";
    downloadMidi.dataset.ready = "1";
    downloadMidi.classList.remove("is-disabled");
    downloadMidi.setAttribute("aria-disabled", "false");
  }
  if (!baseNotes.length) {
    downloadMidi.classList.add("is-disabled");
    downloadMidi.setAttribute("aria-disabled", "true");
    delete downloadMidi.dataset.ready;
  }

  showWarnings(project.analysis && project.analysis.warnings);

  if (project.lyrics && (project.lyrics.text || !currentLyrics)) {
    currentLyrics = project.lyrics.text || "";
    lyricsBox.value = currentLyrics;
  }
  updateLyricsCount();
  updateBadges();
  showPreview(project.preview);
}

/* ───────── 录音座 ───────── */

function buildLedMeter() {
  ledMeter.innerHTML = "";
  for (let i = 0; i < LED_SEGMENTS; i += 1) {
    const seg = document.createElement("span");
    seg.className = "led-seg";
    seg.dataset.zone = i < 16 ? "green" : i < 21 ? "amber" : "red";
    ledMeter.appendChild(seg);
  }
}

function lightMeter(level) {
  const lit = Math.round(Math.max(0, Math.min(1, level)) * LED_SEGMENTS);
  const segs = ledMeter.children;
  for (let i = 0; i < segs.length; i += 1) {
    segs[i].classList.toggle("on", i < lit);
  }
}

function sizeScope() {
  const dpr = window.devicePixelRatio || 1;
  const w = scope.clientWidth || 600;
  const h = scope.clientHeight || 150;
  scope.width = Math.round(w * dpr);
  scope.height = Math.round(h * dpr);
  const ctx = scope.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  return { w: w, h: h };
}

function drawScopeIdle() {
  const ctx = scope.getContext("2d");
  const size = sizeScope();
  const w = size.w;
  const h = size.h;
  ctx.clearRect(0, 0, w, h);
  ctx.strokeStyle = "rgba(255,255,255,0.06)";
  ctx.lineWidth = 1;
  for (let i = 1; i < 6; i += 1) {
    const y = (h / 6) * i;
    ctx.beginPath();
    ctx.moveTo(0, y);
    ctx.lineTo(w, y);
    ctx.stroke();
  }
  ctx.strokeStyle = "#F59E0B";
  ctx.globalAlpha = 0.45;
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.moveTo(0, h / 2);
  ctx.lineTo(w, h / 2);
  ctx.stroke();
  ctx.globalAlpha = 1;
  ctx.fillStyle = "#6B7280";
  ctx.font = "15px 'PingFang SC','Microsoft YaHei',sans-serif";
  ctx.textAlign = "center";
  ctx.fillText("按下 REC 开始哼唱，结束前绝不上传", w / 2, h / 2 - 14);
}

function drawScope() {
  const ctx = scope.getContext("2d");
  const size = sizeScope();
  const w = size.w;
  const h = size.h;
  const buffer = new Uint8Array(analyser.fftSize);
  analyser.getByteTimeDomainData(buffer);

  ctx.clearRect(0, 0, w, h);
  ctx.strokeStyle = "rgba(255,255,255,0.06)";
  ctx.lineWidth = 1;
  for (let i = 1; i < 6; i += 1) {
    const y = (h / 6) * i;
    ctx.beginPath();
    ctx.moveTo(0, y);
    ctx.lineTo(w, y);
    ctx.stroke();
  }

  ctx.strokeStyle = "#F59E0B";
  ctx.lineWidth = 2;
  ctx.beginPath();
  const step = w / (buffer.length - 1);
  for (let i = 0; i < buffer.length; i += 1) {
    const v = (buffer[i] - 128) / 128;
    const y = h / 2 + v * (h / 2 - 6);
    if (i === 0) ctx.moveTo(0, y);
    else ctx.lineTo(i * step, y);
  }
  ctx.stroke();

  let peak = 0;
  for (let i = 0; i < buffer.length; i += 1) {
    peak = Math.max(peak, Math.abs(buffer[i] - 128) / 128);
  }
  lightMeter(Math.pow(peak, 0.6) * 1.25);
}

function meterLoop() {
  drawScope();
  const elapsed = (performance.now() - recordStartAt) / 1000;
  recTimer.textContent = formatTimer(elapsed);
  meterRaf = requestAnimationFrame(meterLoop);
}

function formatTimer(seconds) {
  const m = Math.floor(seconds / 60);
  const s = seconds - m * 60;
  return String(m).padStart(2, "0") + ":" + s.toFixed(1).padStart(4, "0");
}

function stopMeter() {
  cancelAnimationFrame(meterRaf);
  clearInterval(timerTimer);
  lightMeter(0);
  drawScopeIdle();
  timerBox.classList.remove("is-live");
  if (meterContext) {
    meterContext.close().catch(() => {});
    meterContext = null;
    analyser = null;
  }
}

startBtn.addEventListener("click", async () => {
  try {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      throw new Error("这个浏览器不能录音");
    }
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    recordStream = stream;
    chunks = [];
    mediaRecorder = new MediaRecorder(stream);
    mediaRecorder.ondataavailable = (event) => {
      if (event.data.size > 0) chunks.push(event.data);
    };
    mediaRecorder.start();

    meterContext = new (window.AudioContext || window.webkitAudioContext)();
    analyser = meterContext.createAnalyser();
    analyser.fftSize = 1024;
    meterContext.createMediaStreamSource(stream).connect(analyser);

    recordStartAt = performance.now();
    timerBox.classList.add("is-live");
    meterLoop();

    startBtn.disabled = true;
    startBtn.classList.add("is-live");
    stopBtn.disabled = false;
    micGuide.hidden = true;
    setStatus("正在录音。结束前不会上传任何声音。", "rec");
  } catch (error) {
    micGuide.hidden = false;
    setStatus("没能开始录音：" + error.message + "。没有你的同意或没有麦克风时，我们不会采集声音。", "warn");
  }
});

stopBtn.addEventListener("click", async () => {
  if (!mediaRecorder) return;
  const stopped = new Promise((resolve) => {
    mediaRecorder.onstop = resolve;
  });
  mediaRecorder.stop();
  recordStream.getTracks().forEach((track) => track.stop());
  await stopped;
  stopMeter();

  startBtn.disabled = false;
  startBtn.classList.remove("is-live");
  stopBtn.disabled = true;

  try {
    const blob = new Blob(chunks, { type: mediaRecorder.mimeType || "audio/webm" });
    await ensureProject();
    setStatus("正在保存原始母带…", "busy");
    const form = new FormData();
    form.append("consent", "true");
    form.append("file", blob, "hum.webm");
    await api("/api/projects/" + projectId + "/recordings", { method: "POST", body: form });
    originalPlayer.setAttribute("src", "");
    await refresh();
    setStatus("录音已保存，刷新不丢，原始母带绝不被覆盖。", "ok");
  } catch (error) {
    setStatus("保存没成功：" + friendlyError(error), "warn");
  } finally {
    mediaRecorder = null;
    recordStream = null;
  }
});

newProjectBtn.addEventListener("click", async () => {
  try {
    const created = await api("/api/projects", { method: "POST" });
    projectId = created.id;
    localStorage.setItem("museProjectId", projectId);
    project = null;
    resetUi();
    await refresh();
    setStatus("已经开了新作品，麦克风还没开。按下 REC 才开始录。", "idle");
  } catch (error) {
    setStatus("新建作品没成功：" + friendlyError(error), "warn");
  }
});

/* ───────── 摇滚 Riff 样例（仅本地模拟音符） ───────── */

demoRiffBtn.addEventListener("click", () => {
  const riff = [
    [0.0, 0.35, 52], [0.4, 0.75, 55], [0.8, 1.15, 57], [1.2, 1.9, 59],
    [2.0, 2.35, 57], [2.4, 2.75, 55], [2.8, 3.5, 52], [3.6, 3.95, 55],
    [4.0, 4.35, 57], [4.4, 4.75, 59], [4.8, 5.2, 62], [5.3, 6.2, 64]
  ];
  const notes = riff.map(([start, end, midi]) => ({
    start: start,
    end: end,
    pitchMidi: midi,
    pitchHz: midiToHz(midi, 0),
    centsFromSemitone: 0,
    confidence: 1,
    source: "demo"
  }));
  isDemo = true;
  baseNotes = [];
  selectedIndex = -1;
  renderNotes(notes);
  showWarnings([]);
  previewNotesBtn.disabled = true;
  downloadMidi.classList.add("is-disabled");
  downloadMidi.setAttribute("aria-disabled", "true");
  setStatus("这是本地模拟的摇滚 Riff 样例，只用来试玩钢琴卷帘和音色，不会当成你的录音保存。", "busy");
});

/* ───────── 音符工具 ───────── */

function midiToHz(midi, cents) {
  return 440 * Math.pow(2, (Number(midi) + Number(cents || 0) / 100 - 69) / 12);
}

function midiName(midi) {
  const n = Number(midi);
  return NOTE_NAMES[((n % 12) + 12) % 12] + (Math.floor(n / 12) - 1);
}

function isBlackKey(midi) {
  return [1, 3, 6, 8, 10].indexOf(((Number(midi) % 12) + 12) % 12) >= 0;
}

function centsLabel(cents) {
  const c = Number(cents || 0);
  return (c >= 0 ? "+" : "") + c.toFixed(1) + "¢";
}

function showWarnings(list) {
  const items = (list || []).filter(Boolean);
  if (!items.length) {
    warningsEl.hidden = true;
    warningsEl.textContent = "";
    return;
  }
  warningsEl.hidden = false;
  warningsEl.textContent = items.join(" ");
}

function renderNotes(notes) {
  currentNotes = (notes || []).map((note) => Object.assign({}, note));
  selectedIndex = -1;
  renderNoteTable();
  renderRoll();
  updateSelectedInfo();
  noteCountEl.textContent = currentNotes.length + " 个音符";
  rollEmpty.hidden = currentNotes.length > 0;
  previewNotesBtn.disabled = isDemo || !currentNotes.length;
  if (!isDemo) {
    previewNotesBtn.disabled = !currentNotes.length;
  }
}

function renderNoteTable() {
  noteBody.innerHTML = "";
  currentNotes.forEach((note, index) => {
    const row = document.createElement("tr");
    row.dataset.index = String(index);
    if (index === selectedIndex) row.classList.add("is-selected");

    const nameCell = document.createElement("td");
    nameCell.textContent = midiName(note.pitchMidi);

    const startCell = document.createElement("td");
    startCell.appendChild(makeNumberInput(index, "start", note.start, 0.01));

    const endCell = document.createElement("td");
    endCell.appendChild(makeNumberInput(index, "end", note.end, 0.01));

    const midiCell = document.createElement("td");
    midiCell.appendChild(makeNumberInput(index, "pitchMidi", note.pitchMidi, 1));

    const centsCell = document.createElement("td");
    const cents = Number(note.centsFromSemitone || 0);
    centsCell.textContent = centsLabel(cents);
    if (Math.abs(cents) >= 30) centsCell.classList.add("cents-warn");

    const indexCell = document.createElement("td");
    indexCell.textContent = String(index + 1);

    row.append(indexCell, nameCell, startCell, endCell, midiCell, centsCell);
    row.addEventListener("click", () => selectNote(index));
    noteBody.appendChild(row);
  });
}

function makeNumberInput(index, field, value, step) {
  const input = document.createElement("input");
  input.type = "number";
  input.step = String(step);
  input.value = Number(value).toFixed(step === 1 ? 0 : 2);
  input.dataset.index = String(index);
  input.dataset.field = field;
  input.addEventListener("change", () => {
    const note = currentNotes[index];
    if (!note) return;
    const next = Number(input.value);
    if (!Number.isFinite(next)) return;
    note[field] = next;
    if (field === "pitchMidi") {
      note.pitchMidi = Math.max(0, Math.min(127, Math.round(next)));
      note.pitchHz = midiToHz(note.pitchMidi, note.centsFromSemitone);
    }
    if (note.end <= note.start) note.end = note.start + 0.05;
    renderNoteTable();
    renderRoll();
    updateSelectedInfo();
    setStatus("改好了，这是本地改动。点「预览音符修改」才会生成待确认的预览。", "busy");
  });
  return input;
}

function selectNote(index) {
  selectedIndex = index;
  renderNoteTable();
  renderRoll();
  updateSelectedInfo();
}

function updateSelectedInfo() {
  const note = currentNotes[selectedIndex];
  if (!note) {
    selectedInfo.textContent = currentNotes.length ? "点一下卷帘里的音符就能选中" : "还没有音符";
    return;
  }
  selectedInfo.textContent =
    "第 " + (selectedIndex + 1) + " 个 · " + midiName(note.pitchMidi) +
    " · " + centsLabel(note.centsFromSemitone) +
    " · " + Number(note.start).toFixed(2) + "–" + Number(note.end).toFixed(2) + " 秒";
}

function nudgeSelected(delta) {
  const note = currentNotes[selectedIndex];
  if (!note) {
    setStatus("先点一下卷帘里的音符，选中之后再微调。", "idle");
    return;
  }
  note.pitchMidi = Math.max(0, Math.min(127, Number(note.pitchMidi) + delta));
  note.pitchHz = midiToHz(note.pitchMidi, note.centsFromSemitone);
  renderNoteTable();
  renderRoll();
  updateSelectedInfo();
  setStatus("已调到 " + midiName(note.pitchMidi) + "。点「预览音符修改」生成待确认的预览。", "busy");
}

document.querySelectorAll("[data-nudge]").forEach((button) => {
  button.addEventListener("click", () => nudgeSelected(Number(button.dataset.nudge)));
});

/* ───────── 钢琴卷帘 ───────── */

function rollGeometry() {
  const duration = currentNotes.reduce((max, note) => Math.max(max, Number(note.end)), 0);
  const lowest = currentNotes.reduce((min, note) => Math.min(min, Number(note.pitchMidi)), 127);
  const highest = currentNotes.reduce((max, note) => Math.max(max, Number(note.pitchMidi)), 0);
  let lo = currentNotes.length ? lowest - 2 : 60;
  let hi = currentNotes.length ? highest + 2 : 72;
  if (hi - lo < 12) {
    const pad = Math.ceil((12 - (hi - lo)) / 2);
    lo -= pad;
    hi += pad;
  }
  const rows = hi - lo + 1;
  const plotH = ROLL_HEIGHT - AXIS_HEIGHT;
  const rowH = plotH / rows;
  const width = Math.max(rollScroll.clientWidth || 640, KEY_GUTTER + duration * PX_PER_SEC + 60);
  return { lo, hi, rows, rowH, plotH, width, duration };
}

function renderRoll(playhead) {
  const geo = rollGeometry();
  const dpr = window.devicePixelRatio || 1;
  rollCanvas.style.width = geo.width + "px";
  rollCanvas.width = Math.round(geo.width * dpr);
  rollCanvas.height = Math.round(ROLL_HEIGHT * dpr);
  const ctx = rollCanvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

  ctx.fillStyle = "#0A0B0E";
  ctx.fillRect(0, 0, geo.width, ROLL_HEIGHT);

  // 行底色与刻线
  for (let i = 0; i < geo.rows; i += 1) {
    const midi = geo.hi - i;
    const y = i * geo.rowH;
    if (isBlackKey(midi)) {
      ctx.fillStyle = "rgba(255,255,255,0.025)";
      ctx.fillRect(KEY_GUTTER, y, geo.width - KEY_GUTTER, geo.rowH);
    }
    ctx.strokeStyle = "rgba(43,47,58,0.7)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(KEY_GUTTER, Math.round(y) + 0.5);
    ctx.lineTo(geo.width, Math.round(y) + 0.5);
    ctx.stroke();
  }

  // 竖向时间刻线
  ctx.font = "11px 'JetBrains Mono', ui-monospace, Consolas, monospace";
  ctx.textAlign = "left";
  ctx.textBaseline = "middle";
  for (let t = 0; KEY_GUTTER + t * PX_PER_SEC < geo.width; t += 0.5) {
    const x = KEY_GUTTER + t * PX_PER_SEC;
    ctx.strokeStyle = Number.isInteger(t) ? "rgba(43,47,58,0.95)" : "rgba(43,47,58,0.45)";
    ctx.beginPath();
    ctx.moveTo(Math.round(x) + 0.5, 0);
    ctx.lineTo(Math.round(x) + 0.5, geo.plotH);
    ctx.stroke();
    if (Number.isInteger(t)) {
      ctx.fillStyle = "#6B7280";
      ctx.fillText(t + " 秒", x + 4, geo.plotH + AXIS_HEIGHT / 2);
    }
  }

  // 左侧琴键 / 音名轴
  ctx.fillStyle = "#12141A";
  ctx.fillRect(0, 0, KEY_GUTTER, ROLL_HEIGHT);
  for (let i = 0; i < geo.rows; i += 1) {
    const midi = geo.hi - i;
    const y = i * geo.rowH;
    const black = isBlackKey(midi);
    ctx.fillStyle = black ? "#14161B" : "#C9CDD6";
    ctx.fillRect(0, y, black ? KEY_GUTTER - 20 : KEY_GUTTER - 6, Math.max(1, geo.rowH - 1));
    if (geo.rowH >= 9 || midi % 12 === 0) {
      ctx.save();
      ctx.textAlign = "right";
      ctx.fillStyle = black ? "#9CA3AF" : "#0E0F12";
      ctx.fillText(midiName(midi), KEY_GUTTER - 8, y + geo.rowH / 2);
      ctx.restore();
    }
  }
  ctx.strokeStyle = "#2B2F3A";
  ctx.beginPath();
  ctx.moveTo(KEY_GUTTER + 0.5, 0);
  ctx.lineTo(KEY_GUTTER + 0.5, ROLL_HEIGHT);
  ctx.stroke();

  // 音符条
  noteRects = [];
  currentNotes.forEach((note, index) => {
    const x = KEY_GUTTER + Number(note.start) * PX_PER_SEC;
    const w = Math.max(8, (Number(note.end) - Number(note.start)) * PX_PER_SEC);
    const row = geo.hi - Number(note.pitchMidi);
    const y = row * geo.rowH + 1;
    const h = Math.max(6, geo.rowH - 2);
    const cents = Number(note.centsFromSemitone || 0);
    const selected = index === selectedIndex;

    ctx.fillStyle = Math.abs(cents) >= 30 ? "#D97706" : "#F59E0B";
    roundRect(ctx, x, y, w, h, 3);
    ctx.fill();
    if (selected) {
      ctx.strokeStyle = "#FFFFFF";
      ctx.lineWidth = 2;
      roundRect(ctx, x + 1, y + 1, w - 2, h - 2, 3);
      ctx.stroke();
    }
    if (Math.abs(cents) >= 30) {
      ctx.fillStyle = "#EF4444";
      ctx.fillRect(x, y, 3, h);
    }
    if (w > 46 && h >= 10) {
      ctx.fillStyle = "#0E0F12";
      ctx.font = "11px 'JetBrains Mono', ui-monospace, Consolas, monospace";
      ctx.textAlign = "left";
      ctx.fillText(midiName(note.pitchMidi) + " " + centsLabel(cents), x + 6, y + h / 2);
    }
    noteRects.push({ x: x, y: y, w: w, h: h, index: index });
  });

  if (typeof playhead === "number") {
    const px = KEY_GUTTER + playhead * PX_PER_SEC;
    ctx.strokeStyle = "#22C55E";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(px, 0);
    ctx.lineTo(px, geo.plotH);
    ctx.stroke();
  }
}

function roundRect(ctx, x, y, w, h, r) {
  const radius = Math.min(r, w / 2, h / 2);
  ctx.beginPath();
  ctx.moveTo(x + radius, y);
  ctx.arcTo(x + w, y, x + w, y + h, radius);
  ctx.arcTo(x + w, y + h, x, y + h, radius);
  ctx.arcTo(x, y + h, x, y, radius);
  ctx.arcTo(x, y, x + w, y, radius);
  ctx.closePath();
}

rollCanvas.addEventListener("click", (event) => {
  const rect = rollCanvas.getBoundingClientRect();
  const x = event.clientX - rect.left;
  const y = event.clientY - rect.top;
  let hit = -1;
  noteRects.forEach((item) => {
    if (x >= item.x && x <= item.x + item.w && y >= item.y && y <= item.y + item.h) hit = item.index;
  });
  if (hit >= 0) {
    selectNote(hit);
    const row = noteBody.querySelector('tr[data-index="' + hit + '"]');
    if (row && $("noteFold").open) row.scrollIntoView({ block: "nearest" });
  }
});

window.addEventListener("resize", () => {
  if (playingNotes) return;
  renderRoll();
  if (!analyser) drawScopeIdle();
});

/* ───────── Web Audio 回放 ───────── */

function makeVoice(context, timbre) {
  const out = context.createGain();
  const filter = context.createBiquadFilter();
  filter.type = "lowpass";
  let oscillators = [];

  if (timbre === "clean") {
    filter.frequency.value = 2600;
    const tri = context.createOscillator();
    tri.type = "triangle";
    const saw = context.createOscillator();
    saw.type = "sawtooth";
    const sawGain = context.createGain();
    sawGain.gain.value = 0.35;
    tri.connect(filter);
    saw.connect(sawGain);
    sawGain.connect(filter);
    oscillators = [tri, saw];
  } else if (timbre === "tube") {
    filter.frequency.value = 1400;
    filter.Q.value = 1.2;
    const shaper = context.createWaveShaper();
    const curve = new Float32Array(256);
    for (let i = 0; i < 256; i += 1) {
      const x = (i / 255) * 2 - 1;
      curve[i] = Math.tanh(x * 2.2);
    }
    shaper.curve = curve;
    const saw = context.createOscillator();
    saw.type = "sawtooth";
    saw.connect(shaper);
    shaper.connect(filter);
    oscillators = [saw];
  } else {
    filter.frequency.value = 3400;
    const square = context.createOscillator();
    square.type = "square";
    const saw = context.createOscillator();
    saw.type = "sawtooth";
    saw.detune.value = 9;
    const sawGain = context.createGain();
    sawGain.gain.value = 0.6;
    square.connect(filter);
    saw.connect(sawGain);
    sawGain.connect(filter);
    oscillators = [square, saw];
  }

  filter.connect(out);
  out.connect(context.destination);
  return { out: out, oscillators: oscillators, timbre: timbre };
}

function scheduleNote(context, voice, note, when) {
  const freq = midiToHz(note.pitchMidi, note.centsFromSemitone);
  const start = Math.max(0, Number(note.start));
  const dur = Math.max(0.08, Number(note.end) - start);
  const t0 = when + start;
  const t1 = t0 + dur;

  voice.oscillators.forEach((osc) => {
    osc.frequency.setValueAtTime(freq, t0);
  });

  const peak = voice.timbre === "clean" ? 0.16 : voice.timbre === "tube" ? 0.12 : 0.09;
  const gain = voice.out.gain;
  gain.gain.setValueAtTime(0.0001, t0);
  if (voice.timbre === "clean") {
    gain.gain.linearRampToValueAtTime(peak, t0 + 0.008);
    gain.gain.exponentialRampToValueAtTime(peak * 0.25, t0 + Math.min(dur, 0.5));
  } else if (voice.timbre === "tube") {
    gain.gain.linearRampToValueAtTime(peak, t0 + 0.03);
  } else {
    gain.gain.linearRampToValueAtTime(peak, t0 + 0.05);
  }
  gain.gain.setValueAtTime(gain.gain.value, Math.max(t0 + 0.06, t1 - 0.05));
  gain.gain.linearRampToValueAtTime(0.0001, t1);

  voice.oscillators.forEach((osc) => {
    osc.start(t0);
    osc.stop(t1 + 0.02);
  });
}

function playNotes(notes, label) {
  if (!notes || !notes.length) {
    setStatus("现在没有可以播放的音符。", "idle");
    return;
  }
  stopPlayback();
  const Context = window.AudioContext || window.webkitAudioContext;
  playContext = new Context();
  playingNotes = notes;
  const startAt = playContext.currentTime + 0.05;
  playStartAt = startAt;
  playDuration = notes.reduce((max, note) => Math.max(max, Number(note.end)), 0) + 0.3;

  notes.forEach((note) => {
    scheduleNote(playContext, makeVoice(playContext, currentTimbre), note, startAt);
  });

  playMidiBtn.textContent = "停止";
  setStatus((label || "正在播放旋律") + "，卷帘上的绿线就是播放头。", "busy");

  const tick = () => {
    if (!playContext || !playingNotes) return;
    const t = playContext.currentTime - playStartAt;
    if (t >= playDuration) {
      stopPlayback();
      return;
    }
    renderRoll(Math.max(0, t));
    playRaf = requestAnimationFrame(tick);
  };
  playRaf = requestAnimationFrame(tick);
}

function stopPlayback() {
  cancelAnimationFrame(playRaf);
  if (playContext) {
    playContext.close().catch(() => {});
    playContext = null;
  }
  playingNotes = null;
  playMidiBtn.textContent = "播放";
  auditionPreviewBtn.textContent = "试听预览旋律";
  renderRoll();
}

playMidiBtn.addEventListener("click", () => {
  if (playingNotes) stopPlayback();
  else playNotes(currentNotes, "正在播放旋律");
});

document.querySelectorAll("[data-timbre]").forEach((chip) => {
  chip.addEventListener("click", () => {
    currentTimbre = chip.dataset.timbre;
    document.querySelectorAll("[data-timbre]").forEach((other) => {
      other.classList.toggle("is-on", other === chip);
    });
    if (playingNotes) {
      const notes = playingNotes;
      stopPlayback();
      playNotes(notes, "已切换音色，正在播放");
    } else {
      setStatus("音色已切到「" + chip.textContent + "」，点播放听听看。", "idle");
    }
  });
});

/* ───────── 分析 ───────── */

analyzeBtn.addEventListener("click", async () => {
  try {
    await ensureProject();
    analyzeBtn.disabled = true;
    analyzeBtn.textContent = "分析中…";
    setStatus("正在用本地音频算法分析音高，不让语言模型瞎猜…", "busy");
    const result = await api("/api/projects/" + projectId + "/analyze", { method: "POST" });
    isDemo = false;
    baseNotes = result.notes || [];
    renderNotes(baseNotes);
    showWarnings(result.warnings);
    downloadMidi.href = "/api/projects/" + projectId + "/midi";
    downloadMidi.dataset.ready = "1";
    downloadMidi.classList.remove("is-disabled");
    downloadMidi.setAttribute("aria-disabled", "false");
    await refresh();
    if (baseNotes.length) {
      setStatus("已经得到可以编辑的 MIDI，音分也留着。点「下载 .mid」就能带走。", "ok");
    } else {
      setStatus("这段没听清，我们没有硬写音符。换个安静点的地方再哼一次试试。", "warn");
    }
  } catch (error) {
    setStatus("分析没有完成：" + friendlyError(error), "warn");
  } finally {
    analyzeBtn.disabled = false;
    analyzeBtn.textContent = "转成 MIDI";
  }
});

/* ───────── 预览与写入 ───────── */

function buildMelodySummary(previewNotes) {
  const frag = document.createDocumentFragment();
  const line = (text, cls) => {
    const p = document.createElement("p");
    p.className = cls || "sum-line";
    p.textContent = text;
    frag.appendChild(p);
  };

  line("音符数量：现在 " + baseNotes.length + " 个 → 预览 " + previewNotes.length + " 个");

  const changes = [];
  const count = Math.min(baseNotes.length, previewNotes.length);
  for (let i = 0; i < count; i += 1) {
    const before = Number(baseNotes[i].pitchMidi);
    const after = Number(previewNotes[i].pitchMidi);
    if (before !== after) {
      changes.push("第 " + (i + 1) + " 个：" + midiName(before) + " → " + midiName(after) +
        "（" + (after > before ? "+" : "") + (after - before) + " 半音）");
    }
  }
  if (changes.length) {
    line("音高改动 " + changes.length + " 处：");
    const ul = document.createElement("ul");
    changes.slice(0, 8).forEach((text) => {
      const li = document.createElement("li");
      li.textContent = text;
      ul.appendChild(li);
    });
    if (changes.length > 8) {
      const li = document.createElement("li");
      li.textContent = "……还有 " + (changes.length - 8) + " 处";
      ul.appendChild(li);
    }
    frag.appendChild(ul);
  } else {
    line("音高没有变化，改的是起止时间或只是重新确认一遍。", "sum-muted");
  }

  const off = previewNotes.filter((note) => Math.abs(Number(note.centsFromSemitone || 0)) >= 30).length;
  if (off) line("其中 " + off + " 个音符偏离标准音高超过 30 音分，条上带红线标记。", "sum-muted");
  return frag;
}

function buildLyricsSummary(newText) {
  const frag = document.createDocumentFragment();
  const label = (text) => {
    const p = document.createElement("p");
    p.className = "sum-muted";
    p.textContent = text;
    frag.appendChild(p);
  };
  const block = (text, cls) => {
    const p = document.createElement("p");
    p.className = "lyric-block " + cls;
    p.textContent = text;
    frag.appendChild(p);
  };

  label("现在的词（" + countChars(currentLyrics) + " 字）：");
  block(currentLyrics || "（还没有词）", "diff-old");
  label("写入后的词（" + countChars(newText) + " 字）：");
  block(newText || "（空）", "diff-new");
  return frag;
}

function showPreview(preview) {
  if (!preview) {
    previewBox.hidden = true;
    currentPreview = null;
    return;
  }
  currentPreview = preview;
  previewBox.hidden = false;
  previewSummary.innerHTML = "";

  if (preview.kind === "lyrics") {
    previewKind.textContent = "歌词修改预览";
    previewSummary.appendChild(buildLyricsSummary(preview.lyrics || ""));
    auditionPreviewBtn.hidden = true;
  } else {
    previewKind.textContent = "旋律修改预览";
    const notes = preview.notes || [];
    previewSummary.appendChild(buildMelodySummary(notes));
    auditionPreviewBtn.hidden = !notes.length;
  }
  previewText.textContent = JSON.stringify(preview, null, 2);
}

previewNotesBtn.addEventListener("click", async () => {
  if (isDemo) {
    setStatus("样例只是本地试玩，不会生成预览。先录一段自己的哼唱吧。", "idle");
    return;
  }
  if (!currentNotes.length) {
    setStatus("现在还没有音符可以预览。", "idle");
    return;
  }
  try {
    await ensureProject();
    const notes = currentNotes.map((note) => {
      const copy = Object.assign({}, note);
      copy.pitchMidi = Number(copy.pitchMidi);
      copy.pitchHz = midiToHz(copy.pitchMidi, copy.centsFromSemitone);
      return copy;
    });
    const preview = await api("/api/projects/" + projectId + "/melody/preview", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ notes: notes }),
    });
    showPreview(preview);
    previewBox.scrollIntoView({ behavior: "smooth", block: "nearest" });
    setStatus("这是预览，确认后才会写入新版本。", "busy");
  } catch (error) {
    setStatus("生成预览没成功：" + friendlyError(error), "warn");
  }
});

auditionPreviewBtn.addEventListener("click", () => {
  if (playingNotes) {
    stopPlayback();
    return;
  }
  const notes = currentPreview && currentPreview.notes;
  if (!notes || !notes.length) return;
  auditionPreviewBtn.textContent = "停止试听";
  playNotes(notes, "正在试听预览旋律");
});

discardPreviewBtn.addEventListener("click", () => {
  previewBox.hidden = true;
  setStatus("先不写入，正式版本一个字都没动。你随时可以重新生成预览。", "idle");
});

commitBtn.addEventListener("click", async () => {
  if (!currentPreview || !currentPreview.previewId) return;
  try {
    await api("/api/projects/" + projectId + "/previews/" + currentPreview.previewId + "/commit", {
      method: "POST",
    });
    previewBox.hidden = true;
    currentPreview = null;
    await refresh();
    flash(melodyVersionEl);
    flash(lyricsVersionEl);
    setStatus("新版本已写入，原始母带安然无恙。", "ok");
  } catch (error) {
    setStatus("写入没成功：" + friendlyError(error), "warn");
  }
});

/* ───────── 歌词与教练 ───────── */

function countChars(text) {
  return (text || "").replace(/\s/g, "").length;
}

function updateLyricsCount() {
  lyricsCount.textContent = countChars(lyricsBox.value) + " 字";
}

lyricsBox.addEventListener("input", updateLyricsCount);

async function askCoach(message) {
  if (!message || !message.trim()) {
    setStatus("先写一句想对教练说的话。", "idle");
    return;
  }
  try {
    await ensureProject();
    coachBtn.disabled = true;
    coachBtn.textContent = "发送中…";
    coachReply.textContent = "教练正在想…";
    setStatus("正在问本地教练，不会产生任何费用。", "busy");
    const reply = await api("/api/projects/" + projectId + "/coach", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: message }),
    });
    coachReply.textContent = reply.message || "教练没有说话。";
    if (reply.preview) {
      showPreview(reply.preview);
      previewBox.scrollIntoView({ behavior: "smooth", block: "nearest" });
      setStatus("有修改待你确认。确认之前正式版本不会变。", "busy");
    } else {
      setStatus("教练回话了，没有要写入的修改。", "ok");
    }
  } catch (error) {
    coachReply.textContent = "教练没接上话：" + friendlyError(error);
    setStatus("问教练没成功：" + friendlyError(error), "warn");
  } finally {
    coachBtn.disabled = false;
    coachBtn.textContent = "发给教练";
  }
}

coachBtn.addEventListener("click", () => askCoach(coachBox.value));

document.querySelectorAll("[data-ask]").forEach((chip) => {
  chip.addEventListener("click", () => {
    coachBox.value = chip.dataset.ask;
    askCoach(chip.dataset.ask);
  });
});

lyricsToCoachBtn.addEventListener("click", () => {
  const text = lyricsBox.value.trim();
  if (!text) {
    setStatus("歌词还是空的，先写两句再让教练出预览。", "idle");
    return;
  }
  const message = "把歌词改成：" + text;
  coachBox.value = message;
  askCoach(message);
});

/* ───────── 启动 ───────── */

buildLedMeter();
lightMeter(0);
drawScopeIdle();
renderNotes([]);
updateLyricsCount();

if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
  micGuide.hidden = false;
}

refresh()
  .then(() => {
    if (project && project.originalAudio) {
      setStatus("录音已保存，刷新不丢，原始母带绝不被覆盖。", "ok");
    } else if (project && project.melody && project.melody.notes.length) {
      setStatus("旋律已经在了，可以直接播放、微调或者找教练聊。", "ok");
    } else {
      setStatus("还没开始。按下 REC 之后才会开启麦克风。", "idle");
    }
  })
  .catch((error) => {
    setStatus("读取作品失败：" + friendlyError(error), "warn");
  });
