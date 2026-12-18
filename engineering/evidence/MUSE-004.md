# MUSE-004 证据

- 日期：2026-12-18
- 需求：FR-004 的可行性，以及 FR-005 在合成音频上的 MIDI 输出
- 证据等级：Synthetic

## 材料

- 报告：`evaluations/reports/MUSE-004-哼唱转音符可行性验证.md`
- 数字：`evaluations/reports/muse-004-results.json`
- 可播放 MIDI：`evaluations/audio/examples/`
- 重跑：`python evaluations/audio/run_feasibility.py`

## 方法

- 音高：librosa 1.0.1 的 pYIN，C2 到 C6
- MIDI：basic-pitch 0.4.0 自带的 ICASSP 2022 ONNX 权重，onnxruntime，CPU
- 指标：mir_eval 的旋律指标，以及 50 毫秒 / 50 音分的音符匹配
- 没有使用付费转写
- CREPE 没有跑，因为 Python 3.12 上装不了它要求的旧 TensorFlow

## 边界

23 条样本全部由程序合成。没有授权的真实人声。结论不能写成真实哼唱已经通过。

产品引擎、录音界面和 Agent 都还没有。这个证据不能把 MUSE-008 标成完成。
