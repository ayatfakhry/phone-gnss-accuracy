"""Signal frequencies and observation-code selection for GPS and Galileo.

RINEX stores carrier phase in cycles. Version 0.1 of this project combined
those cycles directly with pseudoranges in metres, which made the Hatch
filter reset on every epoch (so "smoothed" equalled raw) and made the
code-minus-carrier and ionosphere-free carrier values meaningless.
"""

C_LIGHT = 299792458.0
F_L1 = 1575.42e6  # GPS L1, Galileo E1
F_L5 = 1176.45e6  # GPS L5, Galileo E5a
LAMBDA_L1 = C_LIGHT / F_L1
LAMBDA_L5 = C_LIGHT / F_L5
GAMMA_15 = (F_L1 / F_L5) ** 2

# Preferred tracking-mode order; phones log different ones (Pixel 4: X, Pixel 6: Q).
L1_CODES = ("1C", "1X", "1B")
L5_CODES = ("5X", "5Q", "5I")


def pick(obs, codes):
    """First tracking mode present with a pseudorange.

    Returns (pseudorange_m, carrier_m, cn0, slip) or None. carrier_m is the
    carrier phase converted to metres, or None when the phone reported no
    valid accumulated delta range (blank or zero in RINEX). slip is True when
    the RINEX loss-of-lock indicator is set for that carrier.
    """
    for code in codes:
        pr = obs.get("C" + code)
        if pr is None or pr <= 0.0:
            continue
        cyc = obs.get("L" + code)
        lam = LAMBDA_L1 if code[0] == "1" else LAMBDA_L5
        car = cyc * lam if cyc else None
        return pr, car, obs.get("S" + code), bool(obs.get("LLI" + code))
    return None
