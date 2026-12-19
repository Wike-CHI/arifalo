"""本地 MVP 接口：保存录音、分析 MIDI、共同修改。"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from muse_agent.analyze import midi_bytes_from_notes
from muse_agent.runtime import MusicAgentRuntime, commit_preview
from muse_store.store import OriginalAudioImmutable, ProjectNotFound, ProjectStore

WEB_DIR = Path(__file__).resolve().parents[3] / "web"


class MelodyPreviewBody(BaseModel):
    notes: list[dict[str, Any]] = Field(default_factory=list)


class CoachBody(BaseModel):
    message: str


def default_data_dir() -> Path:
    return Path(os.environ.get("MUSE_DATA_DIR", ".muse/mvp"))


def create_app(data_dir: str | Path | None = None) -> FastAPI:
    store = ProjectStore(data_dir or default_data_dir())
    runtime = MusicAgentRuntime(store)
    app = FastAPI(title="MuseAgent MVP")
    app.state.store = store
    app.state.runtime = runtime

    def snapshot_payload(project_id: str) -> dict[str, Any]:
        snapshot = store.get_project(project_id)
        melody_notes = snapshot.melody.notes if snapshot.melody else []
        return {
            "id": snapshot.project.id,
            "stage": snapshot.project.stage,
            "originalAudio": None
            if snapshot.original_audio is None
            else {
                "id": snapshot.original_audio.id,
                "sha256": snapshot.original_audio.sha256,
                "filename": snapshot.original_audio.filename,
            },
            "analysis": None
            if snapshot.analysis is None
            else {
                "id": snapshot.analysis.id,
                "notes": snapshot.analysis.notes,
                "pitchCurve": snapshot.analysis.pitch_curve,
                "warnings": snapshot.analysis.warnings,
            },
            "melody": {"notes": melody_notes, "version": snapshot.melody.version_index if snapshot.melody else 0},
            "lyrics": {"text": snapshot.lyrics.text if snapshot.lyrics else "", "version": snapshot.lyrics.version_index if snapshot.lyrics else 0},
            "preview": None
            if snapshot.preview is None
            else {
                "previewId": snapshot.preview.id,
                "kind": snapshot.preview.kind,
                **snapshot.preview.payload,
            },
        }

    @app.post("/api/projects")
    def create_project() -> dict[str, str]:
        project = store.create_project()
        return {"id": project.id}

    @app.get("/api/projects/{project_id}")
    def get_project(project_id: str) -> dict[str, Any]:
        try:
            return snapshot_payload(project_id)
        except ProjectNotFound as exc:
            raise HTTPException(status_code=404, detail="作品不存在") from exc

    @app.post("/api/projects/{project_id}/recordings")
    async def save_recording(
        project_id: str,
        consent: str = Form(...),
        file: UploadFile = File(...),
    ) -> dict[str, Any]:
        if consent.lower() not in {"true", "1", "yes"}:
            raise HTTPException(status_code=403, detail="未经同意不能保存录音")
        payload = await file.read()
        try:
            asset = store.save_original_audio(
                project_id,
                payload,
                consent=True,
                filename=file.filename or "hum.wav",
                content_type=file.content_type or "application/octet-stream",
            )
        except ProjectNotFound as exc:
            raise HTTPException(status_code=404, detail="作品不存在") from exc
        except OriginalAudioImmutable as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        return {"id": asset.id, "sha256": asset.sha256}

    @app.get("/api/projects/{project_id}/audio")
    def get_audio(project_id: str) -> FileResponse:
        try:
            path = store.original_audio_path(project_id)
        except (ProjectNotFound, FileNotFoundError) as exc:
            raise HTTPException(status_code=404, detail="录音不存在") from exc
        return FileResponse(path)

    @app.post("/api/projects/{project_id}/analyze")
    def analyze(project_id: str) -> dict[str, Any]:
        try:
            result = runtime.analyze_project(project_id)
        except ProjectNotFound as exc:
            raise HTTPException(status_code=404, detail="作品不存在") from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {
            "notes": result["notes"],
            "pitchCurve": result["pitchCurve"],
            "warnings": result["warnings"],
        }

    @app.get("/api/projects/{project_id}/midi")
    def get_midi(project_id: str) -> Response:
        try:
            path = store.melody_midi_path(project_id)
        except (ProjectNotFound, FileNotFoundError) as exc:
            raise HTTPException(status_code=404, detail="还没有 MIDI") from exc
        return Response(path.read_bytes(), media_type="audio/midi")

    @app.post("/api/projects/{project_id}/melody/preview")
    def preview_melody(project_id: str, body: MelodyPreviewBody) -> dict[str, Any]:
        try:
            preview = store.create_preview(project_id, "melody", {"notes": body.notes})
        except ProjectNotFound as exc:
            raise HTTPException(status_code=404, detail="作品不存在") from exc
        return {"previewId": preview.id, "kind": "melody", "notes": body.notes}

    @app.post("/api/projects/{project_id}/previews/{preview_id}/commit")
    def commit(project_id: str, preview_id: str) -> dict[str, Any]:
        try:
            commit_preview(store, project_id, preview_id)
            return snapshot_payload(project_id)
        except ProjectNotFound as exc:
            raise HTTPException(status_code=404, detail="作品不存在") from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="预览不存在") from exc
        except OriginalAudioImmutable as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.post("/api/projects/{project_id}/coach")
    def coach(project_id: str, body: CoachBody) -> dict[str, Any]:
        try:
            reply = runtime.chat(project_id, body.message)
        except ProjectNotFound as exc:
            raise HTTPException(status_code=404, detail="作品不存在") from exc
        return {
            "message": reply.message,
            "preview": reply.preview,
            "usage": {
                "inputTokens": reply.usage.input_tokens,
                "outputTokens": reply.usage.output_tokens,
                "requests": reply.usage.requests,
                "paidCalls": reply.usage.paid_calls,
            },
        }

    if WEB_DIR.is_dir():
        app.mount("/", StaticFiles(directory=str(WEB_DIR), html=True), name="web")

    return app


def melody_preview_midi(notes: list[dict[str, Any]]) -> bytes:
    return midi_bytes_from_notes(notes)
