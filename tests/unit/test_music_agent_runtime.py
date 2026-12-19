from pathlib import Path

from muse_agent.runtime import MusicAgentRuntime
from muse_audio.synthesis import HumSpec, NoteSpec, render_hum, write_wav
from muse_store.store import ProjectStore


def test_runtime_registers_only_known_music_tools(tmp_path: Path):
    runtime = MusicAgentRuntime(ProjectStore(tmp_path / "data"))
    names = set(runtime.registered_tools())
    assert "audio.analyze_pitch" in names
    assert "melody.transcribe" in names
    assert "melody.propose_edit" in names
    assert "lyrics.revise" in names
    assert "shell.exec" not in names
    assert "coding.edit" not in names


def test_runtime_uses_analysis_tools_instead_of_inventing_pitch(tmp_path: Path):
    store = ProjectStore(tmp_path / "data")
    project = store.create_project()
    rendered = render_hum(HumSpec(notes=(NoteSpec(0.2, 1.2, 62),), seed=5))
    wav_path = tmp_path / "d4.wav"
    write_wav(wav_path, rendered)
    store.save_original_audio(project.id, wav_path.read_bytes(), consent=True, filename="d4.wav")

    runtime = MusicAgentRuntime(store)
    reply = runtime.chat(project.id, "请根据录音告诉我听到了哪些音")
    loaded = store.get_project(project.id)
    assert loaded.analysis is not None
    assert loaded.analysis.notes
    assert "62" in reply.message or "D4" in reply.message or "d4" in reply.message.lower()
    assert reply.usage.paid_calls == 0
