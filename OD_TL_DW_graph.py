#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
OD600, Total Lipids %, and Dry Weight Plotter
- Reads ONLY necessary columns
- Plots reactors directly compared on SAME plot
- Fixed: Lipids % sign handling
"""

import pathlib as pl
import tkinter as tk
from tkinter import filedialog
from typing import Tuple, Dict, List

import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.ticker import MultipleLocator


def pick_one_csv_file(file_type: str) -> pl.Path | None:
    """Open file picker to select ONE CSV file."""
    root = tk.Tk()
    root.withdraw()
    root.lift()
    root.attributes("-topmost", 1)
    root.focus_force()
    root.update()

    path = filedialog.askopenfilename(
        parent=root,
        title=f"Choose {file_type} CSV file",
        filetypes=[("CSV files", "*.csv"), ("All files", "*.*")]
    )
    root.destroy()

    return pl.Path(path) if path else None


def prompt(msg: str, default: str | None = None) -> str:
    s = input(f"{msg}" + (f" [{default}]:" if default else ": ")).strip()
    return s if s else (default or "")


def show_menu(options: List[str], title: str = "Choose an option") -> str:
    """Display menu and return user choice."""
    print(f"\n{title}")
    print("="*50)
    for i, option in enumerate(options, 1):
        print(f"  {i}. {option}")
    
    while True:
        choice = input(f"Enter number (1-{len(options)}): ").strip()
        try:
            idx = int(choice) - 1
            if 0 <= idx < len(options):
                return options[idx]
        except ValueError:
            pass
        print(f"Invalid choice. Please enter 1-{len(options)}.")


def load_od_data(path: pl.Path) -> Tuple[pd.Series, Dict[str, pd.Series]]:
    """
    Load OD data from file.
    Looks for: "Hours after inoculation" and "OD R#" columns
    """
    df = pd.read_csv(path, encoding='latin-1')
    
    # Find hours column
    hours_col = None
    for col in df.columns:
        if 'hours' in col.lower():
            hours_col = col
            break
    
    if hours_col is None:
        raise RuntimeError(f"{path.name}: 'Hours after inoculation' column not found.")
    
    hours = pd.to_numeric(df[hours_col], errors='coerce')
    
    # Extract OD columns: "OD R1", "OD R2", etc.
    data = {}
    for col in df.columns:
        col_lower = col.lower()
        if 'od' in col_lower and 'r' in col_lower:
            for reactor in ['r1', 'r2', 'r3', 'r4']:
                if reactor in col_lower:
                    key = f"{reactor.upper()}_OD"
                    if key not in data:
                        data[key] = pd.to_numeric(df[col], errors='coerce')
                    break
    
    return hours, data


def load_lipids_data(path: pl.Path) -> Tuple[pd.Series, Dict[str, pd.Series]]:
    """
    Load Total Lipids (%) data from file.
    Looks for: "Hours after inoculation" and "R # (%)" columns
    FIXED: Removes % sign before converting to number
    """
    df = pd.read_csv(path, encoding='latin-1')
    
    # Find hours column
    hours_col = None
    for col in df.columns:
        if 'hours' in col.lower():
            hours_col = col
            break
    
    if hours_col is None:
        raise RuntimeError(f"{path.name}: 'Hours after inoculation' column not found.")
    
    hours = pd.to_numeric(df[hours_col], errors='coerce')
    
    # Extract lipid columns: "R 1 (%)", "R 2 (%)", etc.
    data = {}
    for col in df.columns:
        col_lower = col.lower().replace(" ", "")
        if 'r' in col_lower and '%' in col_lower:
            for reactor in ['r1', 'r2', 'r3', 'r4']:
                if reactor in col_lower:
                    key = f"{reactor.upper()}_TL"
                    if key not in data:
                        # FIX: Remove % sign first!
                        values = df[col].astype(str).str.replace('%', '').str.strip()
                        data[key] = pd.to_numeric(values, errors='coerce')
                    break
    
    return hours, data


def load_dw_data(path: pl.Path) -> Tuple[pd.Series, Dict[str, pd.Series]]:
    """
    Load Dry Weight (g/L) data from file.
    Looks for: "Hours after inoculation" and "R # g/L" columns
    """
    df = pd.read_csv(path, encoding='latin-1')
    
    # Find hours column
    hours_col = None
    for col in df.columns:
        if 'hours' in col.lower():
            hours_col = col
            break
    
    if hours_col is None:
        raise RuntimeError(f"{path.name}: 'Hours after inoculation' column not found.")
    
    hours = pd.to_numeric(df[hours_col], errors='coerce')
    
    # Extract DW columns: "R 1 g/L", "R1 g/L", etc.
    data = {}
    for col in df.columns:
        col_lower = col.lower().replace(" ", "")
        if 'r' in col_lower and 'g/l' in col_lower:
            for reactor in ['r1', 'r2', 'r3', 'r4']:
                if reactor in col_lower:
                    key = f"{reactor.upper()}_DW"
                    if key not in data:
                        data[key] = pd.to_numeric(df[col], errors='coerce')
                    break
    
    return hours, data


def create_single_plot(
    hours_od: pd.Series,
    od_data: Dict[str, pd.Series],
    hours_tl: pd.Series,
    tl_data: Dict[str, pd.Series],
    hours_dw: pd.Series,
    dw_data: Dict[str, pd.Series],
    reactors: List[str],
):
    """
    Create 3 plots (OD, Lipids, DW) with selected reactors overlaid.
    All reactors on SAME plot for direct comparison.
    """
    
    colors = {
        'R1': '#1f77b4',  # blue
        'R2': '#ff7f0e',  # orange
        'R3': '#2ca02c',  # green
        'R4': '#d62728',  # red
    }
    
    # Single column, all reactors overlaid
    fig, axes = plt.subplots(nrows=3, ncols=1, figsize=(12, 10))
    
    # Row 0: OD
    ax = axes[0]
    for reactor in reactors:
        key = f"{reactor}_OD"
        if key in od_data:
            mask = (od_data[key] > 0) & (od_data[key].notna())
            ax.plot(hours_od[mask], od_data[key][mask], 
                       marker='o', label=reactor, color=colors[reactor], linewidth=2)
    ax.set_ylabel('OD600', fontsize=10, fontweight='bold')
    ax.set_title(f'OD600 - {" vs ".join(reactors)}', fontsize=11, fontweight='bold')
    ax.legend(loc='best', fontsize=9)
    ax.grid(True, alpha=0.3, which='both')
    ax.xaxis.set_major_locator(MultipleLocator(2))
    ax.xaxis.set_minor_locator(MultipleLocator(1))
    
    # Row 1: Lipids
    ax = axes[1]
    for reactor in reactors:
        key = f"{reactor}_TL"
        if key in tl_data:
            mask = tl_data[key].notna()
            ax.plot(hours_tl[mask], tl_data[key][mask], 
                   marker='s', label=reactor, color=colors[reactor], linewidth=2)
    ax.set_ylabel('Total Lipids (% of biomass)', fontsize=10, fontweight='bold')
    ax.set_title(f'Lipid Content - {" vs ".join(reactors)}', fontsize=11, fontweight='bold')
    ax.legend(loc='best', fontsize=9)
    ax.grid(True, alpha=0.3)
    ax.xaxis.set_major_locator(MultipleLocator(2))
    ax.xaxis.set_minor_locator(MultipleLocator(1))
    
    # Row 2: DW
    ax = axes[2]
    for reactor in reactors:
        key = f"{reactor}_DW"
        if key in dw_data:
            mask = dw_data[key].notna()
            ax.plot(hours_dw[mask], dw_data[key][mask], 
                   marker='^', label=reactor, color=colors[reactor], linewidth=2)
    ax.set_xlabel('Time after inoculation (hours)', fontsize=10, fontweight='bold')
    ax.set_ylabel('Dry Weight (g/L)', fontsize=10, fontweight='bold')
    ax.set_title(f'Biomass - {" vs ".join(reactors)}', fontsize=11, fontweight='bold')
    ax.legend(loc='best', fontsize=9)
    ax.grid(True, alpha=0.3)
    ax.xaxis.set_major_locator(MultipleLocator(2))
    ax.xaxis.set_minor_locator(MultipleLocator(1))
    
    title = f"OD, Lipids, Dry Weight - {' vs '.join(reactors)}"
    fig.suptitle(title, fontsize=14, fontweight='bold', y=0.995)
    plt.tight_layout()
    
    return fig


def main():
    try:
        print("\n" + "="*70)
        print("OD600, Total Lipids, & Dry Weight Plotter")
        print("="*70)
        print("\nReading ONLY necessary columns:")
        print("  - Hours after inoculation")
        print("  - OD: 'OD R#' columns")
        print("  - Lipids: 'R # (%)' columns (% sign removed)")
        print("  - DW: 'R# g/L' columns\n")
        
        # Pick files
        print("Step 1: Select OD600 file")
        od_path = pick_one_csv_file("OD600")
        if not od_path:
            print("Cancelled.")
            return
        
        print("Step 2: Select Total Lipids (%) file")
        tl_path = pick_one_csv_file("Total Lipids (%)")
        if not tl_path:
            print("Cancelled.")
            return
        
        print("Step 3: Select Dry Weight (g/L) file")
        dw_path = pick_one_csv_file("Dry Weight (g/L)")
        if not dw_path:
            print("Cancelled.")
            return
        
        print("\n" + "="*70)
        print("Loading data...")
        print("="*70)
        
        # Load data
        hours_od, od_data = load_od_data(od_path)
        print(f"✓ Loaded OD data: {list(od_data.keys())}")
        
        hours_tl, tl_data = load_lipids_data(tl_path)
        print(f"✓ Loaded Lipids data: {list(tl_data.keys())}")
        
        hours_dw, dw_data = load_dw_data(dw_path)
        print(f"✓ Loaded Dry Weight data: {list(dw_data.keys())}")
        
        # Ask which reactors to plot
        available_reactors = sorted(set(
            r.replace('_OD', '').replace('_TL', '').replace('_DW', '') 
            for r in list(od_data.keys()) + list(tl_data.keys()) + list(dw_data.keys())
        ))
        
        print(f"\nAvailable reactors: {', '.join(available_reactors)}")
        
        reactor_options = [
            "R1 vs R2",
            "R3 vs R4",
            "R1 vs R3",
            "R2 vs R4",
            "All (R1, R2, R3, R4)",
            "Custom selection",
        ]
        
        choice = show_menu(reactor_options, "Which reactors to plot?")
        
        if choice == "R1 vs R2":
            reactors = ['R1', 'R2']
        elif choice == "R3 vs R4":
            reactors = ['R3', 'R4']
        elif choice == "R1 vs R3":
            reactors = ['R1', 'R3']
        elif choice == "R2 vs R4":
            reactors = ['R2', 'R4']
        elif "All" in choice:
            reactors = ['R1', 'R2', 'R3', 'R4']
        else:  # Custom
            reactors = []
            while True:
                r = prompt("Enter reactor (e.g., R1, R2) or 'done' to finish").upper()
                if r == 'DONE':
                    break
                if r in available_reactors:
                    if r not in reactors:
                        reactors.append(r)
                    print(f"  ✓ Added {r}")
                else:
                    print(f"  ✗ {r} not found. Available: {', '.join(available_reactors)}")
        
        if not reactors:
            print("No reactors selected.")
            return
        
        # Create plots - all on same plot
        print(f"\nGenerating plots for: {', '.join(reactors)}")
        fig = create_single_plot(
            hours_od, od_data,
            hours_tl, tl_data,
            hours_dw, dw_data,
            reactors=reactors
        )
        
        # Save option
        if prompt("\nSave figure? (y/n)", default="y").lower().startswith("y"):
            out = prompt("Filename", default=f"Biomass_Lipids_{'-'.join(reactors)}.png")
            fig.savefig(out, dpi=300, bbox_inches='tight')
            print(f"✓ Saved: {out}")
        
        plt.show()
        
    except Exception as e:
        print(f"\n✗ Error: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
