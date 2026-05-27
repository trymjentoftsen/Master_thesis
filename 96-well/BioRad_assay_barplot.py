#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import argparse
import pathlib as pl
from datetime import datetime
from tkinter import Tk, filedialog

import matplotlib.colors as mcolors
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from pandas.errors import EmptyDataError, ParserError

def choose_csv_file() -> str:
    root = Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    root.lift()
    root.focus_force()

    print("Please select your BioRad assay CSV file...")
    file_path = filedialog.askopenfilename(
        title="Select BioRad assay CSV file",
        filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
    )

    root.destroy()
    return file_path


def read_biorad_csv(file_path: str) -> pd.DataFrame:
    """Read BioRad CSV with fallbacks for encoding and delimiter differences."""
    file = pl.Path(file_path)
    if not file.exists():
        raise FileNotFoundError(f"File not found: {file_path}")
    file_size = file.stat().st_size
    if file_size == 0:
        raise EmptyDataError(
            "Selected file is empty on disk (0 bytes). "
            "If the file has content in the editor, save it first, then run again."
        )

    attempts = [
        {"encoding": "utf-8-sig", "sep": ","},
        {"encoding": "utf-8", "sep": ","},
        {"encoding": "latin-1", "sep": ","},
        {"encoding": "utf-8-sig", "sep": None, "engine": "python"},
        {"encoding": "latin-1", "sep": None, "engine": "python"},
    ]

    last_error = None
    for params in attempts:
        try:
            df = pd.read_csv(file_path, **params)
            if not df.empty and len(df.columns) > 0:
                return df
        except (EmptyDataError, ParserError, UnicodeDecodeError, ValueError) as exc:
            last_error = exc

    raise RuntimeError(f"Could not parse CSV. Last error: {last_error}")


def color_adjust(color, factor):
    rgb = mcolors.to_rgb(color)
    if factor < 1.0:
        return tuple(max(0.0, c * factor) for c in rgb)
    return tuple(min(1.0, c + (1.0 - c) * (factor - 1.0)) for c in rgb)


def extract_group(sample_name: str) -> str:
    s_lower = sample_name.lower()
    if "blank" in s_lower:
        return "Blank"
    if "(" in sample_name:
        return sample_name.split("(")[0].strip()
    return sample_name.strip()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", default=None, help="Path to CSV file")
    parser.add_argument("--output", default=None, help="Output filename stem (no extension)")
    args = parser.parse_args()

    if args.file:
        file_path = args.file
    else:
        file_path = choose_csv_file()
    if not file_path:
        print("No file selected. Exiting...")
        return

    print(f"Selected file: {file_path}")
    try:
        selected_size = pl.Path(file_path).stat().st_size
        print(f"Detected file size: {selected_size} bytes")
    except Exception:
        pass

    try:
        df = read_biorad_csv(file_path)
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
            return

    df[value_col] = pd.to_numeric(
        df[value_col].astype(str).str.replace(",", ".", regex=False),
        errors="coerce",
    )
    df[sd_col] = pd.to_numeric(
        df[sd_col].astype(str).str.replace(",", ".", regex=False),
        errors="coerce",
    )

    data = df[[sample_col, value_col, sd_col]].copy()
    data = data.dropna(subset=[sample_col, value_col, sd_col])
    data[sample_col] = data[sample_col].astype(str).str.strip()

    if data.empty:
        print("No valid rows found after parsing concentration and SD columns.")
        return

    print("\nAvailable columns in the dataset:")
    print(df.columns.tolist())
    print(f"Total rows used for plotting: {len(data)}\n")

    data["Group"] = data[sample_col].apply(extract_group)

    group_order = []
    for group in data["Group"]:
        if group not in group_order and group != "Blank":
            group_order.append(group)

    palette = plt.cm.tab10(np.linspace(0, 1, max(1, len(group_order))))
    base_colors = {group: palette[i % len(palette)] for i, group in enumerate(group_order)}

    bar_colors = []
    for _, row in data.iterrows():
        sample = str(row[sample_col])
        group = row["Group"]

        if group == "Blank":
            bar_colors.append("lightgray")
            continue

        base = base_colors.get(group, (0.4, 0.4, 0.8))
        sample_lower = sample.lower()
        if "t0" in sample_lower:
            bar_colors.append(color_adjust(base, 0.75))
        elif "t60" in sample_lower:
            bar_colors.append(color_adjust(base, 1.35))
        else:
            bar_colors.append(base)

    samples = data[sample_col].astype(str).tolist()
    means = data[value_col].to_numpy()
    sds = data[sd_col].to_numpy()
    x_pos = np.arange(len(samples))

    fig_width = max(14, 0.6 * len(samples))
    fig, ax = plt.subplots(figsize=(fig_width, 7))

    ax.bar(
        x_pos,
        means,
        yerr=sds,
        capsize=5,
        alpha=0.95,
        color=bar_colors,
        edgecolor="black",
        linewidth=0.9,
    )

    ax.set_xlabel("Samples", fontsize=12, fontweight="bold")
    ax.set_ylabel("Protein (mg/ml)", fontsize=12, fontweight="bold")
    ax.set_ylim(bottom=0.0)
    ax.set_xticks(x_pos)
    ax.set_xticklabels(samples, rotation=45, ha="right")

    ax.grid(axis="y", alpha=0.25, linestyle="--")
    ax.set_axisbelow(True)

    plt.tight_layout()

    output_folder = pl.Path(__file__).parent / "BioRad_assay_plots"
    output_folder.mkdir(parents=True, exist_ok=True)

    if args.output:
        output_file = output_folder / f"{args.output}.png"
    else:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_file = output_folder / f"BioRad_assay_barplot_{timestamp}.png"

    fig.savefig(output_file, dpi=300, bbox_inches="tight")
    print(f"\n[OK] Plot saved to: {output_file}")

    if args.file:
        plt.close(fig)
    else:
        plt.show()
        print("Plot displayed successfully!")


if __name__ == "__main__":
    main()
