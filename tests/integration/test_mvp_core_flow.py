from pathlib import Path

import pretty_midi
from fastapi.testclient import TestClient

from muse_api.app import create_app
from muse_audio.synthesis import HumSpec, NoteSpec, render_hum, write_wav
from muse_store.store import ProjectStore


def _write_hum(path: Path, midi: int = 64) -> Path:
    rendered = render_hum(HumSpec(notes=(NoteSpec(0.25, 1.3, midi),), seed=4))
    write_wav(path, rendered)
    return path


def test_saved_hum_becomes_playable_editable_midi_with_cents(tmp_path: Path):
    wav_path = _write_hum(tmp_path / "g4.wav", midi=64)
    app = create_app(tmp_path / "data")
    client = TestClient(app)

    project_id = client.post("/api/projects").json()["id"]
    with wav_path.open("rb") as handle:
        saved = client.post(
            f"/api/projects/{project_id}/recordings",
            data={"consent": "true"},
            files={"file": ("g4.wav", handle, "audio/wav")},
        )
    assert saved.status_code == 200

    analyzed = client.post(f"/api/projects/{project_id}/analyze")
    assert analyzed.status_code == 200
    payload = analyzed.json()
    assert payload["notes"]
    assert "centsFromSemitone" in payload["notes"][0]
    assert payload["pitchCurve"]

    midi_response = client.get(f"/api/projects/{project_id}/midi")
    assert midi_response.status_code == 200
    assert midi_response.content[:4] == b"MThd"
    midi_path = tmp_path / "out.mid"
    midi_path.write_bytes(midi_response.content)
    restored = pretty_midi.PrettyMIDI(str(midi_path))
    assert restored.instruments[0].notes

    notes = payload["notes"]
    notes[0]["pitchMidi"] = int(notes[0]["pitchMidi"]) + 1
    preview = client.post(
        f"/api/projects/{project_id}/melody/preview",
        json={"notes": notes},
    )
    assert preview.status_code == 200
    preview_id = preview.json()["previewId"]
    before_commit = client.get(f"/api/projects/{project_id}").json()
    assert before_commit["melody"]["notes"][0]["pitchMidi"] != notes[0]["pitchMidi"]

    committed = client.post(f"/api/projects/{project_id}/previews/{preview_id}/commit")
    assert committed.status_code == 200
    after = client.get(f"/api/projects/{project_id}").json()
    assert after["melody"]["notes"][0]["pitchMidi"] == notes[0]["pitchMidi"]
    original = client.get(f"/api/projects/{project_id}/audio")
    assert original.content == wav_path.read_bytes()


def test_recording_survives_new_api_process(tmp_path: Path):
    data_dir = tmp_path / "data"
    wav_path = _write_hum(tmp_path / "c4.wav", midi=60)
    first = TestClient(create_app(data_dir))
    project_id = first.post("/api/projects").json()["id"]
    with wav_path.open("rb") as handle:
        saved = first.post(
            f"/api/projects/{project_id}/recordings",
            data={"consent": "true"},
            files={"file": ("c4.wav", handle, "audio/wav")},
        )
    assert saved.status_code == 200

    second = TestClient(create_app(data_dir))
    restored = second.get(f"/api/projects/{project_id}")
    assert restored.status_code == 200
    assert restored.json()["originalAudio"]["id"]
    audio = second.get(f"/api/projects/{project_id}/audio")
    assert audio.content == wav_path.read_bytes()


def test_coach_previews_lyric_edit_without_overwriting_audio(tmp_path: Path):
    data_dir = tmp_path / "data"
    wav_path = _write_hum(tmp_path / "a4.wav", midi=69)
    client = TestClient(create_app(data_dir))
    project_id = client.post("/api/projects").json()["id"]
    with wav_path.open("rb") as handle:
        client.post(
            f"/api/projects/{project_id}/recordings",
            data={"consent": "true"},
            files={"file": ("a4.wav", handle, "audio/wav")},
        )
    client.post(f"/api/projects/{project_id}/analyze")

    reply = client.post(
        f"/api/projects/{project_id}/coach",
        json={"message": "把歌词改成：晚风把这段旋律留下来"},
    )
    assert reply.status_code == 200
    body = reply.json()
    assert body["preview"]["kind"] == "lyrics"
    assert "晚风把这段旋律留下来" in body["preview"]["lyrics"]
    current = client.get(f"/api/projects/{project_id}").json()
    assert current["lyrics"]["text"] == ""

    committed = client.post(
        f"/api/projects/{project_id}/previews/{body['preview']['previewId']}/commit"
    )
    assert committed.status_code == 200
    after = client.get(f"/api/projects/{project_id}").json()
    assert after["lyrics"]["text"] == "晚风把这段旋律留下来"
    store = ProjectStore(data_dir)
    assert store.read_original_audio(project_id) == wav_path.read_bytes()


def test_coach_does_not_invent_notes_on_silence(tmp_path: Path):
    rendered = render_hum(HumSpec(duration=0.8, notes=(), seed=9))
    wav_path = tmp_path / "silence.wav"
    write_wav(wav_path, rendered)
    client = TestClient(create_app(tmp_path / "data"))
    project_id = client.post("/api/projects").json()["id"]
    with wav_path.open("rb") as handle:
        client.post(
            f"/api/projects/{project_id}/recordings",
            data={"consent": "true"},
            files={"file": ("silence.wav", handle, "audio/wav")},
        )
    analyzed = client.post(f"/api/projects/{project_id}/analyze").json()
    assert analyzed["notes"] == []

    reply = client.post(
        f"/api/projects/{project_id}/coach",
        json={"message": "你听到了什么旋律？"},
    ).json()
    assert "没听清" in reply["message"]
    assert reply.get("preview") in (None, {})
