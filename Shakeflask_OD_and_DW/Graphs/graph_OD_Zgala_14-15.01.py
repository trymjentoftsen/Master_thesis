# -*- coding: utf-8 -*-
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.ticker import MultipleLocator
from pathlib import Path

try:
    HERE = Path(__file__).parent
except NameError:
    HERE = Path.cwd()
OUTDIR = HERE / "outputs"
OUTDIR.mkdir(parents=True, exist_ok=True)

hours = [0, 2, 4, 6, 8, 10, 12, 14, 24, 26]
od    = [0.093, 0.075, 0.106, 0.212, 0.483, 0.886, 1.192, 1.392, 2.051, 2.163]

fig, ax = plt.subplots(figsize=(14, 8))
fig.patch.set_facecolor("white")
ax.set_facecolor("white")

ax.plot(
    hours,
    od,
    color="#e45756",
    marker="o",
    markersize=4,
    linewidth=1.8,
    linestyle="-",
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

fig.tight_layout()

png_path = OUTDIR / "OD_Zgala_14-15.01_plot.png"
fig.savefig(png_path, dpi=150)
plt.show()

print(f"Saved plot: {png_path}")
