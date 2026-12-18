# MUSE-004 音高及节奏分析

- 状态：feasibility-done
- 需求：FR-004，以及为 FR-005 提供的可行性
- 依赖：MUSE-001。产品实现还依赖以后的音频存储，但不阻塞这次可行性验证。

## 本轮做了

用合成哼唱比较 pYIN 和 Basic Pitch。报告在 `evaluations/reports/MUSE-004-哼唱转音符可行性验证.md`。

## 本轮没做

- 产品里的 `audio.analyze_pitch` 和 `audio.analyze_rhythm`
- CREPE
- 授权的真实人声

## 结论边界

合成的干净单音和分开的旋律值得继续。滑音的 MIDI、深颤音、纯噪声不可靠。不能写成真实人声已经通过。

## 下一步

先采集授权哼唱，再把算法收成产品工具。不要在这之前做整曲生成。
