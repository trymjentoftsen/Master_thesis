import pathlib as pl
import tkinter as tk
from tkinter import filedialog
import pandas as pd


def choose_co2_file() -> pl.Path | None:
    """Open dialog to choose a single CO₂ CSV file."""
    root = tk.Tk()
    root.withdraw()
    root.lift()
    root.attributes("-topmost", True)
    root.focus_force()
    root.update()
    try:
        path = filedialog.askopenfilename(
            parent=root,
            title="Choose CO₂ CSV file",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")]
        )
    finally:
        try:
            root.attributes("-topmost", False)
        except Exception:
            pass
        root.destroy()
    return pl.Path(path) if path else None


def extract_rms_flow(infile: pl.Path, outfile: pl.Path | None = None) -> pl.Path:
    """
    Read a gas-analyser CSV and write a new CSV with only:
    Time&Date,_dt  and  RMS Flow.
    Returns path to the new file.
    """
    # If no outfile given, put it next to infile
    if outfile is None:
        outfile = infile.with_name(infile.stem + "_RMS_flow_only.csv")

    # Adjust sep/decimal if needed
    df = pd.read_csv(infile, sep=";", decimal=",")
    df.rename(columns=lambda c: c.strip(), inplace=True)

    time_col = "Time&Date"
    flow_col = "RMS Flow"

    rms_df = df[[time_col, flow_col]].copy()
    rms_df.rename(columns={time_col: "Time", flow_col: "RMS_Flow"}, inplace=True)

    rms_df.to_csv(outfile, index=False)
    print(f"Saved {len(rms_df)} rows to {outfile}")
    return outfile


def main():
    path = choose_co2_file()
    if path is None:
        print("No file selected, aborting.")
        return

    extract_rms_flow(path)


if __name__ == "__main__":
    main()
