#!/usr/bin/env python3
"""
Lowry analysis: standard curve + sample concentrations + blank correction.
"""

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt

# ---------------------------------------------------------------------
# USER INPUT
# ---------------------------------------------------------------------

INPUT_FILE = "Lowry_150226_raw_data.xlsx"

STANDARD_CONC = {
    1: 12.5,
    2: 25,
    3: 50,
    4: 100,
    5: 150,
    6: 200,
    7: 300,
}

# Max concentration to use for fitting
MAX_FIT_CONC = 150

# Dilution factors per group
DILUTION = {
    "blank":       10,   # column 8, rows A–C
    "sample_9_10": 20,   # columns 9–10, rows A–C
    "sample_11":   10,   # column 11, rows A–C
    "sample_EG":   20,   # columns 1–6, rows E–G
}

# ---------------------------------------------------------------------
# LOAD DATA
# ---------------------------------------------------------------------

df_wide = pd.read_excel(INPUT_FILE, sheet_name=0, header=0, index_col=0)

data = []
for row_label, row in df_wide.iterrows():
    for col_label, val in row.items():
        if pd.isna(val):
            continue
        col_num = int(col_label)
        data.append({
            "Row": str(row_label),
            "Col": col_num,
            "Well": f"{row_label}{col_num}",
            "Abs": float(val),
        })

df = pd.DataFrame(data)

# ---------------------------------------------------------------------
# STANDARD CURVE
# ---------------------------------------------------------------------

std = df[(df["Col"].between(1, 7)) & (df["Row"].isin(["A", "B", "C"]))].copy()
std["Concentration"] = std["Col"].map(STANDARD_CONC)

std_stats = std.groupby("Concentration")["Abs"].agg(["mean", "std", "count"]).reset_index()

print("\nStandard curve points (mean ± SD):")
print(std_stats.to_string(index=False))

# Fit only up to MAX_FIT_CONC
mask = std_stats["Concentration"] <= MAX_FIT_CONC
std_fit = std_stats[mask].copy()

x = std_fit["Concentration"].values
y = std_fit["mean"].values

slope, intercept = np.polyfit(x, y, 1)
y_pred = slope * x + intercept
ss_res = np.sum((y - y_pred) ** 2)
ss_tot = np.sum((y - np.mean(y)) ** 2)
r2 = 1 - ss_res / ss_tot

print(f"\nLinear fit (standards ≤ {MAX_FIT_CONC}):")
print(f"  Abs = {slope:.6f} * Conc + {intercept:.6f}")
print(f"  R²  = {r2:.6f}")

# ---------------------------------------------------------------------
# HELPER FUNCTIONS
# ---------------------------------------------------------------------

def get_group(row, col):
    """Return group label for each well."""
    if col in range(1, 8) and row in ["A", "B", "C"]:
        return f"STD_{col}"
    if col == 8 and row in ["A", "B", "C"]:
        return "BLANK"
    if col in [9, 10] and row in ["A", "B", "C"]:
        return f"Sample_Col{col}"
    if col == 11 and row in ["A", "B", "C"]:
        return "Sample_Col11"
    if col in range(1, 7) and row in ["E", "F", "G"]:
        return f"Sample_Col{col}_EG"
    return "OTHER"

def get_dilution(row, col):
    """Return dilution factor for each well."""
    if col == 8 and row in ["A", "B", "C"]:
        return DILUTION["blank"]
    if col in [9, 10] and row in ["A", "B", "C"]:
        return DILUTION["sample_9_10"]
    if col == 11 and row in ["A", "B", "C"]:
        return DILUTION["sample_11"]
    if col in range(1, 7) and row in ["E", "F", "G"]:
        return DILUTION["sample_EG"]
    return 1

# ---------------------------------------------------------------------
# CALCULATE CONCENTRATIONS FOR ALL WELLS
# ---------------------------------------------------------------------

df["Group"]   = df.apply(lambda r: get_group(r["Row"], r["Col"]), axis=1)
df["Dilution"] = df.apply(lambda r: get_dilution(r["Row"], r["Col"]), axis=1)

# Concentration in the well (from raw absorbance and the standard curve)
df["Conc_in_well"] = (df["Abs"] - intercept) / slope

# Concentration in the original stock (after dilution correction)
df["Conc_stock"] = df["Conc_in_well"] * df["Dilution"]

# ---------------------------------------------------------------------
# BLANK: mean stock concentration (dilution already applied)
# ---------------------------------------------------------------------

blank_vals = df[df["Group"] == "BLANK"]["Conc_stock"]
blank_mean = blank_vals.mean()
blank_std  = blank_vals.std()

print(f"\nBlank concentration (stock, dilution {DILUTION['blank']}x):")
print(f"  {blank_mean:.4f} ± {blank_std:.4f} µg/mL")

# ---------------------------------------------------------------------
# SUBTRACT BLANK FROM SAMPLES (at concentration level)
# ---------------------------------------------------------------------

df["Conc_corrected"] = df["Conc_stock"] - blank_mean

# ---------------------------------------------------------------------
# SUMMARY: mean ± SD per group (samples only)
# ---------------------------------------------------------------------

samples = df[df["Group"].str.startswith("Sample_")].copy()

summary = samples.groupby("Group").agg(
    n         = ("Conc_corrected", "count"),
    Conc_mean = ("Conc_corrected", "mean"),
    Conc_std  = ("Conc_corrected", "std"),
    Abs_mean  = ("Abs", "mean"),
    Abs_std   = ("Abs", "std"),
).reset_index()

summary["CV_%"] = (summary["Conc_std"] / summary["Conc_mean"] * 100).round(2)

print("\nSample concentrations (blank-corrected, µg/mL):")
print(summary[["Group", "n", "Conc_mean", "Conc_std", "CV_%"]].to_string(index=False))

# ---------------------------------------------------------------------
# SAVE RESULTS
# ---------------------------------------------------------------------

summary.to_csv("lowry_sample_results.csv", index=False)
df.to_csv("lowry_all_wells.csv", index=False)
print("\nSaved: lowry_sample_results.csv, lowry_all_wells.csv")

# ---------------------------------------------------------------------
# PLOT STANDARD CURVE
# ---------------------------------------------------------------------

plt.figure(figsize=(5, 4))

plt.errorbar(std_fit["Concentration"], std_fit["mean"],
             yerr=std_fit["std"], fmt="o", capsize=4, label="Standards")

x_fit = np.linspace(std_fit["Concentration"].min(),
                    std_fit["Concentration"].max(), 100)
plt.plot(x_fit, slope * x_fit + intercept, "r-",
         label=f"Linear fit (R²={r2:.3f})")

plt.xlabel(r"Protein concentration ($\mu$g/mL)")
plt.ylabel("Absorbance")
plt.title("Lowry standard curve")
plt.legend()
plt.tight_layout()
plt.show()
