"""本地 SQLite 加文件系统的作品库。

原始录音一旦写入就不可覆盖。旋律和歌词修改只追加新版本。
这是 MVP 的本地存储，不是生产库迁移。
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class OriginalAudioImmutable(RuntimeError):
    """原始录音已经保存，不能被覆盖。"""


class ProjectNotFound(KeyError):
    """作品不存在。"""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class AudioAsset:
    id: str
    project_id: str
    path: str
    sha256: str
    content_type: str
    filename: str


@dataclass(frozen=True)
class AnalysisRecord:
    id: str
    project_id: str
    audio_asset_id: str
    notes: list[dict[str, Any]]
    pitch_curve: list[dict[str, Any]]
    warnings: list[str]
    midi_path: str


@dataclass(frozen=True)
class MelodyVersion:
    id: str
    project_id: str
    version_index: int
    notes: list[dict[str, Any]]
    midi_path: str
    source: str


@dataclass(frozen=True)
class LyricVersion:
    id: str
    project_id: str
    version_index: int
    text: str


@dataclass(frozen=True)
class EditPreview:
    id: str
    project_id: str
    kind: str
    payload: dict[str, Any]
    committed: bool


@dataclass(frozen=True)
class Project:
    id: str
    created_at: str
    stage: str


@dataclass(frozen=True)
class ProjectSnapshot:
    project: Project
    original_audio: AudioAsset | None
    analysis: AnalysisRecord | None
    melody: MelodyVersion | None
    lyrics: LyricVersion | None
    preview: EditPreview | None


SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    stage TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audio_assets (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL UNIQUE,
    path TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    content_type TEXT NOT NULL,
    filename TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS analyses (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    audio_asset_id TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    midi_path TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS melody_versions (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    version_index INTEGER NOT NULL,
    notes_json TEXT NOT NULL,
    midi_path TEXT NOT NULL,
    source TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS lyric_versions (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    version_index INTEGER NOT NULL,
    text TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS edit_previews (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    committed INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
"""


class ProjectStore:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.files_dir = self.root / "files"
        self.files_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.root / "muse.sqlite"
        with self._connect() as conn:
            conn.executescript(SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def create_project(self) -> Project:
        project = Project(id=str(uuid.uuid4()), created_at=utc_now(), stage="CAPTURE")
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO projects (id, created_at, stage) VALUES (?, ?, ?)",
                (project.id, project.created_at, project.stage),
            )
            conn.execute(
                "INSERT INTO lyric_versions (id, project_id, version_index, text, created_at) VALUES (?, ?, ?, ?, ?)",
                (str(uuid.uuid4()), project.id, 0, "", utc_now()),
            )
        return project

    def get_project(self, project_id: str) -> ProjectSnapshot:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
            if row is None:
                raise ProjectNotFound(project_id)
            project = Project(id=row["id"], created_at=row["created_at"], stage=row["stage"])
            audio = self._audio_from_row(
                conn.execute(
                    "SELECT * FROM audio_assets WHERE project_id = ?", (project_id,)
                ).fetchone()
            )
            analysis = self._analysis_from_row(
                conn.execute(
                    "SELECT * FROM analyses WHERE project_id = ? ORDER BY created_at DESC LIMIT 1",
                    (project_id,),
                ).fetchone()
            )
            melody = self._melody_from_row(
                conn.execute(
                    "SELECT * FROM melody_versions WHERE project_id = ? ORDER BY version_index DESC LIMIT 1",
                    (project_id,),
                ).fetchone()
            )
            lyrics = self._lyrics_from_row(
                conn.execute(
                    "SELECT * FROM lyric_versions WHERE project_id = ? ORDER BY version_index DESC LIMIT 1",
                    (project_id,),
                ).fetchone()
            )
            latest_preview = conn.execute(
                "SELECT * FROM edit_previews WHERE project_id = ? ORDER BY created_at DESC LIMIT 1",
                (project_id,),
            ).fetchone()
            preview = self._preview_from_row(latest_preview)
            if preview is not None and preview.committed:
                preview = None
        return ProjectSnapshot(
            project=project,
            original_audio=audio,
            analysis=analysis,
            melody=melody,
            lyrics=lyrics,
            preview=preview,
        )

    def save_original_audio(
        self,
        project_id: str,
        payload: bytes,
        *,
        consent: bool,
        filename: str,
        content_type: str = "audio/wav",
    ) -> AudioAsset:
        if not consent:
            raise PermissionError("未经同意不能保存录音")
        if not payload:
            raise ValueError("录音内容为空")
        snapshot = self.get_project(project_id)
        if snapshot.original_audio is not None:
            raise OriginalAudioImmutable("原始录音已经保存，不能覆盖")

        asset_id = str(uuid.uuid4())
        suffix = Path(filename).suffix or ".wav"
        relative = Path(project_id) / f"original{suffix}"
        destination = self.files_dir / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            raise OriginalAudioImmutable("原始录音文件已经存在，不能覆盖")
        destination.write_bytes(payload)
        digest = hashlib.sha256(payload).hexdigest()
        asset = AudioAsset(
            id=asset_id,
            project_id=project_id,
            path=str(relative),
            sha256=digest,
            content_type=content_type,
            filename=filename,
        )
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO audio_assets
                (id, project_id, path, sha256, content_type, filename, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    asset.id,
                    asset.project_id,
                    asset.path,
                    asset.sha256,
                    asset.content_type,
                    asset.filename,
                    utc_now(),
                ),
            )
            conn.execute(
                "UPDATE projects SET stage = ? WHERE id = ?",
                ("REVIEW", project_id),
            )
        return asset

    def original_audio_path(self, project_id: str) -> Path:
        snapshot = self.get_project(project_id)
        if snapshot.original_audio is None:
            raise FileNotFoundError("还没有保存录音")
        return self.files_dir / snapshot.original_audio.path

    def read_original_audio(self, project_id: str) -> bytes:
        return self.original_audio_path(project_id).read_bytes()

    def save_analysis(
        self,
        project_id: str,
        *,
        notes: list[dict[str, Any]],
        pitch_curve: list[dict[str, Any]],
        warnings: list[str],
        midi_bytes: bytes,
    ) -> AnalysisRecord:
        snapshot = self.get_project(project_id)
        if snapshot.original_audio is None:
            raise FileNotFoundError("还没有保存录音")
        analysis_id = str(uuid.uuid4())
        midi_relative = Path(project_id) / f"analysis-{analysis_id}.mid"
        midi_path = self.files_dir / midi_relative
        midi_path.parent.mkdir(parents=True, exist_ok=True)
        midi_path.write_bytes(midi_bytes)
        payload = {
            "notes": notes,
            "pitchCurve": pitch_curve,
            "warnings": warnings,
        }
        record = AnalysisRecord(
            id=analysis_id,
            project_id=project_id,
            audio_asset_id=snapshot.original_audio.id,
            notes=notes,
            pitch_curve=pitch_curve,
            warnings=warnings,
            midi_path=str(midi_relative),
        )
        melody_relative = Path(project_id) / f"melody-v1-{analysis_id}.mid"
        melody_path = self.files_dir / melody_relative
        melody_path.write_bytes(midi_bytes)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO analyses
                (id, project_id, audio_asset_id, payload_json, midi_path, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    record.id,
                    project_id,
                    record.audio_asset_id,
                    json.dumps(payload, ensure_ascii=False),
                    record.midi_path,
                    utc_now(),
                ),
            )
            conn.execute(
                """
                INSERT INTO melody_versions
                (id, project_id, version_index, notes_json, midi_path, source, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    project_id,
                    1,
                    json.dumps(notes, ensure_ascii=False),
                    str(melody_relative),
                    "analysis",
                    utc_now(),
                ),
            )
            conn.execute(
                "UPDATE projects SET stage = ? WHERE id = ?",
                ("CO_CREATE", project_id),
            )
        return record

    def create_preview(self, project_id: str, kind: str, payload: dict[str, Any]) -> EditPreview:
        self.get_project(project_id)
        preview = EditPreview(
            id=str(uuid.uuid4()),
            project_id=project_id,
            kind=kind,
            payload=payload,
            committed=False,
        )
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO edit_previews
                (id, project_id, kind, payload_json, committed, created_at)
                VALUES (?, ?, ?, ?, 0, ?)
                """,
                (
                    preview.id,
                    project_id,
                    kind,
                    json.dumps(payload, ensure_ascii=False),
                    utc_now(),
                ),
            )
        return preview

    def get_preview(self, project_id: str, preview_id: str) -> EditPreview:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM edit_previews WHERE id = ? AND project_id = ?",
                (preview_id, project_id),
            ).fetchone()
        preview = self._preview_from_row(row)
        if preview is None:
            raise KeyError(preview_id)
        return preview

    def commit_preview(self, project_id: str, preview_id: str, midi_bytes: bytes | None = None) -> ProjectSnapshot:
        preview = self.get_preview(project_id, preview_id)
        if preview.committed:
            raise ValueError("这份预览已经提交过")
        snapshot = self.get_project(project_id)
        with self._connect() as conn:
            if preview.kind == "melody":
                notes = list(preview.payload.get("notes") or [])
                next_index = 1 if snapshot.melody is None else snapshot.melody.version_index + 1
                relative = Path(project_id) / f"melody-v{next_index}-{preview.id}.mid"
                path = self.files_dir / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                if midi_bytes is None:
                    raise ValueError("提交旋律版本需要 MIDI")
                path.write_bytes(midi_bytes)
                conn.execute(
                    """
                    INSERT INTO melody_versions
                    (id, project_id, version_index, notes_json, midi_path, source, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(uuid.uuid4()),
                        project_id,
                        next_index,
                        json.dumps(notes, ensure_ascii=False),
                        str(relative),
                        "edit",
                        utc_now(),
                    ),
                )
            elif preview.kind == "lyrics":
                text = str(preview.payload.get("lyrics") or "")
                next_index = 1 if snapshot.lyrics is None else snapshot.lyrics.version_index + 1
                conn.execute(
                    """
                    INSERT INTO lyric_versions
                    (id, project_id, version_index, text, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (str(uuid.uuid4()), project_id, next_index, text, utc_now()),
                )
            else:
                raise ValueError(f"未知预览类型: {preview.kind}")
            conn.execute(
                "UPDATE edit_previews SET committed = 1 WHERE id = ?",
                (preview_id,),
            )
        if snapshot.original_audio is not None:
            current = hashlib.sha256(self.read_original_audio(project_id)).hexdigest()
            if current != snapshot.original_audio.sha256:
                raise OriginalAudioImmutable("提交版本时发现原始录音被改动")
        return self.get_project(project_id)

    def melody_midi_path(self, project_id: str) -> Path:
        snapshot = self.get_project(project_id)
        if snapshot.melody is None:
            raise FileNotFoundError("还没有 MIDI")
        return self.files_dir / snapshot.melody.midi_path

    def _audio_from_row(self, row: sqlite3.Row | None) -> AudioAsset | None:
        if row is None:
            return None
        return AudioAsset(
            id=row["id"],
            project_id=row["project_id"],
            path=row["path"],
            sha256=row["sha256"],
            content_type=row["content_type"],
            filename=row["filename"],
        )

    def _analysis_from_row(self, row: sqlite3.Row | None) -> AnalysisRecord | None:
        if row is None:
            return None
        payload = json.loads(row["payload_json"])
        return AnalysisRecord(
            id=row["id"],
            project_id=row["project_id"],
            audio_asset_id=row["audio_asset_id"],
            notes=list(payload.get("notes") or []),
            pitch_curve=list(payload.get("pitchCurve") or []),
            warnings=list(payload.get("warnings") or []),
            midi_path=row["midi_path"],
        )

    def _melody_from_row(self, row: sqlite3.Row | None) -> MelodyVersion | None:
        if row is None:
            return None
        return MelodyVersion(
            id=row["id"],
            project_id=row["project_id"],
            version_index=int(row["version_index"]),
            notes=list(json.loads(row["notes_json"])),
            midi_path=row["midi_path"],
            source=row["source"],
        )

    def _lyrics_from_row(self, row: sqlite3.Row | None) -> LyricVersion | None:
        if row is None:
            return None
        return LyricVersion(
            id=row["id"],
            project_id=row["project_id"],
            version_index=int(row["version_index"]),
            text=row["text"],
        )

    def _preview_from_row(self, row: sqlite3.Row | None) -> EditPreview | None:
        if row is None:
            return None
        return EditPreview(
            id=row["id"],
            project_id=row["project_id"],
            kind=row["kind"],
            payload=dict(json.loads(row["payload_json"])),
            committed=bool(row["committed"]),
        )
