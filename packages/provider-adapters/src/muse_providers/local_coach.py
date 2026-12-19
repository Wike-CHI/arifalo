"""本地 FunctionModel 教练。

没有批准时不调用付费语言模型。这个模型根据用户句子决定调用哪些已注册工具，
听音结果只来自工具返回，不编造音符。
"""

from __future__ import annotations

import json
import re

from pydantic_ai import ModelMessage, ModelResponse, TextPart, ToolCallPart
from pydantic_ai.messages import ToolReturnPart, UserPromptPart
from pydantic_ai.models.function import AgentInfo, FunctionModel


def _user_text(messages: list[ModelMessage]) -> str:
    for message in reversed(messages):
        for part in message.parts:
            if isinstance(part, UserPromptPart) and isinstance(part.content, str):
                return part.content
    return ""


def _tool_returns(messages: list[ModelMessage]) -> list[ToolReturnPart]:
    found: list[ToolReturnPart] = []
    for message in messages:
        for part in message.parts:
            if isinstance(part, ToolReturnPart):
                found.append(part)
    return found


def _parse_json(content: object) -> dict:
    if isinstance(content, dict):
        return content
    if isinstance(content, str):
        try:
            payload = json.loads(content)
        except json.JSONDecodeError:
            return {"text": content}
        if isinstance(payload, dict):
            return payload
        return {"data": payload}
    return {"text": str(content)}


def local_coach_function(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    del info
    returns = _tool_returns(messages)
    user_text = _user_text(messages)

    if not returns:
        return ModelResponse(parts=[ToolCallPart("get_project_state", {})])

    last = _parse_json(returns[-1].content)
    last_name = returns[-1].tool_name

    if last_name == "get_project_state":
        if not last.get("hasAudio"):
            return ModelResponse(parts=[TextPart("还没有保存的哼唱。请先录音并保存，我才能一起改。")])
        if not last.get("hasAnalysis"):
            return ModelResponse(parts=[ToolCallPart("analyze_current_hum", {})])
        return _after_state(user_text, last)

    if last_name == "analyze_current_hum":
        return _after_state(user_text, last)

    if last_name in {"propose_melody_edit", "revise_lyrics"}:
        preview = last.get("preview") or {}
        summary = last.get("message") or "我先给出修改预览，确认后才会写入新版本。"
        if preview:
            summary += " 原始录音不会被覆盖。"
        return ModelResponse(parts=[TextPart(summary)])

    return ModelResponse(parts=[TextPart("我只能根据当前作品和已经注册的工具来回答。")])


def _after_state(user_text: str, state: dict) -> ModelResponse:
    notes = list(state.get("notes") or [])
    if not notes:
        return ModelResponse(
            parts=[TextPart("这段录音我没听清，没有稳定的音高。我不会编一段旋律。你可以再录一次，或先听原始录音。")]
        )

    lyric_match = re.search(r"歌词改成[:：]\s*(.+)$", user_text)
    if "歌词" in user_text and lyric_match:
        return ModelResponse(
            parts=[ToolCallPart("revise_lyrics", {"lyrics": lyric_match.group(1).strip()})]
        )
    if "歌词" in user_text:
        drafted = user_text.replace("歌词", "").strip() or "把刚才哼的旋律留下来"
        return ModelResponse(parts=[ToolCallPart("revise_lyrics", {"lyrics": drafted})])

    if any(token in user_text for token in ("升高", "提高", "高一点")):
        return ModelResponse(
            parts=[ToolCallPart("propose_melody_edit", {"action": "raise_first"})]
        )
    if any(token in user_text for token in ("降低", "低一点")):
        return ModelResponse(
            parts=[ToolCallPart("propose_melody_edit", {"action": "lower_first"})]
        )

    names = []
    for note in notes:
        midi = int(note.get("pitchMidi"))
        cents = float(note.get("centsFromSemitone") or 0.0)
        names.append(f"{midi} ({cents:+.0f} 音分)")
    warning = ""
    warnings = state.get("warnings") or []
    if warnings:
        warning = " 需要注意：" + "；".join(str(item) for item in warnings)
    text = (
        "我根据音频算法的结果看到这些音："
        + "，".join(names)
        + "。这是算法测到的，不是我编的。"
        + warning
        + " 你可以让我改歌词，或把第一个音升高、降低。改之前会先预览。"
    )
    return ModelResponse(parts=[TextPart(text)])


def build_local_coach_model() -> FunctionModel:
    return FunctionModel(local_coach_function, model_name="muse-local-coach")
