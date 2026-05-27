#!/usr/bin/env python3
import sys
sys.path.insert(0, r'c:\Users\trymj\OneDrive - NTNU\Master_thesis\96-well')

import pandas as pd
import numpy as np
import re

# Read the CSV
file_path = r'c:\Users\trymj\OneDrive - NTNU\Master_thesis\96-well\Cellulase_Assay_110326_cellulose.csv'
df = pd.read_csv(file_path)
df.columns = df.columns.str.strip()

sample_col = "Sample"
value_col = "Estimated_Concentration_mg_per_mL"
replicate_col = "Absorbances_Corrected"

def parse_replicates(replicate_str):
    if pd.isna(replicate_str) or replicate_str == "" or replicate_str == "[]":
        return []
    replicate_str = str(replicate_str).strip()
    numbers = re.findall(r'\(([\d.]+)\)', replicate_str)
    try:
        return [float(n) for n in numbers]
    except (ValueError, AttributeError):
        return []

# Test conversion on one sample
row = df.iloc[4]  # Cellulose + MCC (T0)
sample_name = row[sample_col]
reps = parse_replicates(row[replicate_col])
mean_concentration = float(row[value_col])

print(f"Sample: {sample_name}")
print(f"  Original replicates: {reps}")
print(f"  Expected concentration: {mean_concentration:.6f} mg/mL")

if len(reps) > 0:
    mean_absorbance = np.mean(reps)
    print(f"  Mean absorbance: {mean_absorbance:.6f}")
    
    if mean_absorbance > 0:
        scale_factor = mean_concentration / mean_absorbance
        print(f"  Scale factor: {scale_factor:.2f}")
        
        scaled_reps = [float(r) * scale_factor for r in reps]
        print(f"  Scaled replicates: {scaled_reps}")
        print(f"  Mean of scaled: {np.mean(scaled_reps):.6f}")
