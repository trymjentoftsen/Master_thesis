# -*- coding: utf-8 -*-
"""
Created on Fri Sep 26 09:55:32 2025

@author: Trym Jentoftsen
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
    ts("25.09.2025","08:30"),
    ts("25.09.2025","10:30"),
    ts("25.09.2025","12:30"),
    ts("25.09.2025","14:30"),
    ts("25.09.2025","16:30"),
    ts("25.09.2025","18:30"),
    ts("25.09.2025","20:30"),
    ts("26.09.2025","08:30"),
    ts("26.09.2025","10:30"),
    ts("26.09.2025","12:30"),
    ts("26.09.2025","14:30"),
    ts("26.09.2025","16:30"),
    ts("27.09.2025","08:30"),
    ts("27.09.2025","10:30"),
    ts("27.09.2025","12:30"),
    ts("27.09.2025","14:30"),
    ts("27.09.2025","16:30"),
]

data = {
    "0 g/L": [0.081, 0.115, 0.157, 0.234, 0.363, 0.542, 0.888, 3.768, 4.14, 4.452, 4.648, 4.564, 6.174, 4.592, 4.62, 6.636, 7.14],
    "9 g/L": [0.101, 0.164, 0.259, 0.427, 0.750, 1.360, 3.400, 8.942, 10.787, 10.368, 8.12, 8.47, 7.77, 7.98, 8.26, 8.925, 8.19],
    "18 g/L": [0.102, 0.166, 0.275, 0.455, 0.802, 1.532, 3.384, 11.381, 11.232, 15.54, 9.8, 9.94, 9.695, 9.94, 9.835, 9.695, 9.065],
    "27 g/L": [0.101, 0.160, 0.269, 0.429, 0.716, 1.292, 3.504, 11.506, 11.637, 13.108, 10.395, 10.675, 10.115, 9.975, 9.94, 10.08, 9.275],
    "36 g/L": [0.093, 0.150, 0.246, 0.377, 0.602, 0.936, 1.776, 10.840, 12.123, 14.094, 11.165, 10.78, 9.695, 9.485, 9.625, 9.45, 9.1],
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

# Bioreactor-style strong palette for multiple OD cultivations.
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
    loc="upper center",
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
