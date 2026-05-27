# -*- coding: utf-8 -*-
"""
Growth Kinetic Parameter Calculator (without lipid calculations)
Equations from thesis Section 2.5.1 and 2.5.2

Calculates:
  - Growth rate mu             (Eq. 2.1)
  - Volumetric substrate rate  (Eq. 2.2)
  - Specific substrate rate    (Eq. 2.3, using CDW instead of FF_CDW)
  - Biomass yield Y_X/S        (Eq. 2.5 analogue)
  - Carbon balance w+b = c+d   (Eq. 2.7)
"""

import numpy as np


# =============================================================================
# INPUT DATA — edit these values to match your experiment
# =============================================================================

# Time points (hours)
time = [0, 12, 24, 36, 48, 60, 72]

# Optical density measurements (dimensionless)
OD = [0.1, 0.3, 0.9, 2.5, 5.0, 7.2, 8.1]

# Substrate concentration (g/L) — glucose or glycerol
substrate = [20.0, 18.5, 15.2, 10.1, 4.8, 1.2, 0.3]

# Dry cell weight / CDW (g/L)  [used for yield calculation]
CDW = [0.5, 1.2, 3.0, 6.5, 10.2, 13.1, 14.0]

# CO2 produced (g/L) — measured from off-gas analysis
# Set to None if not available (carbon balance will be skipped)
CO2 = [0.0, 0.8, 2.1, 4.5, 7.2, 9.8, 11.0]

# Other carbon sources contributing to growth (g C / L) — e.g. from yeast extract
# Set to 0.0 if substrate is the only carbon source
other_carbon_gCL = 0.0

# Carbon fractions (g carbon / g compound)
# Glucose: 40%C,  Glycerol: 39%C,  CDW (biomass): ~47%C,  CO2: 12/44 = 27.3%C
carbon_fraction_substrate = 0.40   # adjust if using glycerol (0.39)
carbon_fraction_CDW       = 0.47
carbon_fraction_CO2       = 12 / 44

# Growth phase: indices of the two time points used for mu calculation
# (should be within the exponential growth phase)
growth_start_idx = 1   # index in the lists above
growth_end_idx   = 3


# =============================================================================
# CALCULATIONS
# =============================================================================

def growth_rate(OD, time, i1, i2):
    """
    Eq. 2.1  μ ≈ μ_max = (ln OD2 - ln OD1) / (t2 - t1)   [h⁻¹]
    """
    mu = (np.log(OD[i2]) - np.log(OD[i1])) / (time[i2] - time[i1])
    return mu


def volumetric_substrate_rate(substrate, time):
    """
    Eq. 2.2  r_s = -Δs / Δt = -(s_{i+1} - s_i) / (t_{i+1} - t_i)
    Units: g substrate / (L·h)
    Returns array of length (n-1).
    """
    s = np.array(substrate)
    t = np.array(time)
    r_s = -(s[1:] - s[:-1]) / (t[1:] - t[:-1])
    return r_s


def specific_substrate_rate(substrate, CDW, time):
    """
    Eq. 2.3  q_s = -(s_{i+1} - s_i) / ((CDW_{i+1} - CDW_i)(t_{i+1} - t_i))
    Uses CDW in place of FF_CDW (no lipid extraction required).
    Units: g substrate / (g CDW * h)
    """
    s = np.array(substrate)
    x = np.array(CDW)
    t = np.array(time)
    delta_s = s[1:] - s[:-1]
    delta_x = x[1:] - x[:-1]
    delta_t = t[1:] - t[:-1]
    with np.errstate(divide='ignore', invalid='ignore'):
        q_s = np.where(delta_x != 0,
                       -delta_s / (delta_x * delta_t),
                       np.nan)
    return q_s


def biomass_yield(CDW, substrate):
    """
    Y_X/S = g CDW produced / g substrate consumed  (overall)
    Eq. 2.5 analogue using CDW instead of FF_CDW.
    """
    delta_X = CDW[-1] - CDW[0]
    delta_S = substrate[0] - substrate[-1]   # substrate consumed (positive)
    return delta_X / delta_S


def carbon_balance(substrate, CDW, CO2,
                   fc_sub, fc_cdw, fc_co2,
                   other_carbon_gCL=0.0):
    """
    Eq. 2.7  w + b = c + d
      w = carbon from substrate consumed  (g C/L)
      b = carbon from other sources       (g C/L)
      c = carbon in biomass produced      (g C/L)
      d = carbon in CO2 produced          (g C/L)

    Returns the balance ratio (c + d) / (w + b); ideal = 1.0
    """
    w = (substrate[0] - substrate[-1]) * fc_sub
    b = other_carbon_gCL
    c = (CDW[-1] - CDW[0]) * fc_cdw
    d = (CO2[-1] - CO2[0]) * fc_co2
    lhs = w + b   # carbon in
    rhs = c + d   # carbon out
    ratio = rhs / lhs if lhs > 0 else float('nan')
    return w, b, c, d, lhs, rhs, ratio


# =============================================================================
# RESULTS
# =============================================================================

print("=" * 55)
print("  GROWTH KINETIC PARAMETERS  (no lipid calculations)")
print("=" * 55)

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

# --- Eq. 2.3: Specific substrate consumption rate (using CDW) ---
q_s = specific_substrate_rate(substrate, CDW, time)
print(f"\nEq. 2.3 — Specific substrate consumption rate (q_s)  [CDW used]")
print(f"  {'Interval (h)':<20} {'q_s (g/g CDW·h)':<20}")
print(f"  {'-'*40}")
for i, q in enumerate(q_s):
    interval = f"{time[i]} – {time[i+1]}"
    val = f"{q:.4f}" if not np.isnan(q) else "N/A (delta CDW = 0)"
    print(f"  {interval:<20} {val:<20}")
valid_qs = q_s[~np.isnan(q_s)]
if len(valid_qs) > 0:
    print(f"  Mean q_s: {np.mean(valid_qs):.4f} g substrate / (g CDW·h)")

# --- Eq. 2.5: Biomass yield ---
Y_XS = biomass_yield(CDW, substrate)
print(f"\nEq. 2.5 — Biomass yield on substrate (Y_X/S)")
print(f"  delta CDW = {CDW[-1] - CDW[0]:.2f} g/L")
print(f"  delta S   = {substrate[0] - substrate[-1]:.2f} g/L consumed")
print(f"  Y_X/S = {Y_XS:.4f} g CDW / g substrate")

# --- Eq. 2.7: Carbon balance ---
if CO2 is not None:
    w, b, c, d, lhs, rhs, ratio = carbon_balance(
        substrate, CDW, CO2,
        carbon_fraction_substrate,
        carbon_fraction_CDW,
        carbon_fraction_CO2,
        other_carbon_gCL
    )
    print(f"\nEq. 2.7 — Carbon balance  (w + b = c + d)")
    print(f"  Carbon fractions used:")
    print(f"    Substrate : {carbon_fraction_substrate*100:.1f} %C")
    print(f"    CDW       : {carbon_fraction_CDW*100:.1f} %C")
    print(f"    CO2       : {carbon_fraction_CO2*100:.1f} %C")
    print(f"  w  (substrate carbon consumed) = {w:.3f} g C/L")
    print(f"  b  (other carbon sources)      = {b:.3f} g C/L")
    print(f"  c  (carbon in biomass)         = {c:.3f} g C/L")
    print(f"  d  (carbon in CO2)             = {d:.3f} g C/L")
    print(f"  LHS (w + b) = {lhs:.3f} g C/L")
    print(f"  RHS (c + d) = {rhs:.3f} g C/L")
    print(f"  Balance ratio (c+d)/(w+b) = {ratio:.3f}  (ideal: 1.000)")
    if ratio < 0.9 or ratio > 1.1:
        print(f"  WARNING: balance is off by more than 10% — check measurements")
else:
    print(f"\nEq. 2.7 — Carbon balance skipped (CO2 data not provided)")

print("\n" + "=" * 55)
