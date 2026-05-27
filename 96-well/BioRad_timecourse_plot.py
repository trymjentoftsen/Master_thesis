#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import pathlib as pl
from datetime import datetime
from tkinter import Tk, filedialog

import matplotlib.pyplot as plt
import pandas as pd


def choose_csv_file() -> str:
    root = Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    root.lift()
    root.focus_force()

    print("Please select your BioRad time-course CSV file...")
    file_path = filedialog.askopenfilename(
        title="Select BioRad time-course CSV file",
        filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
    )

    root.destroy()
    return file_path


def read_timecourse_csv(file_path: str) -> pd.DataFrame:
    attempts = [
        {"encoding": "utf-8-sig", "sep": ","},
        {"encoding": "utf-8", "sep": ","},
        {"encoding": "latin-1", "sep": ","},
        {"encoding": "utf-8-sig", "sep": None, "engine": "python"},
    ]

    last_error = None
    for params in attempts:
        try:
            df = pd.read_csv(file_path, **params)
            if len(df.columns) > 0:
                return df
        except Exception as exc:
            last_error = exc

    raise RuntimeError(f"Could not parse CSV. Last error: {last_error}")


def main():
    file_path = choose_csv_file()
    if not file_path:
        print("No file selected. Exiting...")
        return

    print(f"Selected file: {file_path}")

    file_size = pl.Path(file_path).stat().st_size
    print(f"Detected file size: {file_size} bytes")
    if file_size == 0:
        print("Selected file is empty on disk (0 bytes).")
        return

    try:
        df = read_timecourse_csv(file_path)
    except Exception as exc:
        print(f"Error reading file: {exc}")
        return

    df.columns = df.columns.str.strip()

    sample_col = "Sample"
    value_col = "Estimated_Concentration_mg_per_mL"
    sd_col = "Estimated_Concentration_SD_mg_per_mL"

    for col in [sample_col, value_col, sd_col]:
        if col not in df.columns:
            print(f"Error: Column '{col}' not found in CSV")
            print(f"Available columns: {df.columns.tolist()}")
            return

    data = df[[sample_col, value_col, sd_col]].copy()
    data[sample_col] = data[sample_col].astype(str).str.strip()
    data[value_col] = pd.to_numeric(
        data[value_col].astype(str).str.replace(",", ".", regex=False),
        errors="coerce",
    )
    data[sd_col] = pd.to_numeric(
        data[sd_col].astype(str).str.replace(",", ".", regex=False),
        errors="coerce",
    )

    data = data.dropna(subset=[sample_col, value_col, sd_col])

    # Parse sample labels as HH:MM for proper time ordering.
    data["_time"] = pd.to_datetime(data[sample_col], format="%H:%M", errors="coerce")
    if data["_time"].notna().all():
        data = data.sort_values("_time")
        x_labels = data[sample_col].tolist()
    else:
        x_labels = data[sample_col].tolist()

    if data.empty:
        print("No valid rows found after parsing data.")
        return

    print("\nRows used for plotting:")
    print(data[[sample_col, value_col, sd_col]].to_string(index=False))

    reactor_id = input("Enter reactor number/id (e.g. 1): ").strip()
    if not reactor_id:
        reactor_id = "?"

    # Species name is italicized using matplotlib math text.
    plot_title = rf"Total protein secretion by $\it{{Z.Galactanivorans}}$ in Reactor {reactor_id}"

    fig, ax = plt.subplots(figsize=(11, 6))

    x_pos = range(len(data))
    ax.errorbar(
        x_pos,
        data[value_col],
        yerr=data[sd_col],
        fmt="-o",
        color="#0b7285",
        ecolor="#495057",
        elinewidth=1.5,
        capsize=4,
        capthick=1.2,
        markersize=6,
        linewidth=2,
    )

    ax.set_title(plot_title, fontsize=15, fontweight="bold", pad=14)
    ax.set_xlabel("Time (Sample)", fontsize=12, fontweight="bold")
    ax.set_ylabel("Protein (mg/ml)", fontsize=12, fontweight="bold")
    ax.set_xticks(list(x_pos))
    ax.set_xticklabels(x_labels)
    ax.set_ylim(bottom=0.0)
    ax.grid(axis="y", linestyle="--", alpha=0.3)

    plt.tight_layout()

    output_folder = pl.Path(__file__).parent / "BioRad_assay_plots"
    output_folder.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_file = output_folder / f"BioRad_timecourse_plot_{timestamp}.png"
    fig.savefig(output_file, dpi=300, bbox_inches="tight")

    print(f"\n[OK] Plot saved to: {output_file}")

    plt.show()
    print("Plot displayed successfully!")


if __name__ == "__main__":
    main()
