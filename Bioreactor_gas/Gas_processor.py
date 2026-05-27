# -*- coding: utf-8 -*-
"""
Gas_processor.py
----------------
Combines multiple gas-analyser CSV files (semicolon-delimited, comma-decimal)
into a single chronologically sorted output file.

Usage: run this script, then answer the dialog:
  Yes = pick a FOLDER  (all .csv files inside are used)
  No  = pick specific FILES (multi-select)

Output: combined_gas_YYYYMMDD-HHMMSS.csv  saved next to the selected files.
"""

import pathlib as pl
import tkinter as tk
from tkinter import filedialog, messagebox
from datetime import datetime

import pandas as pd


TIMESTAMP_COL = "Time&Date"
TIMESTAMP_FMT = "%Y.%m.%d %H:%M:%S,%f"  # e.g. 2026.03.02 18:57:56,48


# ---------------------------------------------------------------------------
# File selection
# ---------------------------------------------------------------------------

def select_csv_paths():
    """Open a dialog to choose CSV files.

    Returns:
        (files, out_dir)  where files is a list of Path objects and
        out_dir is the directory where the output should be saved.
    """
    root = tk.Tk()
    root.withdraw()
    root.lift()
    root.attributes("-topmost", 1)
    root.update()

    resp = messagebox.askyesno(
        "Select CSV files",
        "Yes = Select a FOLDER (will use all .csv files inside)\n"
        "No  = Select specific FILES (multi-select)",
        parent=root,
    )

    if resp:  # folder mode
        folder = filedialog.askdirectory(
            title="Choose folder containing CSV files", parent=root
        )
        if not folder:
            root.destroy()
            raise RuntimeError("No folder selected.")
        folder = pl.Path(folder)
        files = sorted(folder.glob("*.csv"))
        if not files:
            root.destroy()
            raise RuntimeError("No CSV files found in that folder.")
        out_dir = folder
    else:  # individual files mode
        paths = filedialog.askopenfilenames(
            parent=root,
            title="Choose one or more CSV files",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
        )
        if not paths:
            root.destroy()
            raise RuntimeError("No files selected.")
        files = [pl.Path(p) for p in paths]
        parents = {p.resolve().parent for p in files}
        out_dir = parents.pop() if len(parents) == 1 else files[0].resolve().parent

    root.destroy()
    return list(files), out_dir


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------

def read_gas_csv(path: pl.Path) -> pd.DataFrame:
    """Read a single gas-analyser CSV into a DataFrame.

    The file uses ';' as the field delimiter and ',' as the decimal separator.
    A sortable '_dt' column is added from the timestamp, and '_source_file'
    records the origin filename.
    """
    df = pd.read_csv(
        path,
        sep=";",
        decimal=",",
        encoding="utf-8-sig",   # handles BOM transparently
        low_memory=False,
    )

    # Normalise column names (strip surrounding whitespace/quotes)
    df.columns = [c.strip().strip('"') for c in df.columns]

    # Identify the timestamp column (case-insensitive fallback)
    ts_col = next(
        (c for c in df.columns if c.lower() == TIMESTAMP_COL.lower()), None
    )
    if ts_col is None:
        raise ValueError(
            f"Column '{TIMESTAMP_COL}' not found in {path.name}.\n"
            f"  Columns present: {list(df.columns)}"
        )

    df["_dt"] = pd.to_datetime(df[ts_col], format=TIMESTAMP_FMT, errors="coerce")
    df["_source_file"] = path.name
    return df


# ---------------------------------------------------------------------------
# Combining
# ---------------------------------------------------------------------------

def combine_gas_files(files: list) -> pd.DataFrame:
    """Read all files, concatenate, sort chronologically, remove exact duplicates.

    Args:
        files: list of Path objects pointing to gas-analyser CSVs.

    Returns:
        A single sorted DataFrame.
    """
    frames = []
    for f in files:
        print(f"  Reading: {f.name} ...", end=" ")
        try:
            df = read_gas_csv(f)
            n = len(df)
            bad = df["_dt"].isna().sum()
            print(f"{n} rows" + (f" ({bad} unparseable timestamps skipped)" if bad else ""))
            frames.append(df)
        except Exception as exc:
            print(f"SKIPPED — {exc}")

    if not frames:
        raise RuntimeError("No files could be read successfully.")

    combined = pd.concat(frames, ignore_index=True)

    # Drop rows where the timestamp could not be parsed
    combined = combined.dropna(subset=["_dt"])

    # Sort chronologically, then remove exact timestamp duplicates
    combined = combined.sort_values("_dt").drop_duplicates(
        subset=["_dt"], keep="first"
    )
    combined = combined.reset_index(drop=True)
    return combined


# ---------------------------------------------------------------------------
# Saving
# ---------------------------------------------------------------------------

def save_combined(df: pd.DataFrame, out_dir: pl.Path) -> pl.Path:
    """Save the combined DataFrame as a semicolon-delimited, comma-decimal CSV.

    The internal '_dt' helper column is dropped before saving so the output
    format matches the original files.  '_source_file' is kept so each row
    can be traced back to its origin.

    Returns:
        Path to the saved file.
    """
    save_df = df.drop(columns=["_dt"])

    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out_path = out_dir / f"combined_gas_{timestamp}.csv"

    save_df.to_csv(
        out_path,
        sep=";",
        decimal=",",
        index=False,
        encoding="utf-8-sig",
    )
    return out_path


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("Gas file combiner")
    print("=" * 40)

    try:
        files, out_dir = select_csv_paths()
    except RuntimeError as exc:
        print(f"Cancelled: {exc}")
        raise SystemExit(1)

    print(f"\nSelected {len(files)} file(s):")
    for f in files:
        print(f"  {f.name}")
    print()

    try:
        combined = combine_gas_files(files)
    except RuntimeError as exc:
        print(f"\nError: {exc}")
        raise SystemExit(1)

    n_in = sum(1 for _ in files)  # already printed per-file counts above
    print(f"\nCombined total: {len(combined)} rows")

    out_path = save_combined(combined, out_dir)
    print(f"Saved to: {out_path}")
    print("\nDone.")
