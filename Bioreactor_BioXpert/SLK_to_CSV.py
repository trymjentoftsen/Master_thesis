# -*- coding: utf-8 -*-
"""
Created on Sun Nov  2 19:21:13 2025

@author: trymj
"""

#!/usr/bin/env python3

import pathlib as pl
import tkinter as tk
from tkinter import filedialog, messagebox
from sylk_parser import SylkParser

def convert_one(slk_path: pl.Path) -> pl.Path:
    out_path = slk_path.with_suffix(".csv")
    parser = SylkParser(str(slk_path))
    with open(out_path, "w", encoding="utf-8", newline="") as f:
        parser.to_csv(f)
    return out_path

def main():
    root = tk.Tk()
    root.withdraw()
    root.lift()
    root.attributes("-topmost", 1)
    root.focus_force()
    root.update()

    paths = filedialog.askopenfilenames(
        parent=root,
        title="Choose one or more SYLK (.SLK) files",
        filetypes=[("SYLK files", "*.slk *.SLK"), ("All files", "*.*")]
    )

    if not paths:
        print("No files selected.")
        root.destroy()
        return

    # (Optional) release topmost after dialog opens
    try:
        root.attributes("-topmost", 0)
    except Exception:
        pass

    successes, failures = [], []
    for p in paths:
        slk_path = pl.Path(p)
        try:
            out = convert_one(slk_path)
            successes.append((slk_path.name, out.name))
        except Exception as e:
            failures.append((slk_path.name, str(e)))

    msg_lines = []
    if successes:
        msg_lines.append("Converted:")
        msg_lines += [f"  {s}  →  {o}" for s, o in successes]
    if failures:
        msg_lines.append("\nFailed:")
        msg_lines += [f"  {s}: {err}" for s, err in failures]

    msg = "\n".join(msg_lines) if msg_lines else "Nothing converted."
    try:
        messagebox.showinfo("SYLK → CSV", msg, parent=root)
    except Exception:
        pass
    print(msg)

    root.destroy()

if __name__ == "__main__":
    main()
