#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import pandas as pd
from pathlib import Path
import tkinter as tk
from tkinter import filedialog


def pick_input_files() -> list[Path]:
    root = tk.Tk()
    root.withdraw()
    root.lift()
    root.attributes("-topmost", 1)
    root.focus_force()
    root.update()
    paths = filedialog.askopenfilenames(
        parent=root,
        title="Choose one or more metabolite CSV files",
        filetypes=[("CSV", "*.csv *.CSV"), ("All files", "*.*")],
    )
    root.destroy()
    return [Path(p) for p in paths]


def _parse_factor(text: str) -> float:
    t = text.strip().replace(",", ".")
    factor = float(t)
    if factor <= 0:
        raise ValueError("Dilution factor must be > 0.")
    return factor


def _safe_factor_tag(factor: float) -> str:
    s = f"{factor:g}"
    return s.replace(".", "p")


def _next_available(path: Path) -> Path:
    if not path.exists():
        return path
    base, ext = path.stem, path.suffix
    i = 1
    while True:
        candidate = path.with_name(f"{base}_{i}{ext}")
        if not candidate.exists():
            return candidate
        i += 1


def _find_sample_col(df: pd.DataFrame) -> str:
    if "Sample" in df.columns:
        return "Sample"
    return df.columns[0]


def process_file(input_path: Path, dilution_factor: float, group_prefix: str = "") -> Path:
    input_path = Path(input_path)
    df = pd.read_csv(input_path, sep=";", decimal=",")

    sample_col = _find_sample_col(df)

    if group_prefix:
        pref = group_prefix.strip().upper()
        df = df[df[sample_col].astype(str).str.upper().str.startswith(pref)].copy()

    conc_cols = [c for c in df.columns if c.lower().endswith("_concentration")]
    if not conc_cols:
        raise RuntimeError(f"No concentration columns found in: {input_path.name}")

    for col in conc_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce") * dilution_factor

    out_dir = input_path.parent
    factor_tag = _safe_factor_tag(dilution_factor)
    group_tag = f"_{group_prefix.strip()}" if group_prefix.strip() else "_all"
    out_name = f"{input_path.stem}_df{factor_tag}{group_tag}.csv"
    out_path = _next_available(out_dir / out_name)

    df.to_csv(out_path, index=False, sep=";", decimal=",")
    print(f"Saved {len(df)} rows to:\n{out_path}")
    return out_path


if __name__ == "__main__":
    files = pick_input_files()
    if not files:
        print("No files selected.")
        raise SystemExit(0)

    raw_factor = input("Dilution factor (e.g. 2 or 2,5): ").strip()
    factor = _parse_factor(raw_factor)

    group = input("Sample group prefix to keep (e.g. R1). Press Enter for all samples: ").strip()

    for f in files:
        try:
            process_file(f, factor, group)
        except Exception as e:
            print(f"Failed: {f.name}: {e}")