#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Graph_CO2_and_glucose.py  —  Fermentation overview plotter
-----------------------------------------------------------
Plots up to 3 panels (shared x-axis, hours after inoculation):

  Panel 1: CPR (mmol/L·h)  +  DO (%) on right axis
    Panel 2: CDW / FF_CDW / TL / Protein (g/L)  +  OD600 on right axis
    Panel 3: Glucose / Acetic acid (g/L)

Every data source is optional — you are asked yes/no before each file picker.
Panels with no data are omitted automatically, so y-axes only appear when data
is present.
"""

import pathlib as pl
import traceback

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.ticker import MultipleLocator
import tkinter as tk
from tkinter import filedialog, messagebox


# ═══════════════════════════════════════════════════════════════════════════
# I/O helpers
# ═══════════════════════════════════════════════════════════════════════════

def pick_file(title: str) -> pl.Path | None:
    root = tk.Tk(); root.withdraw()
    root.lift(); root.attributes("-topmost", True); root.update()
    path = filedialog.askopenfilename(
        parent=root, title=title,
        filetypes=[("CSV files", "*.csv"), ("All files", "*.*")]
    )
    root.destroy()
    return pl.Path(path) if path else None


def ask_yes(question: str, default: bool = True) -> bool:
    hint = "[Y/n]" if default else "[y/N]"
    ans = input(f"\n{question} {hint}: ").strip().lower()
    if not ans:
        return default
    return ans.startswith("y")


def read_flex(path: pl.Path) -> pd.DataFrame:
    """Read a CSV trying common delimiters and encodings."""
    for enc in ["utf-8-sig", "utf-8", "latin-1", "cp1252"]:
        for sep in [";", ",", "\t"]:
            try:
                df = pd.read_csv(path, sep=sep, decimal=",",
                                 encoding=enc, engine="python")
                if len(df.columns) > 1:
                    df.columns = [c.strip().strip('"').strip("'") for c in df.columns]
                    return df
            except Exception:
                continue
    # last resort: let pandas sniff
    df = pd.read_csv(path, sep=None, engine="python", low_memory=False)
    df.columns = [c.strip() for c in df.columns]
    return df


# ═══════════════════════════════════════════════════════════════════════════
# Datetime parsing
# ═══════════════════════════════════════════════════════════════════════════

_TS_FMTS = [
    "%Y.%m.%d %H:%M:%S,%f",
    "%Y.%m.%d %H:%M:%S",
    "%Y.%m.%d %H:%M",
    "%d.%m.%Y %H:%M:%S,%f",
    "%d.%m.%Y %H:%M:%S",
    "%d.%m.%Y %H:%M",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M",
]


def parse_dt(series: pd.Series) -> pd.Series:
    s = series.astype(str).str.strip()
    for fmt in _TS_FMTS:
        dt = pd.to_datetime(s, format=fmt, errors="coerce")
        if dt.notna().sum() >= max(1, len(s) * 0.5):
            return dt
    # generic fallback (slower but flexible)
    s2 = s.str.replace(",", ".", regex=False)
    return pd.to_datetime(s2, errors="coerce")


def find_time_col(df: pd.DataFrame) -> str | None:
    """Return the name of the timestamp column, or None."""
    for c in df.columns:
        cl = c.lower().replace("&", "").replace(" ", "").replace("_", "")
        if cl in ("time", "timedate", "datetime", "date"):
            return c
    # fallback: first column parseable as datetime
    for c in df.columns:
        sample = df[c].dropna().head(5)
        if sample.empty:
            continue
        if parse_dt(sample).notna().sum() >= 3:
            return c
    return None


def _is_time_only(series: pd.Series) -> bool:
    """Return True if the series looks like HH:MM or H:MM values (no date)."""
    sample = series.dropna().astype(str).head(5)
    import re
    return all(re.fullmatch(r'\d{1,2}:\d{2}', v.strip()) for v in sample if v.strip())


def _time_only_to_dt(series: pd.Series, inoc_ts: pd.Timestamp) -> pd.Series:
    """
    Convert HH:MM strings to full datetimes using the inoculation date as base.
    If the resulting time is before inoculation, assume it rolled over to the next day.
    """
    base_date = inoc_ts.normalize()  # midnight of inoculation day
    result = []
    for val in series.astype(str):
        val = val.strip()
        try:
            h, m = int(val.split(":")[0]), int(val.split(":")[1])
            dt = base_date + pd.Timedelta(hours=h, minutes=m)
            if dt < inoc_ts:
                dt += pd.Timedelta(days=1)
            result.append(dt)
        except Exception:
            result.append(pd.NaT)
    return pd.Series(result, index=series.index)


def to_relative_hours(df: pd.DataFrame, time_col: str,
                       inoc_ts: pd.Timestamp,
                       end_ts: pd.Timestamp | None,
                       relative: bool = False) -> tuple[pd.Series, pd.Series]:
    """
    Convert the time column to hours-since-inoculation.

    relative=True  →  column already contains numeric hours after inoculation
    relative=False →  column contains absolute datetimes or HH:MM time-only strings

    Returns (hours_series, boolean_mask)
    """
    if relative:
        hrs = pd.to_numeric(df[time_col], errors="coerce")
        mask = hrs.notna() & (hrs >= 0)
        if end_ts is not None:
            abs_dt = inoc_ts + pd.to_timedelta(hrs.fillna(0), unit="h")
            mask &= (abs_dt <= end_ts)
        return hrs, mask
    else:
        # detect HH:MM-only times (e.g. Sample column with '08:00', '10:00')
        if _is_time_only(df[time_col]):
            dt = _time_only_to_dt(df[time_col], inoc_ts)
        else:
            dt = parse_dt(df[time_col].astype(str))
        hrs = (dt - inoc_ts).dt.total_seconds() / 3600.0
        mask = hrs.notna() & (hrs >= 0)
        if end_ts is not None:
            mask &= (dt <= end_ts)
        return hrs, mask


# ═══════════════════════════════════════════════════════════════════════════
# Data readers
# ═══════════════════════════════════════════════════════════════════════════

def read_cpr(path: pl.Path, inoc_ts, end_ts) -> list:
    """
    Read CPR_calc (and optionally OUR_calc) from CPR_calculator.py output.
    Returns list of (legend, x_hours, y_values).
    """
    df = pd.read_csv(path, sep=";", decimal=",", encoding="utf-8-sig", low_memory=False)
    df.columns = [c.strip() for c in df.columns]

    tc = find_time_col(df)
    if tc is None:
        raise RuntimeError(f"No time column found in CPR file: {list(df.columns)}")
    hrs, mask = to_relative_hours(df, tc, inoc_ts, end_ts)

    lines = []
    if "CPR_calc" in df.columns:
        y = pd.to_numeric(df["CPR_calc"], errors="coerce")
        keep = mask & y.notna()
        if keep.any():
            nm = input(f'  Legend for CPR [CO\u2082 (mmol/L\u00b7h)]: ').strip() or "CO\u2082 (mmol/L\u00b7h)"
            x_raw = hrs[keep].values
            y_raw = y[keep].values
            x_clean, y_clean = _interpolate_cpr(x_raw, y_raw)
            lines.append((nm, x_raw, y_raw, x_clean, y_clean))
    else:
        print("  WARNING: 'CPR_calc' column not found in CPR file.")
    return lines


def read_do(path: pl.Path, inoc_ts, end_ts) -> list:
    """
    Read dissolved oxygen from a BioXpert CSV (timestamp-converted).
    Looks for 'mdo' column (or any column whose name contains 'do').
    Returns list of (legend, x_hours, y_values).
    """
    df = read_flex(path)

    tc = find_time_col(df)
    if tc is None:
        raise RuntimeError(f"No time column found in DO file: {list(df.columns)}")
    hrs, mask = to_relative_hours(df, tc, inoc_ts, end_ts)

    # find DO column
    do_col = None
    for c in df.columns:
        cl = c.lower().replace(" ", "").replace("_", "")
        if cl in ("mdo", "do", "do%", "do(%)", "dissolvedoxygen"):
            do_col = c
            break
    if do_col is None:
        print(f"  DO file columns: {list(df.columns)}")
        do_col = input("  Which column contains DO (%)? ").strip()
        if do_col not in df.columns:
            print(f"  Column '{do_col}' not found — skipping DO.")
            return []

    y = pd.to_numeric(df[do_col], errors="coerce")
    keep = mask & y.notna()
    if not keep.any():
        return []

    nm = input(f'  Legend for DO [DO (%)]: ').strip() or "DO (%)"
    return [(nm, hrs[keep].values, y[keep].values)]


def _find_time_col_in_file(df: pd.DataFrame) -> tuple[str, bool]:
    """
    Return (col_name, is_relative).
    is_relative=True means the column holds numeric hours after inoculation.
    """
    for c in df.columns:
        if "hours" in c.lower() and "inoc" in c.lower():
            return c, True
    # treat 'Sample' column as time if it contains HH:MM values
    if "Sample" in df.columns and _is_time_only(df["Sample"]):
        return "Sample", False
    tc = find_time_col(df)
    return tc, False


def _extract_series(df: pd.DataFrame, col: str, hrs: pd.Series,
                    mask: pd.Series) -> tuple[np.ndarray, np.ndarray]:
    raw = df[col].astype(str).str.replace(",", ".", regex=False).str.replace("%", "", regex=False)
    y = pd.to_numeric(raw, errors="coerce")
    keep = mask & y.notna()
    return hrs[keep].values, y[keep].values


def read_cell_data(path: pl.Path, inoc_ts, end_ts) -> dict:
    """
    Read OD600, CDW, FF_CDW, TL, TL% from one CSV.
    Columns are auto-detected; unrecognised ones are silently skipped.
    Returns dict with keys: 'OD', 'CDW', 'FF_CDW', 'TL', 'TL_PCT'
    OD, CDW, TL_PCT are plotted; FF_CDW and TL (g/L) are stored for calculations only.
    """
    result = {"OD": [], "CDW": [], "FF_CDW": [], "TL": [], "TL_PCT": []}
    df = read_flex(path)

    tc, is_rel = _find_time_col_in_file(df)
    if tc is None:
        raise RuntimeError(f"No time column found in cell data file: {list(df.columns)}")
    hrs, mask = to_relative_hours(df, tc, inoc_ts, end_ts, relative=is_rel)

    # ── categorise columns ────────────────────────────────────────────────
    # OD:     starts with "OD " (case-insensitive)
    # FF_CDW: contains "ff" or "fat" (check before CDW to avoid mis-match)
    # CDW:    contains "cdw" or ("g/l" but not ff/fat/tl)
    # TL:     contains "tl" or "total lip" AND "g/l"
    od_cols   = [c for c in df.columns if "od" in c.lower().replace("_", " ").split()
                 or c.upper().startswith("OD ") or c.upper().endswith(" OD")]
    ff_cols     = [c for c in df.columns
                   if ("ff" in c.lower() or "fat" in c.lower())
                   and "g/l" in c.lower()]
    tl_pct_cols = [c for c in df.columns
                   if ("tl" in c.lower() or "total lip" in c.lower() or "total_lip" in c.lower())
                   and "%" in c]
    tl_cols     = [c for c in df.columns
                   if ("tl" in c.lower() or "total lip" in c.lower() or "total_lip" in c.lower())
                   and "g/l" in c.lower()
                   and c not in tl_pct_cols]
    cdw_cols    = [c for c in df.columns
                   if "g/l" in c.lower()
                   and c not in ff_cols and c not in tl_cols
                   and not c.upper().startswith("OD ")
                   and "protein" not in c.lower()]

    print(f"  OD cols      : {od_cols or '(none found)'}")
    print(f"  CDW cols     : {cdw_cols or '(none found)'}")
    print(f"  TL % cols    : {tl_pct_cols or '(none found)'}")
    print(f"  FF_CDW cols  : {ff_cols or '(none found)'} (stored for calculations, not plotted)")
    print(f"  TL g/L cols  : {tl_cols or '(none found)'} (stored for calculations, not plotted)")

    for col in od_cols:
        x, y = _extract_series(df, col, hrs, mask)
        if len(x):
            nm = input(f'  Legend for OD col "{col}" [{col}]: ').strip() or col
            result["OD"].append((nm, x, y))

    for col in cdw_cols:
        x, y = _extract_series(df, col, hrs, mask)
        if len(x):
            nm = input(f'  Legend for CDW col "{col}" [{col}]: ').strip() or col
            result["CDW"].append((nm, x, y))

    for col in ff_cols:
        x, y = _extract_series(df, col, hrs, mask)
        if len(x):
            result["FF_CDW"].append((col, x, y))  # stored for calculations, not plotted

    for col in tl_cols:
        x, y = _extract_series(df, col, hrs, mask)
        if len(x):
            result["TL"].append((col, x, y))  # stored for calculations, not plotted

    for col in tl_pct_cols:
        x, y = _extract_series(df, col, hrs, mask)
        if len(x):
            nm = input(f'  Legend for TL% col "{col}" [TL (%)]: ').strip() or "TL (%)"
            result["TL_PCT"].append((nm, x, y))

    return result


def read_metabolites(path: pl.Path, inoc_ts, end_ts) -> dict:
    """
    Read Glucose and Acetic acid from one CSV.
    Supports both:
      - A file with a 'Sample' column + individual concentration columns
      - A long-format file with Time&Date + concentration columns directly
    Returns dict: {'Glucose': [...], 'Acetic': [...]}
    """
    df = read_flex(path)

    # Optional sample filter (skip when Sample is actually a time column, e.g. 08:00)
    if "Sample" in df.columns:
        if _is_time_only(df["Sample"]):
            print("  'Sample' contains time points (HH:MM) — skipping sample-ID filter.")
        else:
            samples = df["Sample"].dropna().unique().tolist()
            print(f"  Available samples: {samples[:15]}")
            sid = input("  Filter by sample identifier (e.g. R1, or blank for all): ").strip()
            if sid:
                df = df[df["Sample"].str.contains(sid, case=False, na=False)].copy()

    tc, is_rel = _find_time_col_in_file(df)
    if tc is None:
        raise RuntimeError(f"No time column found in metabolites file: {list(df.columns)}")
    hrs, mask = to_relative_hours(df, tc, inoc_ts, end_ts, relative=is_rel)

    result = {}
    patterns = {
        "Glucose":     lambda c: "glucose" in c.lower() and "rt" not in c.lower(),
        "Acetic":      lambda c: ("acetic" in c.lower() or "acetate" in c.lower()) and "rt" not in c.lower(),
    }
    default_labels = {
        "Glucose": "Glucose (g/L)",
        "Acetic":  "Acetic acid (g/L)",
    }

    for key, matcher in patterns.items():
        cols = [c for c in df.columns if matcher(c)]
        for col in cols:
            x, y = _extract_series(df, col, hrs, mask)
            if len(x):
                nm = input(f'  Legend for "{col}" [{default_labels[key]}]: ').strip() \
                     or default_labels[key]
                result.setdefault(key, []).append((nm, x, y))

    return result


def read_protein(path: pl.Path, inoc_ts, end_ts) -> list:
    """
    Read protein concentration from a CSV.
    Returns list of (legend, x_hours, y_values).
    """
    df = read_flex(path)

    # Optional sample filter
    if "Sample" in df.columns:
        samples = df["Sample"].dropna().unique().tolist()
        print(f"  Available samples: {samples[:15]}")
        sid = input("  Filter by sample identifier (e.g. R1, or blank for all): ").strip()
        if sid:
            df = df[df["Sample"].str.contains(sid, case=False, na=False)].copy()

    tc, is_rel = _find_time_col_in_file(df)
    if tc is None:
        raise RuntimeError(f"No time column in protein file: {list(df.columns)}")
    hrs, mask = to_relative_hours(df, tc, inoc_ts, end_ts, relative=is_rel)

    prot_cols = [c for c in df.columns
                 if ("protein" in c.lower() or "prot" in c.lower()
                     or "concentration" in c.lower())
                 and "sd" not in c.lower() and "rt" not in c.lower()]
    if not prot_cols:
        print(f"  Protein file columns: {list(df.columns)}")
        col = input("  Which column contains protein concentration? ").strip()
        prot_cols = [col] if col and col in df.columns else []

    # find SD columns: for each concentration column look for a matching SD column
    def _find_sd_col() -> str | None:
        for c in df.columns:
            cl = c.lower()
            if "sd" in cl and any(kw in cl for kw in ["protein", "prot", "concentration"]):
                return c
        return None

    lines = []
    for col in prot_cols:
        x, y = _extract_series(df, col, hrs, mask)
        if not len(x):
            continue
        nm = input(f'  Legend for "{col}" [Protein (mg/mL)]: ').strip() or "Protein (mg/mL)"
        sd_col = _find_sd_col()
        if sd_col is not None:
            _, yerr = _extract_series(df, sd_col, hrs, mask)
            print(f"  SD column found: {sd_col} — error bars will be shown")
        else:
            yerr = None
        lines.append((nm, x, y, yerr))
    return lines


# ═══════════════════════════════════════════════════════════════════════════
# Growth kinetics
# ═══════════════════════════════════════════════════════════════════════════

def ask_phases() -> list:
    """
    Prompt for explicit start AND end of each phase.
    The user can set any window they like — phases do not have to be
    contiguous, and the end of one phase does not constrain the start of the next.

    Returns list of (phase_name, t_start, t_end_or_None).
    """
    print("\n  Define fermentation phases (hours after inoculation).")
    print("  Enter the exact start and end for each phase.")
    print("  Leave the END blank to skip that phase (or use end-of-data for Stationary).\n")

    phases = []
    t_cursor = 0.0   # suggested default start for next phase

    for phase_name in ("Lag", "Exponential", "Stationary"):
        print(f"  {phase_name} phase:")

        # ── start ──────────────────────────────────────────────────────────
        raw_s = input(f"    Start (h) [{t_cursor:.4g}]: ").strip()
        if raw_s:
            try:
                t_start = float(raw_s)
            except ValueError:
                print(f"    Could not parse '{raw_s}' — {phase_name} phase skipped.\n")
                continue
        else:
            t_start = t_cursor

        # ── end ────────────────────────────────────────────────────────────
        if phase_name == "Stationary":
            raw_e = input("    End (h, blank = end of data): ").strip()
            if raw_e:
                try:
                    t_end = float(raw_e)
                except ValueError:
                    print("    Could not parse — will use end of data.")
                    t_end = None
            else:
                t_end = None
        else:
            raw_e = input("    End (h, blank = skip this phase): ").strip()
            if not raw_e:
                print(f"    {phase_name} phase skipped.\n")
                continue
            try:
                t_end = float(raw_e)
            except ValueError:
                print(f"    Could not parse '{raw_e}' — {phase_name} phase skipped.\n")
                continue

        phases.append((phase_name, t_start, t_end))
        t_cursor = t_end if t_end is not None else t_cursor
        print()

    return phases


def _twopoint_mu(x: np.ndarray, y: np.ndarray) -> float:
    """
    Two-point formula:  μ = (ln X₂ − ln X₁) / (t₂ − t₁)
    Uses the first and last valid (positive) points in the arrays.
    Returns nan if fewer than 2 valid points or Δt = 0.
    """
    mask = y > 0
    xv, yv = x[mask], y[mask]
    if len(xv) < 2:
        return float("nan")
    dt = float(xv[-1] - xv[0])
    if dt == 0:
        return float("nan")
    return float((np.log(yv[-1]) - np.log(yv[0])) / dt)


# ═══════════════════════════════════════════════════════════════════════════
# CPR interpolation (for integration only — plot data is unchanged)
# ═══════════════════════════════════════════════════════════════════════════

def _interpolate_cpr(x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """
    Ask the user if any disruption periods should be interpolated before
    integration. The raw arrays are NOT modified — a cleaned copy is returned.

    Returns (x_clean, y_clean) with points in the disruption window replaced
    by linear interpolation between the surrounding values.
    """
    print("\n  CPR data loaded for integration.")
    if not ask_yes("  Apply linear interpolation over a disruption period "
                   "(e.g. clogged gas outlet) before integration?", default=False):
        return x, y

    x_clean = x.copy().astype(float)
    y_clean = y.copy().astype(float)

    while True:
        print("  Enter the disruption window (hours after inoculation).")
        try:
            t_start = float(input("    Disruption start (h): ").strip())
            t_end   = float(input("    Disruption end (h):   ").strip())
        except ValueError:
            print("    Could not parse — interpolation skipped.")
            break

        in_window = (x_clean >= t_start) & (x_clean <= t_end)
        y_clean[in_window] = np.nan

        not_nan = ~np.isnan(y_clean)
        if not_nan.sum() >= 2:
            y_clean = np.interp(x_clean, x_clean[not_nan], y_clean[not_nan])
            n_replaced = int(in_window.sum())
            print(f"    Interpolated {n_replaced} points between "
                  f"{t_start:.3f} h and {t_end:.3f} h.")
        else:
            print("    Not enough valid points outside window to interpolate.")

        if not ask_yes("  Add another interpolation window?", default=False):
            break

    return x_clean, y_clean


_M_C = 12.011                              # g/mol carbon
_C_FRAC_GLUCOSE = 6 * _M_C / 180.16       # ≈ 0.4002 g C/g glucose
# _C_FRAC_CDW is now organism-specific — see _cdw_carbon_frac()
_C_FRAC_CDW_GENERAL = _M_C / (_M_C + 1.8*1.008 + 0.5*15.999 + 0.2*14.007)  # ≈ 0.488 (CH1.8O0.5N0.2)
_C_FRAC_CDW_ALIM    = 12.011 / 21.050     # ≈ 0.571 (CH1.88O0.38N0.06S0.007, Sirirak et al. 2020)
_C_FRAC_LIPID   = 0.77                    # g C/g TL   (triacylglycerols)
_C_FRAC_ACETIC  = 2 * _M_C / 60.052       # ≈ 0.4003 g C/g acetic acid
_C_FRAC_PROTEIN = 0.53                    # g C/g protein (avg amino acid composition)


def _cdw_carbon_frac(organism: str, custom: float = 0.488) -> float:
    """Return the CDW carbon fraction for the given organism."""
    if organism == "A_limacinum":
        return _C_FRAC_CDW_ALIM
    elif organism == "Z_galactanivorans":
        return _C_FRAC_CDW_GENERAL
    else:
        return custom


def compute_kinetics(cell_data: dict, metab_data: dict,
                     cpr_lines: list, prot_lines: list, phases: list,
                     organism: str = "other", c_frac_cdw: float = 0.488,
                     ye_params: dict | None = None) -> list:
    """
    Compute per-phase growth kinetics for each CDW series.

    Parameters
    ----------
    cpr_lines      : list of (legend, x_hours, cpr_mmol_L_h)
    phases         : list of (phase_name, t_start, t_end_or_None)
    organism       : 'A_limacinum' | 'Z_galactanivorans' | 'other'
    c_frac_cdw     : CDW carbon fraction for biomass C balance
    ye_params      : None | {'conc': float, 'c_frac': float, 'utilization': float}

    Returns
    -------
    List of dicts — one row per (CDW series × phase).
    """
    rows = []
    has_tl = bool(cell_data["TL"])
    glucose_list = metab_data.get("Glucose", [])

    # sort CPR data once (used for CO₂ integration)
    cpr_sorted = []
    for entry in cpr_lines:
        # use cleaned arrays (indices 3/4) for integration if available
        xc_raw = entry[3] if len(entry) == 5 else entry[1]
        yc_raw = entry[4] if len(entry) == 5 else entry[2]
        ic = np.argsort(xc_raw)
        cpr_sorted.append((xc_raw[ic], yc_raw[ic]))

    # sort protein data once (used for carbon balance)
    # prot_lines values are in mg/mL = g/L (the ×1000 in _scale_protein is for plotting only)
    prot_sorted = []
    for entry in prot_lines:
        xp_raw, yp_raw = entry[1], entry[2]   # (name, x, y[, yerr])
        ip = np.argsort(xp_raw)
        prot_sorted.append((xp_raw[ip], yp_raw[ip]))

    # sort acetic acid data once (used for carbon balance)
    acetic_sorted = []
    for _, xa_raw, ya_raw in metab_data.get("Acetic", []):
        ia = np.argsort(xa_raw)
        acetic_sorted.append((xa_raw[ia], ya_raw[ia]))

    # sort OD data once (used for μ)
    od_sorted = []
    for _, xo_raw, yo_raw in cell_data["OD"]:
        io = np.argsort(xo_raw)
        od_sorted.append((xo_raw[io], yo_raw[io]))

    if not od_sorted:
        print("  WARNING: no OD data loaded — μ cannot be computed.")

    # sort FF_CDW data once (used for qs and qlipid with A. limacinum)
    ff_sorted = []
    for _, xf_raw, yf_raw in cell_data["FF_CDW"]:
        iff = np.argsort(xf_raw)
        ff_sorted.append((xf_raw[iff], yf_raw[iff]))

    # sort metabolite series once (used in multiple phase calculations)
    gluc_sorted = []
    for _, xg_raw, yg_raw in metab_data.get("Glucose", []):
        ig = np.argsort(xg_raw)
        gluc_sorted.append((xg_raw[ig], yg_raw[ig]))

    tl_sorted = []
    for _, xt_raw, yt_raw in cell_data["TL"]:
        it = np.argsort(xt_raw)
        tl_sorted.append((xt_raw[it], yt_raw[it]))

    def _series_max(series_list: list[tuple[np.ndarray, np.ndarray]]) -> float:
        vals = [float(np.max(x)) for x, _ in series_list if len(x)]
        return max(vals) if vals else float("nan")

    overall_end = _series_max(cpr_sorted + prot_sorted + acetic_sorted + od_sorted + ff_sorted + gluc_sorted + tl_sorted)

    for cdw_name, x_cdw_raw, y_cdw_raw in cell_data["CDW"]:
        idx = np.argsort(x_cdw_raw)
        x_cdw = x_cdw_raw[idx]
        y_cdw = y_cdw_raw[idx]

        for phase_name, t_start, t_end in phases:
            t_hi = t_end if t_end is not None else overall_end
            if not np.isfinite(t_hi):
                t_hi = float(x_cdw.max()) if len(x_cdw) else t_start
            phase_duration = t_hi - t_start

            row = {
                "CDW_series":  cdw_name,
                "Phase":       phase_name,
                "t_start (h)": t_start,
                "t_end (h)":   t_end if t_end is not None else "",
            }
            notes = []

            # ── CDW in phase window ───────────────────────────────────────
            mask = (x_cdw >= t_start) & (x_cdw <= t_hi)
            x_p = x_cdw[mask]
            y_p = y_cdw[mask]
            row["n_CDW_points"] = int(mask.sum())

            cdw_ok = len(x_p) >= 2
            if not cdw_ok:
                notes.append("< 2 CDW points in phase")
            else:
                row["CDW_start (g/L)"] = round(float(y_p[0]),  3)
                row["CDW_end (g/L)"]   = round(float(y_p[-1]), 3)
                row["ΔCDW (g/L)"]      = round(float(y_p[-1] - y_p[0]), 3)

            # ── μ = (ln OD₂ − ln OD₁) / (t₂ − t₁)  using OD data ────────
            if od_sorted:
                x_od, y_od = od_sorted[0]
                od_mask = (x_od >= t_start) & (x_od <= t_hi)
                x_od_p  = x_od[od_mask]
                y_od_p  = y_od[od_mask]
                row["n_OD_points"]  = int(od_mask.sum())
                if od_mask.sum() >= 2:
                    mu = _twopoint_mu(x_od_p, y_od_p)
                    row["OD_start"]    = round(float(y_od_p[0]),  3)
                    row["OD_end"]      = round(float(y_od_p[-1]), 3)
                    row["t1_used (h)"] = round(float(x_od_p[0]),  4)
                    row["t2_used (h)"] = round(float(x_od_p[-1]), 4)
                    row["μ (h⁻¹)"]    = round(mu, 4) if np.isfinite(mu) else ""
                else:
                    notes.append("< 2 OD points in phase — μ not computed")

            # ── glucose-based yields ──────────────────────────────────────
            if gluc_sorted:
                x_g, y_g = gluc_sorted[0]   # use first glucose series
                if x_g.min() <= t_start and x_g.max() >= t_hi:
                    g_s = float(np.interp(t_start, x_g, y_g))
                    g_e = float(np.interp(t_hi,    x_g, y_g))
                    delta_S = g_s - g_e  # consumed (positive when glucose drops)
                    row["Glucose_start (g/L)"]    = round(g_s, 3)
                    row["Glucose_end (g/L)"]      = round(g_e, 3)
                    row["ΔGlucose_consumed (g/L)"] = round(delta_S, 3)
                    if phase_duration > 0:
                        row["r_s (g/L/h)"] = round(delta_S / phase_duration, 4)
                    if delta_S > 0 and cdw_ok:
                        delta_X = float(y_p[-1] - y_p[0])
                        row["Yx/s (g CDW/g gluc)"] = round(delta_X / delta_S, 4)
                        # qs denominator: FF_CDW (A. limacinum) or ΔCDW (others)
                        if organism == "A_limacinum":
                            if ff_sorted:
                                x_ff, y_ff = ff_sorted[0]
                                if x_ff.min() <= t_start and x_ff.max() >= t_hi:
                                    ff_s = float(np.interp(t_start, x_ff, y_ff))
                                    ff_e = float(np.interp(t_hi,    x_ff, y_ff))
                                    delta_FF = ff_e - ff_s
                                    if delta_FF > 0 and phase_duration > 0:
                                        row["Qs (g gluc/g FFCDW/h)"] = round(delta_S / (delta_FF * phase_duration), 4)
                            else:
                                print("  WARNING: A. limacinum selected but no FF_CDW data — Qs skipped.")
                        else:
                            if delta_X > 0 and phase_duration > 0:
                                row["Qs (g gluc/g CDW/h)"] = round(delta_S / (delta_X * phase_duration), 4)

            # ── lipid metrics (skipped entirely when no TL data) ──────────
            if has_tl and tl_sorted and cdw_ok:
                x_tl, y_tl = tl_sorted[0]   # use first TL series
                if x_tl.min() <= t_start and x_tl.max() >= t_hi:
                    tl_s = float(np.interp(t_start, x_tl, y_tl))
                    tl_e = float(np.interp(t_hi,    x_tl, y_tl))
                    delta_TL = tl_e - tl_s
                    row["TL_start (g/L)"] = round(tl_s, 3)
                    row["TL_end (g/L)"]   = round(tl_e, 3)
                    row["ΔTL (g/L)"]      = round(delta_TL, 3)
                    row["Lipid_content_end (%)"] = round(tl_e / float(y_p[-1]) * 100, 2) \
                                                   if y_p[-1] > 0 else ""
                    delta_S_lip = row.get("ΔGlucose_consumed (g/L)")
                    if isinstance(delta_S_lip, float) and delta_S_lip > 0:
                        row["Ylipid/s (g TL/g gluc)"] = round(delta_TL / delta_S_lip, 4)
                    dt2 = float(x_p[-1] - x_p[0])
                    # qlipid denominator: ΔFF_CDW (A. limacinum only)
                    if organism == "A_limacinum":
                        if ff_sorted:
                            x_ff2, y_ff2 = ff_sorted[0]
                            if x_ff2.min() <= t_start and x_ff2.max() >= t_hi:
                                ff_s2 = float(np.interp(t_start, x_ff2, y_ff2))
                                ff_e2 = float(np.interp(t_hi,    x_ff2, y_ff2))
                                avg_ff2 = (ff_s2 + ff_e2) / 2
                                if avg_ff2 > 0 and dt2 > 0:
                                    row["qlipid (g TL/g FFCDW/h)"] = round((delta_TL / dt2) / avg_ff2, 4)
                        else:
                            print("  WARNING: A. limacinum selected but no FF_CDW data — qlipid skipped.")

            # ── CO₂ integration → C_CO₂ (g C/L) ─────────────────────────
            # C_CO₂ = ∫ CPR dt  [mmol/L]  × M_C/1000  [g/mmol]
            c_co2 = float("nan")
            if cpr_sorted:
                x_cpr, y_cpr = cpr_sorted[0]
                cpr_mask = (x_cpr >= t_start) & (x_cpr <= t_hi)
                if cpr_mask.sum() >= 2:
                    x_cpr_p = x_cpr[cpr_mask]
                    y_cpr_p = y_cpr[cpr_mask]
                    c_co2 = float(np.trapezoid(y_cpr_p, x_cpr_p)) * _M_C / 1000.0
                    row["C_CO2 (g C/L)"] = round(c_co2, 4)

            # ── biomass carbon ────────────────────────────────────────────
            c_biomass = float("nan")
            if cdw_ok:
                c_biomass = float(y_p[-1] - y_p[0]) * c_frac_cdw
                row["C_biomass (g C/L)"] = round(c_biomass, 4)

            # ── lipid carbon (only if TL data present) ────────────────────
            c_lipids = float("nan")
            if has_tl and cdw_ok and isinstance(row.get("ΔTL (g/L)"), float):
                c_lipids = row["ΔTL (g/L)"] * _C_FRAC_LIPID
                row["C_lipids (g C/L)"] = round(c_lipids, 4)

            # ── acetic acid carbon (if produced, Δ > 0) ───────────────────
            c_acetic = 0.0
            if acetic_sorted:
                x_ac, y_ac = acetic_sorted[0]
                if x_ac.min() <= t_start and x_ac.max() >= t_hi:
                    delta_ac = float(np.interp(t_hi, x_ac, y_ac)) \
                             - float(np.interp(t_start, x_ac, y_ac))
                    row["ΔAcetic (g/L)"] = round(delta_ac, 4)
                    if delta_ac > 0:
                        c_acetic = delta_ac * _C_FRAC_ACETIC
                        row["C_acetic (g C/L)"] = round(c_acetic, 4)

            # ── excreted protein carbon (if produced, Δ > 0) ─────────────
            # protein unit assumed mg/mL = g/L (confirmed at start of function)
            c_protein = 0.0
            if prot_sorted:
                x_pr, y_pr = prot_sorted[0]
                if x_pr.min() <= t_start and x_pr.max() >= t_hi:
                    delta_pr = float(np.interp(t_hi, x_pr, y_pr)) \
                             - float(np.interp(t_start, x_pr, y_pr))
                    row["ΔProtein (g/L)"] = round(delta_pr, 4)
                    if delta_pr > 0:
                        c_protein = delta_pr * _C_FRAC_PROTEIN
                        row["C_protein (g C/L)"] = round(c_protein, 4)

            # ── C_in from glucose ─────────────────────────────────────────
            delta_s = row.get("ΔGlucose_consumed (g/L)")
            c_in = float("nan")
            if isinstance(delta_s, float) and delta_s > 0:
                c_in = delta_s * _C_FRAC_GLUCOSE
                row["C_in from glucose (g C/L)"] = round(c_in, 4)

            # ── C_in from yeast extract (optional) ──────────────────────────
            c_in_ye = 0.0
            if ye_params is not None:
                c_in_ye = (ye_params["conc"] * ye_params["c_frac"]
                           * ye_params["utilization"])
                row["C_in from YE (g C/L)"] = round(c_in_ye, 4)

            # ── total C_out and carbon recovery ─────────────────────────────────
            c_out_parts = [v for v in [
                c_co2 if np.isfinite(c_co2) else None,
                c_biomass if np.isfinite(c_biomass) else None,
                c_lipids if np.isfinite(c_lipids) else None,
                c_acetic,
                c_protein,
            ] if v is not None]
            if c_out_parts:
                c_out = sum(c_out_parts)
                row["C_out_total (g C/L)"] = round(c_out, 4)
                c_in_total = (c_in if np.isfinite(c_in) else 0.0) + c_in_ye
                if c_in_total > 0:
                    row["C_in total (g C/L)"] = round(c_in_total, 4)
                    row["Carbon Recovery (%)"] = round(c_out / c_in_total * 100, 2)

            if notes:
                row["Note"] = "; ".join(notes)

            rows.append(row)

    return rows


def save_kinetics_csv(rows: list) -> None:
    """Print the kinetics table to console and offer to save as CSV."""
    if not rows:
        print("  No kinetics data computed.")
        return

    df = pd.DataFrame(rows)

    print("\n── Kinetics per phase ──────────────────────────────────────────")
    print(df.to_string(index=False))
    print("─" * 70)

    print("\n  (A dialog box will appear — check your taskbar if it is not visible.)")
    root = tk.Tk(); root.withdraw()
    root.lift(); root.attributes("-topmost", True); root.update()
    if messagebox.askyesno("Save kinetics", "Save kinetics table as CSV?",
                           parent=root):
        root.destroy()
        default = "Fermentation_kinetics.csv"
        out = input(f"  Output filename [{default}]: ").strip() or default
        df.to_csv(out, index=False, sep=";", decimal=",", encoding="utf-8-sig")
        print(f"  Saved: {out}")
    else:
        root.destroy()


# ═══════════════════════════════════════════════════════════════════════════
# Plotting
# ═══════════════════════════════════════════════════════════════════════════

# Colour palettes — carefully chosen to be distinct
_C_CPR   = '#1f77b4'                # blue  — CO₂ continuous line
_C_DO    = '#2ca02c'                # green — DO continuous line
_C_CDW   = '#d62728'                # red
_C_FFCDW = '#e6550d'                # orange-red
_C_TL    = '#8c564b'                # brown
_C_PROT  = '#9467bd'                # purple
_C_OD    = '#17becf'                # cyan
_C_GLUC  = '#e377c2'                # pink
_C_ACET  = '#ff7f0e'                # orange

# fallback palettes for multi-reactor overlays
_C_CONT  = [_C_CPR,  '#aec7e8', '#6baed6', '#2171b5']

_C_DO_P  = [_C_DO,   '#74c476']
_C_OD_P  = [_C_OD,   '#9ecae1']
_MARKERS = ['o', 's', '^', 'D', 'v', 'p', '*', 'h']


def _scale_protein(prot_lines):
    """Convert protein from mg/mL → mg/L (×1000)."""
    out = []
    for entry in prot_lines:
        name, x, y = entry[0], entry[1], entry[2]
        yerr = entry[3] if len(entry) == 4 else None
        label = name.replace("mg/mL", "mg/L").replace("(g/L)", "(mg/L)")
        if "mg/L" not in label and "mg/" not in label:
            label = label.rstrip(")").rstrip() + " (mg/L)"
        out.append((label, x, y * 1000, yerr * 1000 if yerr is not None else None))
    return out


def _gl_label(cell_data, prot_lines):
    """Build a dynamic g/L axis label from whatever data is actually present."""
    parts = []
    if cell_data["CDW"]:    parts.append("CDW")
    if prot_lines:          parts.append("Protein (mg/L)")
    return " / ".join(parts) + (" (g/L)" if parts and "Protein" not in parts[-1] else "") \
           if parts else "g/L"


def _add_foaming(ax, foam_h):
    """Draw a vertical dotted line for the foaming event (legend-labeled)."""
    if foam_h is None:
        return
    ax.axvline(foam_h, color='black', linestyle=':', linewidth=1.5,
               alpha=0.7, label='Foaming event')


def _add_antifoam(ax, antifoam_hrs):
    """Draw vertical dashed lines for antifoam additions (legend-labeled)."""
    if not antifoam_hrs:
        return
    for i, t in enumerate(antifoam_hrs):
        label = 'Antifoam addition' if i == 0 else '_nolegend_'
        ax.axvline(t, color='#7b3f00', linestyle='--', linewidth=1.2,
                   alpha=0.6, label=label)


def _plot(ax, lines, colors, markers=None, linestyle='-', lw=2, ms=6):
    for i, entry in enumerate(lines):
        name, x, y = entry[0], entry[1], entry[2]
        yerr = entry[3] if len(entry) == 4 else None
        color = colors[i % len(colors)]
        kw = dict(color=color, linewidth=lw, label=name, linestyle=linestyle)
        if markers:
            kw.update(marker=markers[i % len(markers)], markersize=ms)
        if yerr is not None:
            ax.errorbar(x, y, yerr=yerr, capsize=4, capthick=1.5,
                        elinewidth=1.5, ecolor=color, **kw)
        else:
            ax.plot(x, y, **kw)


def _merged_legend(axes):
    lines, labels = [], []
    seen = set()
    for ax in axes:
        l, lab = ax.get_legend_handles_labels()
        for handle, label in zip(l, lab):
            if not label or label == '_nolegend_' or label in seen:
                continue
            seen.add(label)
            lines.append(handle)
            labels.append(label)
    return lines, labels


def build_single_figure(cpr_lines, do_lines, cell_data, metab_data, prot_lines,
                        foam_h=None, antifoam_hrs=None):
    """
    Auto-groups data series with compatible value ranges onto shared y-axes.
    Series whose max values are within a factor of _AXIS_RATIO are placed on
    the same axis, reducing clutter on the right side of the plot.
    """
    _SPLIT_RATIO = 6.0   # stricter separation threshold inside each axis group
    _SOFT_MAX_AXES = 3   # preferred readability target
    _HARD_MAX_AXES = 4   # allow temporary extra axis for difficult runs

    prot_scaled   = _scale_protein(prot_lines)
    acetic_lines  = metab_data.get("Acetic", [])
    glucose_lines = metab_data.get("Glucose", [])

    # ── Define axis items ─────────────────────────────────────────────────────
    # Each item: label, tick_color, plots[]
    # Each plot entry: lines, colors, markers, ls, lw
    def _make(key, label, tick_color, lines, colors, markers, ls, lw):
        return {'label': label, 'tick_color': tick_color,
                'key': key,
                'plots': [{'lines': lines, 'colors': colors,
                            'markers': markers, 'ls': ls, 'lw': lw}]}

    items = []
    if cpr_lines:
        items.append(_make("CO2", "CO\u2082 (mmol/L\u00b7h)", _C_CPR,
                           cpr_lines, _C_CONT, None, '-', 1.5))
    if do_lines:
        items.append(_make("DO", "DO (%)", _C_DO,
                           do_lines, [_C_DO], None, '--', 1.2))
    if cell_data["CDW"]:
        items.append(_make("CDW", "CDW (g/L)", _C_CDW,
                           cell_data["CDW"], [_C_CDW], _MARKERS, '-', 2))
    if prot_scaled:
        items.append(_make("Protein", "Protein (mg/L)", _C_PROT,
                           prot_scaled, [_C_PROT], _MARKERS, '-.', 2))
    if cell_data["OD"]:
        items.append(_make("OD", "OD\u2086\u2080\u2080", _C_OD,
                           cell_data["OD"], [_C_OD], _MARKERS, '--', 2))
    if cell_data["TL_PCT"]:
        items.append(_make("TL_PCT", "TL (%)", _C_TL,
                           cell_data["TL_PCT"], [_C_TL], _MARKERS, ':', 2))
    if glucose_lines:
        items.append(_make("Glucose", "Glucose (g/L)", _C_GLUC,
                           glucose_lines, [_C_GLUC], _MARKERS, '-', 2))
    if acetic_lines:
        acid_item = {'key': 'Acids', 'label': 'Acetic acid (g/L)',
                     'tick_color': _C_ACET, 'plots': []}
        acid_item['plots'].append({'lines': acetic_lines, 'colors': [_C_ACET],
                                   'markers': _MARKERS, 'ls': '-', 'lw': 2})
        items.append(acid_item)

    if not items:
        return None

    # ── Compute robust scale stats for each item ─────────────────────────────
    def _item_stats(item):
        vals = []
        for p in item['plots']:
            for entry in p['lines']:
                y = np.array(entry[2], dtype=float)
                finite = y[np.isfinite(y)]
                if len(finite):
                    vals.extend(np.abs(finite).tolist())
        if not vals:
            return 0.0, 0.0
        arr = np.array(vals, dtype=float)
        p95 = float(np.percentile(arr, 95))
        ymax = float(np.max(arr))
        return p95, ymax

    for item in items:
        p95, ymax = _item_stats(item)
        item['p95_val'] = p95
        item['max_val'] = ymax
    items = [i for i in items if i['p95_val'] > 0]
    if not items:
        return None

    # ── Hybrid grouping strategy ─────────────────────────────────────────────
    # 1) Seed semantic 3-axis groups for readability.
    # 2) Split obvious scale outliers when a group gets too broad.
    # 3) Keep <=3 axes when possible, but allow a 4th for hard cases.
    key_to_item = {i['key']: i for i in items}
    seed_groups = [
        ["CO2", "Glucose", "Acids"],
        ["DO", "TL_PCT"],
        ["CDW", "OD", "Protein"],
    ]

    groups = []
    used = set()
    for keys in seed_groups:
        grp = [key_to_item[k] for k in keys if k in key_to_item]
        if grp:
            groups.append(grp)
            used.update(i['key'] for i in grp)

    leftovers = [i for i in items if i['key'] not in used]

    def _group_stats(group):
        p95_vals = [i['p95_val'] for i in group]
        return max(p95_vals), min(p95_vals)

    def _group_ratio(group):
        g_max, g_min = _group_stats(group)
        return g_max / max(g_min, 1e-9)

    # Assign any unexpected leftover series to the closest existing group.
    for item in leftovers:
        if not groups:
            groups.append([item])
            continue
        best_idx = 0
        best_score = -np.inf
        for gi, group in enumerate(groups):
            g_max, _ = _group_stats(group)
            closeness = -abs(np.log10(max(g_max, 1e-9)) - np.log10(max(item['p95_val'], 1e-9)))
            if closeness > best_score:
                best_score = closeness
                best_idx = gi
        groups[best_idx].append(item)

    # Split strong outliers away from overcrowded groups.
    changed = True
    while changed:
        changed = False
        for gi, group in enumerate(list(groups)):
            if len(group) <= 1:
                continue
            if _group_ratio(group) <= _SPLIT_RATIO:
                continue

            p95_vals = np.array([it['p95_val'] for it in group], dtype=float)
            center = float(np.median(np.log10(np.maximum(p95_vals, 1e-9))))
            dists = np.abs(np.log10(np.maximum(p95_vals, 1e-9)) - center)
            outlier_idx = int(np.argmax(dists))
            outlier = group.pop(outlier_idx)

            # Try fitting the outlier into another existing group first.
            target_idx = None
            best_ratio = np.inf
            for gj, other in enumerate(groups):
                if gj == gi:
                    continue
                test_group = other + [outlier]
                ratio = _group_ratio(test_group)
                if ratio <= _SPLIT_RATIO and ratio < best_ratio:
                    best_ratio = ratio
                    target_idx = gj

            if target_idx is not None:
                groups[target_idx].append(outlier)
            elif len(groups) < _HARD_MAX_AXES:
                groups.append([outlier])
            else:
                # Hard cap reached: place where mismatch is smallest.
                fallback_idx = None
                fallback_ratio = np.inf
                for gj, other in enumerate(groups):
                    if gj == gi:
                        continue
                    ratio = _group_ratio(other + [outlier])
                    if ratio < fallback_ratio:
                        fallback_ratio = ratio
                        fallback_idx = gj
                if fallback_idx is None:
                    group.append(outlier)
                else:
                    groups[fallback_idx].append(outlier)

            # remove emptied groups
            groups = [g for g in groups if g]
            changed = True
            break

    # Prefer <=3 axes by merging the most compatible pair, unless that would
    # create a very poor scale match.
    while len(groups) > _SOFT_MAX_AXES:
        best_pair = (0, 1)
        best_ratio = np.inf
        for i in range(len(groups)):
            for j in range(i + 1, len(groups)):
                ratio = _group_ratio(groups[i] + groups[j])
                if ratio < best_ratio:
                    best_ratio = ratio
                    best_pair = (i, j)

        # If even the best merge is too mismatched, keep the extra axis.
        if best_ratio > _SPLIT_RATIO:
            break

        i, j = best_pair
        groups[i].extend(groups[j])
        del groups[j]

    # ── Build figure ──────────────────────────────────────────────────────────
    fig, ax1 = plt.subplots(figsize=(18, 8))
    ax1.set_xlabel("Time after inoculation (hours)", fontsize=12, fontweight='bold')
    _add_foaming(ax1, foam_h)
    _add_antifoam(ax1, antifoam_hrs)

    twin_axes = []
    offset = 0

    for gi, group in enumerate(groups):
        combined_label = ' / '.join(i['label'] for i in group)
        tick_color = group[0]['tick_color']

        if gi == 0:
            ax = ax1
        else:
            ax = ax1.twinx()
            ax.spines['right'].set_position(('outward', offset))
            offset += 65

        ax.set_ylabel(combined_label, fontsize=11, fontweight='bold', color=tick_color)
        ax.tick_params(axis='y', labelcolor=tick_color)

        for item in group:
            for p in item['plots']:
                _plot(ax, p['lines'], p['colors'], p['markers'],
                      linestyle=p['ls'], lw=p['lw'])

        twin_axes.append(ax)

    lines, labels = _merged_legend(twin_axes)
    fig.legend(lines, labels, fontsize=8, loc='upper center',
               bbox_to_anchor=(0.5, 0.955), ncol=3,
               framealpha=0.9, edgecolor='grey')

    ax1.xaxis.set_major_locator(MultipleLocator(2))
    ax1.xaxis.set_minor_locator(MultipleLocator(1))

    title = input("\nTitle for single combined plot [Fermentation overview (combined)]: ").strip() \
            or "Fermentation overview (combined)"
    fig.suptitle(title, fontsize=14, fontweight='bold', y=0.985)
    fig.tight_layout(rect=[0, 0, 1, 0.88])
    return fig


def build_figure(cpr_lines, do_lines, cell_data, metab_data, prot_lines,
                 foam_h=None, antifoam_hrs=None, show_grid=False):
    prot_scaled = _scale_protein(prot_lines)
    glucose_lines = metab_data.get("Glucose", [])
    acid_lines    = metab_data.get("Acetic", [])

    has_gas   = bool(cpr_lines or do_lines)
    has_cell  = bool(cell_data["OD"] or cell_data["CDW"] or
                     cell_data["FF_CDW"] or cell_data["TL"] or
                     cell_data["TL_PCT"] or prot_scaled)
    has_metab = bool(glucose_lines or acid_lines)

    panels = [h for h in [has_gas, has_cell, has_metab] if h]
    n = len(panels)
    if n == 0:
        print("\nNo data to plot.")
        return None

    fig, axes = plt.subplots(n, 1, figsize=(14, 5 * n), sharex=True)
    if n == 1:
        axes = [axes]
    ax_iter = iter(axes)
    legend_axes = []

    def _panel_grid(ax):
        if show_grid:
            ax.grid(True, which='major', alpha=0.15, linewidth=0.6)
        else:
            ax.grid(False)

    # ── Panel 1: CO₂ + DO ────────────────────────────────────────────────
    if has_gas:
        ax = next(ax_iter)
        ax.set_ylabel("CO\u2082 (mmol/L\u00b7h)", fontsize=11, fontweight='bold', color=_C_CPR)
        ax.tick_params(axis='y', labelcolor=_C_CPR)
        _plot(ax, cpr_lines, _C_CONT, linestyle='-', lw=1.5)
        _panel_grid(ax)
        _add_foaming(ax, foam_h)
        _add_antifoam(ax, antifoam_hrs)

        twin_axes = [ax]
        if do_lines:
            ax_do = ax.twinx()
            ax_do.set_ylabel("DO (%)", fontsize=11, fontweight='bold', color=_C_DO)
            ax_do.tick_params(axis='y', labelcolor=_C_DO)
            _plot(ax_do, do_lines, [_C_DO], linestyle='--', lw=1.2)
            twin_axes.append(ax_do)
        legend_axes.extend(twin_axes)

    # ── Panel 2: Cell growth ──────────────────────────────────────────────
    if has_cell:
        ax = next(ax_iter)
        gl_lines = cell_data["CDW"]
        gl_label = _gl_label(cell_data, prot_scaled)

        ax.set_ylabel(gl_label, fontsize=11, fontweight='bold', color=_C_CDW)
        ax.tick_params(axis='y', labelcolor=_C_CDW)
        _plot(ax, gl_lines,    [_C_CDW], _MARKERS, linestyle='-')
        _plot(ax, prot_scaled, [_C_PROT], _MARKERS, linestyle='-.')
        _panel_grid(ax)
        _add_foaming(ax, foam_h)
        _add_antifoam(ax, antifoam_hrs)

        twin_axes = [ax]
        if cell_data["OD"]:
            ax_od = ax.twinx()
            ax_od.set_ylabel("OD\u2086\u2080\u2080", fontsize=11, fontweight='bold', color=_C_OD)
            ax_od.tick_params(axis='y', labelcolor=_C_OD)
            _plot(ax_od, cell_data["OD"], [_C_OD], _MARKERS, linestyle='--')
            twin_axes.append(ax_od)

        if cell_data["TL_PCT"]:
            ax_tl = ax.twinx()
            ax_tl.spines['right'].set_position(('outward', 65))
            ax_tl.set_ylabel("TL (%)", fontsize=11, fontweight='bold', color=_C_TL)
            ax_tl.tick_params(axis='y', labelcolor=_C_TL)
            _plot(ax_tl, cell_data["TL_PCT"], [_C_TL], _MARKERS, linestyle=':')
            twin_axes.append(ax_tl)
        legend_axes.extend(twin_axes)

    # ── Panel 3: Metabolites — glucose on left, acids on right ───────────
    if has_metab:
        ax = next(ax_iter)
        ax.set_ylabel("Glucose (g/L)", fontsize=11, fontweight='bold', color=_C_GLUC)
        ax.tick_params(axis='y', labelcolor=_C_GLUC)
        _plot(ax, glucose_lines, [_C_GLUC], _MARKERS, linestyle='-')
        _panel_grid(ax)
        _add_foaming(ax, foam_h)
        _add_antifoam(ax, antifoam_hrs)

        twin_axes = [ax]
        if acid_lines:
            ax_ac = ax.twinx()
            ax_ac.set_ylabel("Acetic acid (g/L)", fontsize=11,
                             fontweight='bold', color=_C_ACET)
            ax_ac.tick_params(axis='y', labelcolor=_C_ACET)
            _plot(ax_ac, metab_data.get("Acetic", []), [_C_ACET], _MARKERS, linestyle='-')
            twin_axes.append(ax_ac)
        legend_axes.extend(twin_axes)

    axes[-1].set_xlabel("Time after inoculation (hours)", fontsize=12, fontweight='bold')
    axes[-1].xaxis.set_major_locator(MultipleLocator(2))
    axes[-1].xaxis.set_minor_locator(MultipleLocator(1))

    lines, labels = _merged_legend(legend_axes)
    if lines:
        fig.legend(lines, labels, fontsize=8, loc='upper center',
                   bbox_to_anchor=(0.5, 0.955), ncol=4,
                   framealpha=0.9, edgecolor='grey')

    title = input("\nPlot title [Fermentation overview]: ").strip() or "Fermentation overview"
    fig.suptitle(title, fontsize=14, fontweight='bold')
    fig.tight_layout(rect=[0, 0, 1, 0.9])
    return fig


# ═══════════════════════════════════════════════════════════════════════════
# Main
# ═══════════════════════════════════════════════════════════════════════════

def main():
    try:
        print("\n" + "="*60)
        print("FERMENTATION OVERVIEW PLOTTER")
        print("="*60)

        # ── organism selection ───────────────────────────────────────────────────
        print("\n" + "="*60)
        print("ORGANISM SELECTION")
        print("="*60)
        print("Select organism:")
        print("  1. Aurantiochytrium limacinum (A. limacinum)")
        print("  2. Zobellia galactanivorans (Z. galactanivorans)")
        print("  3. Other (enter custom CDW carbon fraction)")
        org_choice = input("Choice [1]: ").strip() or "1"
        if org_choice == "2":
            organism = "Z_galactanivorans"
        elif org_choice == "3":
            organism = "other"
        else:
            organism = "A_limacinum"
        custom_c_frac = 0.488
        if organism == "other":
            raw_cf = input("  CDW carbon fraction (e.g. 0.488): ").strip()
            try:
                custom_c_frac = float(raw_cf.replace(",", "."))
            except ValueError:
                print("  Could not parse — using 0.488.")
        c_frac_cdw = _cdw_carbon_frac(organism, custom_c_frac)
        print(f"  Organism  : {organism}")
        print(f"  CDW C-frac: {c_frac_cdw:.4f}")

        # ── yeast extract carbon contribution ──────────────────────────────
        ye_params = None
        if ask_yes("Include yeast extract (YE) carbon contribution to C_in?",
                   default=False):
            default_cf_ye = 0.40 if organism == "A_limacinum" else 0.41
            default_util  = 0.60 if organism == "A_limacinum" else 0.80
            raw_ye_conc  = input("  YE initial concentration (g/L): ").strip()
            raw_ye_cf    = input(f"  YE carbon fraction [{default_cf_ye}]: ").strip() or str(default_cf_ye)
            raw_ye_util  = input(f"  Fraction of YE utilized [{default_util}]: ").strip() or str(default_util)
            try:
                ye_params = {
                    "conc":        float(raw_ye_conc.replace(",", ".")),
                    "c_frac":      float(raw_ye_cf.replace(",", ".")),
                    "utilization": float(raw_ye_util.replace(",", ".")),
                }
                print(f"  YE C_in = {ye_params['conc']:.3f} × {ye_params['c_frac']:.3f}"
                      f" × {ye_params['utilization']:.2f}"
                      f" = {ye_params['conc']*ye_params['c_frac']*ye_params['utilization']:.4f} g C/L")
            except ValueError:
                print("  Could not parse YE parameters — YE contribution skipped.")
                ye_params = None

        # ── inoculation / end times ───────────────────────────────────────
        inoc_str = input("Inoculation time (e.g. 28.10.2025 22:00): ").strip()
        inoc_ts = pd.to_datetime(inoc_str.replace(",", "."), dayfirst=True, errors="coerce")
        if pd.isna(inoc_ts):
            inoc_ts = pd.to_datetime(inoc_str, errors="coerce")
        if pd.isna(inoc_ts):
            raise RuntimeError(f"Could not parse inoculation time: '{inoc_str}'")

        end_str = input("Fermentation end time (leave blank for no cutoff): ").strip()
        end_ts = None
        if end_str:
            end_ts = pd.to_datetime(end_str.replace(",", "."), dayfirst=True, errors="coerce")
            if pd.isna(end_ts):
                end_ts = pd.to_datetime(end_str, errors="coerce")
            if pd.isna(end_ts):
                print("  Could not parse end time — no cutoff applied.")
                end_ts = None

        # ── data selection ────────────────────────────────────────────────
        print("\n" + "="*60)
        print("DATA SELECTION  (answer y/n for each)")
        print("="*60)

        cpr_lines = []
        do_lines  = []
        cell_data = {"OD": [], "CDW": [], "FF_CDW": [], "TL": [], "TL_PCT": []}
        metab_data = {}
        prot_lines = []

        if ask_yes("Include CPR data (CO₂ production rate, mmol/L·h)?"):
            p = pick_file("Select CPR CSV  (output of CPR_calculator.py)")
            if p and p.exists():
                print(f"  Reading: {p.name}")
                cpr_lines = read_cpr(p, inoc_ts, end_ts)
            else:
                print("  No file selected — skipping CPR.")

        if ask_yes("Include DO data (dissolved oxygen, % from BioXpert)?"):
            p = pick_file("Select BioXpert DO CSV  (run timestamp converter first)")
            if p and p.exists():
                print(f"  Reading: {p.name}")
                do_lines = read_do(p, inoc_ts, end_ts)
            else:
                print("  No file selected — skipping DO.")

        if ask_yes("Include cell data (OD600, CDW, FF_CDW, TL)?"):
            p = pick_file("Select cell data CSV  (OD / CDW / FF_CDW / TL columns)")
            if p and p.exists():
                print(f"  Reading: {p.name}")
                cell_data = read_cell_data(p, inoc_ts, end_ts)
            else:
                print("  No file selected — skipping cell data.")

        if ask_yes("Include metabolite data (Glucose, Acetic acid)?"):
            p = pick_file("Select metabolites CSV")
            if p and p.exists():
                print(f"  Reading: {p.name}")
                metab_data = read_metabolites(p, inoc_ts, end_ts)
            else:
                print("  No file selected — skipping metabolites.")

        if ask_yes("Include protein data?"):
            p = pick_file("Select protein CSV")
            if p and p.exists():
                print(f"  Reading: {p.name}")
                prot_lines = read_protein(p, inoc_ts, end_ts)
            else:
                print("  No file selected — skipping protein.")

        # ── foaming event ─────────────────────────────────────────────────
        foam_h = None
        if ask_yes("Mark a foaming event on the plot?", default=False):
            foam_str = input("  Foaming event time (hours after inoculation): ").strip()
            try:
                foam_h = float(foam_str)
            except ValueError:
                print("  Could not parse — foaming marker skipped.")

        # ── antifoam additions ────────────────────────────────────────────
        antifoam_hrs = []
        if ask_yes("Mark antifoam addition(s) on the plot?", default=False):
            print("  Enter each antifoam time (hours after inoculation).")
            print("  Press Enter on a blank line when done.")
            while True:
                t_str = input("  Antifoam time: ").strip()
                if not t_str:
                    break
                try:
                    antifoam_hrs.append(float(t_str))
                except ValueError:
                    print(f"  Could not parse '{t_str}' — skipped.")
            print(f"  {len(antifoam_hrs)} antifoam time(s) recorded.")

        # ── growth kinetics ───────────────────────────────────────────────
        if cell_data["CDW"] and ask_yes("Compute growth kinetics (μ, Yx/s, Qs"
                                        + (", Ylipid/s, qlipid" if cell_data["TL"] else "")
                                        + ")?"):
            phases = ask_phases()
            kin_rows = compute_kinetics(
                cell_data, metab_data, cpr_lines, prot_lines, phases,
                organism=organism, c_frac_cdw=c_frac_cdw,
                ye_params=ye_params)
            save_kinetics_csv(kin_rows)

        # ── plot ──────────────────────────────────────────────────────────
        args = (cpr_lines, do_lines, cell_data, metab_data, prot_lines,
                foam_h, antifoam_hrs)

        fig_single = build_single_figure(*args)
        fig_panels = build_figure(*args)

        if fig_single is None and fig_panels is None:
            return

        def save_prompt(fig, default_name):
            if fig is None:
                return
            root = tk.Tk(); root.withdraw()
            root.lift(); root.attributes("-topmost", True); root.update()
            if messagebox.askyesno("Save figure", f"Save as '{default_name}'?", parent=root):
                root.destroy()
                out = input(f"Output filename [{default_name}]: ").strip() or default_name
                fig.savefig(out, dpi=300, bbox_inches="tight")
                print(f"Saved: {out}")
            else:
                root.destroy()

        save_prompt(fig_single, "Fermentation_overview_combined.png")
        save_prompt(fig_panels, "Fermentation_overview_panels.png")

        plt.show()

    except Exception as e:
        try:
            messagebox.showerror("Error", str(e))
        except Exception:
            pass
        print(f"\nError: {e}")
        traceback.print_exc()


if __name__ == "__main__":
    main()
