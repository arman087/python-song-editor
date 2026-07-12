# SongStitch

A small desktop app for cleaning up and re-arranging songs. Open a track, mark
the spots you want to cut, delete or reorder the pieces, brush on a few effects,
and export the parts you kept — stitched back together into one file.

I built it to restore old **Kurdish wedding recordings**: long takes with dead
air, mains hum, tape hiss, and sections that just need to go. It works just as
well for podcasts, voice notes, mixtapes, or trimming any audio file.

## What it can do

- **Waveform + playhead.** A clean loudness curve so you can see exactly where
  the singing starts. Click anywhere to move the playhead; play the whole thing
  or just one selected piece.
- **Zoom.** Zoom with the buttons or the mouse wheel and drag to scroll — you can
  land on an exact second even in a 20-minute recording. The view follows along
  while it plays.
- **Cut into segments.** Put the playhead where you want and hit *Split*. Each
  piece is listed with its time range (e.g. `2.  01:12 – 02:03`).
- **Delete, mute, reorder.** Remove the bad parts, mute a piece to A/B it, or
  drag pieces around to rearrange the song.
- **Undo / Redo** for everything.
- **Effects** — apply to a single piece or the whole song:
  - Normalize, Volume
  - Bass Boost, Treble Boost, Vocal Presence
  - Reverb (adds a bit of space)
  - Remove Rumble, Remove Hum (50/60 Hz)
  - Gentle Noise Reduction
  - Trim Silence
- **Export** to MP3, WAV, FLAC, or OGG. Only the pieces you kept are written.

## Requirements

- Python 3.10+
- Windows, macOS, or Linux

## Install

```bash
git clone https://github.com/arman087/python-song-editor.git
cd python-song-editor
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS / Linux:
source .venv/bin/activate
pip install -r requirements.txt
```

## Run

```bash
python run.py
```

## How to use it

1. **Open** your song.
2. Play through it. When you reach the start of a part you want gone, click the
   waveform to place the playhead and press **Split** (or `S`). Do the same at
   the end of that part. Now it's its own piece.
3. Select that piece in the list and **Delete** it (or **Mute** to compare).
4. Reorder pieces if you want to change the running order.
5. Add effects. For a noisy wedding tape a good starting point is:
   **Remove Rumble** → **Remove Hum** → a little **Gentle Noise Reduction**,
   then taste with **Bass/Treble Boost**, **Vocal Presence** and a touch of
   **Reverb**, and finish with **Normalize**.
6. **Export** as MP3 (or WAV/FLAC/OGG).

### Just need to convert a file to MP3?

There's a standalone helper — no need to open the editor:

```bash
python convert_to_mp3.py                 # pick files with dialogs
python convert_to_mp3.py song.wav        # -> song.mp3
python convert_to_mp3.py song.wav out.mp3
```

## Keyboard shortcuts

| Action            | Shortcut |
| ----------------- | -------- |
| Open              | Ctrl+O   |
| Export            | Ctrl+E   |
| Play / Pause      | Space    |
| Split at playhead | S        |
| Delete segment    | Del      |
| Undo / Redo       | Ctrl+Z / Ctrl+Y |

## Troubleshooting

- **`ModuleNotFoundError: No module named 'PySide6'`** — you're using a Python
  that doesn't have the dependencies. Activate the virtual environment (see
  *Install*) or run with `.venv\Scripts\python.exe run.py`.
- **No sound** — check your output device. Editing and export still work even if
  playback isn't available.
- **An MP3 won't open** — some files use codecs the audio backend can't read.
  Convert it to WAV first (`ffmpeg -i song.mp3 song.wav`) and open that.

## Built with

Python, [PySide6](https://doc.qt.io/qtforpython/) (Qt),
[pyqtgraph](https://www.pyqtgraph.org/), NumPy, SciPy,
[soundfile](https://python-soundfile.readthedocs.io/),
[sounddevice](https://python-sounddevice.readthedocs.io/), and
[noisereduce](https://github.com/timsainb/noisereduce).

## License

Released under the MIT License. See [LICENSE](LICENSE).
