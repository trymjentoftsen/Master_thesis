#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Kinetic_calculations.py — Fermentation kinetics calculator
-----------------------------------------------------------
Reads a single CSV file containing all cultivation data and computes
per-phase kinetic parameters:

    μ (h⁻¹), Yx/s, Qs, Ylipid/s, qlipid,
    C_biomass, C_CO2, C_lipids, carbon recovery (%)

Usage: run the script and follow the prompts.
"""

import pathlib as pl
import traceback

import numpy as np
import pandas as pd
import tkinter as tk
from tkinter import filedialog, messagebox


# ═══════════════════════════════════════════════════════════════════════════
# Constants
# ═══════════════════════════════════════════════════════════════════════════

_M_C = 12.011
_C_FRAC_GLUCOSE = 6 * _M_C / 180.16                     # ≈ 0.400 g C/g glucose
_C_FRAC_CDW_GENERAL = _M_C / (_M_C + 1.8*1.008 + 0.5*15.999 + 0.2*14.007)  # ≈ 0.488 (CH1.8O0.5N0.2)
_C_FRAC_CDW_ALIM    = 12.011 / 21.050                   # ≈ 0.571 (CH1.88O0.38N0.06S0.007, Sirirak et al. 2020)
_C_FRAC_LIPID   = 0.77                                  # g C/g TL (triacylglycerols)
_C_FRAC_ACETIC  = 2 * _M_C / 60.052                     # ≈ 0.400 g C/g acetic acid
_C_FRAC_PROTEIN = 0.53                                  # g C/g protein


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
    df = pd.read_csv(path, sep=None, engine="python", low_memory=False)
    df.columns = [c.strip() for c in df.columns]
    return df


# ═══════════════════════════════════════════════════════════════════════════
# Time parsing
# ═══════════════════════════════════════════════════════════════════════════

_TS_FMTS = [
    "%Y.%m.%d %H:%M:%S,%f", "%Y.%m.%d %H:%M:%S", "%Y.%m.%d %H:%M",
    "%d.%m.%Y %H:%M:%S,%f", "%d.%m.%Y %H:%M:%S", "%d.%m.%Y %H:%M",
    "%Y-%m-%d %H:%M:%S",    "%Y-%m-%d %H:%M",
]


def parse_dt(series: pd.Series) -> pd.Series:
    s = series.astype(str).str.strip()
    for fmt in _TS_FMTS:
        dt = pd.to_datetime(s, format=fmt, errors="coerce")
        if dt.notna().sum() >= max(1, len(s) * 0.5):
            return dt
    return pd.to_datetime(s.str.replace(",", ".", regex=False), errors="coerce")


def _is_time_only(series: pd.Series) -> bool:
    import re
    sample = series.dropna().astype(str).head(5)
    return all(re.fullmatch(r'\d{1,2}:\d{2}', v.strip()) for v in sample if v.strip())


def _time_only_to_dt(series: pd.Series, inoc_ts: pd.Timestamp) -> pd.Series:
    base_date = inoc_ts.normalize()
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


def find_time_col(df: pd.DataFrame) -> str | None:
    # Prefer a numeric "hours after inoculation" column if present
    for c in df.columns:
        if "hours" in c.lower() and "inoc" in c.lower():
            return c
    # Fall back to any column whose values are already numeric hours
    for c in df.columns:
        numeric = pd.to_numeric(df[c], errors="coerce")
        if numeric.notna().sum() >= max(1, len(df) * 0.8) and numeric.min() >= 0:
            return c
    # Fall back to datetime columns
    for c in df.columns:
        cl = c.lower().replace("&", "").replace(" ", "").replace("_", "")
        if cl in ("time", "timedate", "datetime", "date"):
            return c
    for c in df.columns:
        sample = df[c].dropna().head(5)
        if sample.empty:
            continue
        if parse_dt(sample).notna().sum() >= 3:
            return c
    return None


def to_hours(df: pd.DataFrame, time_col: str,
             inoc_ts: pd.Timestamp | None) -> pd.Series:
    """
    Convert time column to hours after inoculation.
    If the column already contains numeric hours, return as-is.
    """
    raw = df[time_col]
    numeric = pd.to_numeric(raw, errors="coerce")
    if numeric.notna().sum() >= max(1, len(raw) * 0.8):
        return numeric

    if inoc_ts is None:
        raise RuntimeError("Inoculation timestamp required to convert datetime column to hours.")

    if _is_time_only(raw):
        dt = _time_only_to_dt(raw, inoc_ts)
    else:
        dt = parse_dt(raw.astype(str))

    return (dt - inoc_ts).dt.total_seconds() / 3600.0


def _extract(df: pd.DataFrame, col: str, hrs: pd.Series) -> tuple[np.ndarray, np.ndarray]:
    raw = df[col].astype(str).str.replace(",", ".", regex=False).str.replace("%", "", regex=False)
    y = pd.to_numeric(raw, errors="coerce")
    mask = hrs.notna() & y.notna() & (hrs >= 0)
    return hrs[mask].values, y[mask].values


# ═══════════════════════════════════════════════════════════════════════════
# Column detection from a single file
# ═══════════════════════════════════════════════════════════════════════════

def detect_columns(df: pd.DataFrame) -> dict:
    """
    Auto-detect which columns contain which data type.
    Returns dict with keys: OD, CDW, FF_CDW, TL, TL_PCT, Glucose, Acetic, CPR, Protein
    Each value is a list of matching column names.
    """
    cols = df.columns.tolist()

    od_cols     = [c for c in cols if c.lower().startswith("od") or c.upper().startswith("OD ")]
    ff_cols     = [c for c in cols if ("ff" in c.lower() or "fat" in c.lower()) and "g/l" in c.lower()]
    tl_pct_cols = [c for c in cols if ("tl" in c.lower() or "total lip" in c.lower()) and "%" in c]
    tl_cols     = [c for c in cols
                   if ("tl" in c.lower() or "total lip" in c.lower())
                   and "g/l" in c.lower() and c not in tl_pct_cols]
    cdw_cols    = [c for c in cols
                   if "g/l" in c.lower()
                   and c not in ff_cols and c not in tl_cols
                   and not c.lower().startswith("od")
                   and "protein" not in c.lower()
                   and "glucose" not in c.lower()
                   and "acet" not in c.lower()]
    gluc_cols   = [c for c in cols if "glucose" in c.lower() and "rt" not in c.lower()]
    cpr_cols    = [c for c in cols if "cpr" in c.lower() or "co2" in c.lower()]

    return {
        "OD": od_cols, "CDW": cdw_cols, "FF_CDW": ff_cols,
        "TL": tl_cols, "TL_PCT": tl_pct_cols,
        "Glucose": gluc_cols, "CPR": cpr_cols,
    }


def confirm_columns(detected: dict, df: pd.DataFrame) -> dict:
    """
    Show detected columns to the user and allow corrections.
    Returns confirmed mapping: same structure as detected.
    """
    all_cols = df.columns.tolist()
    print("\n── Detected columns ─────────────────────────────────────────────")
    for key, cols in detected.items():
        print(f"  {key:<10}: {cols if cols else '(none)'}")

    print("\nAll columns in file:", all_cols)

    if not ask_yes("\nAre the detected columns correct?"):
        print("\nFor each data type, enter the column name(s) to use, comma-separated.")
        print("Press Enter to keep the current detection.")
        for key in detected:
            current = ", ".join(detected[key]) if detected[key] else "(none)"
            raw = input(f"  {key} [{current}]: ").strip()
            if raw:
                names = [n.strip() for n in raw.split(",") if n.strip() in all_cols]
                if names:
                    detected[key] = names
                else:
                    print(f"    None of those found in file — keeping {current}")

    return detected


# ═══════════════════════════════════════════════════════════════════════════
# Kinetics helpers (copied from Graph_CO2_and_glucose.py)
# ═══════════════════════════════════════════════════════════════════════════

def _cdw_carbon_frac(organism: str, custom: float = 0.488) -> float:
    if organism == "A_limacinum":
        return _C_FRAC_CDW_ALIM
    elif organism == "Z_galactanivorans":
        return _C_FRAC_CDW_GENERAL
    else:
        return custom


def _twopoint_mu(x: np.ndarray, y: np.ndarray) -> float:
    mask = y > 0
    xv, yv = x[mask], y[mask]
    if len(xv) < 2:
        return float("nan")
    dt = float(xv[-1] - xv[0])
    if dt == 0:
        return float("nan")
    return float((np.log(yv[-1]) - np.log(yv[0])) / dt)


def _interpolate_cpr(x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    print("\n  CPR data loaded for integration.")
    if not ask_yes("  Apply linear interpolation over a disruption period before integration?",
                   default=False):
        return x, y

    x_clean = x.copy().astype(float)
    y_clean = y.copy().astype(float)

    while True:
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
            print(f"    Interpolated {int(in_window.sum())} points between {t_start:.3f} h and {t_end:.3f} h.")
        else:
            print("    Not enough valid points outside window to interpolate.")

        if not ask_yes("  Add another interpolation window?", default=False):
            break

    return x_clean, y_clean


# ═══════════════════════════════════════════════════════════════════════════
# Phase input
# ═══════════════════════════════════════════════════════════════════════════

def ask_phases() -> list:
    print("\n  Define fermentation phases (hours after inoculation).")
    print("  Enter the exact start and end for each phase.")
    print("  Leave the END blank to skip that phase.\n")

    phases = []
    t_cursor = 0.0

    for phase_name in ("Lag", "Exponential", "Stationary"):
        print(f"  {phase_name} phase:")
        raw_s = input(f"    Start (h) [{t_cursor:.4g}]: ").strip()
        try:
            t_start = float(raw_s) if raw_s else t_cursor
        except ValueError:
            print(f"    Could not parse — {phase_name} phase skipped.\n")
            continue

        if phase_name == "Stationary":
            raw_e = input("    End (h, blank = end of data): ").strip()
            t_end = float(raw_e) if raw_e else None
        else:
            raw_e = input("    End (h, blank = skip): ").strip()
            if not raw_e:
                print(f"    {phase_name} phase skipped.\n")
                continue
            try:
                t_end = float(raw_e)
            except ValueError:
                print(f"    Could not parse — {phase_name} phase skipped.\n")
                continue

        phases.append((phase_name, t_start, t_end))
        t_cursor = t_end if t_end is not None else t_cursor
        print()

    return phases


# ═══════════════════════════════════════════════════════════════════════════
# Kinetics computation (adapted from Graph_CO2_and_glucose.py)
# ═══════════════════════════════════════════════════════════════════════════

def compute_kinetics(series: dict, phases: list,
                     organism: str = "other",
                     c_frac_cdw: float = 0.488,
                     ye_params: dict | None = None) -> list:
    """
    series keys: OD, CDW, FF_CDW, TL, Glucose, Acetic, CPR, Protein
    Each value is (x_hours, y_values) or None.
    """

    def _get(key):
        v = series.get(key)
        if v is None or len(v[0]) == 0:
            return None, None
        idx = np.argsort(v[0])
        return v[0][idx], v[1][idx]

    x_od,   y_od   = _get("OD")
    x_cdw,  y_cdw  = _get("CDW")
    x_ff,   y_ff   = _get("FF_CDW")
    x_tl,   y_tl   = _get("TL")
    x_g,    y_g    = _get("Glucose")
    x_cpr,  y_cpr  = _get("CPR")

    has_tl = x_tl is not None

    def _overall_end(*arrays):
        vals = [float(np.max(a)) for a in arrays if a is not None and len(a)]
        return max(vals) if vals else float("nan")

    overall_end = _overall_end(x_od, x_cdw, x_ff, x_tl, x_g, x_cpr)

    rows = []

    for phase_name, t_start, t_end in phases:
        t_hi = t_end if t_end is not None else overall_end
        if not np.isfinite(t_hi) and x_cdw is not None:
            t_hi = float(x_cdw.max())
        phase_duration = t_hi - t_start

        row = {
            "Phase":       phase_name,
            "t_start (h)": t_start,
            "t_end (h)":   t_end if t_end is not None else "",
        }
        notes = []

        # ── CDW ───────────────────────────────────────────────────────────
        cdw_ok = False
        if x_cdw is not None:
            mask = (x_cdw >= t_start) & (x_cdw <= t_hi)
            x_p, y_p = x_cdw[mask], y_cdw[mask]
            row["n_CDW_points"] = int(mask.sum())
            if len(x_p) >= 2:
                cdw_ok = True
                row["CDW_start (g/L)"] = round(float(y_p[0]),  3)
                row["CDW_end (g/L)"]   = round(float(y_p[-1]), 3)
                row["ΔCDW (g/L)"]      = round(float(y_p[-1] - y_p[0]), 3)
            else:
                notes.append("< 2 CDW points in phase")

        # ── μ from OD ─────────────────────────────────────────────────────
        if x_od is not None:
            od_mask = (x_od >= t_start) & (x_od <= t_hi)
            x_od_p, y_od_p = x_od[od_mask], y_od[od_mask]
            row["n_OD_points"] = int(od_mask.sum())
            if od_mask.sum() >= 2:
                mu = _twopoint_mu(x_od_p, y_od_p)
                row["OD_start"]    = round(float(y_od_p[0]),  3)
                row["OD_end"]      = round(float(y_od_p[-1]), 3)
                row["t1_used (h)"] = round(float(x_od_p[0]),  4)
                row["t2_used (h)"] = round(float(x_od_p[-1]), 4)
                row["μ (h⁻¹)"]    = round(mu, 4) if np.isfinite(mu) else ""
            else:
                notes.append("< 2 OD points — μ not computed")

        # ── Glucose yields ────────────────────────────────────────────────
        if x_g is not None and x_g.min() <= t_start and x_g.max() >= t_hi:
            g_s = float(np.interp(t_start, x_g, y_g))
            g_e = float(np.interp(t_hi,    x_g, y_g))
            delta_S = g_s - g_e
            row["Glucose_start (g/L)"]    = round(g_s, 3)
            row["Glucose_end (g/L)"]      = round(g_e, 3)
            row["ΔGlucose_consumed (g/L)"] = round(delta_S, 3)
            if phase_duration > 0:
                row["r_s (g/L/h)"] = round(delta_S / phase_duration, 4)
            if delta_S > 0 and cdw_ok:
                delta_X = float(y_p[-1] - y_p[0])
                row["Yx/s (g CDW/g gluc)"] = round(delta_X / delta_S, 4)
                if organism == "A_limacinum":
                    if x_ff is not None and x_ff.min() <= t_start and x_ff.max() >= t_hi:
                        ff_s = float(np.interp(t_start, x_ff, y_ff))
                        ff_e = float(np.interp(t_hi,    x_ff, y_ff))
                        delta_FF = ff_e - ff_s
                        if delta_FF > 0 and phase_duration > 0:
                            row["Qs (g gluc/g FFCDW/h)"] = round(delta_S / (delta_FF * phase_duration), 4)
                else:
                    if delta_X > 0 and phase_duration > 0:
                        row["Qs (g gluc/g CDW/h)"] = round(delta_S / (delta_X * phase_duration), 4)

        # ── Lipid metrics ─────────────────────────────────────────────────
        if has_tl and cdw_ok and x_tl.min() <= t_start and x_tl.max() >= t_hi:
            tl_s = float(np.interp(t_start, x_tl, y_tl))
            tl_e = float(np.interp(t_hi,    x_tl, y_tl))
            delta_TL = tl_e - tl_s
            row["TL_start (g/L)"]       = round(tl_s, 3)
            row["TL_end (g/L)"]         = round(tl_e, 3)
            row["ΔTL (g/L)"]            = round(delta_TL, 3)
            row["Lipid_content_end (%)"] = round(tl_e / float(y_p[-1]) * 100, 2) if y_p[-1] > 0 else ""
            delta_S_lip = row.get("ΔGlucose_consumed (g/L)")
            if isinstance(delta_S_lip, float) and delta_S_lip > 0:
                row["Ylipid/s (g TL/g gluc)"] = round(delta_TL / delta_S_lip, 4)
            dt2 = float(x_p[-1] - x_p[0])
            if organism == "A_limacinum" and x_ff is not None and x_ff.min() <= t_start and x_ff.max() >= t_hi:
                ff_s2 = float(np.interp(t_start, x_ff, y_ff))
                ff_e2 = float(np.interp(t_hi,    x_ff, y_ff))
                avg_ff2 = (ff_s2 + ff_e2) / 2
                if avg_ff2 > 0 and dt2 > 0:
                    row["qlipid (g TL/g FFCDW/h)"] = round((delta_TL / dt2) / avg_ff2, 4)

        # ── CO₂ → C_CO₂ ──────────────────────────────────────────────────
        c_co2 = float("nan")
        if x_cpr is not None:
            cpr_mask = (x_cpr >= t_start) & (x_cpr <= t_hi)
            if cpr_mask.sum() >= 2:
                c_co2 = float(np.trapezoid(y_cpr[cpr_mask], x_cpr[cpr_mask])) * _M_C / 1000.0
                row["C_CO2 (g C/L)"] = round(c_co2, 4)

        # ── C_biomass ─────────────────────────────────────────────────────
        c_biomass = float("nan")
        if cdw_ok:
            c_biomass = float(y_p[-1] - y_p[0]) * c_frac_cdw
            row["C_biomass (g C/L)"] = round(c_biomass, 4)

        # ── C_lipids ──────────────────────────────────────────────────────
        c_lipids = float("nan")
        if has_tl and cdw_ok and isinstance(row.get("ΔTL (g/L)"), float):
            c_lipids = row["ΔTL (g/L)"] * _C_FRAC_LIPID
            row["C_lipids (g C/L)"] = round(c_lipids, 4)

        # ── C_in from glucose ─────────────────────────────────────────────
        delta_s = row.get("ΔGlucose_consumed (g/L)")
        c_in = float("nan")
        if isinstance(delta_s, float) and delta_s > 0:
            c_in = delta_s * _C_FRAC_GLUCOSE
            row["C_in from glucose (g C/L)"] = round(c_in, 4)

        # ── C_in from yeast extract ───────────────────────────────────────
        c_in_ye = 0.0
        if ye_params is not None:
            c_in_ye = ye_params["conc"] * ye_params["c_frac"] * ye_params["utilization"]
            row["C_in from YE (g C/L)"] = round(c_in_ye, 4)

        # ── Carbon recovery ───────────────────────────────────────────────
        c_out_parts = [v for v in [
            c_co2     if np.isfinite(c_co2)     else None,
            c_biomass if np.isfinite(c_biomass) else None,
            c_lipids  if np.isfinite(c_lipids)  else None,
        ] if v is not None]
        if c_out_parts:
            c_out = sum(c_out_parts)
            row["C_out_total (g C/L)"] = round(c_out, 4)
            c_in_total = (c_in if np.isfinite(c_in) else 0.0) + c_in_ye
            if c_in_total > 0:
                row["C_in total (g C/L)"]  = round(c_in_total, 4)
                row["Carbon Recovery (%)"] = round(c_out / c_in_total * 100, 2)

        if notes:
            row["Note"] = "; ".join(notes)

        rows.append(row)

    return rows


# ═══════════════════════════════════════════════════════════════════════════
# Save
# ═══════════════════════════════════════════════════════════════════════════

def save_results(rows: list) -> None:
    if not rows:
        print("  No results to save.")
        return

    df = pd.DataFrame(rows)
    print("\n── Kinetics per phase ──────────────────────────────────────────")
    print(df.to_string(index=False))
    print("─" * 70)

    if ask_yes("\nSave results as CSV?"):
        default = "Kinetic_results.csv"
        out = input(f"  Output filename [{default}]: ").strip() or default
        df.to_csv(out, index=False, sep=";", decimal=",", encoding="utf-8-sig")
        print(f"  Saved: {out}")


# ═══════════════════════════════════════════════════════════════════════════
# Main
# ═══════════════════════════════════════════════════════════════════════════

def main():
    try:
        print("\n" + "="*60)
        print("FERMENTATION KINETICS CALCULATOR")
        print("="*60)

        # ── Load data file ────────────────────────────────────────────────
        print("\nSelect the CSV file containing your cultivation data.")
        p = pick_file("Select cultivation data CSV")
        if p is None or not p.exists():
            print("No file selected — exiting.")
            return

        print(f"  Reading: {p.name}")
        df = read_flex(p)
        print(f"  Columns found: {df.columns.tolist()}")

        # ── Time column ───────────────────────────────────────────────────
        tc = find_time_col(df)
        if tc is None:
            print(f"\nAvailable columns: {df.columns.tolist()}")
            tc = input("  Which column contains time? ").strip()

        print(f"  Time column: '{tc}'")

        # Check if the time column is already numeric hours
        numeric_check = pd.to_numeric(df[tc], errors="coerce")
        is_numeric_hours = numeric_check.notna().sum() >= max(1, len(df) * 0.8)

        inoc_ts = None
        if not is_numeric_hours:
            inoc_str = input("  Inoculation time (e.g. 28.10.2025 22:00): ").strip()
            inoc_ts = pd.to_datetime(inoc_str.replace(",", "."), dayfirst=True, errors="coerce")
            if pd.isna(inoc_ts):
                inoc_ts = pd.to_datetime(inoc_str, errors="coerce")
            if pd.isna(inoc_ts):
                raise RuntimeError(f"Could not parse inoculation time: '{inoc_str}'")

        hrs = to_hours(df, tc, inoc_ts)

        # ── Detect and confirm columns ────────────────────────────────────
        detected = detect_columns(df)
        confirmed = confirm_columns(detected, df)

        # ── Build series dict ─────────────────────────────────────────────
        series = {}
        for key, col_list in confirmed.items():
            if not col_list:
                series[key] = (np.array([]), np.array([]))
                continue
            col = col_list[0]
            x, y = _extract(df, col, hrs)
            # For CPR: offer interpolation
            if key == "CPR" and len(x) >= 2:
                x, y = _interpolate_cpr(x, y)
            series[key] = (x, y)

        # ── Organism ──────────────────────────────────────────────────────
        print("\n" + "="*60)
        print("ORGANISM SELECTION")
        print("="*60)
        print("  1. Aurantiochytrium limacinum")
        print("  2. Zobellia galactanivorans")
        print("  3. Other (custom carbon fraction)")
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

        # ── Yeast extract ─────────────────────────────────────────────────
        ye_params = None
        if ask_yes("Include yeast extract (YE) carbon contribution?", default=False):
            default_cf_ye = 0.40 if organism == "A_limacinum" else 0.41
            default_util  = 0.60 if organism == "A_limacinum" else 0.80
            try:
                ye_params = {
                    "conc":        float(input("  YE initial concentration (g/L): ").strip().replace(",", ".")),
                    "c_frac":      float((input(f"  YE carbon fraction [{default_cf_ye}]: ").strip() or str(default_cf_ye)).replace(",", ".")),
                    "utilization": float((input(f"  Fraction of YE utilized [{default_util}]: ").strip() or str(default_util)).replace(",", ".")),
                }
                print(f"  YE C_in = {ye_params['conc']:.3f} × {ye_params['c_frac']:.3f}"
                      f" × {ye_params['utilization']:.2f}"
                      f" = {ye_params['conc']*ye_params['c_frac']*ye_params['utilization']:.4f} g C/L")
            except ValueError:
                print("  Could not parse YE parameters — skipped.")
                ye_params = None

        # ── Phases ────────────────────────────────────────────────────────
        print("\n" + "="*60)
        print("PHASE DEFINITION")
        print("="*60)
        phases = ask_phases()
        if not phases:
            print("No phases defined — exiting.")
            return

        # ── Compute and save ──────────────────────────────────────────────
        rows = compute_kinetics(series, phases, organism=organism,
                                c_frac_cdw=c_frac_cdw, ye_params=ye_params)
        save_results(rows)

    except Exception as e:
        try:
            messagebox.showerror("Error", str(e))
        except Exception:
            pass
        print(f"\nError: {e}")
        traceback.print_exc()


if __name__ == "__main__":
    main()
