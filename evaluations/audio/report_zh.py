"""把可行性结果写成中文报告。数字只来自结果 JSON，不另写一套。"""

from __future__ import annotations


def render_report(results: dict) -> str:
    lines: list[str] = []
    lines.append("# MUSE-004 哼唱转音符可行性验证")
    lines.append("")
    lines.append("## 结论")
    lines.append("")
    lines.append(results["judgment"]["summary"])
    lines.append("")
    lines.append(
        "本报告的全部音频都是程序合成的哼唱状谐波，外加可控的跑调、滑音、颤音和噪声。"
        "聊天记录里没有保存用户的原始哼唱，只有文字转写。仓库里也没有获得授权的真实人声。"
        "因此不能宣称真实人声已经验证通过。合成结果只能说明算法在已知答案上的上限，"
        "真实哼唱通常更不稳定，不能把这里的数字直接当成产品指标。"
    )
    lines.append("")
    lines.append("## 测了什么")
    lines.append("")
    lines.append("| 项目 | 内容 |")
    lines.append("|---|---|")
    lines.append("| 音高检测 | librosa pYIN，音域 C2 到 C6 |")
    lines.append("| 音频转 MIDI | Spotify Basic Pitch，ICASSP 2022 ONNX 权重，Apache-2.0 |")
    lines.append("| 运行环境 | 本地 CPU，onnxruntime。没有调用付费转写服务 |")
    lines.append("| 没有跑的方法 | CREPE。官方包在 Python 3.12 上要求装不上的旧版 TensorFlow |")
    lines.append("| 样本 | " + str(results["case_count"]) + " 条合成音频，分组见下表 |")
    lines.append("| 旋律指标 | mir_eval 的 MIREX 定义：50 音分内算音高正确 |")
    lines.append("| 音符指标 | 起音误差 50 毫秒内，音高误差 50 音分内，一对一匹配 |")
    lines.append("| 结束时间 | 在起音和音高都对的前提下，结束误差不超过 max(50 毫秒, 音长的 20%) |")
    lines.append("")
    lines.append("pYIN 的音符由音高轨迹切分得到，保留了相对标准音高的音分偏差。")
    lines.append("Basic Pitch 直接给出量化后的 MIDI 音高，模型输出里的力度被当作未校准的置信度，不能当成概率。")
    lines.append("")
    lines.append("## 分组结果")
    lines.append("")
    lines.append(_group_table(results))
    lines.append("")
    lines.append("原始音高准确率只在参考音高存在时计算。纯静音和纯噪声的这项是空的，要看整体准确率和有没有误报音符。")
    lines.append("")
    lines.append("## 分项判断")
    lines.append("")
    for item in results["judgment"]["items"]:
        lines.append(f"- **{item['title']}**：{item['text']}")
    lines.append("")
    lines.append("## 逐条结果")
    lines.append("")
    lines.append(
        "| 样本 | pYIN 音高准确率 | pYIN 中位音分误差 | pYIN 起音 F1 | pYIN 起止 F1 | Basic Pitch 起音 F1 | Basic Pitch 起止 F1 | pYIN 音符数/答案 | Basic Pitch 音符数/答案 |"
    )
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for case in results["cases"]:
        pyin = case["methods"]["pyin"]
        basic = case["methods"]["basic_pitch"]
        lines.append(
            "| {title} | {rpa} | {cents} | {pf1} | {pfull} | {bf1} | {bfull} | {pratio} | {bratio} |".format(
                title=case["title"],
                rpa=_pct(pyin.get("raw_pitch_accuracy")),
                cents=_num(pyin.get("median_abs_cents"), 1),
                pf1=_pct(pyin.get("onset_f1")),
                pfull=_pct(pyin.get("onset_offset_f1")),
                bf1=_pct(basic.get("onset_f1")),
                bfull=_pct(basic.get("onset_offset_f1")),
                pratio=_count_ratio(pyin),
                bratio=_count_ratio(basic),
            )
        )
    lines.append("")
    lines.append("## 节奏")
    lines.append("")
    lines.append("节奏不单独做节拍跟踪。能对上的音符之间，比较相邻起音间隔（IOI）和每个音的起止时间。")
    lines.append("")
    lines.append("| 样本 | 方法 | 起音绝对误差中位数 (毫秒) | 结束绝对误差中位数 (毫秒) | 音间隔绝对误差中位数 (毫秒) |")
    lines.append("|---|---|---:|---:|---:|")
    for case in results["cases"]:
        if case["group"] not in {"melody", "timing", "single"}:
            continue
        for method, label in (("pyin", "pYIN"), ("basic_pitch", "Basic Pitch")):
            metrics = case["methods"][method]
            lines.append(
                "| {title} | {label} | {onset} | {offset} | {ioi} |".format(
                    title=case["title"],
                    label=label,
                    onset=_num(metrics.get("median_abs_onset_error_ms"), 1),
                    offset=_num(metrics.get("median_abs_offset_error_ms"), 1),
                    ioi=_num(metrics.get("median_abs_ioi_error_ms"), 1),
                )
            )
    lines.append("")
    lines.append("## 跑调时不要只看 MIDI")
    lines.append("")
    lines.append(
        "产品如果只保存量化后的 MIDI，会把“唱低了”伪装成“唱了旁边那个音”或者直接抹平。"
        "pYIN 切分会同时给出 MIDI 音名和相对该音名的音分。下面是名义音名和实际音高四舍五入后的音名各对上多少。"
        "Basic Pitch 的音分列接近 0，是因为它只写出半音，偏差被量化掉了，不是因为它听出唱准了。"
    )
    lines.append("")
    lines.append("| 样本 | 方法 | 对上名义音名 | 对上实际音高四舍五入 | 估计音分偏差中位数 |")
    lines.append("|---|---|---:|---:|---:|")
    for case in results["cases"]:
        if case["group"] != "detune":
            continue
        for method, label in (("pyin", "pYIN"), ("basic_pitch", "Basic Pitch")):
            metrics = case["methods"][method]
            lines.append(
                "| {title} | {label} | {nominal} | {sounded} | {cents} |".format(
                    title=case["title"],
                    label=label,
                    nominal=_pct(metrics.get("nominal_midi_accuracy")),
                    sounded=_pct(metrics.get("sounded_midi_accuracy")),
                    cents=_num(metrics.get("median_cents_from_semitone"), 1),
                )
            )
    lines.append("")
    lines.append("## 示例 MIDI")
    lines.append("")
    lines.append("可播放的示例在 `evaluations/audio/examples/`。音源是 GM 第 54 号音色 Voice Oohs，只用于试听音高和节奏，不是人声还原。")
    lines.append("")
    for name in results["example_midis"]:
        lines.append(f"- `{name}`")
    lines.append("")
    lines.append("## 和已有 music-agent 仓库的关系")
    lines.append("")
    lines.append(
        "用户 GitHub 上的私有仓库 `Wike-CHI/music-agent` 没有被修改。"
        "它用 JSON 乐谱生成 MIDI、分轨和混音，输入是已经写好的音高、拍点和力度，不是录音。"
        "以后如果要把哼唱得到的旋律渲染成伴奏小样，可以复用它的这几部分："
        "PrettyMIDI 事件字段（音高、开始、时值、力度）、GM 乐器编号，以及它已经测过的 MIDI 多轨写出。"
        "不能复用它来做哼唱识别。本仓库的音符时间单位是秒，那个仓库的乐谱时间单位是拍，接入前要先对齐，不要把两个项目合成一个仓库。"
    )
    lines.append("")
    lines.append("## 还缺什么")
    lines.append("")
    lines.append("- 需要用户提供授权的真实哼唱：至少覆盖单音、短乐句、跑调、滑音、颤音、房间噪声。没有这些录音，就不能进入 MUSE-008 的真实音频验收。")
    lines.append("- 计划中的 100 条音频测试集还没采集。规范里的 30 条真实人声、20 条跑调与滑音、15 条环境噪声都还是空的。")
    lines.append("- CREPE 没有跑。若要补，需要单独的 Python 3.11 和能安装的 TensorFlow，仍然不必使用付费服务。")
    lines.append("- 本轮没有产品内的录音、工作区或 Agent。EVAL-006 到 EVAL-010 要等那些功能存在以后再测。")
    lines.append("- pYIN 的有声概率和 Basic Pitch 的力度都还没有用真实标注校准，不能直接显示成“准确率百分比”。")
    lines.append("")
    lines.append("## 复现")
    lines.append("")
    lines.append("```bash")
    lines.append("scripts/bootstrap.sh")
    lines.append("scripts/ci.sh")
    lines.append("```")
    lines.append("")
    lines.append("`scripts/ci.sh` 会重跑单元测试、冒烟测试和这份合成验证，并覆盖本报告。随机噪声使用固定种子。")
    lines.append("")
    return "\n".join(lines)


def _group_table(results: dict) -> str:
    header = (
        "| 分组 | 条数 | pYIN 音高准确率 | pYIN 起音 F1 | pYIN 起止 F1 | Basic Pitch 起音 F1 | Basic Pitch 起止 F1 |\n"
        "|---|---:|---:|---:|---:|---:|---:|"
    )
    rows = [header]
    labels = {
        "single": "单音",
        "melody": "连续旋律",
        "detune": "跑调",
        "glide": "滑音",
        "vibrato": "颤音",
        "noise": "背景噪声",
        "timing": "短音起止",
        "boundary": "静音与纯噪声",
    }
    for group_id, label in labels.items():
        group = results["groups"].get(group_id)
        if group is None:
            continue
        rows.append(
            "| {label} | {count} | {rpa} | {pf1} | {pfull} | {bf1} | {bfull} |".format(
                label=label,
                count=group["count"],
                rpa=_pct(group["pyin"].get("raw_pitch_accuracy")),
                pf1=_pct(group["pyin"].get("onset_f1")),
                pfull=_pct(group["pyin"].get("onset_offset_f1")),
                bf1=_pct(group["basic_pitch"].get("onset_f1")),
                bfull=_pct(group["basic_pitch"].get("onset_offset_f1")),
            )
        )
    return "\n".join(rows)


def _count_ratio(metrics: dict) -> str:
    reference_count = metrics.get("reference_note_count")
    estimate_count = metrics.get("estimate_note_count")
    if reference_count == 0:
        count = int(estimate_count or 0)
        return "0 个误报" if count == 0 else f"{count} 个误报"
    return _num(metrics.get("note_count_ratio"), 2)


def _pct(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value * 100:.1f}%"


def _num(value: float | None, digits: int) -> str:
    if value is None:
        return "—"
    return f"{value:.{digits}f}"
