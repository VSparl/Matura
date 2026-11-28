#!/usr/bin/env python3
"""
finsim_t3_t8_scaffold.py -- pinning tool for the FinSim brief (final run, 2026-11-26).

Sources (client-pinned, see "FinSim -- Sources & Data References"):
- T3 burdens: ESTV Swiss Tax Calculator (swisstaxcalculator.estv.admin.ch),
  tax year 2026, single, no children, no confession, canton capitals;
  transcribed by the client on 2026-11-26.
- T1/T2/T5 parameters: brief sections 10/T1, T2, T5.
Outputs: t3_marginal_rates.csv, t8_golden_scenarios.csv (written next to this script).
"""
import os

TAX_YEAR = 2026
CANTONS = ["ZG", "ZH", "BE", "GE"]
INCOME_POINTS = [15000, 30000, 50000, 100000, 150000]
GOLDEN_PERSONA_AGE = 30      # single, employed, age 30 (BVG savings band 25-34)

# T1 employee rates
AHV_IVEO = 0.0435   # AHV/IV/EO employee share
ALV     = 0.011     # ALV employee share
NBU     = None      # not pinned -> app displays "varies by branch"

# T1/T2 BVG + 3a (2026)
BVG_ENTRY     = 22680    # Eintrittsschwelle
BVG_COORD     = 26460    # Koordinationsabzug
BVG_MAX_COORD = 64260    # max. koordinierter Lohn (cap on savings basis)
BVG_SAV_25_34 = 0.07      # Altersgutschrift age 25-34
THREE_A_CAP   = 7258      # 3a maximum, employed

# T5 AHV
AHV_MIN_PENSION  = 1260.0
AHV_YEARS_FULL   = 44
STUDENT_CONTR    = 530.0   # min. annual voluntary student contribution (Stand 01.01.2025)

# T3 published annual burdens (CHF), tax year 2026, single, no confession
BURDENS = {
    ("ZG", 15000): 0.0,     ("ZG", 30000): 215.0,   ("ZG", 50000): 1081.0,
    ("ZG", 100000): 5321.0, ("ZG", 150000): 12833.0,
    ("ZH", 15000): 49.0,    ("ZH", 30000): 1127.0,  ("ZH", 50000): 3253.0,
    ("ZH", 100000): 11848.0,("ZH", 150000): 23926.0,
    ("BE", 15000): 0.0,     ("BE", 30000): 2073.0,  ("BE", 50000): 5686.0,
    ("BE", 100000): 16366.0,("BE", 150000): 30468.0,
    ("GE", 15000): 25.0,    ("GE", 30000): 565.0,   ("GE", 50000): 3811.0,
    ("GE", 100000): 15484.0,("GE", 150000): 30043.0,
}

def _points(canton):
    return sorted(inc for (c, inc) in BURDENS if c == canton)

def _pairs(canton):
    # anchor at (0, 0); below the lowest published point, linear from zero (S1)
    return [(0, 0.0)] + [(p, BURDENS[(canton, p)]) for p in _points(canton)]

def tax_at(canton, income):
    if income <= 0:
        return 0.0
    pairs = _pairs(canton)
    for (x1, y1), (x2, y2) in zip(pairs, pairs[1:]):
        if x1 <= income <= x2:
            return y1 + (y2 - y1) * (income - x1) / (x2 - x1)
    (x1, y1), (x2, y2) = pairs[-2], pairs[-1]   # extrapolate with last band slope
    return y2 + (y2 - y1) * (income - x2) / (x2 - x1)

def marginal_at(canton, income):
    if income <= 0:
        return 0.0
    pairs = _pairs(canton)
    for (x1, y1), (x2, y2) in zip(pairs, pairs[1:]):
        if x1 <= income < x2:
            return (y2 - y1) / (x2 - x1)
    return (pairs[-1][1] - pairs[-2][1]) / (pairs[-1][0] - pairs[-2][0])

def social_annual(income):
    s = income * (AHV_IVEO + ALV)
    if NBU is not None:
        s += income * NBU
    return s

def bvg_annual(income, age):
    if income <= BVG_ENTRY:
        return 0.0
    if 25 <= age <= 34:
        coordinated = min(income - BVG_COORD, BVG_MAX_COORD)
        return max(0.0, coordinated) * BVG_SAV_25_34
    return 0.0

def tax_saved_3a(canton, income, amount):
    return marginal_at(canton, income) * min(amount, THREE_A_CAP)

def ahv_gap_cost_per_year():
    return AHV_MIN_PENSION / AHV_YEARS_FULL

def main():
    missing = [(c, p) for c in CANTONS for p in INCOME_POINTS if (c, p) not in BURDENS]
    assert not missing, f"missing burdens: {missing}"
    out = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(out, "t3_marginal_rates.csv"), "w", newline="") as f:
        f.write("canton,band_from,band_to,marginal_rate_pct\n")
        for c in CANTONS:
            pairs = _pairs(c)
            for (x1, y1), (x2, y2) in zip(pairs, pairs[1:]):
                f.write(f"{c},{x1},{x2},{(y2-y1)/(x2-x1)*100:.4f}\n")
    with open(os.path.join(out, "t8_golden_scenarios.csv"), "w", newline="") as f:
        f.write("canton,gross_income,expected_tax,expected_social,expected_bvg,expected_net\n")
        for c in CANTONS:
            for inc in INCOME_POINTS:
                tax = BURDENS[(c, inc)]
                soc = social_annual(inc)
                bvg = bvg_annual(inc, GOLDEN_PERSONA_AGE)
                f.write(f"{c},{inc},{tax:.2f},{soc:.2f},{bvg:.2f},{inc-tax-soc-bvg:.2f}\n")
    print(f"Wrote t3_marginal_rates.csv and t8_golden_scenarios.csv (tax year {TAX_YEAR}).")
    print(f"S9 gap rule: {ahv_gap_cost_per_year():.2f} CHF/month per missing min-level year.")
    print(f"Student voluntary AHV contribution: {STUDENT_CONTR:.0f} CHF/year (Stand 01.01.2025).")

if __name__ == "__main__":
    main()
