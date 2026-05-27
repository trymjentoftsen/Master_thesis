#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import pathlib as pl
from datetime import datetime
from tkinter import Tk, filedialog

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


def choose_csv_file() -> str:
    root = Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    root.lift()
    root.focus_force()

    print("Please select your glucose concentration CSV file...")
    file_path = filedialog.askopenfilename(
        title="Select Glucose concentration CSV file",
        filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
    )

    root.destroy()
    return file_path


def read_csv_with_fallbacks(file_path: str) -> pd.DataFrame:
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
        df = read_csv_with_fallbacks(file_path)
    except Exception as exc:
        print(f"Error reading file: {exc}")
        return

    df.columns = df.columns.str.strip()

    sample_col = "Sample"
    value_col = "Glucose_concentration_g/L"

    for col in [sample_col, value_col]:
        if col not in df.columns:
            print(f"Error: Column '{col}' not found in CSV")
            print(f"Available columns: {df.columns.tolist()}")
            return

    data = df[[sample_col, value_col]].copy()
    data[sample_col] = data[sample_col].astype(str).str.strip()
    data[value_col] = pd.to_numeric(
        data[value_col].astype(str).str.replace(",", ".", regex=False),
        errors="coerce",
    )
    data = data.dropna(subset=[sample_col, value_col])

    if data.empty:
        print("No valid rows found after parsing data.")
        return

    print("\nRows used for plotting:")
    print(data.to_string(index=False))

    plot_title = input("Enter plot title (leave empty for default): ").strip()
    if not plot_title:
        plot_title = "Glucose concentration across samples"

    samples = data[sample_col].tolist()
    values = data[value_col].to_numpy()
    x_pos = np.arange(len(samples))

    fig_width = max(8, 0.8 * len(samples))
    fig, ax = plt.subplots(figsize=(fig_width, 6))

    colors = []
    for sample in samples:
        if "blank" in sample.lower() or sample.lower() in {"sb", "eb"}:
            colors.append("lightgray")
        else:
            colors.append("#2b8a3e")

    ax.bar(x_pos, values, color=colors, edgecolor="black", linewidth=0.8, alpha=0.95)

    ax.set_title(plot_title, fontsize=15, fontweight="bold", pad=14)
    ax.set_xlabel("Samples", fontsize=12, fontweight="bold")
    ax.set_ylabel("Glucose concentration (g/L)", fontsize=12, fontweight="bold")
    ax.set_xticks(x_pos)
    ax.set_xticklabels(samples, rotation=45, ha="right")
    ax.set_ylim(bottom=0.0)
    ax.grid(axis="y", linestyle="--", alpha=0.3)
    ax.set_axisbelow(True)

    plt.tight_layout()

    output_folder = pl.Path(__file__).parent / "Glucose_plots"
    output_folder.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_file = output_folder / f"glucose_barplot_{timestamp}.png"
    fig.savefig(output_file, dpi=300, bbox_inches="tight")

    print(f"\n[OK] Plot saved to: {output_file}")

    plt.show()
    print("Plot displayed successfully!")


if __name__ == "__main__":
    main()
