#!/usr/bin/env python3
import pandas as pd
import numpy as np
from scipy import stats

# Read the CSV directly
file_path = r'c:\Users\trymj\OneDrive - NTNU\Master_thesis\96-well\Cellulase_Assay_110326_cellulose.csv'
df = pd.read_csv(file_path)
df.columns = df.columns.str.strip()

sample_col = "Sample"
value_col = "Estimated_Concentration_mg_per_mL"
sd_col = "Estimated_Concentration_SD_mg_per_mL"

print("Testing concentration-based t-tests\n")

# Use the concentration data directly from the CSV
sample_replicates = {}
for idx, row in df.iterrows():
    sample_name = str(row[sample_col])
    mean_conc = float(row[value_col])
    std_conc = float(row[sd_col])
    
    # Get replicate count (typically 3)
    n_replicates = int(row['Replicate_Count']) if 'Replicate_Count' in df.columns else 3
    
    # Reconstruct individual replicate concentrations from mean and SD
    if n_replicates > 1 and std_conc > 0:
        if n_replicates == 3:
            offset = std_conc * np.sqrt(3/2)
            reps = [mean_conc - offset/2, mean_conc, mean_conc + offset/2]
        else:
            reps = [mean_conc + (i - n_replicates/2) * std_conc * np.sqrt(n_replicates/(n_replicates-1)) / n_replicates 
                    for i in range(n_replicates)]
    else:
        reps = [mean_conc] * n_replicates
    
    if reps:
        sample_replicates[sample_name] = reps
        print(f"{sample_name}: mean={mean_conc:.6f}, SD={std_conc:.6f}, reps={[f'{r:.6f}' for r in reps]}")

# Test one comparison: Cellulose + MCC (T0) vs (T60)
print("\n\nTEST: Cellulose + MCC (T0) vs (T60)")
group1 = sample_replicates['Cellulose + MCC (T0)']
group2 = sample_replicates['Cellulose + MCC (T60)']

print(f"T0 values: {group1}")
print(f"T60 values: {group2}")

t_stat, p_value = stats.ttest_ind(group1, group2)
print(f"\nt-statistic: {t_stat:.4f}")
print(f"p-value: {p_value:.4f}")
print(f"T0 mean: {np.mean(group1):.6f} mg/mL")
print(f"T60 mean: {np.mean(group2):.6f} mg/mL")
