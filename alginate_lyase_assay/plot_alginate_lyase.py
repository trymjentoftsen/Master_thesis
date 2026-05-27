import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.ticker as ticker
import os

DATA_FILE = os.path.join(os.path.dirname(__file__), "alginate_lyase_data.csv")
OUTPUT_FILE = os.path.join(
    os.path.dirname(__file__),
    "..",
    "Master-template",
    "Master template",
    "Figures",
    "Z.galactanivorans",
    "alginate_lyase_assay.png",
)

df = pd.read_csv(DATA_FILE)
df.columns = df.columns.str.strip()

time = df["Time"].values
absorbance = df["Control"].values

fig, ax = plt.subplots(figsize=(7, 4.5))

ax.plot(
    time,
    absorbance,
    color="#1f77b4",
    linewidth=1.5,
    marker="o",
    markersize=3.5,
)

ax.set_xlabel("Time (min)", fontsize=11)
ax.set_ylabel("Absorbance at 235 nm", fontsize=11)
ax.xaxis.set_minor_locator(ticker.MultipleLocator(1))
ax.yaxis.set_minor_locator(ticker.MultipleLocator(0.05))
ax.tick_params(axis="both", which="major", labelsize=10)
ax.grid(True, which="major", linestyle="--", linewidth=0.5, alpha=0.4)
ax.set_xlim(left=0)
ax.set_ylim(bottom=0)

plt.tight_layout()
plt.savefig(OUTPUT_FILE, dpi=300, bbox_inches="tight")
print(f"Saved to {OUTPUT_FILE}")
plt.show()
