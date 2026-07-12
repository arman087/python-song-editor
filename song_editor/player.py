"""Simple audio playback engine built on sounddevice.

Plays a numpy buffer with play/pause/stop/seek and a lock-free position query so
the UI can draw a moving playhead without ever stalling the audio callback.

Design notes for smooth playback:
- A generous blocksize + "high" latency gives the callback plenty of headroom,
  so GUI repaints can't starve it (which previously caused stutter/slow-down).
- The audio callback touches only ``self._data`` (swapped only while stopped)
  and the integer ``self._pos`` (int read/writes are atomic under the GIL), so
  no lock is held on the audio thread.
"""

from __future__ import annotations

from typing import Optional

import numpy as np

try:
    import sounddevice as sd
except Exception:  # pragma: no cover - handled by the UI
    sd = None

BLOCKSIZE = 2048


class Player:
    def __init__(self):
        self._data: Optional[np.ndarray] = None
        self._sr: int = 44100
        self._pos: int = 0
        self._stream = None
        self._playing = False

    @property
    def available(self) -> bool:
        return sd is not None

    def load_buffer(self, data: np.ndarray, samplerate: int,
                    keep_position: bool = False) -> None:
        """Load audio to play. Optionally keep the current playhead frame."""
        old_pos = self._pos
        self.stop()  # ensures no callback is running before we swap data
        self._data = np.ascontiguousarray(data, dtype=np.float32)
        self._sr = samplerate
        if keep_position:
            self._pos = int(np.clip(old_pos, 0, len(self._data)))
        else:
            self._pos = 0

    def _callback(self, outdata, frames, time_info, status):  # noqa: D401
        data = self._data
        if data is None:
            outdata.fill(0)
            raise sd.CallbackStop
        start = self._pos
        end = start + frames
        chunk = data[start:end]
        n = len(chunk)
        outdata[:n] = chunk
        if n < frames:
            outdata[n:] = 0
            self._pos = len(data)
            raise sd.CallbackStop
        self._pos = end

    def play(self, start_frame: Optional[int] = None) -> None:
        if sd is None or self._data is None or len(self._data) == 0:
            return
        self.stop()
        if start_frame is not None:
            self._pos = int(np.clip(start_frame, 0, len(self._data)))
        if self._pos >= len(self._data):
            self._pos = 0
        channels = self._data.shape[1]
        try:
            self._stream = sd.OutputStream(
                samplerate=self._sr,
                channels=channels,
                dtype="float32",
                blocksize=BLOCKSIZE,
                latency="high",
                callback=self._callback,
                finished_callback=self._on_finished,
            )
            self._playing = True
            self._stream.start()
        except Exception:
            self._playing = False
            self._stream = None

    def _on_finished(self):
        self._playing = False

    def pause(self) -> None:
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None
        self._playing = False

    def stop(self) -> None:
        self.pause()

    def seek(self, frame: int) -> None:
        if self._data is not None:
            self._pos = int(np.clip(frame, 0, len(self._data)))
        else:
            self._pos = max(0, int(frame))

    def seek_seconds(self, seconds: float) -> None:
        self.seek(int(seconds * self._sr))

    @property
    def is_playing(self) -> bool:
        return self._playing

    @property
    def position_frame(self) -> int:
        return self._pos

    @property
    def position_seconds(self) -> float:
        return self._pos / self._sr if self._sr else 0.0

    @property
    def samplerate(self) -> int:
        return self._sr
