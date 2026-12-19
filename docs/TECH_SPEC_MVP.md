# MuseAgent MVP 技术文档

> 本文档面向 MuseAgent（仓库 `Wike-CHI/arifalo`，MVP-001 核心流程）的前后端实现与重构，全部接口契约与现有 FastAPI 后端、SQLite 作品库及测试套件严格对齐。

---

## 1. 项目定位与 MVP 核心目标

MuseAgent 是面向**不懂乐理的音乐玩家与摇滚玩家**的本地音乐创作工作台：
1. **先留住灵感**：用户手动按下录音后，在本地录下哼唱并保存为不可覆盖的「原始母带」。
2. **算法听音转 MIDI**：由本地音频算法（pYIN + Basic Pitch 交叉校验）提取音高曲线、音分偏差（cents）和可编辑 MIDI，**绝不让语言模型直接听音，也不在静音或没听清时编造音符**。
3. **可视化编辑与试听**：在浏览器中以钢琴卷帘（Piano Roll）查看、微调音符，用 Web Audio 实时合成试听，并支持导出标准 `.mid` 文件。
4. **和 AI 乐队教练共同修改**：通过 Pydantic AI 本地音乐教练（零付费调用）协助改词、讨论旋律；所有修改一律**先生成预览，再由用户手动确认写入新版本**，绝不覆盖原始录音。

---

## 2. 总体架构

```
┌────────────────────────────────────────────────────────────────────┐
│  前端工作台 (apps/web: index.html + style.css + app.js)             │
│  纯原生 HTML/CSS/ES6 JS，零构建依赖，由 FastAPI StaticFiles 托管     │
│  - 单块录音座 (MediaRecorder + AnalyserNode 实时电平/波形)           │
│  - 钢琴卷帘 Piano Roll + 数值微调表 + Web Audio 合成回放             │
│  - 歌词手写板 + AI 乐队教练对话舱 + 预览/确认写入安全闸              │
└───────────────────────────────┬────────────────────────────────────┘
                                │ HTTP / JSON / FormData / Audio / MIDI
┌───────────────────────────────▼────────────────────────────────────┐
│  本地后端服务 (apps/api/src/muse_api/app.py - FastAPI)              │
│  - 作品生命周期、录音授权校验、分析触发、预览与版本提交               │
└──────────┬─────────────────────────────┬───────────────────────────┘
           │                             │
┌──────────▼──────────────┐   ┌──────────▼───────────────────────────┐
│ 本地作品库 (muse_store)  │   │ 音乐智能体运行时 (muse_agent)         │
│ SQLite + 本地文件系统     │   │ - Pydantic AI + 本地 FunctionModel  │
│ - 原始录音严格不可覆盖    │   │ - ALLOW_MODEL_REQUESTS = False      │
│ - 旋律/歌词按版本追加     │   │ - 仅注册 6 个受控工具               │
└─────────────────────────┘   └──────────┬───────────────────────────┘
                                         │
                              ┌──────────▼───────────────────────────┐
                              │ 本地音频与旋律引擎                    │
                              │ muse_audio (pYIN) + muse_melody      │
                              │ (分段、音分保留、Basic Pitch、MIDI)   │
                              └──────────────────────────────────────┘
```

---

## 3. 后端 FastAPI 接口契约

基础路径同源托管（本地启动默认 `http://127.0.0.1:8000`），静态资源挂载于 `/`（`apps/web`）。

### 3.1 作品与快照

| 方法 | 路径 | 请求体 | 响应示例 | 说明 |
| --- | --- | --- | --- | --- |
| `POST` | `/api/projects` | 无 | `{"id": "<uuid>"}` | 新建一个作品 |
| `GET` | `/api/projects/{project_id}` | 无 | 见下方快照结构 | 获取作品完整快照；不存在返回 `404` |

**作品快照（`ProjectSnapshot`）JSON 结构：**
```json
{
  "id": "proj-xxx",
  "stage": "created | recorded | analyzed | edited",
  "originalAudio": {
    "id": "aud-xxx",
    "sha256": "...",
    "filename": "hum.webm"
  },
  "analysis": {
    "id": "ana-xxx",
    "notes": [
      {
        "start": 0.12,
        "end": 0.64,
        "pitchMidi": 69,
        "pitchHz": 440.0,
        "centsFromSemitone": 4.2,
        "confidence": 0.91,
        "source": "pyin"
      }
    ],
    "pitchCurve": [
      { "time": 0.0, "hz": 440.0, "voiced": true, "voicedProbability": 0.95 }
    ],
    "warnings": []
  },
  "melody": {
    "notes": [],
    "version": 1
  },
  "lyrics": {
    "text": "",
    "version": 0
  },
  "preview": {
    "previewId": "pre-xxx",
    "kind": "melody | lyrics",
    "notes": [],
    "lyrics": "..."
  }
}
```
> 注：尚未录音、分析或无待确认预览时，对应字段为 `null`。

### 3.2 原始录音（母带）

| 方法 | 路径 | 请求体 | 响应 | 错误码 |
| --- | --- | --- | --- | --- |
| `POST` | `/api/projects/{project_id}/recordings` | `multipart/form-data`: `consent="true"`, `file=<Blob>` | `{"id": "...", "sha256": "..."}` | `403` 未经同意；`404` 作品不存在；`409` 原始录音已存在不可覆盖 |
| `GET` | `/api/projects/{project_id}/audio` | 无 | 二进制音频流 (`FileResponse`) | `404` 录音不存在 |

### 3.3 音频分析与 MIDI

| 方法 | 路径 | 请求体 | 响应 | 错误码 |
| --- | --- | --- | --- | --- |
| `POST` | `/api/projects/{project_id}/analyze` | 无 | `{"notes": [...], "pitchCurve": [...], "warnings": [...]}` | `400` 尚未保存录音；`404` 作品不存在 |
| `GET` | `/api/projects/{project_id}/midi` | 无 | `audio/midi` 二进制文件 | `404` 还没有 MIDI |

### 3.4 旋律预览、教练协作与版本提交

| 方法 | 路径 | 请求体 | 响应 | 说明 |
| --- | --- | --- | --- | --- |
| `POST` | `/api/projects/{project_id}/melody/preview` | `{"notes": [...]}` | `{"previewId": "...", "kind": "melody", "notes": [...]}` | 生成旋律修改预览，不直接覆盖当前版本 |
| `POST` | `/api/projects/{project_id}/coach` | `{"message": "..."}` | `{"message": "...", "preview": {...} \| null, "usage": {"inputTokens": 0, "outputTokens": 0, "requests": 1, "paidCalls": 0}}` | 调用本地 Pydantic AI 音乐教练 |
| `POST` | `/api/projects/{project_id}/previews/{preview_id}/commit` | 无 | 最新完整作品快照 | 将指定预览写入新版本（`version + 1`）；原始录音不受影响 |

---

## 4. 本地作品库与数据安全铁律（`muse_store`）

SQLite 数据库与音频/MIDI 文件存放于 `MUSE_DATA_DIR`（默认 `.muse/mvp`）：
- **`projects`**：作品主表（`id`, `created_at`, `stage`）。
- **`audio_assets`**：原始录音表，`project_id` 设为 `UNIQUE`，并记录 `sha256` 校验值。一旦写入原始录音，再次上传会触发 `OriginalAudioImmutable`（HTTP `409`），确保原始灵感母带永不被意外覆盖。如需重新录一段，应通过「新建作品」开启新工程。
- **`analyses`**：音频算法分析记录（音符列表、音高曲线、警告数组及初始 MIDI 文件路径）。
- **`melody_versions` / `lyric_versions`**：旋律与歌词均采用**仅追加（Append-Only）版本机制**，每次提交递增 `version_index`。
- **`edit_previews`**：暂存尚未确认的修改提案（`kind` 为 `melody` 或 `lyrics`，`committed` 标记是否已写入）。

---

## 5. 音频听音与 MIDI 算法规范（`muse_audio` / `muse_melody`）

1. **统一采样加载**：使用 `librosa.load(..., sr=22050, mono=True)` 统一转为 22050Hz 单声道浮点数组。
2. **主干音高跟踪**：使用 pYIN（`track_pyin`）提取逐帧基频 `f0_hz` 与发声概率 `voiced_probability`，再通过 `segment_pitch_track` 切分为带 `start`、`end`、`pitchMidi`、`pitchHz`、`centsFromSemitone`、`confidence` 的音符序列。
3. **静音与无音高诚实原则**：
   - 若发声比例 `voiced_ratio < 0.05`、切分结果为空、或音频峰值 `peak < 0.01`，返回空数组 `notes: []` 并附中文提示警告，绝不凭空生成音符。
4. **音分保留与交叉提示**：
   - 若与 Basic Pitch 切出的音符数量相差 `>= 3`，提示用户颤音/滑音以音高曲线为准。
   - 若存在任意音符偏离十二平均律 `>= 30` 音分，提示用户 MIDI 音名不能单独代表实际音高。

---

## 6. Pydantic AI 音乐教练与「先预览后确认」状态流

- 运行时位于 `packages/agent-runtime/src/muse_agent/runtime.py`，采用 `pydantic-ai-slim`，强制设置 `models.ALLOW_MODEL_REQUESTS = False`，使用本地 `FunctionModel`（`muse_providers.local_coach`），`paidCalls` 恒为 `0`。
- 仅注册 6 个受控工具：`audio.get_status`、`audio.analyze_pitch`、`melody.transcribe`、`melody.propose_edit`、`lyrics.revise`、`project.get_state`。
- **状态机约束**：
  1. 教练或前端手动修改音符 -> 调用 `/coach` 或 `/melody/preview` -> 生成 `EditPreview`（此时 `GET /api/projects/{id}` 中当前正式旋律与歌词**保持不变**）。
  2. 前端以醒目安全闸展示预览内容，允许用户先试听预览效果。
  3. 用户明确点击「确认写入新版本」 -> 调用 `POST /api/projects/{id}/previews/{previewId}/commit` -> 版本号 +1，刷新快照并关闭预览闸。

---

## 7. 前端模块拆分与实现要求（`apps/web/`）

前端保持纯原生 HTML5 + CSS3 + ES6 JavaScript（无需打包构建），直接由 FastAPI 托管。

### 7.1 模块职责
1. **工程状态与 API 层**：
   - 自动从 `localStorage.museProjectId` 恢复工程；若服务端 404 则自动新建。
   - 提供「新建作品」按钮，方便用户录完一首后立刻开新槽位而不触发原始录音 409 冲突。
   - 统一封装错误处理，将 HTTP 错误码（如 403/409/400）翻译为清晰易懂的中文大白话状态提示。
2. **单块录音座与实时电平/波形模块**：
   - 严格遵守授权规则：仅在用户点击「开始录音」后才请求 `navigator.mediaDevices.getUserMedia({ audio: true })`。
   - 录音时通过 `AudioContext` + `AnalyserNode` 驱动 24 段 LED 电平表（绿/琥珀/红分段）与 Canvas 实时波形示波器，同时显示录音计时器。
   - 结束录音后上传 `consent=true` 与音频 Blob，完成后显示原始母带播放器与「母带已锁存 · 不可覆盖」状态灯。
   - 若浏览器不支持麦克风或无设备（如桌面无麦环境），显示友好的中文引导，并提供**「载入本地摇滚 Riff 试听样例」**按钮（仅在前端生成模拟音符供体验钢琴卷帘和 Web Audio 试听，不伪造未授权录音）。
3. **旋律钢琴卷帘（Piano Roll）与音符微调模块**：
   - 以 Canvas 或结构化网格渲染可交互 Piano Roll：左侧显示音名刻度（如 `C4`、`E4`、`A4`），横向为时间轴（秒），每个音符块显示音名与音分偏移（如 `A4 +4¢`），偏离 `>= 30¢` 的音符带琥珀色提示标记。
   - 支持点击选中任意音符，使用控台上的 `+1 半音` / `-1 半音` / `+1 八度` / `-1 八度` 按钮或直接修改数值表中的 MIDI 编号，实时重新计算 `pitchHz`（保留原 `centsFromSemitone`）。
   - 同时保留可展开/并排的「精密音符表」（`#noteBody`），确保所有音符的开始时间、结束时间、MIDI 编号、音分一目了然。
   - 点击「预览音符修改」调用 `POST /api/projects/{id}/melody/preview`。
4. **Web Audio 合成回放模块**：
   - 内置 3 种面向音乐/摇滚玩家的 Web Audio 合成音色：
     - **清音电吉他（Clean Guitar）**：三角波 + 锯齿波混合、低通滤波与拨弦衰减包络。
     - **暖电子管（Warm Tube）**：柔和饱和波形 + 中频温暖滤波。
     - **合成器铅音（Lead Synth）**：方波/锯齿波 + 顺滑 ADSR 包络。
   - 支持播放当前正式旋律，也支持在预览区单独「试听预览旋律」，播放时带动 Piano Roll 播放头游标移动，并支持一键停止。
5. **歌词手写板与 AI 乐队教练协作舱**：
   - 歌词输入框（`#lyricsBox`）展示当前正式歌词版本号与字数，支持一键将手写词发给教练生成歌词预览（调用 `/coach` 传入 `把歌词改成：<内容>`）。
   - 教练输入区（`#coachBox`）附带 3 个常用中文快捷指令芯片，点击自动填入或发送。
   - 预览确认闸（`#previewBox`）以可读的中文对比卡片展示即将写入的旋律或歌词变更（同时提供可折叠原始数据查看），配「试听预览」「确认写入新版本」「暂不写入」按钮。

### 7.2 DOM 兼容性约定
为便于自动化验收与脚本定位，保留核心功能元素的语义化 ID（`status`、`startBtn`、`stopBtn`、`originalPlayer`、`analyzeBtn`、`playMidiBtn`、`downloadMidi`、`warnings`、`noteBody`、`previewNotesBtn`、`lyricsBox`、`coachBox`、`coachBtn`、`coachReply`、`previewBox`、`previewText`、`commitBtn`），并确保全部原有交互链路正常工作。

---

## 8. 测试与验收标准

1. **自动化测试**：执行 `bash scripts/ci.sh`，全部单元测试与集成测试必须通过（退出码 `0`）。
2. **真机页面渲染验收**：启动本地 `uvicorn` / `python -m muse_api` 服务，用无头 Chrome 分别在桌面端（`1440×900`）与移动端（`390×844`）截图验收：
   - 布局完整、无元素遮挡或横向溢出；
   - 深色录音棚质感高对比度，中文文案清晰无英文生造词；
   - 控制台无未捕获 JS 报错，网络请求正常（`POST /api/projects` 与 `GET /api/projects/{id}` 返回 200）。
