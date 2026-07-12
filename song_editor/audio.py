"""Audio data model: loading, saving, and a segment-based project.

Audio is always kept as a float32 numpy array of shape (n_frames, n_channels).
A :class:`Project` holds an ordered list of :class:`Segment` objects. The
timeline shown in the UI is simply those segments concatenated in order.

Segments are treated as *immutable* once created: every editing operation
replaces segment objects rather than mutating their ``data`` in place. This
makes undo/redo cheap, because a snapshot is just a shallow copy of the segment
list (the heavy numpy arrays are shared between snapshots until an edit creates
a new one).
"""

from __future__ import annotations

import os
from typing import List, Optional, Tuple

import numpy as np
import soundfile as sf


def load_audio(path: str) -> Tuple[np.ndarray, int]:
    """Load an audio file into a float32 array of shape (n_frames, n_channels).

    Uses libsndfile (via ``soundfile``), which supports WAV, FLAC, OGG and,
    with a modern libsndfile, MP3. Raises a friendly error otherwise.
    """
    try:
        data, samplerate = sf.read(path, dtype="float32", always_2d=True)
    except Exception as exc:  # pragma: no cover - depends on local codecs
        raise RuntimeError(
            f"Could not read '{os.path.basename(path)}'.\n\n{exc}\n\n"
            "If this is an MP3/M4A and it failed, convert it to WAV first "
            "(e.g. with ffmpeg) and open that."
        ) from exc
    return data, int(samplerate)


def save_audio(path: str, data: np.ndarray, samplerate: int) -> None:
    """Write audio to ``path``. Format is inferred from the file extension."""
    if data.size == 0:
        raise ValueError("Nothing to export - there is no audio left.")
    data = np.clip(data, -1.0, 1.0)
    ext = os.path.splitext(path)[1].lower()
    if ext == ".mp3":
        sf.write(path, data, samplerate, format="MP3",
                 subtype="MPEG_LAYER_III")
    elif ext in (".wav", ".aiff", ".aif"):
        sf.write(path, data, samplerate, subtype="PCM_16")
    else:
        sf.write(path, data, samplerate)


class Segment:
    """A contiguous chunk of audio with a name and a mute flag."""

    _counter = 0

    def __init__(self, data: np.ndarray, samplerate: int,
                 name: Optional[str] = None, muted: bool = False):
        # Ensure a 2D float32 array.
        if data.ndim == 1:
            data = data[:, None]
        self.data = np.asarray(data, dtype=np.float32)
        self.samplerate = samplerate
        self.muted = muted
        if name is None:
            name = "Part"
        self.name = name

    @property
    def n_frames(self) -> int:
        return self.data.shape[0]

    @property
    def n_channels(self) -> int:
        return self.data.shape[1]

    @property
    def duration(self) -> float:
        return self.n_frames / self.samplerate

    def with_data(self, data: np.ndarray) -> "Segment":
        """Return a copy of this segment carrying new audio data."""
        return Segment(data, self.samplerate, name=self.name, muted=self.muted)

    def copy(self) -> "Segment":
        seg = Segment(self.data, self.samplerate, name=self.name,
                      muted=self.muted)
        return seg


class Project:
    """Holds the segments that make up the edited song, plus undo/redo."""

    def __init__(self):
        self.segments: List[Segment] = []
        self.samplerate: Optional[int] = None
        self.n_channels: int = 1
        self.source_path: Optional[str] = None
        self._undo: List[List[Segment]] = []
        self._redo: List[List[Segment]] = []
        self._undo_limit = 50

    # ---- lifecycle ----------------------------------------------------
    def load(self, path: str) -> None:
        data, sr = load_audio(path)
        self.samplerate = sr
        self.n_channels = data.shape[1]
        self.source_path = path
        base = os.path.splitext(os.path.basename(path))[0]
        self.segments = [Segment(data, sr, name=base)]
        self._undo.clear()
        self._redo.clear()

    @property
    def loaded(self) -> bool:
        return bool(self.segments) and self.samplerate is not None

    # ---- undo/redo ----------------------------------------------------
    def _snapshot(self) -> None:
        self._undo.append(list(self.segments))
        if len(self._undo) > self._undo_limit:
            self._undo.pop(0)
        self._redo.clear()

    def can_undo(self) -> bool:
        return bool(self._undo)

    def can_redo(self) -> bool:
        return bool(self._redo)

    def undo(self) -> bool:
        if not self._undo:
            return False
        self._redo.append(list(self.segments))
        self.segments = self._undo.pop()
        return True

    def redo(self) -> bool:
        if not self._redo:
            return False
        self._undo.append(list(self.segments))
        self.segments = self._redo.pop()
        return True

    # ---- timeline helpers ---------------------------------------------
    def total_frames(self) -> int:
        return sum(s.n_frames for s in self.segments)

    def total_duration(self) -> float:
        if not self.samplerate:
            return 0.0
        return self.total_frames() / self.samplerate

    def segment_bounds(self) -> List[Tuple[int, int]]:
        """Return (start_frame, end_frame) for each segment on the timeline."""
        bounds = []
        acc = 0
        for seg in self.segments:
            bounds.append((acc, acc + seg.n_frames))
            acc += seg.n_frames
        return bounds

    def segment_at_frame(self, frame: int) -> Tuple[int, int]:
        """Return (segment_index, local_frame) for a global timeline frame."""
        acc = 0
        for i, seg in enumerate(self.segments):
            if frame < acc + seg.n_frames:
                return i, frame - acc
            acc += seg.n_frames
        # past the end -> last segment end
        if self.segments:
            last = len(self.segments) - 1
            return last, self.segments[last].n_frames
        return -1, 0

    # ---- assembled buffers --------------------------------------------
    def assemble_preview(self) -> Tuple[np.ndarray, int]:
        """Full timeline for playback/preview: muted segments become silence
        so the playhead stays aligned with what you see."""
        if not self.segments:
            return np.zeros((0, self.n_channels), np.float32), self.samplerate or 44100
        parts = []
        for seg in self.segments:
            if seg.muted:
                parts.append(np.zeros_like(seg.data))
            else:
                parts.append(seg.data)
        return np.concatenate(parts, axis=0), self.samplerate

    def assemble_export(self) -> Tuple[np.ndarray, int]:
        """Only the kept (non-muted) segments, joined end to end."""
        parts = [s.data for s in self.segments if not s.muted]
        if not parts:
            return np.zeros((0, self.n_channels), np.float32), self.samplerate
        return np.concatenate(parts, axis=0), self.samplerate

    # ---- editing operations (each snapshots for undo) -----------------
    def split_at_frame(self, frame: int) -> bool:
        idx, local = self.segment_at_frame(frame)
        if idx < 0:
            return False
        seg = self.segments[idx]
        if local <= 0 or local >= seg.n_frames:
            return False  # on a boundary; nothing to split
        self._snapshot()
        left = Segment(seg.data[:local].copy(), seg.samplerate,
                       name=seg.name, muted=seg.muted)
        right = Segment(seg.data[local:].copy(), seg.samplerate,
                        name=seg.name, muted=seg.muted)
        self.segments[idx:idx + 1] = [left, right]
        return True

    def delete_segment(self, index: int) -> bool:
        if not (0 <= index < len(self.segments)):
            return False
        self._snapshot()
        del self.segments[index]
        return True

    def toggle_mute(self, index: int) -> bool:
        if not (0 <= index < len(self.segments)):
            return False
        self._snapshot()
        seg = self.segments[index]
        self.segments[index] = Segment(seg.data, seg.samplerate,
                                       name=seg.name, muted=not seg.muted)
        return True

    def move_segment(self, index: int, delta: int) -> int:
        """Move a segment by ``delta`` positions. Returns new index."""
        new_index = index + delta
        if not (0 <= index < len(self.segments)):
            return index
        new_index = max(0, min(len(self.segments) - 1, new_index))
        if new_index == index:
            return index
        self._snapshot()
        seg = self.segments.pop(index)
        self.segments.insert(new_index, seg)
        return new_index

    def rename_segment(self, index: int, name: str) -> bool:
        if not (0 <= index < len(self.segments)):
            return False
        self._snapshot()
        seg = self.segments[index]
        self.segments[index] = Segment(seg.data, seg.samplerate,
                                       name=name, muted=seg.muted)
        return True

    def apply_effect(self, index: int, func) -> bool:
        """Replace segment ``index`` with the result of ``func(data, sr)``."""
        if not (0 <= index < len(self.segments)):
            return False
        self._snapshot()
        seg = self.segments[index]
        new_data = func(seg.data, seg.samplerate)
        self.segments[index] = seg.with_data(new_data)
        return True

    def apply_effect_all(self, func) -> bool:
        if not self.segments:
            return False
        self._snapshot()
        new_segments = []
        for seg in self.segments:
            new_data = func(seg.data, seg.samplerate)
            new_segments.append(seg.with_data(new_data))
        self.segments = new_segments
        return True
