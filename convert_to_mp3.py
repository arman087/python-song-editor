"""Standalone converter: load any audio file and save it as MP3.

Usage:
    python convert_to_mp3.py                 # pick input/output with dialogs
    python convert_to_mp3.py in.wav          # -> in.mp3 next to it
    python convert_to_mp3.py in.wav out.mp3  # explicit output
"""

from __future__ import annotations

import os
import sys

import soundfile as sf


def convert(src: str, dst: str) -> None:
    data, sr = sf.read(src, dtype="float32", always_2d=True)
    sf.write(dst, data, sr, format="MP3", subtype="MPEG_LAYER_III")
    print(f"Wrote {dst}  ({os.path.getsize(dst) / 1024:.0f} KB)")


def _pick_files():
    import tkinter as tk
    from tkinter import filedialog

    root = tk.Tk()
    root.withdraw()
    src = filedialog.askopenfilename(
        title="Choose an audio file to convert",
        filetypes=[("Audio", "*.wav *.flac *.ogg *.mp3 *.aiff *.aif"),
                   ("All files", "*.*")])
    if not src:
        return None, None
    default = os.path.splitext(os.path.basename(src))[0] + ".mp3"
    dst = filedialog.asksaveasfilename(
        title="Save MP3 as", defaultextension=".mp3",
        initialfile=default, filetypes=[("MP3", "*.mp3")])
    root.destroy()
    return src, (dst or None)


def main():
    args = sys.argv[1:]
    if not args:
        src, dst = _pick_files()
        if not src or not dst:
            print("Cancelled.")
            return
    else:
        src = args[0]
        dst = args[1] if len(args) > 1 else \
            os.path.splitext(src)[0] + ".mp3"
    convert(src, dst)


if __name__ == "__main__":
    main()
