"""Headless smoke test: exercise the model, effects, and GUI construction."""
import os
import sys
import tempfile

import numpy as np
import soundfile as sf

# Force Qt offscreen so no window is needed.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from song_editor.audio import Project, save_audio
from song_editor import effects


def make_song(path):
    sr = 44100
    t = np.linspace(0, 3.0, int(sr * 3.0), endpoint=False)
    tone = 0.3 * np.sin(2 * np.pi * 440 * t)
    noise = 0.02 * np.random.randn(len(t))
    stereo = np.stack([tone + noise, tone + noise], axis=1).astype(np.float32)
    sf.write(path, stereo, sr)
    return sr


def test_model():
    tmp = tempfile.mkdtemp()
    src = os.path.join(tmp, "song.wav")
    sr = make_song(src)

    p = Project()
    p.load(src)
    assert len(p.segments) == 1
    assert p.n_channels == 2
    total0 = p.total_frames()

    # split at 1s and 2s
    assert p.split_at_frame(sr) is True
    assert p.split_at_frame(2 * sr) is True
    assert len(p.segments) == 3
    assert p.total_frames() == total0

    # mute middle, export drops it
    p.toggle_mute(1)
    exp, _ = p.assemble_export()
    assert exp.shape[0] < total0

    # delete middle
    p.delete_segment(1)
    assert len(p.segments) == 2

    # reorder
    p.move_segment(0, 1)
    assert len(p.segments) == 2

    # effects on a segment
    for name in effects.EFFECTS:
        func, params = effects.EFFECTS[name]
        defaults = {k: v[1] for k, v in params.items()}
        eff = effects.make_effect(name, defaults)
        out = eff(p.segments[0].data, p.samplerate)
        assert out.ndim == 2 and out.shape[1] == 2, name

    # apply effect through project + undo/redo
    eff = effects.make_effect("Normalize (even out volume)", {"target_peak": 0.98})
    assert p.apply_effect(0, eff) is True
    assert p.undo() is True
    assert p.redo() is True

    # export WAV + MP3
    out_wav = os.path.join(tmp, "out.wav")
    out_mp3 = os.path.join(tmp, "out.mp3")
    data, s = p.assemble_export()
    save_audio(out_wav, data, s)
    save_audio(out_mp3, data, s)
    assert os.path.exists(out_wav) and os.path.getsize(out_mp3) > 0
    print("model + effects OK")


def test_gui():
    from PySide6 import QtWidgets
    from song_editor.main_window import MainWindow

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
    win = MainWindow()

    tmp = tempfile.mkdtemp()
    src = os.path.join(tmp, "song.wav")
    make_song(src)
    win.project.load(src)
    win.selected_index = 0
    win._reload_all(keep_position=False)
    win.split_at_playhead()  # playhead at 0 -> no-op is fine
    win.waveform.set_playhead_seconds(1.0)
    win.split_at_playhead()
    assert len(win.project.segments) >= 2
    win._select_segment(0)
    win.effect_combo.setCurrentText("Bass Boost")
    win._apply_effect(False)
    win.effect_combo.setCurrentText("Reverb (add space)")
    win._apply_effect(False)
    win.waveform.zoom_in()
    win.waveform.zoom_out()
    win.waveform.zoom_fit()
    win.undo()
    win.redo()
    win.close()
    print(f"GUI OK ({len(win.project.segments)} segments after split)")


if __name__ == "__main__":
    test_model()
    test_gui()
    print("ALL GOOD")
