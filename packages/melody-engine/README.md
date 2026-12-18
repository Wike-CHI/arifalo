# 旋律引擎

把 pYIN 音高轨迹切成带音分的音符，并用 Basic Pitch 的 ONNX 权重把音频转成 MIDI。

Linux 上的 Python 3.12 不要安装 basic-pitch 声明的 TensorFlow。`scripts/bootstrap.sh` 会用 `--no-deps` 安装包，再加载自带的 `nmp.onnx`。
