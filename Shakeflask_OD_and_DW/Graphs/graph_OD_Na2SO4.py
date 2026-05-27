# -*- coding: utf-8 -*-
"""
Created on Tue Sep 23 15:02:57 2025

@author: Trym Jentoftsen
"""

import pandas as pd
import matplotlib.pyplot as plt
from pathlib import Path

# --- Output folder: "<this script>/outputs" ---
try:
    HERE = Path(__file__).parent
except NameError:  # if running interactively
    HERE = Path.cwd()
OUTDIR = HERE / "outputs"
OUTDIR.mkdir(parents=True, exist_ok=True)

def ts(datestr, timestr):
    return pd.to_datetime(f"{datestr} {timestr}", format="%d.%m.%Y %H:%M")

timestamps = [
    ts("22.09.2025","08:00"),
    ts("22.09.2025","10:00"),
    ts("22.09.2025","12:00"),
    ts("22.09.2025","14:00"),
    ts("22.09.2025","16:00"),
    ts("23.09.2025","08:00"),
    ts("23.09.2025","10:00"),
    ts("23.09.2025","12:00"),
    ts("23.09.2025","14:00"),
]

data = {
    r"OD (0 g/L Na$_2$SO$_4$) - SF1": [0.383, 0.525, 0.786, 1.264, 2.088, 7.12946, 7.128, 8.10, 7.905],
    r"OD (9 g/L Na$_2$SO$_4$) - SF2": [0.35, 0.532, 0.832, 1.372, 2.36, 7.22624, 5.925, 3.22, 3.08],
    r"OD (18 g/L Na$_2$SO$_4$) - SF3": [0.353, 0.554, 0.898, 1.516, 2.416, 7.00042, 6.8375, 6.636, 5.84],
    r"OD (27 g/L Na$_2$SO$_4$) - SF4": [0.342, 0.574, 0.964, 1.584, 3.2, 5.93584, 5.75, 4.144, 5.18],
    r"OD (36 g/L Na$_2$SO$_4$) - SF5": [0.354, 0.569, 0.928, 1.528, 3.28, 7.48432, 7.0625, 6.048, 4.832],
}

df = pd.DataFrame(data, index=timestamps).sort_index()

# --- Save CSV ---
csv_path = OUTDIR / "OD_time_series_2025-09-22_to_2025-09-23.csv"
df.to_csv(csv_path, index_label="timestamp", encoding="utf-8-sig")

# --- Plot ---
plt.figure(figsize=(9, 5))
for col in df.columns:
    plt.plot(df.index, df[col], marker="o", label=col)

plt.title("A. limacinum OD (scaled) per shake flask")
plt.xlabel("Time")
plt.ylabel("OD (scaled by dilution)")
plt.xticks(rotation=45, ha="right")
plt.legend()
plt.tight_layout()

png_path = OUTDIR / "OD_time_series_plot.png"
plt.savefig(png_path, dpi=150)
plt.show()

print(f"Saved plot: {png_path}")
print(f"Saved data: {csv_path}")
