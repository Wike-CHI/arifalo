from pathlib import Path

import pytest

from muse_audio.synthesis import HumSpec, NoteSpec, render_hum, write_wav
from muse_store.store import OriginalAudioImmutable, ProjectStore


def _wav_bytes(tmp_path: Path, midi: int = 60) -> bytes:
    rendered = render_hum(HumSpec(notes=(NoteSpec(0.2, 1.2, midi),), seed=3))
    wav_path = tmp_path / "hum.wav"
    write_wav(wav_path, rendered)
    return wav_path.read_bytes()


def test_saved_recording_survives_reopening_the_store(tmp_path: Path):
    data_dir = tmp_path / "data"
    wav = _wav_bytes(tmp_path)
    store = ProjectStore(data_dir)
    project = store.create_project()
    asset = store.save_original_audio(project.id, wav, consent=True, filename="hum.wav")

    reopened = ProjectStore(data_dir)
    loaded = reopened.get_project(project.id)
    assert loaded.original_audio is not None
    assert loaded.original_audio.id == asset.id
    restored = reopened.read_original_audio(project.id)
    assert restored == wav


def test_original_audio_cannot_be_overwritten(tmp_path: Path):
    store = ProjectStore(tmp_path / "data")
    project = store.create_project()
    first = _wav_bytes(tmp_path, midi=60)
    second = _wav_bytes(tmp_path, midi=67)
    store.save_original_audio(project.id, first, consent=True, filename="first.wav")

    with pytest.raises(OriginalAudioImmutable):
        store.save_original_audio(project.id, second, consent=True, filename="second.wav")

    assert store.read_original_audio(project.id) == first


def test_recording_without_consent_is_rejected(tmp_path: Path):
    store = ProjectStore(tmp_path / "data")
    project = store.create_project()
    with pytest.raises(PermissionError):
        store.save_original_audio(project.id, _wav_bytes(tmp_path), consent=False, filename="hum.wav")
    assert store.get_project(project.id).original_audio is None
