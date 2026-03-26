"""
Path Loss Models for Radio Propagation
=======================================
Implements common empirical path loss models used in cellular network planning.

Models included:
  - Free Space Path Loss (FSPL)
  - Okumura-Hata (Urban, Suburban, Rural/Open)
  - COST-231 Hata (Extension of Hata for higher frequencies)
  - 3GPP UMa (Urban Macro, TR 38.901)

Units:
  - Distance: meters
  - Frequency: MHz
  - Heights: meters
  - Path loss: dB

Missing data notes are documented per model.
"""

import math
import numpy as np


# ---------------------------------------------------------------------------
# 1. Free Space Path Loss (FSPL)
# ---------------------------------------------------------------------------
def fspl(distance_m: float, frequency_mhz: float) -> float:
    """
    Free Space Path Loss (Friis formula).

    Assumes line-of-sight, no obstacles, no reflections.
    Valid for any frequency and distance > 0.

    Args:
        distance_m:     Distance between TX and RX in meters.
        frequency_mhz:  Carrier frequency in MHz.

    Returns:
        Path loss in dB. Returns NaN if distance <= 0.

    Missing data:
        - None. Fully deterministic given distance and frequency.
    """
    if distance_m <= 0:
        return float('nan')
    # FSPL(dB) = 20*log10(d) + 20*log10(f) + 20*log10(4*pi/c)
    # Simplified: FSPL(dB) = 20*log10(d_km) + 20*log10(f_MHz) + 32.45
    d_km = distance_m / 1000.0
    return 20 * math.log10(d_km) + 20 * math.log10(frequency_mhz) + 32.45


# ---------------------------------------------------------------------------
# 2. Okumura-Hata Model
# ---------------------------------------------------------------------------
# Valid range: 150–1500 MHz, d = 1–20 km, h_bs = 30–200 m, h_ue = 1–10 m

def _hata_correction_factor(frequency_mhz: float, h_ue_m: float, environment: str) -> float:
    """Receiver antenna height correction factor a(h_ue)."""
    if environment == 'large_city' and frequency_mhz >= 300:
        return 3.2 * (math.log10(11.75 * h_ue_m)) ** 2 - 4.97
    elif environment == 'large_city':
        return 8.29 * (math.log10(1.54 * h_ue_m)) ** 2 - 1.1
    else:
        # Small/medium city
        return (1.1 * math.log10(frequency_mhz) - 0.7) * h_ue_m - (1.56 * math.log10(frequency_mhz) - 0.8)


def okumura_hata(
    distance_m: float,
    frequency_mhz: float,
    h_bs_m: float = 30.0,
    h_ue_m: float = 1.5,
    environment: str = 'urban',
) -> float:
    """
    Okumura-Hata path loss model.

    Valid for: 150–1500 MHz, 1–20 km, BS height 30–200 m, UE height 1–10 m.

    Args:
        distance_m:     Distance in meters (must be >= 1000 m for valid range).
        frequency_mhz:  Carrier frequency in MHz (150–1500 MHz).
        h_bs_m:         Base station antenna height in meters (default: 30 m).
        h_ue_m:         UE/receiver antenna height in meters (default: 1.5 m).
        environment:    'urban', 'suburban', 'rural', or 'large_city'.

    Returns:
        Path loss in dB.

    Missing data:
        - h_bs_m: Base station antenna height. NOT in OpenCellID data.
          Typical values: 20–50 m for macro cells. Default 30 m used.
        - h_ue_m: UE height. Typically assumed 1.5 m (pedestrian).
        - environment: Urban/suburban classification of each building location.
          Could be derived from OSM land-use data (not currently available).
    """
    if distance_m <= 0:
        return float('nan')

    d_km = max(distance_m / 1000.0, 0.001)
    f = frequency_mhz
    h_b = h_bs_m
    h_m = h_ue_m

    a_hm = _hata_correction_factor(f, h_m, environment)

    # Urban path loss (base formula)
    L_urban = (69.55 + 26.16 * math.log10(f) - 13.82 * math.log10(h_b)
               - a_hm + (44.9 - 6.55 * math.log10(h_b)) * math.log10(d_km))

    if environment in ('urban', 'large_city'):
        return L_urban
    elif environment == 'suburban':
        return L_urban - 2 * (math.log10(f / 28)) ** 2 - 5.4
    else:  # rural / open area
        return L_urban - 4.78 * (math.log10(f)) ** 2 + 18.33 * math.log10(f) - 40.94


# ---------------------------------------------------------------------------
# 3. COST-231 Hata Model
# ---------------------------------------------------------------------------
# Extension of Okumura-Hata for 1500–2000 MHz (UMTS, LTE 1800/2100)

def cost231_hata(
    distance_m: float,
    frequency_mhz: float,
    h_bs_m: float = 30.0,
    h_ue_m: float = 1.5,
    environment: str = 'urban',
) -> float:
    """
    COST-231 Hata path loss model.

    Extension of Okumura-Hata for 1500–2000 MHz.
    Valid for: 1500–2000 MHz, 1–20 km, BS height 30–200 m, UE height 1–10 m.

    Args:
        distance_m:     Distance in meters.
        frequency_mhz:  Carrier frequency in MHz (1500–2000 MHz).
        h_bs_m:         Base station antenna height in meters (default: 30 m).
        h_ue_m:         UE/receiver antenna height in meters (default: 1.5 m).
        environment:    'urban' (metropolitan) or 'suburban'.

    Returns:
        Path loss in dB.

    Missing data:
        - Same as Okumura-Hata: h_bs_m, h_ue_m, environment classification.
        - C_m: metropolitan center correction (0 dB suburban, 3 dB urban).
    """
    if distance_m <= 0:
        return float('nan')

    d_km = max(distance_m / 1000.0, 0.001)
    f = frequency_mhz
    h_b = h_bs_m
    h_m = h_ue_m

    # Correction factor for small/medium cities
    a_hm = (1.1 * math.log10(f) - 0.7) * h_m - (1.56 * math.log10(f) - 0.8)

    C_m = 3.0 if environment == 'urban' else 0.0

    return (46.3 + 33.9 * math.log10(f) - 13.82 * math.log10(h_b)
            - a_hm + (44.9 - 6.55 * math.log10(h_b)) * math.log10(d_km) + C_m)


# ---------------------------------------------------------------------------
# 4. 3GPP UMa (Urban Macro) - TR 38.901
# ---------------------------------------------------------------------------
# Used for 5G NR and LTE planning in urban macro scenarios

def path_loss_3gpp_uma(
    distance_2d_m: float,
    frequency_ghz: float,
    h_bs_m: float = 25.0,
    h_ue_m: float = 1.5,
    h_e_m: float = 1.0,
    los: bool = True,
) -> float:
    """
    3GPP UMa (Urban Macro) path loss model from TR 38.901.

    Args:
        distance_2d_m:  2D distance between BS and UE in meters.
        frequency_ghz:  Carrier frequency in GHz (0.5–100 GHz).
        h_bs_m:         BS height in meters (default: 25 m).
        h_ue_m:         UE height in meters (default: 1.5 m).
        h_e_m:          Effective environment height in meters (default: 1.0 m).
        los:            True for Line-of-Sight, False for NLoS.

    Returns:
        Path loss in dB.

    Missing data:
        - los (Line-of-Sight flag): Critical parameter. Requires knowledge of
          building geometry / ray tracing. Can be estimated probabilistically
          using 3GPP LOS probability formula (needs building density/height).
        - h_bs_m: Not in OpenCellID. Typical macro: 25 m.
        - h_e_m: Effective environment height. Depends on building density.
          Default 1.0 m for low-density, up to 10 m for dense urban.
        - Building density / street width: Needed for NLoS correction.
    """
    if distance_2d_m <= 0:
        return float('nan')

    f_ghz = frequency_ghz
    h_bs = h_bs_m
    h_ue = h_ue_m
    h_e = h_e_m

    # Effective heights
    h_bs_eff = h_bs - h_e
    h_ue_eff = h_ue - h_e

    # Breakpoint distance
    d_bp = 4 * h_bs_eff * h_ue_eff * (f_ghz * 1e9) / 3e8

    d_3d = math.sqrt(distance_2d_m ** 2 + (h_bs - h_ue) ** 2)

    if los:
        if distance_2d_m <= d_bp:
            pl = 28.0 + 22 * math.log10(d_3d) + 20 * math.log10(f_ghz)
        else:
            pl = (28.0 + 40 * math.log10(d_3d) + 20 * math.log10(f_ghz)
                  - 9 * math.log10(d_bp ** 2 + (h_bs - h_ue) ** 2))
    else:
        # NLoS
        pl_los = path_loss_3gpp_uma(distance_2d_m, frequency_ghz, h_bs_m, h_ue_m, h_e_m, los=True)
        pl_nlos = (13.54 + 39.08 * math.log10(d_3d) + 20 * math.log10(f_ghz)
                   - 0.6 * (h_ue - 1.5))
        pl = max(pl_los, pl_nlos)

    return pl


# ---------------------------------------------------------------------------
# 5. LOS Probability (3GPP TR 38.901 UMa)
# ---------------------------------------------------------------------------

def los_probability_uma(distance_2d_m: float, h_ue_m: float = 1.5) -> float:
    """
    Probability of Line-of-Sight for 3GPP UMa scenario.

    Args:
        distance_2d_m:  2D distance in meters.
        h_ue_m:         UE height in meters.

    Returns:
        LOS probability in [0, 1].

    Missing data:
        - This is a statistical model. For deterministic LOS, you need
          building footprints and ray-tracing (e.g., from OSM 3D data).
    """
    if distance_2d_m <= 18:
        return 1.0
    p = ((18 / distance_2d_m)
         + math.exp(-distance_2d_m / 63) * (1 - 18 / distance_2d_m))
    # Height correction for elevated UEs
    if h_ue_m > 13:
        C = ((h_ue_m - 13) / 10) ** 1.5
    else:
        C = 0.0
    return p * (1 + C * (5 / 4) * (distance_2d_m / 100) ** 3 * math.exp(-distance_2d_m / 150))


# ---------------------------------------------------------------------------
# Frequency lookup by radio technology
# ---------------------------------------------------------------------------
# These are typical/default frequencies. Actual frequencies depend on the
# specific operator and cell configuration — NOT available in OpenCellID.

TYPICAL_FREQUENCIES_MHZ = {
    'GSM':  900.0,   # GSM 900 (most common in Germany)
    'UMTS': 2100.0,  # UMTS 2100 (most common)
    'LTE':  1800.0,  # LTE Band 3 (most common in Germany)
    'NR':   3500.0,  # 5G NR n78 (most common in Germany)
}


def get_frequency_for_radio(radio: str) -> float:
    """Return typical frequency in MHz for a given radio technology."""
    return TYPICAL_FREQUENCIES_MHZ.get(radio.upper(), 900.0)


# ---------------------------------------------------------------------------
# Convenience: select model based on frequency
# ---------------------------------------------------------------------------

def compute_path_loss(
    distance_m: float,
    radio: str,
    frequency_mhz: float = None,
    h_bs_m: float = 30.0,
    h_ue_m: float = 1.5,
    environment: str = 'urban',
    model: str = 'auto',
) -> dict:
    """
    Compute path loss using the most appropriate model for the given radio type.

    Args:
        distance_m:     Distance in meters.
        radio:          Radio technology ('GSM', 'UMTS', 'LTE', 'NR').
        frequency_mhz:  Override frequency in MHz. If None, uses typical value.
        h_bs_m:         Base station antenna height in meters.
        h_ue_m:         UE height in meters.
        environment:    'urban', 'suburban', 'rural'.
        model:          'auto', 'fspl', 'hata', 'cost231', '3gpp'.

    Returns:
        dict with keys: 'fspl_db', 'model_db', 'model_name', 'frequency_mhz',
                        'los_probability', 'assumptions'.
    """
    if frequency_mhz is None:
        frequency_mhz = get_frequency_for_radio(radio)

    fspl_db = fspl(distance_m, frequency_mhz)
    los_prob = los_probability_uma(distance_m, h_ue_m)

    # Select model
    if model == 'auto':
        if frequency_mhz <= 1500:
            model = 'hata'
        elif frequency_mhz <= 2000:
            model = 'cost231'
        else:
            model = '3gpp'

    if model == 'fspl':
        model_db = fspl_db
        model_name = 'FSPL'
    elif model == 'hata':
        model_db = okumura_hata(distance_m, frequency_mhz, h_bs_m, h_ue_m, environment)
        model_name = 'Okumura-Hata'
    elif model == 'cost231':
        model_db = cost231_hata(distance_m, frequency_mhz, h_bs_m, h_ue_m, environment)
        model_name = 'COST-231 Hata'
    elif model == '3gpp':
        freq_ghz = frequency_mhz / 1000.0
        los = los_prob > 0.5
        model_db = path_loss_3gpp_uma(distance_m, freq_ghz, h_bs_m, h_ue_m, los=los)
        model_name = f'3GPP UMa ({"LoS" if los else "NLoS"})'
    else:
        model_db = fspl_db
        model_name = 'FSPL (fallback)'

    return {
        'fspl_db': round(fspl_db, 2),
        'model_db': round(model_db, 2),
        'model_name': model_name,
        'frequency_mhz': frequency_mhz,
        'los_probability': round(los_prob, 3),
        'assumptions': {
            'h_bs_m': h_bs_m,
            'h_ue_m': h_ue_m,
            'environment': environment,
        }
    }
