/* engine.js — Sugarscape + personalities + imitation, mirroring scripts/sugarscape.py
 * Rules and constants are kept in lockstep with the Python model so results match.
 * DOM-free: testable under Node, inlined into sugarscape_lab.html.
 */
'use strict';

const GRID = 50;
const SUGAR_PEAKS = [[12, 38], [38, 12]];
const SPICE_PEAKS = [[12, 12], [38, 38]];
const PEAK_CAP = 4.0;

const ARCHETYPES = {
  //          O    C    E    A    N   BAS
  Striver:   [0.30, 0.85, 0.50, 0.30, 0.30, 0.90],
  Guardian:  [0.20, 0.80, 0.30, 0.50, 0.85, 0.25],
  Connector: [0.50, 0.50, 0.95, 0.85, 0.40, 0.50],
  Explorer:  [0.90, 0.40, 0.60, 0.50, 0.40, 0.60],
  Adapter:   [0.50, 0.60, 0.50, 0.60, 0.50, 0.50],
};
const ARCH_ORDER = Object.keys(ARCHETYPES);
const NEUTRAL = { O: 0.0, C: 0.0, E: 0.5, A: 0.5, N: 0.0, BAS: 0.5 };

function clip(v, lo, hi) { return v < lo ? lo : (v > hi ? hi : v); }

/* BIS hoard buffer (Gray): never trade below this stock of the good you give
 * away. Single definition, used by partner search and bargaining. */
const hoard = (a) => 4 * a.N;

/* Deterministic PRNG (mulberry32) + gaussian helper */
function makeRng(seed) {
  let a = seed >>> 0;
  const next = function () {
    a |= 0; a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  // Box-Muller, with (mu, sigma) parameters to match Python's random.gauss.
  // (The original signature took no arguments, so every call site's
  // gauss(0, 0.01) silently returned N(0,1) -- a 100x noise error caught by
  // the parity harness, not by code review.)
  next.gauss = function (mu = 0, sigma = 1) {
    let u = 0, v = 0;
    while (u === 0) u = next();
    while (v === 0) v = next();
    return mu + sigma * Math.sqrt(-2.0 * Math.log(u)) * Math.cos(2.0 * Math.PI * v);
  };
  next.uniform = function (lo, hi) { return lo + (hi - lo) * next(); };
  next.range = function (n) { return Math.floor(next() * n) % n; };
  return next;
}

function buildCapacity(peaks) {
  const cap = new Float64Array(GRID * GRID);
  for (let y = 0; y < GRID; y++) {
    for (let x = 0; x < GRID; x++) {
      let c = 0;
      for (const [px, py] of peaks) {
        const d = Math.sqrt((x - px) * (x - px) + (y - py) * (y - py));
        c = Math.max(c, clip(PEAK_CAP - d / 5.5, 0, PEAK_CAP));
      }
      cap[x + y * GRID] = c;
    }
  }
  return cap;
}

class Sim {
  constructor(opts) {
    const o = Object.assign({
      seed: 11, pop: 500, regrow: 0.35, metab: 1.0, visionMax: 4,
      trade: true, spice: true, personality: false, imitation: 0.0,
      reproduction: false, popCap: 1500,
    }, opts || {});
    this.rng = makeRng(o.seed);
    this.pop0 = o.pop;
    this.regrow = o.regrow;
    this.metab = o.metab;
    this.visionMax = o.visionMax;
    this.trade = o.trade;
    this.spiceOn = o.spice;
    this.personality = o.personality;
    this.imitation = o.imitation;
    this.reproduction = o.reproduction;
    this.popCap = o.popCap;

    this.sugarCap = buildCapacity(SUGAR_PEAKS);
    this.spiceCap = this.spiceOn ? buildCapacity(SPICE_PEAKS) : new Float64Array(GRID * GRID);
    this.sugar = this.sugarCap.slice();
    this.spice = this.spiceCap.slice();
    this.occ = new Int32Array(GRID * GRID).fill(-1);

    this.agents = new Map();   // aid -> agent
    this._nextId = 0;
    for (let i = 0; i < this.pop0; i++) this._spawnRandom();

    this.pBar = 1.0;
    this.t = 0;
    this.births = 0;
    this.deaths = 0;
    this.tradesThisTick = 0;
    this.priceTick = NaN;      // mean trade price this tick
    this._prices = [];
  }

  /* -- spawning ------------------------------------------------------------ */
  _spawnRandom(archetype, parent) {
    for (let i = 0; i < 500; i++) {
      const x = this.rng.range(GRID), y = this.rng.range(GRID);
      if (this.occ[x + y * GRID] === -1) return this._spawnAt(x, y, archetype, parent);
    }
    return null;
  }

  _spawnAt(x, y, archetype, parent) {
    if (!archetype) {
      archetype = this.personality ? ARCH_ORDER[this.rng.range(ARCH_ORDER.length)] : 'Neutral';
    }
    let O, C, E, A, N, BAS;
    if (this.personality) {
      const base = ARCHETYPES[archetype] || ARCHETYPES.Adapter;
      O = clip(base[0] + this.rng.gauss(0, 0.08), 0, 1);
      C = clip(base[1] + this.rng.gauss(0, 0.08), 0, 1);
      E = clip(base[2] + this.rng.gauss(0, 0.08), 0, 1);
      A = clip(base[3] + this.rng.gauss(0, 0.08), 0, 1);
      N = clip(base[4] + this.rng.gauss(0, 0.08), 0, 1);
      BAS = clip(base[5] + this.rng.gauss(0, 0.08), 0, 1);
    } else {
      O = NEUTRAL.O; C = NEUTRAL.C; E = NEUTRAL.E; A = NEUTRAL.A; N = NEUTRAL.N; BAS = NEUTRAL.BAS;
    }

    let mS, mX, vision, w, sugar, spice;
    if (parent) {
      mS = clip(parent.mS * this.rng.uniform(0.8, 1.2), 0.1, 2.0);
      mX = this.spiceOn ? clip(parent.mX * this.rng.uniform(0.8, 1.2), 0.1, 2.0) : 0.0;
      vision = Math.round(clip(parent.vision + [-1, 0, 1][this.rng.range(3)], 1, this.visionMax));
      w = clip(parent.w + this.rng.gauss(0, 0.05), 0.1, 0.9);
      sugar = 20.0; spice = this.spiceOn ? 20.0 : 0.0;
    } else {
      mS = this.rng.uniform(0.25, 1.25) * this.metab;
      mX = this.spiceOn ? this.rng.uniform(0.25, 1.25) * this.metab : 0.0;
      vision = 1 + this.rng.range(this.visionMax);
      w = this.rng.uniform(0.35, 0.65);
      sugar = this.rng.uniform(5, 25);
      spice = this.spiceOn ? this.rng.uniform(5, 25) : 0.0;
    }

    const a = {
      aid: this._nextId++, x, y, sugar, spice, mS, mX, vision, w,
      archetype, O, C, E, A, N, BAS, age: 0, alive: true,
    };
    this.agents.set(a.aid, a);
    this.occ[x + y * GRID] = a.aid;
    return a;
  }

  /* -- main loop ------------------------------------------------------------ */
  tick() {
    this.t += 1;
    this.tradesThisTick = 0;
    this._prices.length = 0;
    this._regrow();
    this._moveAll();
    this._harvestMetabolize();
    if (this.trade && this.spiceOn) this._tradeAll();
    if (this.imitation > 0) this._imitateAll();
    if (this.reproduction) this._reproduceAll();
    this.priceTick = this._prices.length
      ? this._prices.reduce((s, v) => s + v, 0) / this._prices.length : NaN;
    if (this._prices.length) {
      this.pBar = 0.95 * this.pBar + 0.05 * this.priceTick;
    }
    return this;
  }

  _regrow() {
    const { sugar, sugarCap, spice, spiceCap } = this;
    for (let i = 0; i < sugar.length; i++) {
      sugar[i] = Math.min(sugarCap[i], sugar[i] + this.regrow);
      if (this.spiceOn) spice[i] = Math.min(spiceCap[i], spice[i] + this.regrow);
    }
  }

  _moveAll() {
    // BAS = drive/priority: high-BAS agents move first and claim scarce cells.
    const order = Array.from(this.agents.values());
    for (const a of order) a._order = a.BAS + this.rng();
    order.sort((p, q) => q._order - p._order);   // descending: high BAS moves first
    for (const a of order) {
      let cands;
      if (this.rng() < 0.15 * a.O) {           // exploration (openness)
        cands = this._neighborhood(a.x, a.y, a.vision);
        // Fisher-Yates shuffle
        for (let i = cands.length - 1; i > 0; i--) {
          const j = this.rng.range(i + 1);
          [cands[i], cands[j]] = [cands[j], cands[i]];
        }
      } else {
        cands = this._rankedCells(a);
      }
      for (const [nx, ny] of cands) {
        if (this.occ[nx + ny * GRID] === -1) {
          this.occ[a.x + a.y * GRID] = -1;
          a.x = nx; a.y = ny;
          this.occ[nx + ny * GRID] = a.aid;
          break;
        }
      }
    }
  }

  _neighborhood(x, y, r) {
    const out = [];
    const x0 = Math.max(0, x - r), x1 = Math.min(GRID - 1, x + r);
    const y0 = Math.max(0, y - r), y1 = Math.min(GRID - 1, y + r);
    for (let nx = x0; nx <= x1; nx++)
      for (let ny = y0; ny <= y1; ny++)
        if (!(nx === x && ny === y)) out.push([nx, ny]);
    out.push([x, y]);
    return out;
  }

  _rankedCells(a) {
    // E&A rule: maximize log-welfare gain of harvesting the cell
    // (diminishing returns => pulled toward the good you lack).
    const cells = this._neighborhood(a.x, a.y, a.vision);
    const oneMinusW = 1.0 - a.w;
    const sugar = this.sugar, spice = this.spice;
    if (this.spiceOn) {
      for (const c of cells) {
        const i = c[0] + c[1] * GRID;
        c[2] = oneMinusW * Math.log(1 + a.sugar + sugar[i]) + a.w * Math.log(1 + a.spice + spice[i]);
      }
    } else {
      for (const c of cells) {
        const i = c[0] + c[1] * GRID;
        c[2] = Math.log(1 + a.sugar + sugar[i]);
      }
    }
    cells.sort((p, q) => q[2] - p[2]);
    return cells;
  }

  _harvestMetabolize() {
    for (const a of Array.from(this.agents.values())) {
      const i = a.x + a.y * GRID;
      a.sugar += this.sugar[i];
      this.sugar[i] = 0.0;
      if (this.spiceOn) { a.spice += this.spice[i]; this.spice[i] = 0.0; }
      const eff = 1.0 - 0.25 * a.C;            // discipline (conscientiousness)
      a.sugar -= a.mS * eff;
      a.spice -= a.mX * eff;
      a.age += 1;
      if (a.sugar < 0 || a.spice < 0) this._die(a);
    }
  }

  _die(a) {
    a.alive = false;
    this.occ[a.x + a.y * GRID] = -1;
    this.agents.delete(a.aid);
    this.deaths += 1;
  }

  /* -- trade ----------------------------------------------------------------- */
  mrs(a) {
    if (a.spice <= 1e-9 || a.sugar <= 1e-9) return NaN;
    return (a.w * a.sugar) / ((1 - a.w) * a.spice);
  }

  _tradeAll() {
    const order = Array.from(this.agents.values());
    for (let i = order.length - 1; i > 0; i--) {
      const j = this.rng.range(i + 1);
      [order[i], order[j]] = [order[j], order[i]];
    }
    for (const a of order) {
      if (!this.agents.has(a.aid)) continue;
      const partner = this._findPartner(a);
      if (partner) this._bargain(a, partner);
    }
  }

  _findPartner(a) {
    const mrsA = this.mrs(a);
    if (isNaN(mrsA)) return null;
    const r = Math.max(1, Math.round(3.0 * a.E));
    let best = null;
    const x0 = Math.max(0, a.x - r), x1 = Math.min(GRID - 1, a.x + r);
    const y0 = Math.max(0, a.y - r), y1 = Math.min(GRID - 1, a.y + r);
    for (let nx = x0; nx <= x1; nx++) {
      for (let ny = y0; ny <= y1; ny++) {
        const pid = this.occ[nx + ny * GRID];
        if (pid === -1 || pid === a.aid) continue;
        const b = this.agents.get(pid);
        if (!b) continue;
        const mrsB = this.mrs(b);
        if (isNaN(mrsB)) continue;
        if (Math.abs(mrsA - mrsB) > 1e-6 &&
            ((mrsA > mrsB && a.sugar > hoard(a)) || (mrsB > mrsA && a.spice > hoard(a)))) {
          best = b;
          if (mrsA > mrsB) break;   // a buys spice; good enough
        }
      }
    }
    return best;
  }

  _bargain(a, b) {
    let mrsA = this.mrs(a), mrsB = this.mrs(b);
    if (isNaN(mrsA) || isNaN(mrsB) || mrsA === mrsB) return;
    if (mrsA < mrsB) { [a, b] = [b, a]; [mrsA, mrsB] = [mrsB, mrsA]; }
    // a is now the spice-buyer (gives sugar); b sells spice.
    const concession = 0.2 + 0.6 * (a.A + b.A) / 2.0;   // agreeableness
    const pStar = mrsB + (mrsA - mrsB) * (1.0 - concession);
    if (!(mrsB < pStar && pStar < mrsA) || pStar <= 0) return;
    let qty = 0;
    for (let k = 0; k < 4; k++) {
      if (a.sugar - pStar < hoard(a)) break;            // BIS buffer
      if (b.spice - 1.0 < hoard(b)) break;
      const ma = this.mrs(a), mb = this.mrs(b);
      if (isNaN(ma) || isNaN(mb) || !(ma > pStar && pStar > mb)) break;
      a.sugar -= pStar; a.spice += 1.0;
      b.sugar += pStar; b.spice -= 1.0;
      qty++;
    }
    if (qty > 0) {
      this._prices.push(pStar);
      this.tradesThisTick += qty;
    }
  }

  /* -- imitation -------------------------------------------------------------- */
  _imitateAll() {
    for (const a of Array.from(this.agents.values())) {
      if (this.rng() > this.imitation) continue;
      const r = Math.max(1, Math.round(3.0 * a.E));
      let best = null, bestW = -1;
      const wa = a.sugar + a.spice * this.pBar;
      const x0 = Math.max(0, a.x - r), x1 = Math.min(GRID - 1, a.x + r);
      const y0 = Math.max(0, a.y - r), y1 = Math.min(GRID - 1, a.y + r);
      for (let nx = x0; nx <= x1; nx++) {
        for (let ny = y0; ny <= y1; ny++) {
          const pid = this.occ[nx + ny * GRID];
          if (pid === -1 || pid === a.aid) continue;
          const b = this.agents.get(pid);
          if (!b) continue;
          const wb = b.sugar + b.spice * this.pBar;
          if (wb > bestW) { best = b; bestW = wb; }
        }
      }
      if (best && bestW > 1.05 * Math.max(wa, 1e-9)) {
        a.w = clip(best.w + this.rng.gauss(0, 0.01), 0.1, 0.9);
      }
    }
  }

  /* -- reproduction ------------------------------------------------------------ */
  _reproduceAll() {
    for (const a of Array.from(this.agents.values())) {
      if (this.agents.size >= this.popCap) break;   // hard invariant: pop <= popCap
      if (a.age < 20) continue;
      if (a.sugar + a.spice * this.pBar < 60) continue;
      if (this.rng() > 0.05) continue;
      if (a.sugar < 25 || (this.spiceOn && a.spice < 25)) continue;
      const spots = [];
      const x0 = Math.max(0, a.x - 3), x1 = Math.min(GRID - 1, a.x + 3);
      const y0 = Math.max(0, a.y - 3), y1 = Math.min(GRID - 1, a.y + 3);
      for (let nx = x0; nx <= x1; nx++)
        for (let ny = y0; ny <= y1; ny++)
          if (this.occ[nx + ny * GRID] === -1) spots.push([nx, ny]);
      if (!spots.length) continue;
      a.sugar -= 20.0; a.spice -= 20.0;
      this.births += 1;
      const [cx, cy] = spots[this.rng.range(spots.length)];
      const child = this._spawnAt(cx, cy, a.archetype, a);
      child.O = clip(a.O + this.rng.gauss(0, 0.05), 0, 1);
      child.C = clip(a.C + this.rng.gauss(0, 0.05), 0, 1);
      child.E = clip(a.E + this.rng.gauss(0, 0.05), 0, 1);
      child.A = clip(a.A + this.rng.gauss(0, 0.05), 0, 1);
      child.N = clip(a.N + this.rng.gauss(0, 0.05), 0, 1);
      child.BAS = clip(a.BAS + this.rng.gauss(0, 0.05), 0, 1);
    }
  }

  /* -- metrics ------------------------------------------------------------------ */
  wealth(a) { return a.sugar + a.spice * this.pBar; }

  wealthArray() {
    const out = [];
    for (const a of this.agents.values()) out.push(this.wealth(a));
    return out;
  }

  gini(w) {
    if (!w.length) return 0;
    const ws = w.slice().sort((p, q) => p - q);
    let cum = 0, sum = 0;
    for (const v of ws) { cum += v; sum += v; }
    if (sum <= 1e-12) return 0;
    let acc = 0, c = 0;
    for (const v of ws) { c += v; acc += c / sum; }
    const n = ws.length;
    return (n + 1 - 2 * acc) / n;
  }

  lorenz(nPoints) {
    const w = this.wealthArray();
    if (!w.length) return [[0, 1], [1, 1]];
    w.sort((p, q) => p - q);
    const total = w.reduce((s, v) => s + v, 0) || 1e-12;
    const m = nPoints || 60;
    const pts = [[0, 0]];
    for (let i = 0; i < m; i++) {
      const idx = Math.min(w.length - 1, Math.floor((w.length * (i + 1)) / m) - 1);
      let c = 0;
      for (let j = 0; j <= idx; j++) c += w[j];
      pts.push([(i + 1) / m, c / total]);
    }
    return pts;
  }

  sample() {
    const w = this.wealthArray();
    let wMean = NaN, wSd = NaN;
    if (this.spiceOn && w.length) {
      let s = 0, s2 = 0, n = 0;
      for (const a of this.agents.values()) { s += a.w; s2 += a.w * a.w; n++; }
      wMean = s / n;
      wSd = Math.sqrt(Math.max(0, s2 / n - wMean * wMean));
    }
    const byType = {};
    for (const name of ARCH_ORDER) byType[name] = { n: 0, wealth: 0 };
    byType.Neutral = { n: 0, wealth: 0 };
    let meanWealth = 0;
    for (const a of this.agents.values()) {
      const t = byType[a.archetype] || (byType[a.archetype] = { n: 0, wealth: 0 });
      const wv = this.wealth(a);
      t.n++; t.wealth += wv; meanWealth += wv;
    }
    if (w.length) meanWealth /= w.length;
    for (const k in byType) byType[k].wealth = byType[k].n ? byType[k].wealth / byType[k].n : NaN;
    return {
      t: this.t, pop: w.length, gini: this.gini(w), meanWealth,
      pBar: this.pBar, trades: this.tradesThisTick, price: this.priceTick,
      wMean, wSd, births: this.births, deaths: this.deaths, byType,
    };
  }
}

if (typeof module !== 'undefined') {
  module.exports = { Sim, ARCHETYPES, ARCH_ORDER, GRID, makeRng };
}
