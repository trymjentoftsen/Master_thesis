import pathlib as pl
import tkinter as tk
from tkinter import filedialog, messagebox
from typing import List, Tuple

import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.ticker import MultipleLocator

# ---------- GUI: frontmost file picker ----------
def pick_one_csv_file() -> pl.Path | None:
    """
    Opens file picker to select ONE CSV file.
    Returns path or None if cancelled.
    """
    root = tk.Tk()
    root.withdraw()
    root.lift()
    root.attributes("-topmost", 1)
    root.focus_force()
    root.update()

    path = filedialog.askopenfilename(
        parent=root,
        title="Choose a bioreactor CSV file",
        filetypes=[("CSV files", "*.csv"), ("All files", "*.*")]
    )
    root.destroy()

    return pl.Path(path) if path else None


def pick_csv_files_iteratively() -> List[Tuple[pl.Path, str]]:
    """
    Loop: Pick one file at a time, ask for legend name, ask if user wants more.
    Returns list of (path, legend_name) tuples.
    """
    result = []
    file_count = 0
    
    while True:
        print("\n" + "="*60)
        print(f"Select file #{file_count + 1}")
        print("="*60)
        print("(A file picker window will open)")
        
        path = pick_one_csv_file()
        if not path:
            # User cancelled the file picker
            if file_count == 0:
                print("No files selected. Exiting.")
            else:
                print(f"\nFinished. {file_count} file(s) selected.")
            break
        
        # Ask for legend name
        default_legend = path.stem
        legend = input(f'\nLegend name for "{path.name}" [{default_legend}]: ').strip()
        legend = legend if legend else default_legend
        
        result.append((path, legend))
        file_count += 1
        print(f"✓ Added: {legend}")
        
        # Ask if user wants to add more files
        more = input(f"\nAdd another file? (y/n) [n]: ").strip().lower()
        if more != 'y':
            break
    
    return result


def prompt(msg: str, default: str | None = None) -> str:
    s = input(f"{msg}" + (f" [{default}]:" if default else ": ")).strip()
    return s if s else (default or "")


# ---------- parsing helpers ----------
def read_auto(path: pl.Path) -> pd.DataFrame:
    """
    Robust reader:
    - auto-detect delimiter (csv.Sniffer) via sep=None
    - try decimal comma first (European), then decimal dot
    - keep quotes handled by pandas
    """
    for dec in [",", "."]:
        try:
            df = pd.read_csv(path, sep=None, engine="python", decimal=dec)
            return df
        except Exception:
            continue
    # last resort
    return pd.read_csv(path)


def normalize_headers(df: pd.DataFrame) -> pd.DataFrame:
    # strip quotes/whitespace
    df = df.rename(columns=lambda c: str(c).strip().strip('"').strip("'"))

    # if a "units row" exists (e.g., Time == "h:m"), drop it
    if "Time" in df.columns:
        units_mask = df["Time"].astype(str).str.fullmatch(r"\s*h\s*:?\s*m\s*")
        if units_mask.any():
            df = df.loc[~units_mask].copy()

    # rename technical column names to human-friendly
    rename_map = {
        "mph": "pH",
        "mtemp": "Temperature (°C)",
        "mdo": "DO (mg/L)",
        "mstirr": "Stirring (rpm)",
        "Time": "Time",
    }
    # handle case-insensitivity
    lower_map = {c.lower(): c for c in df.columns}
    for k in list(rename_map.keys()):
        if k in lower_map:
            df.rename(columns={lower_map[k]: rename_map[k]}, inplace=True)

    return df


def to_hours_since_start(time_series: pd.Series) -> pd.Series:
    """
    Convert strings like '0:00', '1:35' (H:MM) to hours as float.
    If values already numeric, return as-is.
    """
    # First, try numeric
    s_num = pd.to_numeric(time_series, errors="coerce")
    if s_num.notna().any() and s_num.notna().sum() >= len(time_series) * 0.6:
        return s_num  # assume already hours

    # Try to parse H:MM (or HH:MM:SS)
    s = time_series.astype(str).str.strip()
    def hstr_to_hours(x: str) -> float | None:
        if not x or x.lower() == "nan":
            return None
        parts = x.split(":")
        try:
            if len(parts) == 2:  # H:MM
                h, m = int(parts[0]), int(parts[1])
                return h + m / 60.0
            elif len(parts) == 3:  # H:MM:SS
                h, m, sec = int(parts[0]), int(parts[1]), int(parts[2])
                return h + m / 60.0 + sec / 3600.0
            else:
                # Try datetime parse, then convert relative to min
                dt = pd.to_datetime(x, errors="coerce")
                return pd.NaT if pd.isna(dt) else None
        except Exception:
            return None

    hours = s.map(hstr_to_hours)
    hours = pd.to_numeric(hours, errors="coerce")

    # If still empty, try datetime and subtract first timestamp
    if hours.notna().sum() == 0:
        dt = pd.to_datetime(s, errors="coerce")
        if dt.notna().any():
            t0 = dt.min()
            hours = (dt - t0).dt.total_seconds() / 3600.0

    return hours


def load_and_prepare(path: pl.Path) -> Tuple[str, pd.Series, dict]:
    """
    Returns:
      label (default = filename stem),
      hours series,
      data dict: keys = 'pH','Temperature (°C)','DO (mg/L)','Stirring (rpm)' (present if found)
    """
    df = read_auto(path)
    df = normalize_headers(df)

    # Map available columns
    cols = {c.lower(): c for c in df.columns}
    time_col = cols.get("time")
    if not time_col:
        raise RuntimeError(f"{path.name}: 'Time' column not found.")

    data = {}
    for key in ["pH", "Temperature (°C)", "DO (mg/L)", "Stirring (rpm)"]:
        if key in df.columns:
            data[key] = pd.to_numeric(df[key], errors="coerce")

    hours = to_hours_since_start(df[time_col])

    # drop rows where hours is NaN (keeps alignment)
    mask = hours.notna()
    hours = hours[mask]
    for k in list(data.keys()):
        data[k] = data[k][mask]

    label = path.stem
    return label, hours, data


# ---------- plotting ----------
def main():
    try:
        print("\n" + "="*60)
        print("BIOREACTOR DATA PLOTTER")
        print("="*60)
        print("Pick files from different folders, one at a time.")
        print("Close the file picker when done selecting files.\n")
        
        file_legend_pairs = pick_csv_files_iteratively()
        
        if not file_legend_pairs:
            print("No files selected.")
            return

        print(f"\n\nLoading {len(file_legend_pairs)} file(s)...\n")
        
        series_list: List[Tuple[str, pd.Series, dict]] = []
        for path, legend in file_legend_pairs:
            try:
                label, hours, data = load_and_prepare(path)
                series_list.append((legend, hours, data))
                print(f"✓ Loaded: {legend}")
            except Exception as e:
                print(f"✗ Failed to load {path.name}: {e}")

        if not series_list:
            print("No data successfully loaded.")
            return

        print(f"\nSuccessfully loaded {len(series_list)} file(s)")

        title = prompt("\nPlot title", default="Bioreactor parameters over time")

        # Option: single plot or 4 subplots
        plot_style = prompt("\nPlot style - (s)ingle plot or (4) subplots?", default="4")

        if plot_style.lower().startswith("s"):
            # Single plot with all parameters
            fig, ax = plt.subplots(figsize=(12, 6))
            
            colors = plt.cm.tab10(range(len(series_list)))
            for (legend, hours, data), color in zip(series_list, colors):
                for param in ["pH", "Temperature (°C)", "DO (mg/L)", "Stirring (rpm)"]:
                    if param in data:
                        label = f"{legend} - {param}"
                        ax.plot(hours, data[param], label=label, linewidth=1.5)
            
            ax.set_xlabel("Time after inoculation (hours)", fontsize=11)
            ax.set_ylabel("Value", fontsize=11)
            ax.legend(loc="best", fontsize=9, ncol=2)
            ax.grid(True, alpha=0.3)
            fig.suptitle(title, fontsize=12, fontweight='bold')
            fig.tight_layout(rect=[0, 0, 1, 0.97])

        else:
            # Four subplots (one per parameter)
            fig, axes = plt.subplots(nrows=4, ncols=1, sharex=True, figsize=(12, 10))
            var_axes = [
                ("pH", "pH"),
                ("Temperature (°C)", "Temperature (°C)"),
                ("DO (mg/L)", "Dissolved oxygen (mg/L)"),
                ("Stirring (rpm)", "Stirring speed (rpm)"),
            ]

            for ax, (col_key, y_label) in zip(axes, var_axes):
                plotted_any = False
                for legend, hours, data in series_list:
                    if col_key in data:
                        ax.plot(hours, data[col_key], label=legend, linewidth=2)
                        plotted_any = True
                ax.set_ylabel(y_label, fontsize=10)
                ax.grid(True, alpha=0.3)
                if plotted_any:
                    ax.legend(loc="best", fontsize=9)
                else:
                    ax.text(0.5, 0.5, f"No '{col_key}' data", ha="center", va="center", 
                           transform=ax.transAxes, fontsize=10, color="gray")

            axes[-1].set_xlabel("Time after inoculation (hours)", fontsize=11)
            fig.suptitle(title, fontsize=12, fontweight='bold')
            plt.tight_layout(rect=[0, 0, 1, 0.97])
            
            for ax in axes:
                ax.xaxis.set_major_locator(MultipleLocator(2))
                ax.xaxis.set_minor_locator(MultipleLocator(1))

        # Save option
        if prompt("\nSave PNG? (y/n)", default="y").lower().startswith("y"):
            out = prompt("Output filename", default=title.strip().replace(" ", "_") + ".png")
            fig.savefig(out, dpi=300)
            print(f"✓ Saved: {out}")

        plt.show()

    except Exception as e:
        try:
            messagebox.showerror("Error", str(e))
        except Exception:
            pass
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()