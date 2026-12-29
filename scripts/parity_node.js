/* parity_node.js — JS side of the cross-engine parity harness.
 * MUST mirror the matrix in parity.py (scenarios, seeds, ticks, pop).
 * Run: node parity_node.js ../results/parity_node.json
 */
'use strict';
const fs = require('fs');
const { Sim } = require('./engine.js');

// Mirrors sugarscape.SCENARIOS -- keep the two in lockstep.
const SCEN = {
  malthus:       { spice: false, trade: false, personality: false, imitation: 0,    reproduction: false },
  classic:       { spice: true,  trade: true,  personality: false, imitation: 0,    reproduction: false },
  personalities: { spice: true,  trade: true,  personality: true,  imitation: 0,    reproduction: false },
  imitation:     { spice: true,  trade: true,  personality: true,  imitation: 0.15, reproduction: false },
  full:          { spice: true,  trade: true,  personality: true,  imitation: 0.15, reproduction: true },
};
const SEEDS = [11, 22, 33, 44];
const TICKS = 600;
const POP = 500;

const out = {};
for (const [name, cfg] of Object.entries(SCEN)) {
  out[name] = [];
  for (const seed of SEEDS) {
    const sim = new Sim(Object.assign({ seed, pop: POP, regrow: 0.35, metab: 1.0, popCap: 1500 }, cfg));
    for (let i = 0; i < TICKS; i++) sim.tick();
    const s = sim.sample();
    out[name].push({
      seed, pop: s.pop, gini: s.gini, p_bar: s.pBar,
      w_mean: isFinite(s.wMean) ? s.wMean : null,
      w_sd: isFinite(s.wSd) ? s.wSd : null,
      mean_wealth: s.meanWealth,
    });
  }
  console.log(`[parity-js] ${name}: ` + out[name].map(r => `g=${r.gini.toFixed(3)},p=${r.p_bar.toFixed(2)}`).join(' '));
}
const path = process.argv[2] || '../results/parity_node.json';
fs.writeFileSync(path, JSON.stringify(out, null, 2));
console.log(`wrote ${path}`);
