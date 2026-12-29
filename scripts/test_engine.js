/* test_engine.js — engine tests for engine.js. Run: node test_engine.js
 * Tiers mirror tests_sugarscape.py: UNIT (exact behavior), INVARIANT (must
 * hold for any run), CALIBRATION (observed ranges = regression tripwires).
 */
'use strict';
const { Sim } = require('./engine.js');

let failures = 0;
function check(name, cond, detail) {
  if (cond) console.log(`ok   ${name}${detail !== undefined ? ': ' + detail : ''}`);
  else { console.error(`FAIL ${name}${detail !== undefined ? ': ' + detail : ''}`); failures++; }
}
const finite = (v) => typeof v === 'number' && isFinite(v);
const wf = (x) => Math.pow(x.sugar, 1 - x.w) * Math.pow(x.spice, x.w);

// ── UNIT ────────────────────────────────────────────────────────────────
{
  const sim = new Sim({ seed: 1, pop: 1, spice: false });
  check('gini [1,2,3,4] = 0.25', Math.abs(sim.gini([1, 2, 3, 4]) - 0.25) < 1e-12);
  check('gini [0,0,0,10] = 0.75', Math.abs(sim.gini([0, 0, 0, 10]) - 0.75) < 1e-12);
  check('gini equal wealth = 0', sim.gini([5, 5, 5]) === 0);
  check('gini empty = 0', sim.gini([]) === 0);
}
{
  const sim = new Sim({ seed: 7, pop: 2, spice: true, trade: true, personality: false });
  const [a, b] = Array.from(sim.agents.values());
  a.sugar = 100; a.spice = 10; a.w = 0.5;    // MRS 10, spice-buyer
  b.sugar = 10;  b.spice = 100; b.w = 0.5;   // MRS 0.1, spice-seller
  const wa0 = wf(a), wb0 = wf(b);
  sim._bargain(a, b);
  check('bargain pareto-improves both', wf(a) > wa0 && wf(b) > wb0);
  check('price inside MRS window (0.1, 10)',
    sim._prices.length === 1 && sim._prices[0] > 0.1 && sim._prices[0] < 10,
    sim._prices.map(p => p.toFixed(3)).join(','));
}
{
  const sim = new Sim({ seed: 7, pop: 2, spice: true, trade: true, personality: false });
  const [a, b] = Array.from(sim.agents.values());
  a.sugar = 12; a.spice = 10; a.w = 0.5; a.N = 1.0;   // hoard = 4 sugar
  b.sugar = 10; b.spice = 100; b.w = 0.5;
  sim._bargain(a, b);
  check('BIS hoard buffer respected', a.spice >= 11 && a.sugar >= 4 - 1e-9,
    `sugar=${a.sugar.toFixed(2)}, spice=${a.spice}`);
}

// ── INVARIANT: full run with reproduction ───────────────────────────────
{
  const sim2 = new Sim({ seed: 11, pop: 500, regrow: 0.35, personality: true, trade: true, imitation: 0.15, reproduction: true, popCap: 1500 });
  let s2;
  for (let i = 0; i < 1000; i++) { sim2.tick(); if (i % 100 === 99) s2 = sim2.sample(); }
  check('pop cap is a hard invariant', s2.pop <= 1500, s2.pop);
  check('conservation: pop = founders + births - deaths',
    sim2.agents.size === 500 + sim2.births - sim2.deaths,
    `${sim2.agents.size} = 500 + ${sim2.births} - ${sim2.deaths}`);
  const types = Object.entries(s2.byType).filter(([, v]) => v.n > 0);
  check('multiple archetypes present', types.length >= 4,
    types.map(([k, v]) => `${k}:${v.n}`).join(' '));
  const L = sim2.lorenz(60);
  check('lorenz endpoints', L[0][1] === 0 && Math.abs(L[L.length - 1][1] - 1) < 1e-9);
}

// ── CALIBRATION: observed ranges (regression tripwires) ─────────────────
{
  const sim = new Sim({ seed: 11, pop: 500, regrow: 0.35, personality: false, trade: true, spice: true });
  let last;
  for (let i = 0; i < 1000; i++) { sim.tick(); if (i % 100 === 99) last = sim.sample(); }
  check('classic pop survives', last.pop >= 300 && last.pop <= 520, last.pop);
  check('classic gini in range', last.gini >= 0.05 && last.gini <= 0.5, last.gini.toFixed(3));
  check('classic price ~parity', last.pBar >= 0.6 && last.pBar <= 1.6, last.pBar.toFixed(3));
  check('classic trades happening', last.trades > 0, last.trades);
}
{
  const sim3 = new Sim({ seed: 11, pop: 500, regrow: 0.35, spice: false, trade: false, personality: false });
  let s3;
  for (let i = 0; i < 1000; i++) { sim3.tick(); if (i % 100 === 99) s3 = sim3.sample(); }
  check('malthus pop', s3.pop >= 50 && s3.pop <= 520, s3.pop);
  check('malthus price never used', isNaN(s3.price), String(s3.price));
}

if (failures) { console.error(`${failures} FAILURES`); process.exit(1); }
console.log('all engine tests passed');
