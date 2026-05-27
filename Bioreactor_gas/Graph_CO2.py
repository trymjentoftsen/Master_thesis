#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import pathlib as pl
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.ticker import MultipleLocator   # <-- added
import tkinter as tk
from tkinter import filedialog, messagebox

TITLE   = "Overview over CO\u2082 levels"   # CO₂
X_LABEL = "Time after inoculation (hours)"
Y_LABEL = "CO\u2082 level"                  # CO₂

def choose_co2_files() -> list[pl.Path]:
    root = tk.Tk()
    root.withdraw(); root.lift(); root.attributes("-topmost", True); root.focus_force(); root.update()
    try:
        paths = filedialog.askopenfilenames(
            parent=root,
            title="Choose one or more CO\u2082 CSV files",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")]
        )
    finally:
        try: root.attributes("-topmost", False)
        except Exception: pass
        root.destroy()
    return [pl.Path(p) for p in paths]

def read_csv_semicolon_decimal_comma(path: pl.Path) -> pd.DataFrame:
    return pd.read_csv(path, sep=";", decimal=",", engine="python")

def detect_time_col(df: pd.DataFrame) -> str:
    if "Time&Date" in df.columns: return "Time&Date"
    if "_dt" in df.columns: return "_dt"
    for c in df.columns:
        if pd.to_datetime(df[c], errors="coerce").notna().any():
            return c
    raise RuntimeError("No time-like column found (need 'Time&Date' or '_dt').")

def detect_co2_col(df: pd.DataFrame) -> str:
    for c in df.columns:
        k = str(c).strip().lower().replace(" ", "")
        if k in ("co2", "carbondioxide") or "co2" in k:
            return c
    raise RuntimeError("No CO\u2082 column found (looked for names containing 'CO2' or 'Carbon Dioxide').")

def parse_datetimes(s: pd.Series) -> pd.Series:
    fmts = [
        "%Y.%m.%d %H:%M:%S,%f",
        "%Y.%m.%d %H:%M:%S",
        "%d.%m.%Y %H:%M:%S,%f",
        "%d.%m.%Y %H:%M:%S",
        "%Y-%m-%d %H:%M:%S",
    ]
    for fmt in fmts:
        dt = pd.to_datetime(s, format=fmt, errors="coerce")
        if dt.notna().sum() > 0:
            return dt
    s2 = s.astype(str).str.replace(",", ".", regex=False)
    return pd.to_datetime(s2, errors="coerce", infer_datetime_format=True)

def main():
    try:
        paths = choose_co2_files()
        if not paths:
            print("No files selected.")
            return

        inoc_str = input("Inoculation time (e.g. 28.10.2025 22:00:00): ").strip()
        inoc_ts = pd.to_datetime(inoc_str.replace(",", "."), errors="coerce",
                                 dayfirst=True, infer_datetime_format=True)
        if pd.isna(inoc_ts):
            inoc_ts = pd.to_datetime(inoc_str.replace(",", "."), errors="coerce",
                                     infer_datetime_format=True)
        if pd.isna(inoc_ts):
            raise RuntimeError(f"Could not parse inoculation time: {inoc_str}")

        lines: list[tuple[str, pd.Series, pd.Series]] = []

        for p in paths:
            df = read_csv_semicolon_decimal_comma(p)
            tcol = detect_time_col(df)
            ycol = detect_co2_col(df)

            dt_all = parse_datetimes(df[tcol])
            idx = dt_all.searchsorted(inoc_ts, side="left")
            if idx >= len(dt_all):
                print(f"Skipping {p.name}: no data at/after inoculation.")
                continue

            dt = dt_all.iloc[idx:]
            x_hai = (dt - inoc_ts).dt.total_seconds() / 3600.0

            y_all = pd.to_numeric(df[ycol], errors="coerce")
            y = y_all.iloc[idx:]

            keep = x_hai.notna() & y.notna()
            x_hai = x_hai[keep].reset_index(drop=True)
            y = y[keep].reset_index(drop=True)

            default_name = p.stem
            entered = input(f'Legend/line name for "{p.name}" [{default_name}]: ').strip()
            legend = entered if entered else default_name

            lines.append((legend, x_hai, y))

        if not lines:
            print("No usable series to plot.")
            return

        # ---------- plotting with legend left and 2-hour ticks ----------
        fig, ax = plt.subplots()
        for name, xs, ys in lines:
            ax.plot(xs, ys, label=name)

        ax.set_title(TITLE)
        ax.set_xlabel(X_LABEL)
        ax.set_ylabel(Y_LABEL)

        ax.legend(loc="upper left")                 # legend on the left
        ax.xaxis.set_major_locator(MultipleLocator(2))  # major ticks every 2 hours
        ax.xaxis.set_minor_locator(MultipleLocator(1))  # minor ticks every 1 hour (optional)
        ax.grid(True, which="major", alpha=0.4)
        ax.grid(True, which="minor", alpha=0.2)

        fig.tight_layout()
        # ---------------------------------------------------------------

        out_default = TITLE.strip().replace(" ", "_") + ".png"
        root = tk.Tk(); root.withdraw(); root.lift(); root.attributes("-topmost", True); root.update()
        if messagebox.askyesno("Save", f"Save figure as '{out_default}'?", parent=root):
            fig.savefig(out_default, dpi=300)
            print(f"Saved plot: {out_default}")
        root.destroy()

        plt.show()

    except Exception as e:
        try:
            messagebox.showerror("Error", str(e))
        except Exception:
            pass
        print(f"Error: {e}")

if __name__ == "__main__":
    main()
