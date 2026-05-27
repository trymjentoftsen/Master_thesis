# -*- coding: utf-8 -*-
"""
BioXpert_timestamp_converter.py
---------------------------------
Converts the relative "H:MM" Time column in BioXpert CSV files to absolute
datetime values by adding a user-supplied start date/time.

  Relative time 0:00  →  start datetime        (e.g. 2026.03.03 08:00)
  Relative time 0:05  →  start + 5 min         (e.g. 2026.03.03 08:05)
  Relative time 1:30  →  start + 90 min        (e.g. 2026.03.03 09:30)

Usage: run the script, pick a CSV file, enter the start date and time.
Output: new file saved next to the input with suffix "_datetime.csv".
"""

import pathlib as pl
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog
from datetime import datetime, timedelta

import pandas as pd


START_FMT_DISPLAY = "YYYY.MM.DD HH:MM"      # shown to user
START_FMT_PARSE   = "%Y.%m.%d %H:%M"        # used by strptime
OUTPUT_TIME_FMT   = "%Y.%m.%d %H:%M"        # written to file


# ---------------------------------------------------------------------------
# GUI helpers
# ---------------------------------------------------------------------------

def _make_root() -> tk.Tk:
    root = tk.Tk()
    root.withdraw()
    root.lift()
    root.attributes("-topmost", 1)
    root.update()
    return root


def pick_csv_file() -> pl.Path | None:
    root = _make_root()
    path = filedialog.askopenfilename(
        parent=root,
        title="Choose a BioXpert CSV file",
        filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
    )
    root.destroy()
    return pl.Path(path) if path else None


def ask_start_datetime(default: str = "2026.03.03 08:00") -> datetime | None:
    """Show a simple dialog asking for the start date/time string."""
    root = _make_root()

    result = simpledialog.askstring(
        "Start date & time",
        f"Enter the start date/time for  00:00\nFormat: {START_FMT_DISPLAY}",
        initialvalue=default,
        parent=root,
    )
    root.destroy()

    if result is None:
        return None  # user cancelled

    result = result.strip()
    try:
        return datetime.strptime(result, START_FMT_PARSE)
    except ValueError:
        messagebox.showerror(
            "Invalid format",
            f"Could not parse '{result}'.\nExpected format: {START_FMT_DISPLAY}",
        )
        return None


# ---------------------------------------------------------------------------
# Conversion logic
# ---------------------------------------------------------------------------

def hm_to_minutes(time_str: str) -> int | None:
    """Parse 'H:MM' or 'HH:MM' to total minutes. Returns None on failure."""
    s = str(time_str).strip()
    parts = s.split(":")
    try:
        if len(parts) == 2:
            return int(parts[0]) * 60 + int(parts[1])
        if len(parts) == 3:          # H:MM:SS just in case
            return int(parts[0]) * 60 + int(parts[1])
    except (ValueError, IndexError):
        pass
    return None


def convert_file(csv_path: pl.Path, start_dt: datetime) -> pl.Path:
    """Read a BioXpert CSV, replace relative times with absolute datetimes, save."""

    # --- read ---
    # Auto-detect delimiter (some files are comma-separated, some tab-separated).
    df = pd.read_csv(csv_path, sep=None, engine="python", dtype=str)

    # Normalise column names
    df.columns = [c.strip().strip('"').strip("'") for c in df.columns]

    if "Time" not in df.columns:
        raise ValueError(f"'Time' column not found.\n  Columns: {list(df.columns)}")

    # Drop the units row (row where Time == 'h:m' or similar)
    units_mask = df["Time"].str.strip().str.lower().isin(["h:m", "h:mm", "hm"])
    df = df.loc[~units_mask].copy()

    # --- convert ---
    def to_datetime_str(val: str) -> str:
        mins = hm_to_minutes(val)
        if mins is None:
            return val  # leave unchanged if unparseable
        return (start_dt + timedelta(minutes=mins)).strftime(OUTPUT_TIME_FMT)

    df["Time"] = df["Time"].apply(to_datetime_str)

    # Rename column to make it clear it's now an absolute timestamp
    df.rename(columns={"Time": "Time&Date"}, inplace=True)

    # --- save ---
    out_path = csv_path.with_name(csv_path.stem + "_datetime.csv")
    df.to_csv(out_path, sep=",", index=False)
    return out_path


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("BioXpert timestamp converter")
    print("=" * 40)

    csv_path = pick_csv_file()
    if csv_path is None:
        print("No file selected. Exiting.")
        raise SystemExit(0)

    print(f"File: {csv_path.name}")

    start_dt = ask_start_datetime()
    if start_dt is None:
        print("Cancelled.")
        raise SystemExit(0)

    print(f"Start time: {start_dt.strftime(OUTPUT_TIME_FMT)}")

    try:
        out_path = convert_file(csv_path, start_dt)
        print(f"Saved: {out_path}")
        root = _make_root()
        messagebox.showinfo(
            "Done",
            f"Converted successfully!\n\nSaved as:\n{out_path.name}",
            parent=root,
        )
        root.destroy()
    except Exception as exc:
        print(f"Error: {exc}")
        root = _make_root()
        messagebox.showerror("Error", str(exc), parent=root)
        root.destroy()
        raise SystemExit(1)
