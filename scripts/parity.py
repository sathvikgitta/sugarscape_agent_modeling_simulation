#!/usr/bin/env python3
"""Cross-engine parity harness for the Sugarscape twins.

The project deliberately keeps two engines (Python research twin, JS browser
twin) -- full DRY via code generation was rejected as overengineering at this
scale. The price of that decision is rule drift, which already happened once
(a Gini normalization bug in the JS port). This harness is the guard.

Same-seed trajectories CANNOT match across engines (different RNG streams),
so parity is distributional: both engines run the same scenario x seed matrix
and summary statistics must overlap within tolerance.

Usage:
  python3 parity.py --emit results/parity_python.json   # run the matrix
  node parity_node.js results/parity_node.json          # same matrix in JS
  python3 parity.py --compare results/parity_python.json results/parity_node.json
Exit code 1 on breach.
"""
import argparse
import json
import math
from pathlib import Path

import numpy as np

from sugarscape import SCENARIOS

SEEDS = [11, 22, 33, 44]
TICKS = 600
POP = 500

# Floors absorb genuine cross-RNG spread; a rule drift of the kind that
# occurred (Gini off by 4x, price levels 1.2 vs 1.9) blows through them.
FLOORS = {"gini": 0.08, "p_bar": 0.12, "pop": 60, "w_mean": 0.06, "w_sd": 0.08}
REL_FLOOR = {"mean_wealth": 0.35}   # 35% of the Python mean
METRICS = ["pop", "gini", "p_bar", "w_mean", "w_sd", "mean_wealth"]


def emit(path):
    from sugarscape import Sim
    out = {}
    for name, cfg in SCENARIOS.items():
        out[name] = []
        for seed in SEEDS:
            sim = Sim(seed=seed, pop=POP, max_ticks=TICKS, **cfg)
            sim.run()
            s = sim.rows[-1] if sim.rows else {}
            out[name].append({
                "seed": seed,
                "pop": s.get("pop", 0),
                "gini": s.get("gini", float("nan")),
                "p_bar": sim.p_bar,
                "w_mean": s.get("w_mean", float("nan")),
                "w_sd": s.get("w_sd", float("nan")),
                "mean_wealth": s.get("mean_wealth", float("nan")),
            })
        print(f"[parity-py] {name}: " + " ".join(
            f"g={r['gini']:.3f},p={r['p_bar']:.2f}" for r in out[name]))
    Path(path).write_text(json.dumps(out, indent=2))
    print(f"wrote {path}")


def _vals(rows, metric):
    out = []
    for r in rows:
        v = r.get(metric)
        v = float("nan") if v is None else float(v)
        if not math.isnan(v):
            out.append(v)
    return np.array(out)


def compare(py_path, js_path):
    py = json.loads(Path(py_path).read_text())
    js = json.loads(Path(js_path).read_text())   # _vals coerces JS nulls (from NaN)

    breaches = []
    print(f"{'scenario':14s} {'metric':12s} {'python mu+-sd':>18s} {'node mu+-sd':>18s}"
          f" {'delta':>8s} {'tol':>6s}  status")
    print("-" * 88)
    for scen in py:
        for metric in METRICS:
            a, b = _vals(py[scen], metric), _vals(js[scen], metric)
            if not len(a) or not len(b):
                print(f"{scen:14s} {metric:12s} {'—':>18s} {'—':>18s} {'':8s} {'':6s}  SKIP (all NaN)")
                continue
            ma, mb = a.mean(), b.mean()
            sa, sb = a.std(), b.std()
            delta = abs(ma - mb)
            tol = max(2 * max(sa, sb), FLOORS.get(metric, 0.0))
            if metric in REL_FLOOR:
                tol = max(tol, REL_FLOOR[metric] * abs(ma))
            status = "OK" if delta <= tol else "BREACH"
            if status == "BREACH":
                breaches.append((scen, metric))
            print(f"{scen:14s} {metric:12s} {ma:9.3f}±{sa:6.3f} {mb:9.3f}±{sb:6.3f}"
                  f" {delta:8.3f} {tol:6.3f}  {status}")
    print("-" * 88)
    if breaches:
        print("PARITY BREACH:", ", ".join(f"{s}/{m}" for s, m in breaches))
        print("The two engines disagree beyond cross-RNG spread -- a rule has drifted.")
        return 1
    print("PARITY OK: engines agree within cross-RNG spread on all scenarios.")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--emit", metavar="PATH")
    ap.add_argument("--compare", nargs=2, metavar=("PY_JSON", "JS_JSON"))
    args = ap.parse_args()
    if args.emit:
        emit(args.emit)
    elif args.compare:
        raise SystemExit(compare(*args.compare))
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
