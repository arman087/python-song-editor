"""Main application window."""

from __future__ import annotations

import os
from typing import Optional

from PySide6 import QtCore, QtGui, QtWidgets

from .audio import Project, save_audio
from .effects import EFFECTS, make_effect
from .player import Player
from .waveform import WaveformWidget


def _fmt_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    m, s = divmod(int(seconds), 60)
    ms = int((seconds - int(seconds)) * 1000)
    return f"{m:02d}:{s:02d}.{ms:03d}"


class MainWindow(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("SongStitch")
        self.resize(1180, 720)

        self.project = Project()
        self.player = Player()
        self.selected_index: Optional[int] = None

        self._build_ui()
        self._build_menu()

        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

        if not self.player.available:
            self.statusBar().showMessage(
                "Audio output unavailable (sounddevice failed to load). "
                "Editing and export still work.")

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------
    def _build_ui(self):
        central = QtWidgets.QWidget()
        self.setCentralWidget(central)
        root = QtWidgets.QVBoxLayout(central)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(8)

        root.addLayout(self._build_transport())

        body = QtWidgets.QHBoxLayout()
        body.setSpacing(8)
        root.addLayout(body, 1)

        # Left: waveform
        left = QtWidgets.QVBoxLayout()
        self.waveform = WaveformWidget()
        self.waveform.seeked.connect(self._on_seek)
        self.waveform.segment_clicked.connect(self._select_segment)
        left.addWidget(self.waveform, 1)

        self.time_label = QtWidgets.QLabel("00:00.000 / 00:00.000")
        self.time_label.setAlignment(QtCore.Qt.AlignCenter)
        f = self.time_label.font()
        f.setPointSize(11)
        self.time_label.setFont(f)
        left.addWidget(self.time_label)
        body.addLayout(left, 3)

        # Right: segments + effects
        right = QtWidgets.QVBoxLayout()
        right.setSpacing(8)
        right.addWidget(self._build_segment_panel(), 2)
        right.addWidget(self._build_effects_panel(), 1)
        body.addLayout(right, 1)

    def _build_transport(self):
        bar = QtWidgets.QHBoxLayout()
        self.btn_open = QtWidgets.QPushButton("Open")
        self.btn_open.clicked.connect(self.open_file)
        self.btn_play = QtWidgets.QPushButton("Play")
        self.btn_play.clicked.connect(self.toggle_play)
        self.btn_stop = QtWidgets.QPushButton("Stop")
        self.btn_stop.clicked.connect(self.stop)
        self.btn_split = QtWidgets.QPushButton("Split at Playhead")
        self.btn_split.clicked.connect(self.split_at_playhead)
        self.btn_undo = QtWidgets.QPushButton("Undo")
        self.btn_undo.clicked.connect(self.undo)
        self.btn_redo = QtWidgets.QPushButton("Redo")
        self.btn_redo.clicked.connect(self.redo)
        self.btn_zoom_in = QtWidgets.QPushButton("Zoom +")
        self.btn_zoom_in.clicked.connect(lambda: self.waveform.zoom_in())
        self.btn_zoom_out = QtWidgets.QPushButton("Zoom -")
        self.btn_zoom_out.clicked.connect(lambda: self.waveform.zoom_out())
        self.btn_fit = QtWidgets.QPushButton("Fit")
        self.btn_fit.clicked.connect(lambda: self.waveform.zoom_fit())
        self.btn_export = QtWidgets.QPushButton("Export")
        self.btn_export.clicked.connect(self.export_file)

        group1 = (self.btn_open, self.btn_play, self.btn_stop, self.btn_split)
        group2 = (self.btn_undo, self.btn_redo)
        group3 = (self.btn_zoom_out, self.btn_zoom_in, self.btn_fit)
        for b in group1:
            b.setMinimumHeight(34)
            bar.addWidget(b)
        bar.addSpacing(12)
        for b in group2:
            b.setMinimumHeight(34)
            bar.addWidget(b)
        bar.addSpacing(12)
        for b in group3:
            b.setMinimumHeight(34)
            bar.addWidget(b)
        bar.addStretch(1)
        self.btn_export.setMinimumHeight(34)
        bar.addWidget(self.btn_export)
        return bar

    def _build_segment_panel(self):
        box = QtWidgets.QGroupBox("Segments  (drag to reorder)")
        lay = QtWidgets.QVBoxLayout(box)

        self.seg_list = QtWidgets.QListWidget()
        self.seg_list.setDragDropMode(
            QtWidgets.QAbstractItemView.InternalMove)
        self.seg_list.currentRowChanged.connect(self._on_list_selection)
        self.seg_list.model().rowsMoved.connect(self._on_rows_moved)
        self.seg_list.itemDoubleClicked.connect(self._rename_selected)
        lay.addWidget(self.seg_list, 1)

        btns = QtWidgets.QHBoxLayout()
        self.btn_up = QtWidgets.QPushButton("Up")
        self.btn_up.clicked.connect(lambda: self._move_selected(-1))
        self.btn_down = QtWidgets.QPushButton("Down")
        self.btn_down.clicked.connect(lambda: self._move_selected(1))
        self.btn_mute = QtWidgets.QPushButton("Mute")
        self.btn_mute.clicked.connect(self._mute_selected)
        self.btn_delete = QtWidgets.QPushButton("Delete")
        self.btn_delete.clicked.connect(self._delete_selected)
        for b in (self.btn_up, self.btn_down, self.btn_mute, self.btn_delete):
            btns.addWidget(b)
        lay.addLayout(btns)

        self.btn_play_seg = QtWidgets.QPushButton("Play This Segment")
        self.btn_play_seg.clicked.connect(self._play_selected_segment)
        lay.addWidget(self.btn_play_seg)
        return box

    def _build_effects_panel(self):
        box = QtWidgets.QGroupBox("Effects")
        lay = QtWidgets.QVBoxLayout(box)

        self.effect_combo = QtWidgets.QComboBox()
        self.effect_combo.addItems(list(EFFECTS.keys()))
        self.effect_combo.currentTextChanged.connect(self._rebuild_effect_params)
        lay.addWidget(self.effect_combo)

        self.param_form = QtWidgets.QFormLayout()
        self.param_container = QtWidgets.QWidget()
        self.param_container.setLayout(self.param_form)
        lay.addWidget(self.param_container)
        self._param_widgets = {}

        btns = QtWidgets.QHBoxLayout()
        self.btn_apply_seg = QtWidgets.QPushButton("Apply to Selected")
        self.btn_apply_seg.clicked.connect(lambda: self._apply_effect(False))
        self.btn_apply_all = QtWidgets.QPushButton("Apply to All")
        self.btn_apply_all.clicked.connect(lambda: self._apply_effect(True))
        btns.addWidget(self.btn_apply_seg)
        btns.addWidget(self.btn_apply_all)
        lay.addLayout(btns)
        lay.addStretch(1)

        self._rebuild_effect_params(self.effect_combo.currentText())
        return box

    def _build_menu(self):
        mb = self.menuBar()
        filem = mb.addMenu("&File")
        self._add_action(filem, "Open...", self.open_file, "Ctrl+O")
        self._add_action(filem, "Export...", self.export_file, "Ctrl+E")
        filem.addSeparator()
        self._add_action(filem, "Quit", self.close, "Ctrl+Q")

        editm = mb.addMenu("&Edit")
        self._add_action(editm, "Undo", self.undo, "Ctrl+Z")
        self._add_action(editm, "Redo", self.redo, "Ctrl+Y")
        editm.addSeparator()
        self._add_action(editm, "Split at Playhead", self.split_at_playhead, "S")
        self._add_action(editm, "Delete Segment", self._delete_selected, "Del")

        playm = mb.addMenu("&Playback")
        self._add_action(playm, "Play / Pause", self.toggle_play, "Space")
        self._add_action(playm, "Stop", self.stop)

    def _add_action(self, menu, text, slot, shortcut=None):
        act = QtGui.QAction(text, self)
        act.triggered.connect(slot)
        if shortcut:
            act.setShortcut(QtGui.QKeySequence(shortcut))
        menu.addAction(act)
        return act

    def _rebuild_effect_params(self, name):
        while self.param_form.rowCount():
            self.param_form.removeRow(0)
        self._param_widgets = {}
        _, params = EFFECTS[name]
        for pname, (label, default, mn, mx, step, suffix) in params.items():
            spin = QtWidgets.QDoubleSpinBox()
            spin.setRange(mn, mx)
            spin.setSingleStep(step)
            decimals = 0 if step >= 1 else (2 if step >= 0.01 else 3)
            spin.setDecimals(decimals)
            spin.setValue(default)
            if suffix:
                spin.setSuffix(suffix)
            self.param_form.addRow(label, spin)
            self._param_widgets[pname] = spin

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def open_file(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "Open song", "",
            "Audio (*.wav *.flac *.ogg *.mp3 *.aiff *.aif);;All files (*.*)")
        if not path:
            return
        try:
            self.project.load(path)
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, "Could not open", str(exc))
            return
        self.selected_index = 0
        self._reload_all(keep_position=False, reset_view=True)
        self.setWindowTitle(f"SongStitch - {os.path.basename(path)}")
        self.statusBar().showMessage(
            f"Loaded {os.path.basename(path)} "
            f"({self.project.total_duration():.1f}s, "
            f"{self.project.n_channels}ch, {self.project.samplerate} Hz)")

    def export_file(self):
        if not self.project.loaded:
            return
        default = "edited.mp3"
        if self.project.source_path:
            base = os.path.splitext(os.path.basename(self.project.source_path))[0]
            default = f"{base}_edited.mp3"
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Export edited song", default,
            "MP3 (*.mp3);;WAV (*.wav);;FLAC (*.flac);;OGG (*.ogg)")
        if not path:
            return
        data, sr = self.project.assemble_export()
        try:
            save_audio(path, data, sr)
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, "Export failed", str(exc))
            return
        self.statusBar().showMessage(
            f"Exported {len(data) / sr:.1f}s to {os.path.basename(path)}")

    # ------------------------------------------------------------------
    # Playback
    # ------------------------------------------------------------------
    def toggle_play(self):
        if not self.project.loaded:
            return
        if self.player.is_playing:
            self.player.pause()
        else:
            start = int(self.waveform.playhead_seconds() * self.player.samplerate)
            self.player.play(start_frame=start)
        self._update_play_button()

    def stop(self):
        self.player.stop()
        self.player.seek(0)
        self.waveform.set_playhead_seconds(0)
        self._update_play_button()

    def _play_selected_segment(self):
        if self.selected_index is None or not self.project.loaded:
            return
        bounds = self.project.segment_bounds()
        if not (0 <= self.selected_index < len(bounds)):
            return
        start, _ = bounds[self.selected_index]
        self.player.play(start_frame=start)
        self._update_play_button()

    def _on_seek(self, seconds: float):
        self.player.seek_seconds(seconds)

    def _update_play_button(self):
        self.btn_play.setText("Pause" if self.player.is_playing else "Play")

    def _tick(self):
        if not self.project.loaded:
            return
        if self.player.is_playing:
            self.waveform.set_playhead_seconds(
                self.player.position_seconds, follow=True)
        cur = self.waveform.playhead_seconds()
        total = self.project.total_duration()
        self.time_label.setText(f"{_fmt_time(cur)} / {_fmt_time(total)}")
        if not self.player.is_playing and self.btn_play.text() == "Pause":
            self._update_play_button()

    # ------------------------------------------------------------------
    # Editing
    # ------------------------------------------------------------------
    def split_at_playhead(self):
        if not self.project.loaded:
            return
        frame = int(self.waveform.playhead_seconds() * self.project.samplerate)
        if self.project.split_at_frame(frame):
            self._reload_all(keep_position=True)
            self.statusBar().showMessage("Split.")
        else:
            self.statusBar().showMessage("Nothing to split here.")

    def _delete_selected(self):
        if self.selected_index is None:
            return
        if self.project.delete_segment(self.selected_index):
            self.selected_index = min(self.selected_index,
                                      len(self.project.segments) - 1)
            if self.selected_index < 0:
                self.selected_index = None
            self._reload_all(keep_position=True)

    def _mute_selected(self):
        if self.selected_index is None:
            return
        if self.project.toggle_mute(self.selected_index):
            self._reload_all(keep_position=True)

    def _move_selected(self, delta: int):
        if self.selected_index is None:
            return
        new_index = self.project.move_segment(self.selected_index, delta)
        self.selected_index = new_index
        self._reload_all(keep_position=True)

    def _rename_selected(self, *_):
        if self.selected_index is None:
            return
        seg = self.project.segments[self.selected_index]
        text, ok = QtWidgets.QInputDialog.getText(
            self, "Rename segment", "Name:", text=seg.name)
        if ok and text.strip():
            self.project.rename_segment(self.selected_index, text.strip())
            self._refresh_segment_list()

    def _apply_effect(self, to_all: bool):
        if not self.project.loaded:
            return
        name = self.effect_combo.currentText()
        params = {k: w.value() for k, w in self._param_widgets.items()}
        effect = make_effect(name, params)
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            if to_all:
                ok = self.project.apply_effect_all(effect)
            else:
                if self.selected_index is None:
                    QtWidgets.QApplication.restoreOverrideCursor()
                    self.statusBar().showMessage("Select a segment first.")
                    return
                ok = self.project.apply_effect(self.selected_index, effect)
        except Exception as exc:
            QtWidgets.QApplication.restoreOverrideCursor()
            QtWidgets.QMessageBox.critical(self, "Effect failed", str(exc))
            return
        QtWidgets.QApplication.restoreOverrideCursor()
        if ok:
            self._reload_all(keep_position=True)
            target = "all segments" if to_all else "selected segment"
            self.statusBar().showMessage(f"Applied {name} to {target}.")

    def undo(self):
        if self.project.undo():
            self.selected_index = None
            self._reload_all(keep_position=True)
            self.statusBar().showMessage("Undo.")

    def redo(self):
        if self.project.redo():
            self.selected_index = None
            self._reload_all(keep_position=True)
            self.statusBar().showMessage("Redo.")

    # ------------------------------------------------------------------
    # Segment list <-> project sync
    # ------------------------------------------------------------------
    def _on_list_selection(self, row: int):
        if row < 0:
            self.selected_index = None
        else:
            self.selected_index = row
            self.waveform.highlight_segment(row)

    def _select_segment(self, index: int):
        self.selected_index = index
        self.seg_list.blockSignals(True)
        self.seg_list.setCurrentRow(index)
        self.seg_list.blockSignals(False)
        self.waveform.highlight_segment(index)

    def _on_rows_moved(self, *_):
        # Rebuild project.segments to match the list order.
        order = []
        for i in range(self.seg_list.count()):
            order.append(self.seg_list.item(i).data(QtCore.Qt.UserRole))
        segs = self.project.segments
        if sorted(order) == list(range(len(segs))):
            self.project._snapshot()
            self.project.segments = [segs[i] for i in order]
            self.selected_index = self.seg_list.currentRow()
            self._reload_all(keep_position=True, refresh_list=False)

    def _refresh_segment_list(self):
        self.seg_list.blockSignals(True)
        self.seg_list.clear()
        bounds = self.project.segment_bounds()
        sr = self.project.samplerate or 1
        for i, seg in enumerate(self.project.segments):
            start, end = bounds[i]
            label = (f"{i + 1}.  {_fmt_time(start / sr)} \u2013 "
                     f"{_fmt_time(end / sr)}   ({seg.duration:.1f}s)")
            if seg.muted:
                label += "  [muted]"
            item = QtWidgets.QListWidgetItem(label)
            item.setData(QtCore.Qt.UserRole, i)
            if seg.muted:
                item.setForeground(QtGui.QBrush(QtGui.QColor(150, 150, 150)))
            self.seg_list.addItem(item)
        if self.selected_index is not None and \
                0 <= self.selected_index < self.seg_list.count():
            self.seg_list.setCurrentRow(self.selected_index)
        self.seg_list.blockSignals(False)
        muted = self.project.segments[self.selected_index].muted \
            if self.selected_index is not None else False
        self.btn_mute.setText("Unmute" if muted else "Mute")

    def _reload_all(self, keep_position: bool, refresh_list: bool = True,
                    reset_view: bool = False):
        data, sr = self.project.assemble_preview()
        self.player.load_buffer(data, sr, keep_position=keep_position)
        self.waveform.set_project(self.project, reset_view=reset_view)
        if refresh_list:
            self._refresh_segment_list()
        if self.selected_index is not None:
            self.waveform.highlight_segment(self.selected_index)

    def closeEvent(self, event):
        self.player.stop()
        super().closeEvent(event)
