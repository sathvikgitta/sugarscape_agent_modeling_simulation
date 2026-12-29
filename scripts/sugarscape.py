#!/usr/bin/env python3
"""
sugarscape.py — a staged social-interaction ABM (Epstein & Axtell, "Growing
Artificial Societies", plus personality and imitation layers).

Build-path steps implemented here:
  1. Classic Sugarscape: sugar/spice landscape, metabolism, vision, movement,
     death -> emergent carrying capacity, trade, prices, wealth Gini.
  2. Personality: BIS/BAS + Big Five mapped onto concrete micro-decisions
     (see ARCHETYPES and the personality-to-mechanism table below).
  3. Imitation: success-biased copying of valuations -> fads / cascades.
  4. (optional) Reproduction with inheritance -> dynastic inequality.

PERSONALITY -> MECHANISM MAPPING (all knobs are constructed choices; sweep them)
  O openness      -> exploration: with prob 0.15*O the agent moves to a random
                     cell in its vision radius instead of the best one.
  C conscient.    -> discipline: effective metabolism *= (1 - 0.25*C).
  E extraversion  -> social radius for trade & imitation partners:
                     r = max(1, round(3*E)).
  A agreeableness -> bargaining concession: share of trade surplus given to
                     the other side = 0.2 + 0.6*avg(A_i, A_j).
  N neuroticism   -> BIS (Gray): hoard buffer = 4*N units of the good the
                     agent would give away in trade (never trades below it).
  BAS (Gray)      -> drive/priority: each tick agents move in order of
                     BAS + noise, so high-BAS agents claim scarce cells first.

Trade mechanics (Epstein & Axtell ch. IV):
  Welfare f(s, x) = s^(1-w) * x^w  (s=sugar, x=spice, w = spice-taste in [0.1,0.9])
  MRS_i = (w_i * s_i) / ((1-w_i) * x_i)   # sugar agent i pays for one spice
  If MRS_j < MRS_i, agent i buys spice from j at any price p in (MRS_j, MRS_i).
  p* splits the surplus by bargaining (concession above); agents exchange
  unit-by-unit until one side's MRS crosses p* or a BIS hoard buffer binds.
  The sequence of p* across the run IS the emergent price level.

Usage:
  python3 sugarscape.py --quick          # fast sanity run (300 ticks, 1 seed)
  python3 sugarscape.py                  # full scenario battery + sweep + figures
Outputs: results/*.csv and PNG figures (see make_figures).
"""

from __future__ import annotations

import argparse
import csv
import math
import random
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

# ----------------------------------------------------------------------------
# World constants
# ----------------------------------------------------------------------------
GRID = 50
SUGAR_PEAKS = [(12, 38), (38, 12)]   # (x, y) — one diagonal
SPICE_PEAKS = [(12, 12), (38, 38)]   # the other diagonal
PEAK_CAP = 4.0

ARCHETYPES = {
    #        O     C     E     A     N    BAS
    "Striver":   (0.30, 0.85, 0.50, 0.30, 0.30, 0.90),
    "Guardian":  (0.20, 0.80, 0.30, 0.50, 0.85, 0.25),
    "Connector": (0.50, 0.50, 0.95, 0.85, 0.40, 0.50),
    "Explorer":  (0.90, 0.40, 0.60, 0.50, 0.40, 0.60),
    "Adapter":   (0.50, 0.60, 0.50, 0.60, 0.50, 0.50),
}
ARCH_ORDER = list(ARCHETYPES.keys())

# Personality-off (classic homogeneous) agents use these neutral values:
NEUTRAL = dict(O=0.0, C=0.0, E=0.5, A=0.5, N=0.0, BAS=0.5)


def clip(v, lo, hi):
    return max(lo, min(hi, v))


# ----------------------------------------------------------------------------
# Landscape
# ----------------------------------------------------------------------------
def build_capacity(peaks):
    """Ring-shaped mountains: capacity 4 at the peak, decaying outward."""
    cap = np.zeros((GRID, GRID))
    xx, yy = np.meshgrid(np.arange(GRID), np.arange(GRID), indexing="ij")
    for (px, py) in peaks:
        d = np.sqrt((xx - px) ** 2 + (yy - py) ** 2)
        cap = np.maximum(cap, np.clip(PEAK_CAP - d / 5.5, 0, PEAK_CAP))
    return cap


# ----------------------------------------------------------------------------
# Agent
# ----------------------------------------------------------------------------
@dataclass
class Agent:
    aid: int
    x: int
    y: int
    sugar: float
    spice: float
    m_s: float            # sugar metabolism per tick
    m_x: float            # spice metabolism per tick
    vision: int
    w: float              # taste: welfare = s^(1-w) * x^w
    archetype: str
    O: float
    C: float
    E: float
    A: float
    N: float              # ~ Gray's BIS
    BAS: float
    age: int = 0
    alive: bool = True
    trades: int = 0

    @property
    def social_radius(self):
        return max(1, round(3.0 * self.E))

    @property
    def hoard(self):
        """BIS buffer: never trade away below this stock of the given good."""
        return 4.0 * self.N

    def mrs(self):
        """Sugar this agent would pay for one marginal unit of spice."""
        if self.spice <= 1e-9 or self.sugar <= 1e-9:
            return None
        return (self.w * self.sugar) / ((1.0 - self.w) * self.spice)

    def total_wealth(self, p_bar):
        return self.sugar + self.spice * p_bar


# ----------------------------------------------------------------------------
# Simulation
# ----------------------------------------------------------------------------
class Sim:
    def __init__(self, *, seed=11, pop=500, regrow=0.35, metab=1.0, vision_max=4,
                 trade=True, spice=True, personality=False, imitation=0.0,
                 reproduction=False, max_ticks=1000, sample_every=10,
                 pop_cap=1500):
        self.rng = random.Random(seed)
        self.np_rng = np.random.default_rng(seed)
        self.pop0 = pop
        self.regrow = regrow
        self.metab = metab
        self.vision_max = vision_max
        self.trade = trade
        self.spice = spice
        self.personality = personality
        self.imitation = imitation
        self.reproduction = reproduction
        self.pop_cap = pop_cap
        self.max_ticks = max_ticks
        self.sample_every = sample_every

        self.spice_on = spice                  # boolean: two-good world?
        self.sugar_cap = build_capacity(SUGAR_PEAKS)
        self.spice_cap = build_capacity(SPICE_PEAKS) if self.spice_on else np.zeros((GRID, GRID))
        self.sugar = self.sugar_cap.copy()
        self.spice = self.spice_cap.copy()
        self.occ = -np.ones((GRID, GRID), dtype=int)  # occupant agent id or -1

        self.agents: dict[int, Agent] = {}
        self._next_id = 0
        for _ in range(pop):
            self._spawn_random()

        self.p_bar = 1.0            # EMA of trade prices (sugar per spice)
        self.t = 0
        self.births = 0
        self.deaths = 0
        self.rows = []              # sampled metrics
        self.lorenz_end = None
        # per-tick accumulators
        self._trade_prices = []
        self._trade_qty = 0

    # -- spawning ------------------------------------------------------------
    def _spawn_random(self, archetype=None, parent=None):
        for _ in range(500):
            x = self.rng.randrange(GRID)
            y = self.rng.randrange(GRID)
            if self.occ[x, y] == -1:
                return self._spawn_at(x, y, archetype=archetype, parent=parent)
        return None

    def _spawn_at(self, x, y, archetype=None, parent=None):
        if archetype is None:
            archetype = self.rng.choice(ARCH_ORDER) if self.personality else "Neutral"
        if self.personality:
            base = ARCHETYPES.get(archetype, ARCHETYPES["Adapter"])
            O, C, E, A, N, BAS = (clip(base[i] + self.rng.gauss(0, 0.08), 0.0, 1.0) for i in range(6))
        else:
            O, C, E, A, N, BAS = (NEUTRAL[k] for k in ("O", "C", "E", "A", "N", "BAS"))

        if parent is not None:
            m_s = clip(parent.m_s * self.rng.uniform(0.8, 1.2), 0.1, 2.0)
            m_x = clip(parent.m_x * self.rng.uniform(0.8, 1.2), 0.1, 2.0) if self.spice_on else 0.0
            vision = int(clip(parent.vision + self.rng.choice([-1, 0, 1]), 1, self.vision_max))
            w = clip(parent.w + self.rng.gauss(0, 0.05), 0.1, 0.9)
            sugar, spice = 20.0, 20.0 if self.spice_on else 0.0
        else:
            m_s = self.rng.uniform(0.25, 1.25) * self.metab
            m_x = self.rng.uniform(0.25, 1.25) * self.metab if self.spice_on else 0.0
            vision = self.rng.randint(1, self.vision_max)
            w = self.rng.uniform(0.35, 0.65)
            sugar, spice = (self.rng.uniform(5, 25), self.rng.uniform(5, 25)) if self.spice_on \
                else (self.rng.uniform(5, 25), 0.0)

        a = Agent(self._next_id, x, y, sugar, spice, m_s, m_x, vision, w,
                  archetype, O, C, E, A, N, BAS)
        self._next_id += 1
        self.agents[a.aid] = a
        self.occ[x, y] = a.aid
        return a

    # -- main loop -----------------------------------------------------------
    def run(self):
        next_sample = 0
        while self.t < self.max_ticks and self.agents:
            self.step()
            if self.t >= next_sample:
                self._sample()
                next_sample += self.sample_every
        if self.agents:
            self.lorenz_end = self._lorenz()
        return self.rows

    def step(self):
        self.t += 1
        self._trade_prices = []       # per-tick accumulators (parity with engine.js)
        self._trade_qty = 0
        self._regrow()
        self._move_all()
        self._harvest_metabolize()
        if self.trade and self.spice_on:
            self._trade_all()
        if self.imitation > 0:
            self._imitate_all()
        if self.reproduction:
            self._reproduce_all()
        # Price index: per-tick EMA of the mean price struck this tick.
        # (Was per-sample; engine.js updates per tick -- the cadence mismatch
        # was a real cross-engine divergence. Aligned 2026-12-29 review.)
        if self._trade_prices:
            pm = float(np.mean(self._trade_prices))
            self.p_bar = 0.95 * self.p_bar + 0.05 * pm

    def _regrow(self):
        self.sugar = np.minimum(self.sugar_cap, self.sugar + self.regrow)
        if self.spice_on:
            self.spice = np.minimum(self.spice_cap, self.spice + self.regrow)

    def _move_all(self):
        # BAS = drive/priority: high-BAS agents move first and claim scarce cells.
        order = list(self.agents.values())
        # descending: highest BAS claims scarce cells first (as documented;
        # the original ascending sort silently inverted this)
        order.sort(key=lambda a: a.BAS + self.rng.random(), reverse=True)
        for a in order:
            if self.rng.random() < 0.15 * a.O:      # exploration (openness)
                cands = self._neighborhood(a.x, a.y, a.vision)
                self.rng.shuffle(cands)
            else:
                cands = self._ranked_cells(a)
            for (nx, ny) in cands:
                if self.occ[nx, ny] == -1:
                    self.occ[a.x, a.y] = -1
                    a.x, a.y = nx, ny
                    self.occ[nx, ny] = a.aid
                    break

    def _neighborhood(self, x, y, r):
        out = []
        for nx in range(max(0, x - r), min(GRID, x + r + 1)):
            for ny in range(max(0, y - r), min(GRID, y + r + 1)):
                if not (nx == x and ny == y):
                    out.append((nx, ny))
        out.append((x, y))
        return out

    def _ranked_cells(self, a):
        """E&A rule: move to the unoccupied cell that maximizes welfare gain.
        log-welfare (s^(1-w) x^w) => diminishing returns, so an agent short of
        one good is pulled toward it (migration between mountains)."""
        cells = self._neighborhood(a.x, a.y, a.vision)
        one_minus_w = 1.0 - a.w
        if self.spice_on:
            def score(c):
                return (one_minus_w * math.log1p(a.sugar + self.sugar[c])
                        + a.w * math.log1p(a.spice + self.spice[c]))
        else:
            def score(c):
                return math.log1p(a.sugar + self.sugar[c])
        cells.sort(key=score, reverse=True)
        return cells

    def _harvest_metabolize(self):
        for a in list(self.agents.values()):
            a.sugar += float(self.sugar[a.x, a.y])
            self.sugar[a.x, a.y] = 0.0
            if self.spice_on:
                a.spice += float(self.spice[a.x, a.y])
                self.spice[a.x, a.y] = 0.0
            eff = 1.0 - 0.25 * a.C            # discipline (conscientiousness)
            a.sugar -= a.m_s * eff
            a.spice -= a.m_x * eff
            a.age += 1
            if a.sugar < 0 or a.spice < 0:
                self._die(a)

    def _die(self, a):
        a.alive = False
        self.deaths += 1
        self.occ[a.x, a.y] = -1
        del self.agents[a.aid]

    # -- trade ----------------------------------------------------------------
    def _trade_all(self):
        order = list(self.agents.values())
        self.rng.shuffle(order)
        for a in order:
            if a.aid not in self.agents:
                continue
            partner = self._find_partner(a)
            if partner is not None:
                self._bargain(a, partner)

    def _find_partner(self, a):
        """Nearest-valuable partner within social radius (extraversion)."""
        mrs_a = a.mrs()
        if mrs_a is None:
            return None
        r = a.social_radius
        best = None
        for nx in range(max(0, a.x - r), min(GRID, a.x + r + 1)):
            for ny in range(max(0, a.y - r), min(GRID, a.y + r + 1)):
                pid = self.occ[nx, ny]
                if pid == -1 or pid == a.aid:
                    continue
                b = self.agents.get(pid)
                if b is None:
                    continue
                mrs_b = b.mrs()
                if mrs_b is None:
                    continue
                if abs(mrs_a - mrs_b) > 1e-6 and (
                        (mrs_a > mrs_b and a.sugar > a.hoard) or (mrs_b > mrs_a and a.spice > a.hoard)):
                    best = b
                    if mrs_a > mrs_b:
                        break   # a buys spice; good enough
        return best

    def _bargain(self, a, b):
        """Unit-by-unit exchange at a bargained price until MRS cross or buffers bind."""
        mrs_a, mrs_b = a.mrs(), b.mrs()
        if mrs_a is None or mrs_b is None or mrs_a == mrs_b:
            return
        if mrs_a < mrs_b:
            a, b = b, a                     # make `a` the spice-buyer (sugar-giver)
            mrs_a, mrs_b = mrs_b, mrs_a
        # concession (agreeableness): share of surplus left to buyer a
        concession = 0.2 + 0.6 * (a.A + b.A) / 2.0
        p_star = mrs_b + (mrs_a - mrs_b) * (1.0 - concession)
        if not (mrs_b < p_star < mrs_a) or p_star <= 0:
            return
        qty = 0
        for _ in range(4):                  # cap per encounter per tick
            if a.sugar - p_star < a.hoard:  # BIS buffer binds
                break
            if b.spice - 1.0 < b.hoard:
                break
            ma, mb = a.mrs(), b.mrs()
            if ma is None or mb is None or not (ma > p_star > mb):
                break
            a.sugar -= p_star
            a.spice += 1.0
            b.sugar += p_star
            b.spice -= 1.0
            qty += 1
        if qty > 0:
            a.trades += qty
            b.trades += qty
            self._trade_prices.append(p_star)
            self._trade_qty += qty

    # -- imitation ------------------------------------------------------------
    def _imitate_all(self):
        """Success-biased copying: adopt the valuation of a richer neighbor."""
        for a in list(self.agents.values()):
            if self.rng.random() > self.imitation:
                continue
            r = a.social_radius
            best, best_w = None, -1.0
            wa = a.total_wealth(self.p_bar)
            for nx in range(max(0, a.x - r), min(GRID, a.x + r + 1)):
                for ny in range(max(0, a.y - r), min(GRID, a.y + r + 1)):
                    pid = self.occ[nx, ny]
                    if pid == -1 or pid == a.aid:
                        continue
                    b = self.agents.get(pid)
                    if b is None:
                        continue
                    wb = b.total_wealth(self.p_bar)
                    if wb > best_w:
                        best, best_w = b, wb
            if best is not None and best_w > 1.05 * max(wa, 1e-9):
                a.w = clip(best.w + self.rng.gauss(0, 0.01), 0.1, 0.9)

    # -- reproduction ----------------------------------------------------------
    def _reproduce_all(self):
        for a in list(self.agents.values()):
            if len(self.agents) >= self.pop_cap:   # hard invariant: pop <= pop_cap
                break
            if a.age < 20:
                continue
            if a.total_wealth(self.p_bar) < 60:
                continue
            if self.rng.random() > 0.05:
                continue
            if a.sugar < 25 or (self.spice_on and a.spice < 25):
                continue
            # child appears nearby; parent pays 20 sugar + 20 spice
            spots = [(nx, ny)
                     for nx in range(max(0, a.x - 3), min(GRID, a.x + 4))
                     for ny in range(max(0, a.y - 3), min(GRID, a.y + 4))
                     if self.occ[nx, ny] == -1]
            if not spots:
                continue
            a.sugar -= 20.0
            a.spice -= 20.0
            self.births += 1
            cx, cy = self.rng.choice(spots)
            child = self._spawn_at(cx, cy, archetype=a.archetype, parent=a)
            # personality inherited with mutation (like metabolism/vision/w above)
            for attr in ("O", "C", "E", "A", "N", "BAS"):
                setattr(child, attr, clip(getattr(a, attr) + self.rng.gauss(0, 0.05), 0.0, 1.0))

    # -- metrics ---------------------------------------------------------------
    def _wealth_array(self):
        if not self.agents:
            return np.zeros(0)
        return np.array([a.total_wealth(self.p_bar) for a in self.agents.values()])

    def _gini(self, w):
        if len(w) == 0 or w.sum() <= 1e-12:
            return 0.0
        ws = np.sort(w)
        n = len(ws)
        cum = np.cumsum(ws)
        return float((n + 1 - 2 * (cum / cum[-1]).sum()) / n)

    def _lorenz(self):
        w = self._wealth_array()
        if len(w) == 0:
            return (np.array([0, 1]), np.array([0, 1]))
        ws = np.sort(w)
        cum = np.concatenate([[0.0], np.cumsum(ws)]) / max(ws.sum(), 1e-12)
        p = np.linspace(0.0, 1.0, len(cum))
        return p, cum

    def _sample(self):
        w = self._wealth_array()
        gini = self._gini(w)
        if self.spice_on:
            ws = [a.w for a in self.agents.values()]
            w_mean = float(np.mean(ws)) if ws else float("nan")
            w_sd = float(np.std(ws)) if ws else float("nan")
        else:
            w_mean = w_sd = float("nan")

        by_type = {name: [0, 0.0] for name in set(
            a.archetype for a in self.agents.values()) | set(ARCH_ORDER) | {"Neutral"}}
        for a in self.agents.values():
            by_type[a.archetype][0] += 1
            by_type[a.archetype][1] += a.total_wealth(self.p_bar)
        row = dict(
            t=self.t, pop=len(self.agents), gini=gini,
            births=self.births, deaths=self.deaths,
            mean_wealth=float(w.mean()) if len(w) else 0.0,
            p_bar=self.p_bar,
            trades=self._trade_qty, trade_price=float(np.mean(self._trade_prices))
            if self._trade_prices else float("nan"),
            w_mean=w_mean, w_sd=w_sd,
        )
        for name, (cnt, tot) in by_type.items():
            row[f"n_{name}"] = cnt
            row[f"wealth_{name}"] = tot / cnt if cnt else float("nan")
        self.rows.append(row)


# ----------------------------------------------------------------------------
# Scenario battery
# ----------------------------------------------------------------------------
SCENARIOS = {
    #                 spice trade pers  imit  repro
    "malthus":       dict(spice=False, trade=False, personality=False, imitation=0.0,  reproduction=False),
    "classic":       dict(spice=True,  trade=True,  personality=False, imitation=0.0,  reproduction=False),
    "personalities": dict(spice=True,  trade=True,  personality=True,  imitation=0.0,  reproduction=False),
    "imitation":     dict(spice=True,  trade=True,  personality=True,  imitation=0.15, reproduction=False),
    "full":          dict(spice=True,  trade=True,  personality=True,  imitation=0.15, reproduction=True),
}


def run_scenario(name, cfg, seed, ticks, pop, outdir, regrow, metab):
    t0 = time.time()
    sim = Sim(seed=seed, pop=pop, max_ticks=ticks, regrow=regrow, metab=metab, **cfg)
    rows = sim.run()
    keys = sorted({k for r in rows for k in r})
    path = Path(outdir) / f"metrics_{name}_s{seed}.csv"
    with open(path, "w", newline="") as f:
        wtr = csv.DictWriter(f, fieldnames=keys)
        wtr.writeheader()
        wtr.writerows(rows)
    if sim.lorenz_end is not None:
        p, cum = sim.lorenz_end
        with open(Path(outdir) / f"lorenz_{name}_s{seed}.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["pop_share", "wealth_share"])
            w.writerows(zip(p, cum))
    last = rows[-1] if rows else {}
    print(f"[{name:12s} seed={seed}] t={sim.t:5d} pop={last.get('pop', 0):4d} "
          f"gini={last.get('gini', float('nan')):.3f} p_bar={sim.p_bar:.2f} "
          f"births={sim.births} deaths={sim.deaths} "
          f"trades_total_sampled={sum(r.get('trades', 0) for r in rows)} "
          f"({time.time() - t0:.0f}s)")
    return rows


def aggregate(all_rows):
    """Mean across seeds, aligned on t."""
    import collections
    by_t = collections.defaultdict(list)
    for rows in all_rows:
        for r in rows:
            by_t[r["t"]].append(r)
    out = []
    for t in sorted(by_t):
        rs = by_t[t]
        keys = rs[0].keys()
        row = {"t": t}
        for k in keys:
            if k == "t":
                continue
            vals = np.array([r.get(k, float("nan")) for r in rs], dtype=float)
            good = vals[~np.isnan(vals)]
            row[k] = float(good.mean()) if good.size else float("nan")
        out.append(row)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ticks", type=int, default=1000)
    ap.add_argument("--pop", type=int, default=500)
    ap.add_argument("--regrow", type=float, default=0.35)
    ap.add_argument("--metab", type=float, default=1.0)
    ap.add_argument("--seeds", type=int, nargs="+", default=[11, 22])
    ap.add_argument("--outdir", default="results")
    ap.add_argument("--quick", action="store_true", help="fast sanity check")
    ap.add_argument("--sweep", action="store_true", help="parameter sweep (designer's-curse check)")
    args = ap.parse_args()

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    if args.quick:
        args.ticks, args.seeds = 300, [11]

    battery = SCENARIOS
    if args.quick:
        battery = {"classic": SCENARIOS["classic"], "personalities": SCENARIOS["personalities"]}

    results = {}
    for name, cfg in battery.items():
        results[name] = [run_scenario(name, cfg, s, args.ticks, args.pop, outdir,
                                      args.regrow, args.metab)
                         for s in args.seeds]

    # Parameter sweep on the personalities scenario: how stable is "the result"?
    sweep_rows = []
    if args.sweep and not args.quick:
        for regrow in (0.2, 0.35, 0.7):
            for metab in (0.8, 1.2):
                sim = Sim(seed=11, pop=args.pop, regrow=regrow, metab=metab,
                          personality=True, trade=True, max_ticks=600)
                sim.run()
                last = sim.rows[-1] if sim.rows else {}
                sweep_rows.append(dict(regrow=regrow, metab=metab,
                                       pop=last.get("pop", 0),
                                       gini=last.get("gini", float("nan")),
                                       p_bar=sim.p_bar))
                print(f"[sweep regrow={regrow} metab={metab}] pop={last.get('pop', 0)} "
                      f"gini={last.get('gini', float('nan')):.3f}")
        with open(outdir / "sweep.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(sweep_rows[0].keys()))
            w.writeheader()
            w.writerows(sweep_rows)

    # Save aggregates
    for name, rows_list in results.items():
        agg = aggregate(rows_list)
        if not agg:
            continue
        keys = ["t"] + [k for k in agg[0] if k != "t"]
        with open(outdir / f"agg_{name}.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            w.writerows(agg)

    print("done")


if __name__ == "__main__":
    main()
