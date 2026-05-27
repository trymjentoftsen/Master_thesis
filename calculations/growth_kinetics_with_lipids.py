# -*- coding: utf-8 -*-
"""
Growth Kinetic Parameter Calculator (with lipid calculations)
Equations from thesis Section 2.5.1 and 2.5.2

Calculates:
  - Growth rate μ                     (Eq. 2.1)
  - Volumetric substrate rate r_s     (Eq. 2.2)
  - Specific substrate rate q_s       (Eq. 2.3)
  - Specific lipid productivity q_lip (Eq. 2.4)
  - Fat-free biomass yield Y_X(FF)/S  (Eq. 2.5)
  - Total lipid yield Y_P(TL)/S       (Eq. 2.6)
"""

import numpy as np


# =============================================================================
# INPUT DATA — edit these values to match your experiment
# =============================================================================

# Time points (hours)
time = [0, 12, 24, 36, 48, 60, 72]

# Optical density (dimensionless) — for growth rate
OD = [0.1, 0.3, 0.9, 2.5, 5.0, 7.2, 8.1]

# Substrate concentration (g/L) — glucose or glycerol
substrate = [20.0, 18.5, 15.2, 10.1, 4.8, 1.2, 0.3]

# Fat-free CDW concentration (g/L) — determined by lipid extraction
FF_CDW = [0.4, 1.0, 2.5, 5.5, 8.2, 10.0, 10.5]

# Total lipid concentration (g/L)
TL = [0.05, 0.15, 0.5, 1.2, 2.5, 4.0, 5.8]

# Growth phase: indices of the two OD time points used for μ
growth_start_idx = 1
growth_end_idx   = 3

# Lipid accumulation (LA) phase: index range for q_lipids
# FF_CDW is assumed constant during this phase (averaged over interval)
LA_start_idx = 3
LA_end_idx   = 6


# =============================================================================
# CALCULATIONS
# =============================================================================

def growth_rate(OD, time, i1, i2):
    """
    Eq. 2.1  μ ≈ μ_max = (ln OD2 - ln OD1) / (t2 - t1)   [h⁻¹]
    """
    return (np.log(OD[i2]) - np.log(OD[i1])) / (time[i2] - time[i1])


def volumetric_substrate_rate(substrate, time):
    """
    Eq. 2.2  r_s = -(s_{i+1} - s_i) / (t_{i+1} - t_i)
    Units: g substrate / (L·h)
    """
    s = np.array(substrate)
    t = np.array(time)
    return -(s[1:] - s[:-1]) / (t[1:] - t[:-1])


def specific_substrate_rate(substrate, FF_CDW, time):
    """
    Eq. 2.3  q_s = -(s_{i+1} - s_i) / ((FF_{i+1} - FF_i)(t_{i+1} - t_i))
    Units: g substrate / (g FF_CDW · h)
    """
    s  = np.array(substrate)
    ff = np.array(FF_CDW)
    t  = np.array(time)
    delta_s  = s[1:]  - s[:-1]
    delta_ff = ff[1:] - ff[:-1]
    delta_t  = t[1:]  - t[:-1]
    # Avoid division by zero (if FF_CDW doesn't change in an interval)
    with np.errstate(divide='ignore', invalid='ignore'):
        q_s = np.where(delta_ff != 0,
                       -delta_s / (delta_ff * delta_t),
                       np.nan)
    return q_s


def specific_lipid_productivity(TL, FF_CDW, time, i_start, i_end):
    """
    Eq. 2.4  q_lipids = [(TL_{i+1} - TL_i) / (t_{i+1} - t_i)] / FF_CDW_avg
    FF_CDW is averaged over the LA phase interval.
    Units: g lipids / (g FF_CDW · h)
    Returns array of values across the LA phase.
    """
    tl = np.array(TL[i_start:i_end + 1])
    t  = np.array(time[i_start:i_end + 1])
    ff = np.array(FF_CDW[i_start:i_end + 1])
    FF_avg = (ff[:-1] + ff[1:]) / 2          # average over each sub-interval
    delta_TL = tl[1:] - tl[:-1]
    delta_t  = t[1:]  - t[:-1]
    q_lip = (delta_TL / delta_t) / FF_avg
    return q_lip


def fat_free_biomass_yield(FF_CDW, substrate):
    """
    Eq. 2.5  Y_X(FF)/S = -dX / dS  (overall)
    Units: g FF_CDW / g substrate
    """
    delta_X = FF_CDW[-1] - FF_CDW[0]
    delta_S = substrate[0] - substrate[-1]
    return delta_X / delta_S


def total_lipid_yield(TL, substrate):
    """
    Eq. 2.6  Y_P(TL)/S = -dP / dS  (overall)
    Units: g total lipid / g substrate
    """
    delta_P = TL[-1] - TL[0]
    delta_S = substrate[0] - substrate[-1]
    return delta_P / delta_S


# =============================================================================
# RESULTS
# =============================================================================

print("=" * 60)
print("  GROWTH KINETIC PARAMETERS  (with lipid calculations)")
print("=" * 60)

# --- Eq. 2.1: Growth rate ---
mu = growth_rate(OD, time, growth_start_idx, growth_end_idx)
print(f"\nEq. 2.1 — Growth rate (μ)")
print(f"  Time interval : {time[growth_start_idx]} – {time[growth_end_idx]} h")
print(f"  OD values     : {OD[growth_start_idx]} → {OD[growth_end_idx]}")
print(f"  μ = {mu:.4f} h⁻¹")

# --- Eq. 2.2: Volumetric substrate consumption rate ---
r_s = volumetric_substrate_rate(substrate, time)
print(f"\nEq. 2.2 — Volumetric substrate consumption rate (r_s)")
print(f"  {'Interval (h)':<20} {'r_s (g/L·h)':<15}")
print(f"  {'-'*35}")
for i, r in enumerate(r_s):
    interval = f"{time[i]} – {time[i+1]}"
    print(f"  {interval:<20} {r:.4f}")
print(f"  Mean r_s: {np.mean(r_s):.4f} g substrate / (L·h)")

# --- Eq. 2.3: Specific substrate consumption rate ---
q_s = specific_substrate_rate(substrate, FF_CDW, time)
print(f"\nEq. 2.3 — Specific substrate consumption rate (q_s)")
print(f"  {'Interval (h)':<20} {'q_s (g/g FF_CDW·h)':<22}")
print(f"  {'-'*42}")
for i, q in enumerate(q_s):
    interval = f"{time[i]} – {time[i+1]}"
    val = f"{q:.4f}" if not np.isnan(q) else "N/A (ΔFF_CDW = 0)"
    print(f"  {interval:<20} {val:<22}")
valid_qs = q_s[~np.isnan(q_s)]
if len(valid_qs) > 0:
    print(f"  Mean q_s: {np.mean(valid_qs):.4f} g substrate / (g FF_CDW·h)")

# --- Eq. 2.4: Specific lipid productivity ---
q_lip = specific_lipid_productivity(TL, FF_CDW, time, LA_start_idx, LA_end_idx)
print(f"\nEq. 2.4 — Specific lipid productivity (q_lipids)  [LA phase]")
print(f"  LA phase: {time[LA_start_idx]} – {time[LA_end_idx]} h")
print(f"  FF_CDW assumed approximately constant (averaged per interval)")
print(f"  {'Interval (h)':<20} {'q_lipids (g/g FF_CDW·h)':<25}")
print(f"  {'-'*45}")
for i, q in enumerate(q_lip):
    interval = f"{time[LA_start_idx + i]} – {time[LA_start_idx + i + 1]}"
    print(f"  {interval:<20} {q:.4f}")
print(f"  Mean q_lipids: {np.mean(q_lip):.4f} g lipids / (g FF_CDW·h)")

# --- Eq. 2.5: Fat-free biomass yield ---
Y_XFF_S = fat_free_biomass_yield(FF_CDW, substrate)
print(f"\nEq. 2.5 — Fat-free biomass yield (Y_X(FF)/S)")
print(f"  ΔFF_CDW = {FF_CDW[-1] - FF_CDW[0]:.2f} g/L")
print(f"  ΔS      = {substrate[0] - substrate[-1]:.2f} g/L consumed")
print(f"  Y_X(FF)/S = {Y_XFF_S:.4f} g FF_CDW / g substrate")

# --- Eq. 2.6: Total lipid yield ---
Y_PTL_S = total_lipid_yield(TL, substrate)
print(f"\nEq. 2.6 — Total lipid yield (Y_P(TL)/S)")
print(f"  ΔTL = {TL[-1] - TL[0]:.2f} g/L")
print(f"  ΔS  = {substrate[0] - substrate[-1]:.2f} g/L consumed")
print(f"  Y_P(TL)/S = {Y_PTL_S:.4f} g total lipid / g substrate")

print("\n" + "=" * 60)
