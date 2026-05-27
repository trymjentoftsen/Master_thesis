#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
96-well Plate Colorimetric Data Processor

Processes raw absorbance data from 96-well plates and matches it with plate layouts.
Calculates concentrations using standard curves, provides statistics, and generates plots.
"""

import pathlib as pl
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from scipy import stats
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog
from datetime import datetime
import warnings

warnings.filterwarnings('ignore')


def choose_absorbance_file() -> pl.Path:
    """Open file dialog to select absorbance data file."""
    root = tk.Tk()
    root.withdraw()
    root.lift()
    root.attributes("-topmost", True)
    root.focus_force()
    root.update()
    try:
        path = filedialog.askopenfilename(
            parent=root,
            title="Choose Absorbance Data File (Excel)",
            filetypes=[("Excel files", "*.xlsx *.xls"), ("All files", "*.*")]
        )
    finally:
        try:
            root.attributes("-topmost", False)
        except Exception:
            pass
        root.destroy()
    return pl.Path(path) if path else None


def choose_layout_file() -> pl.Path:
    """Open file dialog to select plate layout file."""
    root = tk.Tk()
    root.withdraw()
    root.lift()
    root.attributes("-topmost", True)
    root.focus_force()
    root.update()
    try:
        path = filedialog.askopenfilename(
            parent=root,
            title="Choose Plate Layout File (Excel)",
            filetypes=[("Excel files", "*.xlsx *.xls"), ("All files", "*.*")]
        )
    finally:
        try:
            root.attributes("-topmost", False)
        except Exception:
            pass
        root.destroy()
    return pl.Path(path) if path else None


def input_wavelength() -> str:
    """Let user input the wavelength value."""
    root = tk.Tk()
    root.withdraw()
    root.lift()
    root.attributes("-topmost", True)
    root.focus_force()
    root.update()
    
    try:
        wavelength = simpledialog.askstring(
            "Input Wavelength", 
            "Enter the wavelength (e.g., 450):",
            parent=root
        )
    finally:
        try:
            root.attributes("-topmost", False)
        except Exception:
            pass
        root.destroy()
    
    return wavelength


def input_standard_concentrations() -> dict:
    """Open dialog for user to input standard concentrations."""
    root = tk.Tk()
    root.title("Standard Concentrations")
    root.geometry("400x300")
    
    label = tk.Label(root, text="Enter standard concentrations\n(one per line, in order Std1, Std2, etc.)\nFormat: Std1=X.XX", wraplength=350)
    label.pack(pady=10)
    
    text = tk.Text(root, height=10, width=40)
    text.pack(pady=10, padx=10)
    
    standards = {}
    
    def submit():
        nonlocal standards
        content = text.get("1.0", tk.END).strip()
        if not content:
            messagebox.showerror("Error", "Please enter standard concentrations")
            return
        
        try:
            for line in content.split('\n'):
                if line.strip():
                    parts = line.split('=')
                    if len(parts) == 2:
                        std_name = parts[0].strip()
                        concentration = float(parts[1].strip())
                        standards[std_name] = concentration
            
            if standards:
                root.destroy()
            else:
                messagebox.showerror("Error", "No valid standards found")
        except ValueError:
            messagebox.showerror("Error", "Could not parse concentrations. Use format: Std1=0.5")
    
    btn = tk.Button(root, text="Submit", command=submit)
    btn.pack(pady=10)
    
    root.lift()
    root.attributes("-topmost", True)
    root.focus_force()
    
    root.mainloop()
    return standards


def read_96well_data(absorbance_path: pl.Path, layout_path: pl.Path, wavelength_col: int = 1) -> tuple:
    """
    Read 96-well plate data from Excel files.
    
    Args:
        absorbance_path: Path to absorbance data file
        layout_path: Path to layout file
        wavelength_col: Column index for wavelength data
        
    Returns:
        Tuple of (absorbance_list, layout_list)
    """
    try:
        # Read absorbance data - try first sheet by default
        abs_df = pd.read_excel(absorbance_path, sheet_name=0, header=None)
    except Exception as e:
        raise Exception(f"Failed to read absorbance file: {e}")
    
    try:
        # Read layout data - try first sheet by default
        layout_df = pd.read_excel(layout_path, sheet_name=0, header=None)
    except Exception as e:
        raise Exception(f"Failed to read layout file: {e}")
    
    # Extract data from 96-well plate (rows 1-8, columns 1-12)
    absorbance_list = []
    layout_list = []
    
    for row_idx in range(1, 9):  # Rows A-H (indices 1-8)
        for col_idx in range(1, 13):  # Columns 1-12 (indices 1-12)
            absorbance = abs_df.iloc[row_idx, col_idx]
            layout = layout_df.iloc[row_idx, col_idx]
            
            absorbance_list.append(float(absorbance) if pd.notna(absorbance) else None)
            layout_list.append(str(layout).strip() if pd.notna(layout) else '')
    
    return absorbance_list, layout_list


def combine_data(layout_list: list, absorbance_list: list) -> dict:
    """
    Combine layout and absorbance data into a dictionary.
    Groups replicates by sample name.
    
    Args:
        layout_list: List of sample names/descriptions
        absorbance_list: List of absorbance values
        
    Returns:
        Dictionary with sample names as keys and lists of absorbance values as values
    """
    combined_dict = {}
    
    for sample_name, absorbance in zip(layout_list, absorbance_list):
        # Skip invalid entries
        if not sample_name or sample_name == '.' or absorbance is None:
            continue
        
        if sample_name not in combined_dict:
            combined_dict[sample_name] = []
        
        combined_dict[sample_name].append(absorbance)
    
    return combined_dict


def calculate_statistics(combined_data: dict) -> dict:
    """
    Calculate statistical values for each sample.
    
    Args:
        combined_data: Dictionary with sample names as keys and lists of absorbance values as values
        
    Returns:
        Dictionary with sample names as keys and statistics dictionaries as values
    """
    statistics = {}
    
    for sample_name, absorbances in combined_data.items():
        mean_abs = np.mean(absorbances)
        std_abs = np.std(absorbances, ddof=1) if len(absorbances) > 1 else 0
        rsd = (std_abs / mean_abs * 100) if mean_abs != 0 else 0
        
        statistics[sample_name] = {
            'Mean_Absorbance': mean_abs,
            'Std_Absorbance': std_abs,
            'RSD_%': rsd,
            'Replicate_Count': len(absorbances),
            'Absorbances': absorbances
        }
    
    return statistics


def main():
    """Main function to orchestrate the analysis."""
    # Get workspace directory
    workspace_dir = pl.Path(__file__).parent
    
    # Choose input files
    absorbance_file = choose_absorbance_file()
    if not absorbance_file or not absorbance_file.exists():
        messagebox.showerror("Error", "No absorbance file selected")
        return
    
    layout_file = choose_layout_file()
    if not layout_file or not layout_file.exists():
        messagebox.showerror("Error", "No layout file selected")
        return
    
    # Input wavelength
    wavelength = input_wavelength()
    if not wavelength:
        messagebox.showerror("Error", "No wavelength entered")
        return
    
    # Get standard concentrations from user
    standard_concentrations = input_standard_concentrations()
    if not standard_concentrations:
        messagebox.showerror("Error", "No standard concentrations provided")
        return
    
    # Read data
    try:
        absorbance_list, layout_list = read_96well_data(absorbance_file, layout_file, wavelength_col=1)
    except Exception as e:
        messagebox.showerror("Error", f"Could not read files: {e}")
        return
    
    # Combine data into dictionary
    combined_data = combine_data(layout_list, absorbance_list)
    
    # Calculate statistics for each sample
    statistics = calculate_statistics(combined_data)

    # Subtract the dedicated Blank from all measurements (case-insensitive exact sample name)
    blank_key = next((name for name in statistics if name.strip().lower() == 'blank'), None)
    blank_mean = statistics[blank_key]['Mean_Absorbance'] if blank_key else 0.0

    if blank_key:
        for item_name, item_stats in statistics.items():
            if item_name.strip().lower() == 'blank':
                # force blank to exactly zero signal after correction
                item_stats['Mean_Absorbance_Corrected'] = 0.0
                item_stats['Absorbances_Corrected'] = [0.0] * len(item_stats['Absorbances'])
                item_stats['Std_Absorbance_Corrected'] = 0.0
                item_stats['RSD_%_Corrected'] = 0.0
                continue

            # preserve original values, add corrected values (clipped to 0 so negative values are not allowed)
            item_stats['Mean_Absorbance_Corrected'] = max(0.0, item_stats['Mean_Absorbance'] - blank_mean)
            item_stats['Absorbances_Corrected'] = [max(0.0, a - blank_mean) for a in item_stats['Absorbances']]
            item_stats['Std_Absorbance_Corrected'] = np.std(item_stats['Absorbances_Corrected'], ddof=1) if len(item_stats['Absorbances_Corrected']) > 1 else 0
            item_stats['RSD_%_Corrected'] = (item_stats['Std_Absorbance_Corrected'] / item_stats['Mean_Absorbance_Corrected'] * 100) if item_stats['Mean_Absorbance_Corrected'] != 0 else 0
    else:
        for item_name, item_stats in statistics.items():
            item_stats['Mean_Absorbance_Corrected'] = item_stats['Mean_Absorbance']
            item_stats['Absorbances_Corrected'] = list(item_stats['Absorbances'])
            item_stats['Std_Absorbance_Corrected'] = item_stats['Std_Absorbance']
            item_stats['RSD_%_Corrected'] = item_stats['RSD_%']

    # Identify standard samples for curve fitting
    standard_stats = {}
    sample_stats = {}
    for sample_name, stats_data in statistics.items():
        if any(std_name.lower() in sample_name.lower() for std_name in standard_concentrations):
            standard_stats[sample_name] = stats_data
        else:
            sample_stats[sample_name] = stats_data

    # Compute standard curve (if we have standards)
    r_value = None
    r_squared = None
    slope = None
    intercept = None
    std_errors = []
    if standard_stats:
        concentrations = []
        absorbances = []
        std_errors = []
        for std_name, conc in standard_concentrations.items():
            # choose first matching standard in data
            matches = [s for s in standard_stats if std_name.lower() in s.lower()]
            if not matches:
                continue
            mean_abs = standard_stats[matches[0]]['Mean_Absorbance_Corrected']
            std_abs = standard_stats[matches[0]]['Std_Absorbance_Corrected']
            concentrations.append(conc)
            absorbances.append(mean_abs)
            std_errors.append(std_abs)

        if len(concentrations) >= 2:
            slope, intercept, r_value, p_value, std_err = stats.linregress(concentrations, absorbances)
            r_squared = r_value ** 2

    # Calculate sample concentrations from the standard curve
    if slope is not None and slope != 0 and r_value is not None:
        for sample_name, sample_data in sample_stats.items():
            mean_abs_corrected = sample_data.get('Mean_Absorbance_Corrected', np.nan)
            if mean_abs_corrected == 0:
                sample_data['Estimated_Concentration_mg_per_mL'] = 0.0
                sample_data['Estimated_Concentration_SD_mg_per_mL'] = 0.0
                sample_data['Estimated_Concentration_SD_from_RSD_mg_per_mL'] = 0.0
                continue

            abs_corrected_reps = sample_data.get('Absorbances_Corrected', [])
            conc_reps = [(a - intercept) / slope for a in abs_corrected_reps if not np.isnan(a)]

            if conc_reps:
                conc_mean = np.mean(conc_reps)
                conc_std = np.std(conc_reps, ddof=1) if len(conc_reps) > 1 else 0.0
            else:
                conc_mean = np.nan
                conc_std = np.nan

            sample_data['Estimated_Concentration_mg_per_mL'] = max(0.0, conc_mean) if not np.isnan(conc_mean) else np.nan
            sample_data['Estimated_Concentration_SD_mg_per_mL'] = conc_std

            raw_rsd_pct = sample_data.get('RSD_%', np.nan)
            if not np.isnan(raw_rsd_pct) and not np.isnan(conc_mean):
                sample_data['Estimated_Concentration_SD_from_RSD_mg_per_mL'] = abs(conc_mean) * (raw_rsd_pct / 100.0)
            else:
                sample_data['Estimated_Concentration_SD_from_RSD_mg_per_mL'] = np.nan
    else:
        for sample_name, sample_data in sample_stats.items():
            sample_data['Estimated_Concentration_mg_per_mL'] = np.nan
            sample_data['Estimated_Concentration_SD_mg_per_mL'] = np.nan
            sample_data['Estimated_Concentration_SD_from_RSD_mg_per_mL'] = np.nan

    output_dir = workspace_dir / "96well_output"
    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    # Save sample stats
    samples_file = output_dir / f"samples_stats_{timestamp}.csv"
    samples_df = pd.DataFrame.from_dict(sample_stats, orient="index")
    samples_df.index.name = "Sample"
    samples_df.reset_index(inplace=True)
    samples_df.to_csv(samples_file, index=False)

    # Save standard stats (include R and R^2 for reference)
    standards_file = output_dir / f"standards_stats_{timestamp}.csv"
    standards_df = pd.DataFrame.from_dict(standard_stats, orient="index")
    standards_df.index.name = "Standard"
    standards_df.reset_index(inplace=True)
    if r_value is not None:
        standards_df["R"] = r_value
        standards_df["R^2"] = r_squared
    standards_df.to_csv(standards_file, index=False)

    # Save summary file
    summary_file = output_dir / f"summary_{timestamp}.txt"
    with open(summary_file, "w") as f:
        f.write("=" * 60 + "\n")
        f.write("96-WELL PLATE COLORIMETRIC ANALYSIS SUMMARY\n")
        f.write("=" * 60 + "\n\n")
        f.write(f"Wavelength: {wavelength} nm\n")
        f.write(f"Concentration units: mg/mL\n")
        f.write(f"Total samples: {len(sample_stats)}\n")
        f.write(f"Total standards: {len(standard_stats)}\n")
        if r_value is not None:
            f.write(f"Standard curve: R = {r_value:.6f}, R^2 = {r_squared:.6f}\n")
            f.write(f"Slope = {slope:.6f}, Intercept = {intercept:.6f}\n")
            f.write(f"Standard curve formula: Absorbance = {slope:.6f} * Concentration + {intercept:.6f}\n")
            f.write(f"Invert to sample concentration: Concentration = (Absorbance - {intercept:.6f}) / {slope:.6f}\n")

    # Save standard curve plot if available
    if r_value is not None:
        plot_file = output_dir / f"standard_curve_{timestamp}.png"
        fig, ax = plt.subplots(figsize=(10, 7))
        ax.errorbar(concentrations, absorbances, yerr=std_errors, fmt='o', color='blue', ecolor='black', capsize=5, label='Standards', zorder=3)
        x_line = np.array([min(concentrations), max(concentrations)])
        y_line = slope * x_line + intercept
        ax.plot(x_line, y_line, 'r-', linewidth=2, label='Linear fit')
        ax.set_xlabel('Concentration (mg/mL)')
        ax.set_ylabel('Mean Absorbance')
        ax.set_title(f'Standard Curve at {wavelength} nm (mg/mL)')
        ax.text(
            0.05,
            0.95,
            f"R = {r_value:.4f}\n$R^2$ = {r_squared:.4f}",
            transform=ax.transAxes,
            fontsize=12,
            verticalalignment='top',
            bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.5)
        )
        ax.legend()
        ax.grid(True, alpha=0.3)
        plt.tight_layout()
        plt.savefig(plot_file, dpi=300, bbox_inches='tight')
        plt.close()

    # Print results
    print("\nSample statistics saved to:", samples_file)
    print("Standard statistics saved to:", standards_file)
    print("Summary saved to:", summary_file)
    if r_value is not None:
        print("Standard curve plot saved to:", plot_file)

    messagebox.showinfo("Success", f"Analysis complete!\n\nFiles saved to:\n{output_dir}")


if __name__ == "__main__":
    main()
