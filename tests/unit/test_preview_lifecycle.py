from pathlib import Path

from muse_store.store import ProjectStore


def test_committing_latest_preview_does_not_revive_an_older_preview(tmp_path: Path):
    store = ProjectStore(tmp_path / "data")
    project = store.create_project()
    lyrics = store.create_preview(project.id, "lyrics", {"lyrics": "旧预览"})
    melody = store.create_preview(
        project.id,
        "melody",
        {"notes": [{"start": 0.2, "end": 1.0, "pitchMidi": 65, "pitchHz": 349.23, "centsFromSemitone": 0.0, "confidence": 0.8, "source": "edit"}]},
    )
    store.commit_preview(project.id, melody.id, midi_bytes=b"MThd")
    snapshot = store.get_project(project.id)
    assert snapshot.preview is None
    leftover = store.get_preview(project.id, lyrics.id)
    assert leftover.committed is False
