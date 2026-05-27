#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import pandas as pd
import re
from pathlib import Path
import tkinter as tk
from tkinter import filedialog

# --- helpers ---
def _to_float_eu(x):
    """Convert European-number strings to float (e.g. '12,345' -> 12.345)."""
    if pd.isna(x):
        return None
    s = str(x).strip()
    if not s:
        return None
    s = re.sub(r"[^0-9,.\-]", "", s)                # keep digits, sign, , .
    if s.count('.') > 1 and ',' in s:               # kill thousand dots if like 1.234.567,89
        s = s.replace('.', '')
    if ',' in s and '.' not in s:                   # decimal comma -> dot
        s = s.replace(',', '.')
    try:
        return float(s)
    except ValueError:
        return None

def read_loose(path):
    """Read your HPLC export (semicolon CSV or Excel) as raw strings, no headers."""
    path = Path(path)
    if path.suffix.lower() in {".xlsx", ".xls"}:
        return pd.read_excel(path, header=None, dtype=str)
    return pd.read_csv(path, sep=";", header=None, dtype=str, engine="python")

def find_sample_col(df, search_rows=300):
    """Find the column that contains sample names (prefer one that actually has 'TJ')."""
    for c in range(df.shape[1]):
        if df.iloc[:search_rows, c].astype(str).str.match(r'(?i)^TJ').any():
            return c
    pat = re.compile(r'^[A-Za-z]{2,}[_A-Za-z0-9-]*$')
    counts = [(c, df.iloc[:search_rows, c].astype(str).str.strip().map(lambda v: bool(pat.match(v))).sum())
              for c in range(df.shape[1])]
    return max(counts, key=lambda t: t[1])[0]

def find_glucose_conc_col(df, header_scan_rows=80, look_cols=20, look_rows=10):
    """Find the Concentration column that belongs to the 'glucose' header."""
    g_pos = None
    for r in range(min(header_scan_rows, len(df))):
        row = df.iloc[r].fillna('')
        hits = row.str.contains(r'(?i)\bglucose\b', na=False)
        if hits.any():
            g_pos = (r, int(hits[hits].index[0]))
            break
    if g_pos is None:
        raise RuntimeError("Couldn't find a 'glucose' header.")
    g_r, g_c = g_pos

    conc_col, rt_col = None, None
    for rr in range(g_r, min(g_r + look_rows, len(df))):
        seg = df.iloc[rr, g_c:min(g_c + look_cols, df.shape[1])].fillna('')
        for cc, val in seg.items():
            s = str(val)
            if conc_col is None and re.search(r'(?i)\bconcentration\b', s):
                conc_col = cc
            if rt_col is None and re.fullmatch(r'(?i)\s*rt\s*', s):
                rt_col = cc
        if conc_col is not None:
            break
    if conc_col is None:
        raise RuntimeError("Found 'glucose' but not its 'Concentration' subheader nearby.")
    return conc_col, rt_col

def extract_glucose_TJ(path):
    df = read_loose(path)
    sample_col = find_sample_col(df)
    conc_col, rt_col = find_glucose_conc_col(df)

    rows = []
    for r in range(len(df)):
        sample = str(df.iat[r, sample_col]).strip() if sample_col < df.shape[1] else ""
        if not sample or sample.lower().startswith(("average", "std")):
            continue
        if not sample.upper().startswith("TJ"):
            continue
        conc = _to_float_eu(df.iat[r, conc_col])
        rt = _to_float_eu(df.iat[r, rt_col]) if rt_col is not None else None
        if conc is None:
            continue
        rows.append({"Sample": sample, "Glucose_Concentration": conc, "RT": rt})

    return pd.DataFrame(rows).sort_values("Sample").reset_index(drop=True)

def save_with_prompt(input_path, sep=';', decimal=','):
    """
    Runs extract_glucose_TJ on input_path, then asks you for an output filename.
    Saves into ./Glucose_concentration (or legacy) and avoids overwriting existing files.
    """
    from datetime import datetime

    try:
        script_dir = Path(__file__).parent.resolve()
    except NameError:
        script_dir = Path.cwd().resolve()

    preferred = script_dir / "Glucose_concentration"
    legacy    = script_dir / "Glucose_concentraion"
    out_dir = preferred if preferred.exists() or not legacy.exists() else legacy
    out_dir.mkdir(exist_ok=True)

    input_path = Path(input_path)
    result = extract_glucose_TJ(input_path)

    raw = input("Output filename (without .csv). Press Enter to auto-name: ").strip()
    if raw:
        fname = f"{raw}.csv" if not raw.lower().endswith(".csv") else raw
    else:
        ts = datetime.now().strftime("%Y%m%d-%H%M%S")
        fname = f"{input_path.stem}_glucose_{ts}.csv"

    out_path = out_dir / fname

    if out_path.exists():
        base, ext = out_path.stem, out_path.suffix
        i = 1
        while (out_dir / f"{base}_{i}{ext}").exists():
            i += 1
        out_path = out_dir / f"{base}_{i}{ext}"

    result.to_csv(out_path, index=False, sep=sep, decimal=decimal)
    print(f"Saved {len(result)} rows to:\n{out_path}")
    return out_path

# --- NEW: front-most file picker + batch auto-save ---
def pick_input_files() -> list[Path]:
    root = tk.Tk()
    root.withdraw(); root.lift(); root.attributes("-topmost", 1); root.focus_force(); root.update()
    paths = filedialog.askopenfilenames(
        parent=root,
        title="Choose one or more HPLC export files (CSV with ';' or Excel)",
        filetypes=[("CSV / Excel", "*.csv *.CSV *.xlsx *.XLSX *.xls *.XLS"), ("All files", "*.*")]
    )
    root.destroy()
    return [Path(p) for p in paths]

def save_auto(input_path, sep=';', decimal=','):
    """Auto-name without asking (for batch use)."""
    from datetime import datetime
    try:
        script_dir = Path(__file__).parent.resolve()
    except NameError:
        script_dir = Path.cwd().resolve()
    preferred = script_dir / "Glucose_concentration"
    legacy    = script_dir / "Glucose_concentraion"
    out_dir = preferred if preferred.exists() or not legacy.exists() else legacy
    out_dir.mkdir(exist_ok=True)

    input_path = Path(input_path)
    result = extract_glucose_TJ(input_path)
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    base = f"{input_path.stem}_glucose_{ts}"
    out_path = out_dir / f"{base}.csv"
    i = 1
    while out_path.exists():
        out_path = out_dir / f"{base}_{i}.csv"; i += 1
    result.to_csv(out_path, index=False, sep=sep, decimal=decimal)
    print(f"Saved {len(result)} rows to:\n{out_path}")
    return out_path

if __name__ == "__main__":
    files = pick_input_files()
    if not files:
        print("No files selected.")
    elif len(files) == 1:
        # single file: keep your original naming prompt
        save_with_prompt(files[0])
    else:
        # multiple files: auto-name each without prompting
        for f in files:
            try:
                save_auto(f)
            except Exception as e:
                print(f"Failed: {f.name}: {e}")
