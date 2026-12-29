# Sugarscape Lab — a social-interaction ABM, built, reviewed, and corrected

An Epstein–Axtell Sugarscape grown in staged layers: the classic two-good world
first — prices and wealth Gini emerge from nothing — then personalities
(BIS/BAS + Big Five mapped onto concrete micro-decisions), success-biased
imitation, and reproduction with inheritance. Those layers are implemented in
two synchronized engines, and this version is the product of a full engineering
review that **found and fixed three real defects, including one that had
silently flipped a scientific conclusion** (see "Correction log"). The results
below are from the corrected engines.

| Artifact | What it is |
|---|---|
| **`sugarscape_lab.html`** | Self-contained interactive lab (open in any browser). Presets layer the society up step by step. The repo copy is a prebuilt snapshot — `build_lab.py` assembles the latest (template + engine.js + inlined GSAP motion). |
| **`scripts/sugarscape.py`** | Python research twin: batch runs, sweeps, and the next model layers. |
| `scripts/engine.js` | Browser twin of the same rules; the lab embeds it. |
| figures (fig1–fig5) | Evidence figures for the results below — regenerate with `make_figures.py` (see "Reproducing everything"); every run is seeded, so they reproduce exactly. |
| `scripts/tests_sugarscape.py`, `scripts/test_engine.js` | Engine test suites (unit economics, invariants, calibration tripwires). |
| `scripts/parity.py`, `scripts/parity_node.js` | Cross-engine parity harness — the guard against rule drift between the twins. |
| `results/` | Designer's-curse sweep + cross-engine parity matrices (JSON). The full per-seed battery CSVs and Lorenz curves regenerate via the commands below. |

## What the corrected battery shows (seed-averaged, tick 1000)

| Scenario | Gini | Price p̄ | Population | The point |
|---|---|---|---|---|
| one good, no trade | 0.32 | — | 358 | Malthusian equilibrium — and the *most* unequal of the no-heir worlds |
| + spice & trade | 0.25 | 0.98 | 384 | **Prices emerge** near parity; trade *reduces* inequality vs. autarky |
| + personalities | 0.23 | 0.97 | 426 | Heterogeneous agents trade their way to similar inequality |
| + imitation | 0.25 | 0.97 (seed-volatile 0.8–1.1) | 432 | Valuations drift slowly, direction is seed-dependent |
| + inheritance (full) | **0.42** | 0.79 | 1500 (cap) | Inequality compounds across generations |

Findings worth internalizing:

1. **Behavioral niches are real — and they crown the *documented* winner.**
   In the full society, Strivers (high-BAS, low-N) go from 18.8% → 37.4% of
   the population while Connectors and Adapters fade. The wealth-gated birth
   rule plus first claim on scarce cells selects for drive. Nobody wrote
   "Strivers win". *(fig3)* — But see the correction log: under the buggy
   inverted move order, *Guardians* had dominated instead. Same world, one
   scheduling direction flipped, different winner. **Selection here is driven
   by an interaction between a micro-implementation detail and a personality
   trait** — the designer's curse operating at the code level.

2. **Imitation is real but gentle at rate 0.15.** Valuations drift off the
   founder mean by ±0.05–0.07, in different directions on different seeds;
   dispersion persists rather than collapsing to a convention. No runaway
   fads in the corrected engine. The lesson from the review: an earlier,
   more dramatic "cascade" reading was an artifact of a noise bug — trust
   results only after the engines agree. *(fig4)*

3. **The designer's curse, measured.** Same rules, same agents — only
   regrowth and metabolism change — and Gini swings 0.12→0.28 and carrying
   capacity 290→496. *(fig5, the sweep)* Any behavioral claim is conditional
   on the world you plugged in.

4. **Trade as an equalizing force.** The no-trade world (Gini 0.32) is
   *more* unequal than the trade world (0.25): bargaining lets the
   resource-poor convert their scarce good into survival. Epstein & Axtell
   saw the same direction.

## Correction log (the review that changed the results)

Three defects found after the first delivery, all fixed and now guarded:

1. **Inverted movement priority** (both engines). The design docs said
   "high-BAS agents move first"; the sort was ascending, so they moved
   *last*. Fixed to descending. This **flipped the niche result** from
   "Guardians dominate" (43.9%) to "Strivers dominate" (37.4%) — both runs
   are preserved in the results as a demonstration of how sensitive ABM
   conclusions are to micro-implementation.
2. **Silent RNG API mismatch in the JS engine.** `gauss()` ignored its
   `(mu, sigma)` arguments and returned N(0,1), so every call site's
   `gauss(0, 0.01)` got 100× the intended noise — caricatured personalities,
   runaway imitation cascades, prices at 1.9 instead of ~1.0. Caught by the
   parity harness (JS imitation Gini 0.40 vs Python 0.25 across 4 seeds
   each), *not* by code reading. Fixed; parity now passes on all scenarios.
3. **Soft population cap + a test tuned to match it.** The cap was checked
   once per tick (overshoot to 1518) and the test bound had been widened to
   1550 to pass — a tautology. The cap is now a hard invariant checked in
   the birth loop, and the test asserts `pop ≤ pop_cap` plus the exact
   conservation law `pop = founders + births − deaths`.

Also learned: `regrow=0.05` does *not* guarantee extinction — high-vision
agents survive by **sweep-harvesting** their vision neighborhood (~4/tick
income). The extinction test now uses `regrow=0` (pure drawdown). The
Malthusian floor depends on the vision×regrowth interaction, not regrowth
alone.

## The personality → mechanism mapping (constructed — sweep before believing)

| Trait | Mechanism |
|---|---|
| **N** (≈ Gray's BIS) | hoard buffer `4·N`: never trade below it |
| **BAS** (drive) | move priority each tick — high-BAS claims scarce cells first |
| **O** | with prob `0.15·O`, explore to a random site in vision |
| **C** | effective metabolism ×(1−0.25·C) |
| **E** | social radius for trade & imitation: `max(1, round(3E))` |
| **A** | concedes `0.2+0.6·avg(A)` of the bargaining surplus |

Trade is Epstein–Axtell MRS-bargaining: agents exchange unit-by-unit at a
bargained price inside the mutual-gain window until MRS cross or a hoard
buffer binds. The price chart in the lab is that price sequence — the "law of
one price" is coded nowhere.

## Reproducing everything

```bash
cd scripts
python3 tests_sugarscape.py            # Python engine suite (~1 min)
node test_engine.js                    # JS engine suite (~1 min)
python3 sugarscape.py --quick          # 300-tick sanity run
node parity_node.js ../results/parity_node.json      # JS parity matrix
python3 parity.py --emit ../results/parity_python.json  # Python matrix (~5 min)
python3 parity.py --compare ../results/parity_python.json ../results/parity_node.json
python3 sugarscape.py --outdir ../results --sweep    # full battery + sweep
python3 make_figures.py                # regenerates the 5 figures
python3 build_lab.py                   # rebuilds lab (inlines GSAP from scripts/vendor/ + engine.js)
```

First build? `build_lab.py` needs GSAP once:
`curl -fsSL https://cdn.jsdelivr.net/npm/gsap@3.13.0/dist/gsap.min.js -o scripts/vendor/gsap.min.js`
(GSAP is not committed; the lab inlines it so the shipped HTML still works offline.)

## How to use the lab

1. Open `sugarscape_lab.html`, press ▶ Play.
2. Click presets 0→4 and watch the stats panel and charts react.
3. Switch world views: **Landscape**, **Archetypes** (who lives where),
   **Wealth** (who's rich where).
4. Hit 🎲 several times — single runs prove nothing. In the full society the
   *price level* is genuinely seed-volatile (observed 0.4–1.4 across seeds
   and engines with identical rules); the Gini is much more stable.
5. Try flipping the world: harsh worlds compress the price level and raise
   the Gini — and note who wins changes with world harshness.

## Roadmap — next layers (status, memory, norms, LLM agents)

- **Step 4 (status + costly signals):** add `status` = local wealth rank
  within social radius; visible wasteful consumption; watch Veblen dynamics.
  The trade loop is where a "signal good" plugs in.
- **Step 5 (memory + self-model):** give agents event memory (trades,
  near-death) and let hoard/valuation rules *learn* from it — regret-driven
  vs. purpose-driven types emerging from experience, not priors.
- **Step 6 (norms/institutions):** per-neighborhood norm vectors agents can
  vote on and enforce by trade exclusion — Ostrom in ~100 lines.
- **LLM agents later:** the decision points (move / trade / imitate /
  reproduce) are the API an LLM-backed agent implements; world, accounting,
  and metrics stay untouched.

## Honest limitations

- The personality mapping is one plausible encoding — a hypothesis generator,
  not a calibration. The Striver/Guardian flip shows conclusions here are
  sensitive to mechanism details; treat any single-run niche story as a
  *question for a 50-seed sweep*, not an answer.
- Parity is distributional (4 seeds × 5 scenarios × 600 ticks): the engines
  agree within cross-RNG spread, but same-seed trajectories will never match.
  Full-scenario price levels pass parity only with wide tolerance — they are
  intrinsically seed-volatile in both engines.
- Two seeds per scenario in the battery is a demonstration; the parity matrix
  (4 seeds) and the sweep are the sturdier evidence, and neither is statistics.
- Gini in the full scenario partly reflects birth-endowment transfers
  (children endowed with 20+20 from parents) — dynastic mechanics, not just
  market luck.
