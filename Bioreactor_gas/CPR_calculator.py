# -*- coding: utf-8 -*-
"""
CPR_calculator.py
-----------------
Converts gas mass-spec data to CPR (CO₂ production rate) and OUR (O₂ uptake
rate) in mmol/L·h using the N₂-correction method.

Calculation pipeline
--------------------
1. N₂ correction  →  true outlet volumetric flow
     V_out = V_in × (N₂_in / N₂_out)
     N₂_in  = 0.7808  (78.08 % in air, constant)
     N₂_out = measured N₂ / 100
     V_in   = RMS Flow [cm³/min] / 1000  → L/min

2. Molar flow of CO₂ at outlet  (ideal gas law, mol/min)
     ṅ_CO₂_out = P × V_out × (CO₂_out/100) / (R × T)

3. Subtract inlet CO₂  (air ≈ 0.04 %)
     ṅ_CO₂_net = ṅ_CO₂_out − P × V_in × 0.0004 / (R × T)

4. Convert to CPR  [mmol/L·h]
     CPR = ṅ_CO₂_net × 60 × 1000 / V_liquid

Same steps for OUR using O₂ (inlet air = 20.95 %, consumption = in − out).
RQ = CPR / OUR.

Inputs
------
- Combined gas CSV  (output of Gas_processor.py)
- Volume profile CSV  (DateTime, Volume_L — linearly interpolated)
- Temperature °C     (prompted; default 35)
- Pressure atm       (prompted; default 1)

Output
------
Same CSV with three appended columns: CPR_calc, OUR_calc, RQ_calc.
"""

import pathlib as pl
import tkinter as tk
from tkinter import filedialog, messagebox
from datetime import datetime

import numpy as np
import pandas as pd


# ── constants ──────────────────────────────────────────────────────────────
R          = 0.08206   # L·atm / mol·K
N2_IN      = 0.7808    # mol fraction N₂ in air
O2_IN      = 0.2095    # mol fraction O₂ in air
CO2_IN     = 0.0004    # mol fraction CO₂ in air (0.04 %)

GAS_TS_FMT = "%Y.%m.%d %H:%M:%S,%f"   # e.g. 2025.10.28 20:48:20,04
VOL_TS_FMT = "%Y.%m.%d %H:%M"         # e.g. 2025.10.28 20:48


# ── GUI helpers ────────────────────────────────────────────────────────────

def _root() -> tk.Tk:
    root = tk.Tk()
    root.withdraw()
    root.lift()
    root.attributes("-topmost", 1)
    root.update()
    return root


def pick_file(title: str, filetypes: list) -> pl.Path | None:
    root = _root()
    path = filedialog.askopenfilename(parent=root, title=title, filetypes=filetypes)
    root.destroy()
    return pl.Path(path) if path else None


def ask_float(prompt: str, default: float) -> float:
    s = input(f"{prompt} [{default}]: ").strip()
    try:
        return float(s) if s else default
    except ValueError:
        print(f"  Invalid input — using default {default}")
        return default


# ── volume profile ─────────────────────────────────────────────────────────

def load_volume_profile(path: pl.Path) -> tuple[np.ndarray, np.ndarray]:
    """Read a volume CSV and return (timestamps_ns, volumes) arrays for np.interp."""
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise RuntimeError(f"Could not access volume CSV: {path} ({exc})") from exc

    if size == 0:
        raise RuntimeError(f"Volume CSV is empty (0 bytes): {path}")

    text = None
    last_err: Exception | None = None
    for enc in ("utf-8-sig", "utf-16", "latin1"):
        try:
            text = path.read_text(encoding=enc)
            break
        except Exception as exc:
            last_err = exc

    if text is None:
        detail = f" ({type(last_err).__name__}: {last_err})" if last_err is not None else ""
        raise RuntimeError(f"Could not read volume CSV text: {path}{detail}") from last_err

    lines = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    if not lines:
        raise RuntimeError(f"Volume CSV is empty or comment-only: {path}")

    header = lines[0]
    delim = ";" if header.count(";") > header.count(",") else ","
    cols = [c.strip() for c in header.split(delim)]

    norm = ["".join(ch for ch in c.lower() if ch.isalnum()) for c in cols]
    dt_idx = next((i for i, n in enumerate(norm) if n in {"datetime", "timeanddate"}), None)
    if dt_idx is None:
        dt_idx = next((i for i, n in enumerate(norm) if "date" in n and "time" in n), None)
    vol_idx = next((i for i, n in enumerate(norm) if n in {"volumel", "volume"}), None)
    if vol_idx is None:
        vol_idx = next((i for i, n in enumerate(norm) if "volume" in n), None)

    if dt_idx is None or vol_idx is None:
        raise RuntimeError(
            "Volume CSV must contain DateTime/Date Time and Volume_L columns. "
            f"Found: {', '.join(cols)}"
        )

    dt_raw: list[str] = []
    vol_raw: list[str] = []
    min_len = max(dt_idx, vol_idx) + 1
    for ln in lines[1:]:
        parts = [p.strip() for p in ln.split(delim)]
        if len(parts) < min_len:
            continue
        dt_raw.append(parts[dt_idx])
        vol_raw.append(parts[vol_idx])

    if not dt_raw:
        raise RuntimeError("No data rows found in volume CSV after header parsing.")

    dt = pd.to_datetime(pd.Series(dt_raw), format=VOL_TS_FMT, errors="coerce")
    if dt.isna().any():
        dt = pd.to_datetime(pd.Series(dt_raw), errors="coerce")

    bad_dt = dt.isna().sum()
    if bad_dt:
        print(f"  WARNING: {bad_dt} volume row(s) had unparseable DateTime — skipped")

    vol_s = pd.Series(vol_raw).str.replace(",", ".", regex=False)
    vols = pd.to_numeric(vol_s, errors="coerce").values.astype(float)
    good = dt.notna().values & np.isfinite(vols)

    bad_vol = len(good) - int(good.sum()) - int(bad_dt)
    if bad_vol > 0:
        print(f"  WARNING: {bad_vol} volume row(s) had non-numeric volume — skipped")

    if not np.any(good):
        raise RuntimeError("No valid volume rows remained after parsing DateTime and Volume_L.")

    dt = dt[good]
    vols = vols[good]

    ts_ns = dt.values.astype(np.int64)   # nanoseconds since epoch → usable by np.interp

    # sort chronologically
    order = np.argsort(ts_ns)
    return ts_ns[order], vols[order]


def interpolate_volume(gas_dt: pd.Series,
                       ts_ns: np.ndarray,
                       vols: np.ndarray) -> pd.Series:
    """
    Step (hold-previous) interpolation: use the volume from the most recent
    volume timepoint.  This reflects discrete sampling events where the volume
    drops instantly rather than gradually.

    Example: volume is 1.5 L at 08:00 and 1.3 L at 10:00.
    Every gas row from 08:00 up to (but not including) 10:00 gets 1.5 L.
    From 10:00 onward it gets 1.3 L.
    """
    gas_ns = gas_dt.values.astype(np.int64)
    # searchsorted returns the index of the first ts_ns > gas_ns, so -1 gives previous
    idx = np.searchsorted(ts_ns, gas_ns, side="right") - 1
    # clamp: before first timepoint → use first volume; after last → use last
    idx = np.clip(idx, 0, len(vols) - 1)
    return pd.Series(vols[idx], index=gas_dt.index)


# ── main calculation ───────────────────────────────────────────────────────

def calculate_cpr_our(df: pd.DataFrame,
                      vol_series: pd.Series,
                      T_K: float,
                      P_atm: float) -> pd.DataFrame:
    """
    Add CPR_calc, OUR_calc, RQ_calc columns to df.
    Rows with zero or missing RMS Flow produce NaN.
    """
    # --- parse gas columns (already numeric if read with decimal=',') ---
    N2  = pd.to_numeric(df["Nitrogen"],       errors="coerce") / 100
    O2  = pd.to_numeric(df["Oxygen"],         errors="coerce") / 100
    CO2 = pd.to_numeric(df["Carbon Dioxide"], errors="coerce") / 100
    Fin = pd.to_numeric(df["RMS Flow"],       errors="coerce") / 1000  # cm³/min → L/min

    # zero flow → NaN (can't calculate)
    Fin = Fin.where(Fin > 0)

    # 1. N₂ correction → true outlet flow
    Fout = Fin * (N2_IN / N2)

    # 2 & 3. Net molar CO₂ flow  [mol/min]
    n_CO2_net = (P_atm / (R * T_K)) * (Fout * CO2 - Fin * CO2_IN)

    # 4. CPR  [mmol/L·h]
    CPR = n_CO2_net * 60 * 1000 / vol_series

    # OUR  [mmol/L·h]  (oxygen consumed = in − out)
    n_O2_net  = (P_atm / (R * T_K)) * (Fin * O2_IN - Fout * O2)
    OUR = n_O2_net * 60 * 1000 / vol_series

    # RQ
    RQ = CPR / OUR

    df = df.copy()
    df["CPR_calc"] = CPR.round(6)
    df["OUR_calc"] = OUR.round(6)
    df["RQ_calc"]  = RQ.round(4)
    return df


# ── entry point ────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("CPR / OUR calculator")
    print("=" * 40)

    # 1. Pick gas file
    gas_path = pick_file(
        "Select combined gas CSV",
        [("CSV files", "*.csv"), ("All files", "*.*")],
    )
    if gas_path is None:
        print("No gas file selected. Exiting.")
        raise SystemExit(0)
    print(f"Gas file : {gas_path.name}")

    # 2. Pick volume profile
    vol_path = pick_file(
        "Select volume profile CSV  (DateTime, Volume_L)",
        [("CSV files", "*.csv"), ("All files", "*.*")],
    )
    if vol_path is None:
        print("No volume file selected. Exiting.")
        raise SystemExit(0)
    print(f"Volume   : {vol_path.name}")

    # 3. Parameters
    T_C   = ask_float("Temperature (°C)", default=35.0)
    P_atm = ask_float("Pressure (atm)",   default=1.0)
    T_K   = T_C + 273.15
    print(f"T = {T_C} °C  ({T_K:.2f} K)    P = {P_atm} atm")

    # 4. Load gas data
    print("\nReading gas file...")
    gas_df = pd.read_csv(gas_path, sep=";", decimal=",", encoding="utf-8-sig",
                         low_memory=False)
    gas_df.columns = [c.strip() for c in gas_df.columns]

    # parse datetime for interpolation
    ts_col = "Time&Date"
    if ts_col not in gas_df.columns:
        ts_col = next((c for c in gas_df.columns if "time" in c.lower()), None)
    if ts_col is None:
        raise RuntimeError("No timestamp column found in gas file.")

    gas_df["_dt_calc"] = pd.to_datetime(
        gas_df[ts_col], format=GAS_TS_FMT, errors="coerce"
    )
    bad = gas_df["_dt_calc"].isna().sum()
    if bad:
        print(f"  WARNING: {bad} rows with unparseable timestamps — will produce NaN")

    # 5. Load and interpolate volume
    print("Loading volume profile...")
    try:
        ts_ns, vols = load_volume_profile(vol_path)
    except Exception as exc:
        print(f"ERROR loading volume profile: {exc}")
        root = _root()
        messagebox.showerror("Volume CSV error", str(exc), parent=root)
        root.destroy()
        raise SystemExit(1)
    print(f"  {len(vols)} volume timepoints: "
          f"{vols.min():.3f} – {vols.max():.3f} L")

    vol_interp = interpolate_volume(gas_df["_dt_calc"], ts_ns, vols)

    # 6. Calculate
    print("Calculating CPR / OUR / RQ...")
    result_df = calculate_cpr_our(gas_df, vol_interp, T_K, P_atm)
    result_df = result_df.drop(columns=["_dt_calc"])

    n_valid = result_df["CPR_calc"].notna().sum()
    print(f"  {n_valid} / {len(result_df)} rows with valid CPR")

    # 7. Save
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out_path = gas_path.with_name(gas_path.stem + f"_CPR_{timestamp}.csv")
    result_df.to_csv(out_path, sep=";", decimal=",", index=False, encoding="utf-8-sig")
    print(f"\nSaved: {out_path}")

    root = _root()
    messagebox.showinfo(
        "Done",
        f"CPR calculation complete.\n\n"
        f"Valid rows: {n_valid} / {len(result_df)}\n"
        f"Saved: {out_path.name}",
        parent=root,
    )
    root.destroy()
