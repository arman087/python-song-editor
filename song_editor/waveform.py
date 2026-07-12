"""Waveform display built on pyqtgraph.

Shows the assembled timeline (all segments concatenated), draws a coloured band
behind each segment, a draggable playhead, and emits signals when the user
clicks to seek or selects a segment.

The envelope is an RMS (energy) curve rather than raw min/max peaks, so it reads
as a smooth "loudness" shape - it's much easier to see where the singing starts.
"""

from __future__ import annotations

from typing import Optional

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore

from .audio import Project

# Antialiasing on makes the smoothed envelope look like a clean line. The audio
# stays glitch-free thanks to the large playback buffer (see player.py).
pg.setConfigOptions(antialias=True)

_SEG_COLORS = [
    (52, 152, 219, 50),   # blue
    (46, 204, 113, 50),   # green
    (155, 89, 182, 50),   # purple
    (241, 196, 15, 50),   # yellow
    (230, 126, 34, 50),   # orange
    (26, 188, 156, 50),   # teal
]
_MUTED_COLOR = (110, 110, 110, 35)
_SELECTED_ALPHA = 120
_WAVE_COLOR = (130, 205, 255, 235)
_WAVE_FILL = (120, 200, 255, 70)


class WaveformWidget(pg.PlotWidget):
    seeked = QtCore.Signal(float)          # seconds
    segment_clicked = QtCore.Signal(int)   # segment index

    _MAX_POINTS = 1000

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setBackground("#161616")
        self.showGrid(x=True, y=False, alpha=0.15)
        # x pans/zooms with the mouse; y stays fixed.
        self.setMouseEnabled(x=True, y=False)
        self.setMenuEnabled(False)
        self.getPlotItem().hideButtons()
        self.setLabel("bottom", "Time", units="s")
        self.getAxis("left").setStyle(showValues=False)
        self.setYRange(-1.05, 1.05, padding=0)

        self._project: Optional[Project] = None
        self._regions = []
        self._region_meta = []   # (start_sec, end_sec, index)
        self._region_colors = []
        self._total = 0.1

        self.playhead = pg.InfiniteLine(
            pos=0, angle=90, movable=True,
            pen=pg.mkPen((231, 76, 60), width=2),
            hoverPen=pg.mkPen((231, 76, 60), width=3),
        )
        self.playhead.setZValue(20)
        self.addItem(self.playhead)
        self.playhead.sigPositionChangeFinished.connect(self._on_playhead_drag)

        self.scene().sigMouseClicked.connect(self._on_click)

    # ---- rendering -----------------------------------------------------
    def set_project(self, project: Project, reset_view: bool = False) -> None:
        self._project = project
        self.redraw(reset_view=reset_view)

    def redraw(self, reset_view: bool = False) -> None:
        plot = self.getPlotItem()
        vb = plot.getViewBox()
        prev_range = vb.viewRange()[0]

        for item in list(plot.items):
            if item is not self.playhead:
                plot.removeItem(item)
        self._regions.clear()
        self._region_meta.clear()
        self._region_colors.clear()

        if self._project is None or not self._project.loaded:
            return

        sr = self._project.samplerate
        bounds = self._project.segment_bounds()

        for i, (start, end) in enumerate(bounds):
            seg = self._project.segments[i]
            s_sec, e_sec = start / sr, end / sr
            color = _MUTED_COLOR if seg.muted else _SEG_COLORS[i % len(_SEG_COLORS)]
            region = pg.LinearRegionItem(
                values=(s_sec, e_sec), movable=False,
                brush=pg.mkBrush(color), pen=pg.mkPen((255, 255, 255, 25)),
            )
            region.setZValue(-10)
            plot.addItem(region)
            self._regions.append(region)
            self._region_meta.append((s_sec, e_sec, i))
            self._region_colors.append(color)

        data, _ = self._project.assemble_preview()
        mono = np.mean(data, axis=1) if data.size else np.zeros(1)
        x, env = self._rms_envelope(mono, sr)
        top = pg.PlotDataItem(x, env, pen=pg.mkPen(_WAVE_COLOR, width=2))
        bottom = pg.PlotDataItem(x, -env, pen=pg.mkPen(_WAVE_COLOR, width=2))
        fill = pg.FillBetweenItem(top, bottom, brush=pg.mkBrush(_WAVE_FILL))
        fill.setZValue(0)
        plot.addItem(fill)
        top.setZValue(1)
        bottom.setZValue(1)
        plot.addItem(top)
        plot.addItem(bottom)

        self._total = max(self._project.total_duration(), 0.1)
        self.setLimits(xMin=-self._total * 0.02,
                       xMax=self._total * 1.02, yMin=-1.05, yMax=1.05)
        if reset_view or prev_range[1] <= prev_range[0]:
            self.setXRange(0, self._total, padding=0.01)
        else:
            # keep the user's current zoom/scroll, clamped to the new length.
            lo = max(0, min(prev_range[0], self._total))
            hi = max(lo + 1e-3, min(prev_range[1], self._total))
            self.setXRange(lo, hi, padding=0)

    def _rms_envelope(self, mono: np.ndarray, sr: int):
        """A smooth loudness curve: RMS per bucket, then heavily window-smoothed
        so it reads as one clean line instead of a spiky signal."""
        n = len(mono)
        if n <= 1:
            return np.array([0.0, 1e-3]), np.array([0.0, 0.0])
        buckets = int(min(self._MAX_POINTS, n))
        idx = np.linspace(0, n, buckets + 1).astype(int)
        sq = mono.astype(np.float64) ** 2
        # fast per-bucket mean via cumulative sum
        csum = np.concatenate([[0.0], np.cumsum(sq)])
        counts = np.maximum(np.diff(idx), 1)
        env = np.sqrt((csum[idx[1:]] - csum[idx[:-1]]) / counts)
        # strong smoothing with a Hann window -> a clean, flowing line
        win = max(7, buckets // 25)
        if win % 2 == 0:
            win += 1
        if buckets > win:
            kernel = np.hanning(win)
            kernel /= kernel.sum()
            padded = np.pad(env, win, mode="edge")
            env = np.convolve(padded, kernel, mode="same")[win:-win]
        peak = float(env.max()) if env.size else 0.0
        if peak > 1e-6:
            env = env / peak * 0.9
        centers = (idx[:-1] + idx[1:]) / 2.0 / sr
        return centers, env.astype(np.float32)

    # ---- zoom ----------------------------------------------------------
    def zoom(self, factor: float, center: Optional[float] = None) -> None:
        vb = self.getPlotItem().getViewBox()
        lo, hi = vb.viewRange()[0]
        if center is None:
            center = (lo + hi) / 2.0
        half = (hi - lo) * factor / 2.0
        half = max(1e-3, min(half, self._total))
        self.setXRange(center - half, center + half, padding=0)

    def zoom_in(self):
        self.zoom(0.5, center=self.playhead_seconds())

    def zoom_out(self):
        self.zoom(2.0, center=self.playhead_seconds())

    def zoom_fit(self):
        self.setXRange(0, self._total, padding=0.01)

    def center_on(self, seconds: float) -> None:
        vb = self.getPlotItem().getViewBox()
        lo, hi = vb.viewRange()[0]
        width = hi - lo
        self.setXRange(seconds - width / 2, seconds + width / 2, padding=0)

    # ---- playhead ------------------------------------------------------
    def set_playhead_seconds(self, seconds: float, follow: bool = False) -> None:
        self.playhead.blockSignals(True)
        self.playhead.setPos(seconds)
        self.playhead.blockSignals(False)
        if follow:
            vb = self.getPlotItem().getViewBox()
            lo, hi = vb.viewRange()[0]
            if seconds < lo or seconds > hi:
                self.center_on(seconds)

    def playhead_seconds(self) -> float:
        return float(self.playhead.value())

    def _on_playhead_drag(self):
        self.seeked.emit(float(self.playhead.value()))

    def _on_click(self, event):
        if event.button() != QtCore.Qt.LeftButton:
            return
        vb = self.getPlotItem().getViewBox()
        mouse_point = vb.mapSceneToView(event.scenePos())
        t = float(mouse_point.x())
        if t < 0:
            return
        for s_sec, e_sec, idx in self._region_meta:
            if s_sec <= t < e_sec:
                self.segment_clicked.emit(idx)
                break
        self.set_playhead_seconds(t)
        self.seeked.emit(t)

    def highlight_segment(self, index: int) -> None:
        for region, base, (_, _, idx) in zip(
                self._regions, self._region_colors, self._region_meta):
            if idx == index:
                r, g, b, _a = base
                region.setBrush(pg.mkBrush((r, g, b, _SELECTED_ALPHA)))
            else:
                region.setBrush(pg.mkBrush(base))
            region.update()
