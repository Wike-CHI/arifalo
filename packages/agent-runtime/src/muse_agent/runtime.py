"""音乐教练运行时：注册工具，调用本地 Pydantic AI 适配器。"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any

from pydantic_ai import Agent, RunContext, models

from muse_agent.analyze import analyze_audio_file, midi_bytes_from_notes
from muse_providers.local_coach import build_local_coach_model
from muse_store.store import ProjectStore

REGISTERED_TOOLS = (
    "audio.get_status",
    "audio.analyze_pitch",
    "melody.transcribe",
    "melody.propose_edit",
    "lyrics.revise",
    "project.get_state",
)


@dataclass(frozen=True)
class CoachUsage:
    input_tokens: int
    output_tokens: int
    requests: int
    paid_calls: int


@dataclass(frozen=True)
class CoachReply:
    message: str
    preview: dict[str, Any] | None
    usage: CoachUsage
    tool_names: tuple[str, ...]


class MusicAgentRuntime:
    def __init__(self, store: ProjectStore) -> None:
        os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
        os.environ.setdefault("PYDANTIC_AI_NO_VERSION_CHECK", "1")
        models.ALLOW_MODEL_REQUESTS = False
        self.store = store
        self._agent = self._build_agent()

    def registered_tools(self) -> tuple[str, ...]:
        return REGISTERED_TOOLS

    def analyze_project(self, project_id: str) -> dict[str, Any]:
        path = self.store.original_audio_path(project_id)
        result = analyze_audio_file(path)
        self.store.save_analysis(
            project_id,
            notes=result["notes"],
            pitch_curve=result["pitchCurve"],
            warnings=result["warnings"],
            midi_bytes=result["midiBytes"],
        )
        return result

    def chat(self, project_id: str, message: str) -> CoachReply:
        self.store.get_project(project_id)
        result = self._agent.run_sync(message, deps={"store": self.store, "project_id": project_id})
        preview = self.store.get_project(project_id).preview
        preview_payload = None
        if preview is not None:
            preview_payload = {
                "previewId": preview.id,
                "kind": preview.kind,
                **preview.payload,
            }
        tool_names = []
        for item in result.all_messages():
            for part in item.parts:
                name = getattr(part, "tool_name", None)
                if name:
                    tool_names.append(name)
        usage = result.usage
        return CoachReply(
            message=str(result.output),
            preview=preview_payload,
            usage=CoachUsage(
                input_tokens=int(getattr(usage, "input_tokens", 0) or 0),
                output_tokens=int(getattr(usage, "output_tokens", 0) or 0),
                requests=int(getattr(usage, "requests", 0) or 0),
                paid_calls=0,
            ),
            tool_names=tuple(tool_names),
        )

    def _build_agent(self) -> Agent:
        agent = Agent(
            build_local_coach_model(),
            deps_type=dict,
            instructions=(
                "你是 MuseAgent 音乐教练。只能使用已注册工具。"
                "音高和音符只能来自工具。没听清就说没听清。修改必须先预览。"
            ),
        )

        @agent.tool
        def get_project_state(ctx: RunContext[dict]) -> str:
            store: ProjectStore = ctx.deps["store"]
            snapshot = store.get_project(ctx.deps["project_id"])
            notes = snapshot.melody.notes if snapshot.melody else (
                snapshot.analysis.notes if snapshot.analysis else []
            )
            payload = {
                "hasAudio": snapshot.original_audio is not None,
                "hasAnalysis": snapshot.analysis is not None,
                "notes": notes,
                "warnings": snapshot.analysis.warnings if snapshot.analysis else [],
                "lyrics": snapshot.lyrics.text if snapshot.lyrics else "",
            }
            return json.dumps(payload, ensure_ascii=False)

        @agent.tool
        def analyze_current_hum(ctx: RunContext[dict]) -> str:
            store: ProjectStore = ctx.deps["store"]
            project_id = ctx.deps["project_id"]
            result = self.analyze_project(project_id)
            payload = {
                "hasAudio": True,
                "hasAnalysis": True,
                "notes": result["notes"],
                "warnings": result["warnings"],
            }
            return json.dumps(payload, ensure_ascii=False)

        @agent.tool
        def propose_melody_edit(ctx: RunContext[dict], action: str) -> str:
            store: ProjectStore = ctx.deps["store"]
            project_id = ctx.deps["project_id"]
            snapshot = store.get_project(project_id)
            notes = [dict(item) for item in (snapshot.melody.notes if snapshot.melody else [])]
            if not notes:
                return json.dumps({"message": "这段录音我没听清，没有可以改的音符。"}, ensure_ascii=False)
            if action == "raise_first":
                notes[0]["pitchMidi"] = min(127, int(notes[0]["pitchMidi"]) + 1)
            elif action == "lower_first":
                notes[0]["pitchMidi"] = max(0, int(notes[0]["pitchMidi"]) - 1)
            preview = store.create_preview(project_id, "melody", {"notes": notes})
            return json.dumps(
                {
                    "message": "我先预览旋律修改，确认后才会生成新版本。",
                    "preview": {"previewId": preview.id, "kind": "melody", "notes": notes},
                },
                ensure_ascii=False,
            )

        @agent.tool
        def revise_lyrics(ctx: RunContext[dict], lyrics: str) -> str:
            store: ProjectStore = ctx.deps["store"]
            project_id = ctx.deps["project_id"]
            preview = store.create_preview(project_id, "lyrics", {"lyrics": lyrics})
            return json.dumps(
                {
                    "message": f"歌词预览：{lyrics}。确认后才会保存，原始录音还在。",
                    "preview": {"previewId": preview.id, "kind": "lyrics", "lyrics": lyrics},
                },
                ensure_ascii=False,
            )

        return agent


def commit_preview(store: ProjectStore, project_id: str, preview_id: str):
    preview = store.get_preview(project_id, preview_id)
    midi_bytes = None
    if preview.kind == "melody":
        midi_bytes = midi_bytes_from_notes(list(preview.payload.get("notes") or []))
    return store.commit_preview(project_id, preview_id, midi_bytes=midi_bytes)
