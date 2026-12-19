const statusEl = document.getElementById("status");
const startBtn = document.getElementById("startBtn");
const stopBtn = document.getElementById("stopBtn");
const analyzeBtn = document.getElementById("analyzeBtn");
const playMidiBtn = document.getElementById("playMidiBtn");
const downloadMidi = document.getElementById("downloadMidi");
const originalPlayer = document.getElementById("originalPlayer");
const noteBody = document.getElementById("noteBody");
const warningsEl = document.getElementById("warnings");
const lyricsBox = document.getElementById("lyricsBox");
const coachBox = document.getElementById("coachBox");
const coachBtn = document.getElementById("coachBtn");
const coachReply = document.getElementById("coachReply");
const previewBox = document.getElementById("previewBox");
const previewText = document.getElementById("previewText");
const commitBtn = document.getElementById("commitBtn");
const previewNotesBtn = document.getElementById("previewNotesBtn");

let projectId = localStorage.getItem("museProjectId");
let mediaRecorder = null;
let chunks = [];
let currentNotes = [];
let currentPreviewId = null;

function setStatus(text) {
  statusEl.textContent = text;
}

async function api(path, options) {
  const response = await fetch(path, options);
  if (!response.ok) {
    const detail = await response.text();
    throw new Error(detail || response.statusText);
  }
  const type = response.headers.get("content-type") || "";
  if (type.includes("application/json")) {
    return response.json();
  }
  return response;
}

async function ensureProject() {
  if (projectId) {
    const existing = await fetch("/api/projects/" + projectId);
    if (existing.ok) {
      return projectId;
    }
  }
  const created = await api("/api/projects", { method: "POST" });
  projectId = created.id;
  localStorage.setItem("museProjectId", projectId);
  return projectId;
}

function renderNotes(notes) {
  currentNotes = notes || [];
  noteBody.innerHTML = "";
  currentNotes.forEach((note, index) => {
    const row = document.createElement("tr");
    row.innerHTML =
      "<td>" + Number(note.start).toFixed(2) + "</td>" +
      "<td>" + Number(note.end).toFixed(2) + "</td>" +
      "<td><input data-index='" + index + "' data-field='pitchMidi' type='number' value='" + note.pitchMidi + "'></td>" +
      "<td>" + Number(note.centsFromSemitone || 0).toFixed(1) + "</td>";
    noteBody.appendChild(row);
  });
}

function showPreview(preview) {
  if (!preview) {
    previewBox.hidden = true;
    currentPreviewId = null;
    return;
  }
  currentPreviewId = preview.previewId;
  previewBox.hidden = false;
  previewText.textContent = JSON.stringify(preview, null, 2);
}

async function refresh() {
  await ensureProject();
  const project = await api("/api/projects/" + projectId);
  if (project.originalAudio) {
    originalPlayer.src = "/api/projects/" + projectId + "/audio";
    setStatus("录音已保存。刷新页面后还在。原始录音不会被修改覆盖。");
  }
  if (project.melody && project.melody.notes) {
    renderNotes(project.melody.notes);
    downloadMidi.href = "/api/projects/" + projectId + "/midi";
  }
  if (project.analysis && project.analysis.warnings) {
    warningsEl.textContent = project.analysis.warnings.join(" ");
  }
  if (project.lyrics) {
    lyricsBox.value = project.lyrics.text || lyricsBox.value;
  }
  showPreview(project.preview);
}

startBtn.addEventListener("click", async () => {
  try {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      throw new Error("这个浏览器不能录音");
    }
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    chunks = [];
    mediaRecorder = new MediaRecorder(stream);
    mediaRecorder.ondataavailable = (event) => {
      if (event.data.size > 0) {
        chunks.push(event.data);
      }
    };
    mediaRecorder.start();
    startBtn.disabled = true;
    stopBtn.disabled = false;
    setStatus("正在录音。结束前不会上传。");
  } catch (error) {
    setStatus("没能开始录音：" + error.message + "。没有得到同意或设备时，不会采集声音。");
  }
});

stopBtn.addEventListener("click", async () => {
  if (!mediaRecorder) {
    return;
  }
  const stopped = new Promise((resolve) => {
    mediaRecorder.onstop = resolve;
  });
  mediaRecorder.stop();
  mediaRecorder.stream.getTracks().forEach((track) => track.stop());
  await stopped;
  const blob = new Blob(chunks, { type: mediaRecorder.mimeType || "audio/webm" });
  await ensureProject();
  const form = new FormData();
  form.append("consent", "true");
  form.append("file", blob, "hum.webm");
  await api("/api/projects/" + projectId + "/recordings", { method: "POST", body: form });
  startBtn.disabled = false;
  stopBtn.disabled = true;
  await refresh();
});

analyzeBtn.addEventListener("click", async () => {
  try {
    await ensureProject();
    setStatus("正在用音频算法分析，不让语言模型听音。");
    const result = await api("/api/projects/" + projectId + "/analyze", { method: "POST" });
    renderNotes(result.notes);
    warningsEl.textContent = (result.warnings || []).join(" ");
    downloadMidi.href = "/api/projects/" + projectId + "/midi";
    setStatus(result.notes.length ? "已经得到可编辑的 MIDI，音分还在。" : "没听清，没有写出音符。");
  } catch (error) {
    setStatus("分析没有完成：" + error.message);
  }
});

previewNotesBtn.addEventListener("click", async () => {
  const inputs = noteBody.querySelectorAll("input[data-field='pitchMidi']");
  const notes = currentNotes.map((note, index) => {
    const copy = Object.assign({}, note);
    copy.pitchMidi = Number(inputs[index].value);
    copy.pitchHz = 440 * Math.pow(2, (copy.pitchMidi + Number(copy.centsFromSemitone || 0) / 100 - 69) / 12);
    return copy;
  });
  const preview = await api("/api/projects/" + projectId + "/melody/preview", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ notes }),
  });
  showPreview(preview);
  setStatus("这是预览，确认后才会写入新版本。");
});

coachBtn.addEventListener("click", async () => {
  await ensureProject();
  const reply = await api("/api/projects/" + projectId + "/coach", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message: coachBox.value }),
  });
  coachReply.textContent = reply.message;
  showPreview(reply.preview);
});

commitBtn.addEventListener("click", async () => {
  if (!currentPreviewId) {
    return;
  }
  await api("/api/projects/" + projectId + "/previews/" + currentPreviewId + "/commit", {
    method: "POST",
  });
  await refresh();
  setStatus("新版本已保存。原始录音还在。");
});

playMidiBtn.addEventListener("click", async () => {
  const context = new AudioContext();
  const notes = currentNotes;
  notes.forEach((note) => {
    const osc = context.createOscillator();
    const gain = context.createGain();
    osc.frequency.value = 440 * Math.pow(2, (Number(note.pitchMidi) - 69) / 12);
    gain.gain.value = 0.08;
    osc.connect(gain);
    gain.connect(context.destination);
    osc.start(context.currentTime + Number(note.start));
    osc.stop(context.currentTime + Number(note.end));
  });
});

refresh().catch((error) => {
  setStatus("读取作品失败：" + error.message);
});
