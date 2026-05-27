# -*- coding: utf-8 -*-
import matplotlib.pyplot as plt
from matplotlib.ticker import MultipleLocator
from pathlib import Path

try:
    HERE = Path(__file__).parent
except NameError:
    HERE = Path.cwd()
OUTDIR = HERE / "outputs"
OUTDIR.mkdir(parents=True, exist_ok=True)

hours = [0, 2, 4, 6, 8, 10, 12, 14, 24, 26, 28, 30, 32, 48, 50, 52, 58]

od_mean = [
    0.0937, 0.1297, 0.2227, 0.2560, 0.3253, 0.5015, 0.7935,
    1.0994, 2.0874, 2.0901, 2.1215, 2.5899, 2.1815,
    3.0673, 3.0450, 2.8280, 3.0123,
]

od_sd = [
    0.0080, 0.0127, 0.0187, 0.0145, 0.0722, 0.1075, 0.2142,
    0.1933, 0.2041, 0.1496, 0.2332, 0.2882, 0.4029,
    0.0630, 0.3705, 0.2773, 0.4793,
]

fig, ax = plt.subplots(figsize=(14, 8))
fig.patch.set_facecolor("white")
ax.set_facecolor("white")

ax.errorbar(
    hours,
    od_mean,
    yerr=od_sd,
    color="#e45756",
    marker="o",
    markersize=4,
    linewidth=1.8,
    linestyle="-",
    capsize=4,
    capthick=1.2,
    elinewidth=1.0,
)

ax.set_xlabel("Hours after inoculation", fontsize=15)
ax.set_ylabel(r"$\mathrm{OD}_{600}$", fontsize=15, labelpad=18)
ax.grid(False)
ax.set_ylim(bottom=0)
ax.set_xlim(left=0)
ax.tick_params(axis="x", labelsize=13)
ax.tick_params(axis="y", labelsize=13)

ax.xaxis.set_major_locator(MultipleLocator(4))
plt.setp(ax.get_xticklabels(), rotation=0, ha="center")

fig.tight_layout()

png_path = OUTDIR / "Z.gala_SF2.png"
fig.savefig(png_path, dpi=300)
plt.show()
print(f"Saved plot: {png_path}")
