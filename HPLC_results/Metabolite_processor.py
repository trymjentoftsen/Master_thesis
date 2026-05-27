#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import pandas as pd
import re
import traceback
from pathlib import Path
import tkinter as tk
from tkinter import filedialog

ANALYTES = [
    "glucose",
    "acetic acid",
    "citric acid",
    "lactic acid",
    "propionic acid",
]


def _to_float_eu(x):
    """Convert European-number strings to float (e.g. '12,345' -> 12.345)."""
    if pd.isna(x):
        return None
    s = str(x).strip()
    if not s:
        return None
    s = re.sub(r"[^0-9,.\-]", "", s)
    if s.count('.') > 1 and ',' in s:
        s = s.replace('.', '')
    if ',' in s and '.' not in s:
        s = s.replace(',', '.')
    try:
        return float(s)
    except ValueError:
        return None


def read_loose(path):
    """Read HPLC export (semicolon CSV or Excel) as raw strings, no headers."""
    path = Path(path)
    if path.suffix.lower() in {".xlsx", ".xls"}:
        # Some instrument exports contain workbook styles that break openpyxl.
        # Try calamine first (if installed), then openpyxl.
        errors = []
        for engine in ("calamine", "openpyxl"):
            try:
                return pd.read_excel(path, header=None, dtype=str, engine=engine)
            except Exception as e:
                errors.append(f"{engine}: {e}")

        msg = (
            f"Could not read Excel file: {path.name}. "
            "Tried calamine and openpyxl. "
            "If this file opens in Excel, save it as CSV and load that file, "
            "or install python-calamine in your environment.\n"
            + "\n".join(errors)
        )
        raise RuntimeError(msg)
    return pd.read_csv(path, sep=";", header=None, dtype=str, engine="python")


def find_sample_col(df, search_rows=300):
    """Find the column that most likely contains sample names."""
    def looks_like_sample(v: str) -> bool:
        if pd.isna(v):
            return False
        v = str(v).strip()
        if not v:
            return False
        if v.lower().startswith(("average", "std")):
            return False
        # Keep sample-name heuristic permissive but deterministic.
        if len(v) < 2:
            return False
        # Numeric helper columns are common in these exports and are not sample IDs.
        if all(ch.isdigit() for ch in v):
            return False
        return all(ch.isalnum() or ch in "_-" for ch in v)

    counts = [
        (
            c,
            df.iloc[:search_rows, c]
            .astype(str)
            .str.strip()
            .map(looks_like_sample)
            .sum(),
        )
        for c in range(df.shape[1])
    ]
    return max(counts, key=lambda t: t[1])[0]


def find_analyte_cols(df, analyte, header_scan_rows=120, look_cols=30, look_rows=12):
    """Find concentration (and optional RT) column for one analyte."""
    if pd.isna(analyte):
        return None, None
    analyte_text = str(analyte).strip()
    if not analyte_text:
        return None, None

    analyte_key = analyte_text.lower()
    pos = None
    for r in range(min(header_scan_rows, len(df))):
        row = df.iloc[r].fillna("")
        row_text = row.astype(str).str.strip().str.lower()
        hits = row_text.map(lambda v: analyte_key in v)
        if hits.any():
            pos = (r, int(hits[hits].index[0]))
            break
    if pos is None:
        return None, None

    a_r, a_c = pos
    conc_col, rt_col = None, None
    for rr in range(a_r, min(a_r + look_rows, len(df))):
        seg = df.iloc[rr, a_c:min(a_c + look_cols, df.shape[1])].fillna("")
        for cc, val in seg.items():
            s = str(val).strip().lower()
            if conc_col is None and "concentration" in s:
                conc_col = cc
            if rt_col is None and s == "rt":
                rt_col = cc
        if conc_col is not None:
            break
    return conc_col, rt_col


def extract_metabolites(path, analytes=None):
    df = read_loose(path)
    analytes = analytes or ANALYTES
    analytes = [str(a).strip() for a in analytes if not pd.isna(a) and str(a).strip()]
    sample_col = find_sample_col(df)

    analyte_map = {}
    for analyte in analytes:
        conc_col, rt_col = find_analyte_cols(df, analyte)
        if conc_col is not None:
            analyte_map[analyte] = (conc_col, rt_col)

    if not analyte_map:
        raise RuntimeError("None of the requested analytes were found in this file.")

    rows = []

    def clean_col_name(name: str) -> str:
        token = "".join(ch if ch.isalnum() else "_" for ch in name.strip())
        token = token.strip("_")
        return "".join(part.capitalize() for part in token.split("_") if part)

    for r in range(len(df)):
        sample = str(df.iat[r, sample_col]).strip() if sample_col < df.shape[1] else ""
        if not sample or sample.lower().startswith(("average", "std")):
            continue

        row_data = {"Sample": sample}
        has_value = False
        for analyte, (conc_col, rt_col) in analyte_map.items():
            col_name = clean_col_name(analyte)
            conc = _to_float_eu(df.iat[r, conc_col])
            rt = _to_float_eu(df.iat[r, rt_col]) if rt_col is not None else None
            row_data[f"{col_name}_Concentration"] = conc
            row_data[f"{col_name}_RT"] = rt
            if conc is not None:
                has_value = True

        if has_value:
            rows.append(row_data)

    result = pd.DataFrame(rows)
    if result.empty:
        return result

    return result.sort_values("Sample").reset_index(drop=True)


def pick_input_files() -> list[Path]:
    root = tk.Tk()
    root.withdraw()
    root.lift()
    root.attributes("-topmost", 1)
    root.focus_force()
    root.update()
    paths = filedialog.askopenfilenames(
        parent=root,
        title="Choose one or more HPLC export files (CSV with ';' or Excel)",
        filetypes=[("CSV / Excel", "*.csv *.CSV *.xlsx *.XLSX *.xls *.XLS"), ("All files", "*.*")],
    )
    root.destroy()
    return [Path(p) for p in paths]


def _get_output_dir() -> Path:
    try:
        script_dir = Path(__file__).parent.resolve()
    except NameError:
        script_dir = Path.cwd().resolve()
    out_dir = script_dir / "Metabolite_concentration"
    out_dir.mkdir(exist_ok=True)
    return out_dir


def save_with_prompt(input_path, sep=';', decimal=','):
    """Extract selected metabolites and ask for output filename."""
    from datetime import datetime

    input_path = Path(input_path)
    result = extract_metabolites(input_path)
    out_dir = _get_output_dir()

    raw = input("Output filename (without .csv). Press Enter to auto-name: ").strip()
    if raw:
        fname = f"{raw}.csv" if not raw.lower().endswith(".csv") else raw
    else:
        ts = datetime.now().strftime("%Y%m%d-%H%M%S")
        fname = f"{input_path.stem}_metabolites_{ts}.csv"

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


def save_auto(input_path, sep=';', decimal=','):
    """Auto-name without asking (for batch use)."""
    from datetime import datetime

    input_path = Path(input_path)
    result = extract_metabolites(input_path)
    out_dir = _get_output_dir()

    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    base = f"{input_path.stem}_metabolites_{ts}"
    out_path = out_dir / f"{base}.csv"
    i = 1
    while out_path.exists():
        out_path = out_dir / f"{base}_{i}.csv"
        i += 1

    result.to_csv(out_path, index=False, sep=sep, decimal=decimal)
    print(f"Saved {len(result)} rows to:\n{out_path}")
    return out_path


if __name__ == "__main__":
    files = pick_input_files()
    if not files:
        print("No files selected.")
    elif len(files) == 1:
        try:
            save_with_prompt(files[0])
        except Exception as e:
            print(f"Failed: {files[0].name}: {e}")
            traceback.print_exc()
    else:
        for f in files:
            try:
                save_auto(f)
            except Exception as e:
                print(f"Failed: {f.name}: {e}")
                traceback.print_exc()