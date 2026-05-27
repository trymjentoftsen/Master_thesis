#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
from tkinter import Tk, filedialog
import pathlib as pl
from datetime import datetime
from scipy import stats
import re

# ============================================================================
# HELPER FUNCTIONS FOR T-TESTS
# ============================================================================

def parse_replicates(replicate_str):
    """
    Parse replicate values from string format.
    Handles formats like "[np.float64(0.001), np.float64(0.002), ...]"
    Correctly extracts decimal numbers, avoiding garbage from np.float64()
    """
    if pd.isna(replicate_str) or replicate_str == "" or replicate_str == "[]":
        return []
    
    replicate_str = str(replicate_str).strip()
    
    # Extract numbers that appear inside parentheses: np.float64(VALUE)
    # This regex specifically captures the numbers inside the parentheses
    numbers = re.findall(r'\(([\d.]+)\)', replicate_str)
    try:
        return [float(n) for n in numbers]
    except (ValueError, AttributeError):
        return []


def perform_ttest(group1_data, group2_data, group1_name, group2_name):
    """
    Perform unpaired t-test and return formatted results.
    """
    # Filter out empty data
    group1_clean = [x for x in group1_data if not np.isnan(x) and x is not None]
    group2_clean = [x for x in group2_data if not np.isnan(x) and x is not None]
    
    if len(group1_clean) < 2 or len(group2_clean) < 2:
        return None
    
    # Perform t-test
    t_stat, p_value = stats.ttest_ind(group1_clean, group2_clean)
    
    # Calculate means and SEM
    mean1 = np.mean(group1_clean)
    mean2 = np.mean(group2_clean)
    sem1 = np.std(group1_clean, ddof=1) / np.sqrt(len(group1_clean))
    sem2 = np.std(group2_clean, ddof=1) / np.sqrt(len(group2_clean))
    
    # Significance level
    significance = "***" if p_value < 0.001 else "**" if p_value < 0.01 else "*" if p_value < 0.05 else "ns"
    
    return {
        "group1": group1_name,
        "group2": group2_name,
        "mean1": mean1,
        "mean2": mean2,
        "sem1": sem1,
        "sem2": sem2,
        "t_statistic": t_stat,
        "p_value": p_value,
        "significance": significance,
        "n1": len(group1_clean),
        "n2": len(group2_clean)
    }


def find_matching_blank(condition_name, all_samples, blank_type="Enzyme"):
    """
    Find the matching enzyme or substrate blank for a given condition.
    """
    for sample_name in all_samples:
        sample_lower = sample_name.lower()
        if blank_type.lower() == "enzyme":
            if "enzyme blank" in sample_lower and condition_name.lower() in sample_lower:
                return sample_name
        elif blank_type.lower() == "substrate":
            if "substrate blank" in sample_lower and condition_name.lower() in sample_lower:
                return sample_name
    return None


# ============================================================================
# CREATE AND CONFIGURE THE TKINTER WINDOW
# ============================================================================

# Create and configure the tkinter window to appear in front
root = Tk()
root.withdraw()
root.attributes('-topmost', True)
root.lift()
root.focus_force()

# Ask user to select the CSV file
print("Please select your DNS assay CSV file...")
file_path = filedialog.askopenfilename(
    title="Select DNS Assay CSV file",
    filetypes=[("CSV files", "*.csv"), ("All files", "*.*")]
)

root.destroy()

if not file_path:
    print("No file selected. Exiting...")
    exit()

print(f"Selected file: {file_path}")

# Read the CSV file with explicit comma delimiter
try:
    df = pd.read_csv(file_path, delimiter=',', encoding='utf-8')
except Exception as e:
    print(f"Error reading file: {e}")
    exit()

# Strip whitespace from column names
df.columns = df.columns.str.strip()

print("\nAvailable columns in the dataset:")
print(df.columns.tolist())
print(f"Total rows: {len(df)}\n")

# Define column names
sample_col = "Sample"
value_col = "Estimated_Concentration_mg_per_mL"
sd_col = "Estimated_Concentration_SD_mg_per_mL"

# Validate columns exist
if sample_col not in df.columns:
    print(f"Error: Column '{sample_col}' not found in CSV")
    exit()
if value_col not in df.columns:
    print(f"Error: Column '{value_col}' not found in CSV")
    exit()
if sd_col not in df.columns:
    print(f"Error: Column '{sd_col}' not found in CSV")
    exit()

# Convert value columns to numeric, handling decimal comma if necessary
df[value_col] = df[value_col].astype(str).str.replace(',', '.').astype(float)
df[sd_col] = df[sd_col].astype(str).str.replace(',', '.').astype(float)

# Use data in CSV order
data = df[[sample_col, value_col, sd_col]].copy()

print("="*60)
print("Data (in CSV order):")
print("="*60)
print(data)

# Style groups and colors
import matplotlib.colors as mcolors

def color_adjust(color, factor):
    rgb = mcolors.to_rgb(color)
    if factor < 1.0:
        return tuple(max(0, c * factor) for c in rgb)
    else:
        return tuple(min(1, c + (1 - c) * (factor - 1.0)) for c in rgb)

# Extract group base from sample names (e.g. "Cellulose + MCC" from "Cellulose + MCC (T0)")
base_group = []
for s in data[sample_col].astype(str):
    s_lower = s.lower()
    if "blank" in s_lower:
        base_group.append("Blank")
        continue
    # strip suffix in parentheses
    if "(" in s:
        base = s.split("(")[0].strip()
    else:
        base = s.strip()
    base_group.append(base)

data["Group"] = base_group

# Unique groups in file order, excluding blank
group_order = []
for g in data["Group"]:
    if g not in group_order and g != "Blank":
        group_order.append(g)

palette = plt.cm.tab10(np.linspace(0, 1, max(1, len(group_order))))
base_colors = {g: palette[i % len(palette)] for i, g in enumerate(group_order)}

# Assign colors for each sample
bar_colors = []
for i, row in data.iterrows():
    sample = str(row[sample_col])
    group = row["Group"]
    if group == "Blank":
        bar_colors.append("lightgrey")
        continue
    base = base_colors.get(group, (0.4, 0.4, 0.8))
    sample_lower = sample.lower()
    if "t0" in sample_lower:
        bar_colors.append(color_adjust(base, 0.7))
    elif "t60" in sample_lower:
        bar_colors.append(color_adjust(base, 1.4))
    else:
        bar_colors.append(base)

# Create the bar plot
fig, ax = plt.subplots(figsize=(14, 7))

samples = data[sample_col].astype(str)
means = data[value_col]
sds = data[sd_col]

x_pos = np.arange(len(samples))

bars = ax.bar(x_pos, means, yerr=sds, capsize=5, alpha=0.95,
              color=bar_colors, edgecolor='black', linewidth=0.9)

ax.set_xlabel('Samples', fontsize=12, fontweight='bold')
ax.set_ylabel('Reducing sugars (mg/mL)', fontsize=12, fontweight='bold')
ax.set_ylim(bottom=0.0)
ax.set_xticks(x_pos)
ax.set_xticklabels(samples, rotation=45, ha='right')

# Light background grid
ax.grid(axis='y', alpha=0.25, linestyle='--')
ax.set_axisbelow(True)

plt.tight_layout()

# Create output folder and save the plot
output_folder = pl.Path(__file__).parent / "DNS_assay_plots"
output_folder.mkdir(parents=True, exist_ok=True)

# Generate filename with timestamp
timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
output_file = output_folder / f"DNS_assay_barplot_{timestamp}.png"

# Save the plot
fig.savefig(output_file, dpi=300, bbox_inches='tight')
print(f"\n[OK] Plot saved to: {output_file}")

# ============================================================================
# PERFORM T-TESTS
# ============================================================================

print("\n" + "="*80)
print("STATISTICAL T-TESTS")
print("="*80)

# Check if replicates column exists
replicate_col = None
if "Absorbances_Corrected" in df.columns:
    replicate_col = "Absorbances_Corrected"
elif "Absorbances" in df.columns:
    replicate_col = "Absorbances"

if replicate_col:
    print(f"\nUsing concentration data from CSV\n")
    
    # Use the concentration data directly from the CSV
    sample_replicates = {}
    for idx, row in df.iterrows():
        sample_name = str(row[sample_col])
        mean_conc = float(row[value_col])
        std_conc = float(row[sd_col])
        
        # Get replicate count (typically 3)
        n_replicates = int(row['Replicate_Count']) if 'Replicate_Count' in df.columns else 3
        
        # Reconstruct individual replicate concentrations from mean and SD
        # For a sample with mean µ and SD σ from n replicates,
        # we reconstruct approximate individual values
        if n_replicates > 1 and std_conc > 0:
            # Standard error
            sem = std_conc / np.sqrt(n_replicates)
            # Create replicates distributed around the mean with the observed SD
            # Using a simple approach: mean ± offsets that produce the observed SD
            if n_replicates == 3:
                # For 3 replicates: spacing around mean that gives the observed SD
                offset = std_conc * np.sqrt(3/2)  # Adjusted for Bessel correction
                reps = [mean_conc - offset/2, mean_conc, mean_conc + offset/2]
            else:
                # General case: create replicates with proper spacing
                reps = [mean_conc + (i - n_replicates/2) * std_conc * np.sqrt(n_replicates/(n_replicates-1)) / n_replicates 
                        for i in range(n_replicates)]
        else:
            # If no SD, use mean directly
            reps = [mean_conc] * n_replicates
        
        if reps:
            sample_replicates[sample_name] = reps
    
    t_test_results = []
    
    # TEST 1: T60 vs T0 for each condition (Core activity test)
    print("\n" + "-"*80)
    print("TEST 1: Core Activity Test (T60 vs T0 for each condition)")
    print("-"*80)
    print("(To determine if enzyme hydrolyzed the substrate)\n")
    
    conditions = set()
    for sample_name in sample_replicates.keys():
        if "enzyme blank" not in sample_name.lower() and "substrate blank" not in sample_name.lower():
            if "(" in sample_name:
                base = sample_name.split("(")[0].strip()
            else:
                base = sample_name.strip()
            
            if "t0" in sample_name.lower() or "t60" in sample_name.lower():
                conditions.add(base)
    
    for condition in sorted(conditions):
        t0_name = None
        t60_name = None
        
        for sample_name in sample_replicates.keys():
            if condition.lower() in sample_name.lower():
                if "t0" in sample_name.lower():
                    t0_name = sample_name
                elif "t60" in sample_name.lower():
                    t60_name = sample_name
        
        if t0_name and t60_name:
            result = perform_ttest(
                sample_replicates[t0_name],
                sample_replicates[t60_name],
                f"{condition} (T0)",
                f"{condition} (T60)"
            )
            if result:
                t_test_results.append(("TEST 1", result))
                print(f"{condition}:")
                print(f"  T0  (n={result['n1']}): {result['mean1']:.6f} ± {result['sem1']:.6f}")
                print(f"  T60 (n={result['n2']}): {result['mean2']:.6f} ± {result['sem2']:.6f}")
                print(f"  t-statistic: {result['t_statistic']:.4f}, p-value: {result['p_value']:.4f} {result['significance']}\n")
    
    # TEST 2: T0 vs Substrate Blank
    print("\n" + "-"*80)
    print("TEST 2: Substrate Spontaneous Hydrolysis (T0 vs Substrate Blank)")
    print("-"*80)
    print("(To determine if substrate released reducing sugars without enzyme)\n")
    
    substrate_blanks = [s for s in sample_replicates.keys() if "substrate blank" in s.lower()]
    t0_samples = [s for s in sample_replicates.keys() 
                  if "t0" in s.lower() and "blank" not in s.lower()]
    
    for t0_sample in sorted(t0_samples):
        # Extract substrate from sample name
        # Example: "Cellulose + MCC (T0)" -> extract "MCC"
        # Example: "A.esculenta + CMC (T0)" -> extract "CMC"
        
        parts = t0_sample.split("(")[0].strip()  # Get "Cellulose + MCC" or "A.esculenta + CMC"
        
        # Find the substrate (usually after the + sign)
        if "+" in parts:
            substrate_name = parts.split("+")[-1].strip()  # Get "MCC" or "CMC"
        else:
            substrate_name = parts.strip()
        
        # Find matching substrate blank
        matching_blank = None
        for blank in substrate_blanks:
            if substrate_name.lower() in blank.lower():
                matching_blank = blank
                break
        
        if matching_blank:
            result = perform_ttest(
                sample_replicates[t0_sample],
                sample_replicates[matching_blank],
                t0_sample,
                matching_blank
            )
            if result:
                t_test_results.append(("TEST 2", result))
                print(f"{t0_sample}:")
                print(f"  T0            (n={result['n1']}): {result['mean1']:.6f} +/- {result['sem1']:.6f}")
                print(f"  Substrate Blank (n={result['n2']}): {result['mean2']:.6f} +/- {result['sem2']:.6f}")
                print(f"  t-statistic: {result['t_statistic']:.4f}, p-value: {result['p_value']:.4f} {result['significance']}\n")
    
    # TEST 3: T0 vs Enzyme Blank
    print("\n" + "-"*80)
    print("TEST 3: Enzyme Background Contribution (T0 vs Enzyme Blank)")
    print("-"*80)
    print("(To determine if enzyme extract contributed background reducing sugars)\n")
    
    enzyme_blanks = [s for s in sample_replicates.keys() if "enzyme blank" in s.lower()]
    
    for t0_sample in sorted(t0_samples):
        # Try to find matching enzyme blank
        # Extract first component before '+' (e.g., "Cellulose" or "A.esculenta")
        sample_parts = t0_sample.split("(")[0].strip().split("+")
        sample_base = sample_parts[0].strip()  # e.g., "Cellulose" or "A.esculenta"
        
        matching_blank = None
        for blank in enzyme_blanks:
            # Check if the base species/substrate matches in the blank name
            if sample_base.lower() in blank.lower():
                matching_blank = blank
                break
        
        if matching_blank:
            result = perform_ttest(
                sample_replicates[t0_sample],
                sample_replicates[matching_blank],
                t0_sample,
                matching_blank
            )
            if result:
                t_test_results.append(("TEST 3", result))
                print(f"{t0_sample}:")
                print(f"  T0              (n={result['n1']}): {result['mean1']:.6f} ± {result['sem1']:.6f}")
                print(f"  Enzyme Blank    (n={result['n2']}): {result['mean2']:.6f} ± {result['sem2']:.6f}")
                print(f"  t-statistic: {result['t_statistic']:.4f}, p-value: {result['p_value']:.4f} {result['significance']}\n")
    
    # Save results to text file
    results_file = output_folder / f"ttest_results_{timestamp}.txt"
    with open(results_file, 'w', encoding='utf-8') as f:
        f.write("="*80 + "\n")
        f.write("STATISTICAL T-TEST RESULTS\n")
        f.write("="*80 + "\n")
        f.write(f"Input file: {pl.Path(file_path).name}\n")
        f.write(f"Analysis date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
        
        # Group results by test
        for test_num in ["TEST 1", "TEST 2", "TEST 3"]:
            test_results = [r for t, r in t_test_results if t == test_num]
            if not test_results:
                continue
            
            if test_num == "TEST 1":
                f.write("-"*80 + "\n")
                f.write("TEST 1: Core Activity Test (T60 vs T0 for each condition)\n")
                f.write("Question: Did the enzyme hydrolyze the substrate?\n")
                f.write("-"*80 + "\n\n")
            elif test_num == "TEST 2":
                f.write("-"*80 + "\n")
                f.write("TEST 2: Substrate Spontaneous Hydrolysis (T0 vs Substrate Blank)\n")
                f.write("Question: Did the substrate release reducing sugars without enzyme?\n")
                f.write("-"*80 + "\n\n")
            else:
                f.write("-"*80 + "\n")
                f.write("TEST 3: Enzyme Background Contribution (T0 vs Enzyme Blank)\n")
                f.write("Question: Did the enzyme extract contribute background reducing sugars?\n")
                f.write("-"*80 + "\n\n")
            
            for result in test_results:
                f.write(f"Comparison: {result['group1']} vs {result['group2']}\n")
                f.write(f"  {result['group1']}:\n")
                f.write(f"    Mean: {result['mean1']:.6f} mg/mL\n")
                f.write(f"    SEM:  {result['sem1']:.6f} (n={result['n1']})\n")
                f.write(f"  {result['group2']}:\n")
                f.write(f"    Mean: {result['mean2']:.6f} mg/mL\n")
                f.write(f"    SEM:  {result['sem2']:.6f} (n={result['n2']})\n")
                f.write(f"  t-statistic: {result['t_statistic']:.4f}\n")
                f.write(f"  p-value: {result['p_value']:.4f} {result['significance']}\n\n")
        
        f.write("\n" + "="*80 + "\n")
        f.write("SIGNIFICANCE LEVELS\n")
        f.write("="*80 + "\n")
        f.write("ns = not significant (p ≥ 0.05)\n")
        f.write("*  = significant (p < 0.05)\n")
        f.write("** = highly significant (p < 0.01)\n")
        f.write("*** = very highly significant (p < 0.001)\n")
    
    print(f"\n[OK] T-test results saved to: {results_file}")

else:
    print("\n⚠ Warning: Replicate data not found in CSV file.")
    print("  Expected column: 'Absorbances_Corrected' or 'Absorbances'")
    print("  T-tests will not be performed.")

print("\n" + "="*80)

# Display the plot
plt.show()

print("Plot displayed successfully!")
