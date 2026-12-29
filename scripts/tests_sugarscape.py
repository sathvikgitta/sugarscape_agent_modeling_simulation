#!/usr/bin/env python3
"""Engine tests for sugarscape.py. Run: python3 tests_sugarscape.py [prefix]

Three tiers, deliberately distinct:
- UNIT (gini, bargain): pin exact behavior. These catch the bug classes that
  actually occurred -- the JS Gini normalization bug and cross-engine rule
  drift in the trade logic.
- INVARIANT (cap, accounting, extinction, lorenz): properties that must hold
  for ANY run, not observed ranges.
- CALIBRATION (price band, survival): ranges observed across seeds; regression
  tripwires, not proofs. Labeled as such.
"""
import sys
import time

import numpy as np

from sugarscape import Sim


def _welfare(a):
    return (a.sugar ** (1.0 - a.w)) * (a.spice ** a.w)


# ── UNIT ────────────────────────────────────────────────────────────────
def test_gini_known_values():
    sim = Sim(seed=1, pop=1, max_ticks=0)
    assert abs(sim._gini(np.array([1.0, 2.0, 3.0, 4.0])) - 0.25) < 1e-12
    assert abs(sim._gini(np.array([0.0, 0.0, 0.0, 10.0])) - 0.75) < 1e-12
    assert sim._gini(np.array([5.0, 5.0, 5.0])) == 0.0
    assert sim._gini(np.zeros(0)) == 0.0


def test_bargain_is_mutually_beneficial():
    """The core economic claim: MRS-bargaining must Pareto-improve both sides
    at a price strictly inside the MRS window."""
    sim = Sim(seed=7, pop=2, spice=True, trade=True, personality=False, max_ticks=0)
    a, b = list(sim.agents.values())
    a.sugar, a.spice, a.w = 100.0, 10.0, 0.5   # MRS_a = 10 (spice-buyer)
    b.sugar, b.spice, b.w = 10.0, 100.0, 0.5   # MRS_b = 0.1 (spice-seller)
    wa, wb = _welfare(a), _welfare(b)
    sim._bargain(a, b)
    assert sim._trade_prices, "a mutually profitable trade was available"
    assert _welfare(a) > wa, "buyer must gain"
    assert _welfare(b) > wb, "seller must gain"
    for p in sim._trade_prices:
        assert 0.1 < p < 10.0, f"price {p:.3f} outside the MRS window (0.1, 10)"


def test_bargain_respects_bis_hoard_buffer():
    """A high-N (BIS) agent must never trade its buffer away."""
    sim = Sim(seed=7, pop=2, spice=True, trade=True, personality=False, max_ticks=0)
    a, b = list(sim.agents.values())
    a.sugar, a.spice, a.w, a.N = 12.0, 10.0, 0.5, 1.0   # hoard = 4 sugar
    b.sugar, b.spice, b.w = 10.0, 100.0, 0.5
    sim._bargain(a, b)
    assert a.spice >= 11.0, "at least one unit should have traded"
    assert a.sugar >= 4.0 - 1e-9, f"buyer dipped below BIS buffer: sugar={a.sugar}"


# ── INVARIANTS ──────────────────────────────────────────────────────────
def test_population_cap_and_accounting():
    sim = Sim(seed=11, pop=500, regrow=0.35, personality=True, trade=True,
              imitation=0.15, reproduction=True, pop_cap=1500,
              max_ticks=500, sample_every=50)
    rows = sim.run()
    assert rows, "run must produce samples"
    assert all(r["pop"] <= 1500 for r in rows), "pop_cap must hold at every sample"
    assert sim.births > 0, "reproduction must fire within 500 ticks"
    assert len(sim.agents) == 500 + sim.births - sim.deaths, \
        "conservation: pop == founders + births - deaths"


def test_extinction_halts_the_run():
    # regrow=0 => pure drawdown of initial stocks; burn >= 2/tick guarantees
    # extinction. (Note: regrow=0.05 does NOT -- high-vision agents survive by
    # sweep-harvesting their vision neighborhood. Learned the hard way.)
    sim = Sim(seed=3, pop=60, regrow=0.0, metab=8.0, spice=False, trade=False,
              personality=False, max_ticks=5000, sample_every=25)
    sim.run()
    assert len(sim.agents) == 0
    assert sim.t < 5000, "run must stop at extinction, not run to max_ticks"


def test_lorenz_endpoints_monotone():
    sim = Sim(seed=11, pop=300, regrow=0.35, spice=True, trade=True,
              personality=True, max_ticks=300, sample_every=100)
    sim.run()
    assert all(0.0 <= r["gini"] <= 1.0 for r in sim.rows)
    assert sim.lorenz_end is not None, "surviving population must yield a Lorenz curve"
    p, cum = sim.lorenz_end
    assert p[0] == 0.0 and abs(p[-1] - 1.0) < 1e-12
    assert abs(cum[0]) < 1e-12 and abs(cum[-1] - 1.0) < 1e-9
    assert (np.diff(cum) >= -1e-12).all(), "Lorenz curve must be monotone"


# ── CALIBRATION (regression tripwires on observed ranges) ───────────────
def test_price_converges_near_parity():
    sim = Sim(seed=11, pop=500, regrow=0.35, spice=True, trade=True,
              personality=False, max_ticks=800, sample_every=100)
    rows = sim.run()
    assert rows[-1]["pop"] > 200, "classic world must stay populated"
    assert sum(r["trades"] for r in rows) > 0, "trades must occur"
    assert abs(sim.p_bar - 1.0) < 0.4, f"price level {sim.p_bar:.3f} far from parity"


def main():
    prefix = sys.argv[1] if len(sys.argv) > 1 else ""
    tests = [(n, f) for n, f in sorted(globals().items())
             if n.startswith("test_") and callable(f) and n.startswith(prefix)]
    failures = []
    for name, fn in tests:
        t0 = time.time()
        try:
            fn()
            print(f"PASS {name:42s} ({time.time() - t0:5.1f}s)")
        except AssertionError as e:
            print(f"FAIL {name:42s} ({time.time() - t0:5.1f}s)  {e}")
            failures.append(name)
    print(f"\n{len(tests) - len(failures)}/{len(tests)} passed")
    if failures:
        sys.exit(1)


if __name__ == "__main__":
    main()
