# -*- coding: utf-8 -*-
"""
Created on Wed Oct  8 14:13:42 2025

@author: trymj
"""

import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.ticker import MultipleLocator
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
    ts("29.09.2025", "22:30"),
    ts("30.09.2025", "08:30"),
    ts("30.09.2025", "10:30"),
    ts("30.09.2025", "12:30"),
    ts("30.09.2025", "14:30"),
    ts("30.09.2025", "16:30"),
    ts("01.10.2025", "08:30"),
    ts("01.10.2025", "12:30"),
    ts("01.10.2025", "15:30")
]

data = {
    "0 g/L": [
        0.095, 0.68, 1.248, 1.936, 2.312, 3.168, 4.59, 4.07, 4.07
    ],
    "9 g/L": [
        0.094, 1.208, 2.16, 5.888, 8.066, 9.432, 9.548, 9.57, 7.612
    ],
    "18 g/L": [
        0.093, 1.2, 2.904, 6.016, 7.362, 8.721, 10.164, 10.538, 10.384
    ],
    "27 g/L": [
        0.096, 1.14, 2.88, 4.384, 7.416, 11.2, 10.538, 9.768, 9.57
    ],
    "36 g/L": [
        0.096, 1.0, 2.264, 5.584, 8.24, 7.002, 9.492, 9.744, 9.912
    ]
}

df = pd.DataFrame(data, index=timestamps).sort_index()
hours_after_inoc = (df.index - df.index[0]).total_seconds() / 3600.0

# --- Save CSV ---
csv_path = OUTDIR / "OD_time_series_2025-09-22_to_2025-09-23.csv"
df.to_csv(csv_path, index_label="timestamp", encoding="utf-8-sig")

# --- Plot ---
fig, ax = plt.subplots(figsize=(14, 8))
fig.patch.set_facecolor("white")
ax.set_facecolor("white")

colors = ["#e45756", "#1f77b4", "#ff7f0e", "#2ca02c", "#9467bd"]
markers = ["o", "s", "^", "D", "v", "p", "*"]

for i, col in enumerate(df.columns):
    ax.plot(
        hours_after_inoc,
        df[col],
        color=colors[i % len(colors)],
        marker=markers[i % len(markers)],
        markersize=4,
        linewidth=1.8,
        linestyle='-',
        label=col,
    )

ax.set_xlabel("Hours after inoculation", fontsize=15)
ax.set_ylabel(r"$\mathrm{OD}_{600}$", fontsize=15, labelpad=18)
ax.grid(False)
ax.set_ylim(bottom=0)
ax.set_xlim(left=0)
ax.tick_params(axis="x", labelsize=13)
ax.tick_params(axis="y", labelsize=13)

ax.xaxis.set_major_locator(MultipleLocator(2))
plt.setp(ax.get_xticklabels(), rotation=0, ha="center")

legend = fig.legend(
    fontsize=15,
    loc='upper center',
    bbox_to_anchor=(0.5, 0.92),
    ncol=max(1, len(df.columns)),
    frameon=True,
)

for text_obj, handle in zip(legend.get_texts(), legend.legend_handles):
    color_getter = getattr(handle, "get_color", None)
    if callable(color_getter):
        color = color_getter()
        if color:
            text_obj.set_color(color)

fig.tight_layout(rect=[0.03, 0, 1, 0.80])

png_path = OUTDIR / "OD_time_series_plot.png"
fig.savefig(png_path, dpi=150)
plt.show()

print(f"Saved plot: {png_path}")
print(f"Saved data: {csv_path}")
