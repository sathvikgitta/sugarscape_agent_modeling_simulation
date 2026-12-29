#!/usr/bin/env python3
"""make_figures.py — publication figures from the scenario battery CSVs.
Reads results/*.csv written by sugarscape.py, writes download/fig*.png."""
import csv
import os
from pathlib import Path

import matplotlib
import matplotlib.pyplot as plt
import numpy as np

# ── style (per charts skill: clean axes, no frame legends, insight titles) ──
plt.rcParams.update({
    'font.sans-serif': ['DejaVu Sans'],
    'axes.unicode_minus': False,
    'figure.facecolor': '#FFFFFF', 'axes.facecolor': '#FFFFFF',
    'axes.edgecolor': '#E5E7EB', 'axes.linewidth': 0.8,
    'axes.spines.top': False, 'axes.spines.right': False,
    'axes.grid': False,
    'xtick.major.size': 0, 'ytick.major.size': 0,
    'xtick.labelsize': 9, 'ytick.labelsize': 9,
    'axes.labelsize': 10, 'axes.titlesize': 13, 'axes.titleweight': 'bold',
    'axes.titlepad': 14,
    'legend.frameon': False, 'legend.fontsize': 9,
    'figure.dpi': 200, 'savefig.dpi': 200, 'savefig.bbox': 'tight',
    'savefig.facecolor': '#FFFFFF', 'savefig.pad_inches': 0.3,
})

G900, G700, G500, G400, G300, G200 = '#111827', '#374151', '#6B7280', '#9CA3AF', '#D1D5DB', '#E5E7EB'
C_BLUE, C_AMBER, C_RED, C_GREEN = '#0077BB', '#EE7733', '#CC3311', '#009988'
TYPE_COLORS = {'Striver': '#EE7733', 'Guardian': '#0077BB', 'Connector': '#33BBEE',
               'Explorer': '#009988', 'Adapter': '#9CA3AF', 'Neutral': '#6B7280'}

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / 'results'
OUT = ROOT / 'download'
OUT.mkdir(exist_ok=True)


def clean_axis(ax, grid=True):
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    if grid:
        ax.yaxis.grid(True, alpha=0.08, color=G300)
        ax.set_axisbelow(True)


def save(fig, name):
    try:
        if not fig.get_constrained_layout():
            fig.tight_layout()
    except Exception:
        pass
    fig.savefig(OUT / name, dpi=200, facecolor='white', bbox_inches='tight')
    plt.close(fig)
    print(f'ok {name} ({os.path.getsize(OUT / name) / 1024:.0f} KB)')


def read_agg(name):
    path = RES / f'agg_{name}.csv'
    with open(path) as f:
        rows = list(csv.DictReader(f))
    return {k: np.array([float(r[k]) if r[k] not in ('', 'nan') else np.nan for r in rows])
            for k in rows[0] if k != 't'}, np.array([float(r['t']) for r in rows])


def read_lorenz(name, seed=11):
    with open(RES / f'lorenz_{name}_s{seed}.csv') as f:
        rows = list(csv.reader(f))[1:]
    return np.array([float(r[0]) for r in rows]), np.array([float(r[1]) for r in rows])


# ═══ Figure 1: the classic result — price & Gini emerge from nothing ═══
def fig1():
    d, t = read_agg('classic')
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.4), constrained_layout=True)

    ax = axes[0]
    ax.plot(t, d['pop'], color=G500, lw=1.8)
    ax.set_title('a · Population finds its carrying capacity', loc='left')
    ax.set_xlabel('tick'); ax.set_ylabel('agents alive')
    clean_axis(ax)

    ax = axes[1]
    ax.plot(t, d['trade_price'], color=C_AMBER, lw=1.2, alpha=0.35)
    ax.plot(t, d['p_bar'], color=C_AMBER, lw=2.6)
    ax.axhline(1.0, color=G400, lw=1, ls='--')
    ax.text(t[-1], 1.02, 'law of one price', color=G500, fontsize=9, ha='right')
    ax.set_title('b · The price of spice emerges — nobody set it', loc='left')
    ax.set_xlabel('tick'); ax.set_ylabel('price (sugar per unit spice)')
    ax.set_ylim(0, max(2.2, np.nanmax(d['trade_price']) * 1.05))
    clean_axis(ax)

    ax = axes[2]
    ax.plot(t, d['gini'], color=C_BLUE, lw=2.6)
    ax.set_title('c · So does inequality (wealth Gini)', loc='left')
    ax.set_xlabel('tick'); ax.set_ylabel('Gini coefficient')
    ax.set_ylim(0, 0.6)
    clean_axis(ax)
    save(fig, 'fig1_classic_emergence.png')


# ═══ Figure 2: lorenz curves — each layer bends the curve further ═══
def fig2():
    fig, ax = plt.subplots(figsize=(7.2, 6), constrained_layout=True)
    order = [('malthus', 'no trade (one good)', G400, ':'),
             ('classic', '+ trade', C_GREEN, '-'),
             ('personalities', '+ personalities', C_AMBER, '-'),
             ('full', '+ inheritance (full society)', C_RED, '-')]
    for name, label, color, ls in order:
        p, c = read_lorenz(name)
        ax.plot(p, c, color=color, ls=ls, lw=2.2, label=label)
    ax.plot([0, 1], [0, 1], color=G300, lw=1, ls='--')
    ax.text(0.02, 0.05, 'equality', color=G400, fontsize=9, rotation=45, rotation_mode='anchor')
    ax.set_title('Each layer bends the Lorenz curve further from equality', loc='left')
    ax.set_xlabel('cumulative share of population (poorest → richest)')
    ax.set_ylabel('cumulative share of wealth')
    ax.legend(loc='upper left', bbox_to_anchor=(0.02, 0.98))
    clean_axis(ax)
    ax.set_aspect('equal')
    save(fig, 'fig2_lorenz_layers.png')


# ═══ Figure 3: behavioral niches — survival & wealth by archetype ═══
def fig3():
    d, t = read_agg('full')
    types = ['Striver', 'Guardian', 'Connector', 'Explorer', 'Adapter']
    fig, axes = plt.subplots(1, 2, figsize=(13.5, 5), constrained_layout=True)

    ax = axes[0]
    for k in types:
        ax.plot(t, d[f'n_{k}'], color=TYPE_COLORS[k], lw=2)
    ax.set_title('a · Population by archetype (full society)', loc='left')
    ax.set_xlabel('tick'); ax.set_ylabel('agents')
    ax.legend([k for k in types], loc='upper left', bbox_to_anchor=(0.01, 0.99))
    clean_axis(ax)

    ax = axes[1]
    width = 0.72
    x = np.arange(len(types))
    # share of population at start vs end
    n0 = np.array([d[f'n_{k}'][0] for k in types]); n0 = n0 / n0.sum()
    nT = np.array([d[f'n_{k}'][-1] for k in types]); nT = nT / nT.sum()
    ax.bar(x - width / 4, n0, width / 2, color=G300, label='start', zorder=3)
    ax.bar(x + width / 4, nT, width / 2, color=[TYPE_COLORS[k] for k in types], label='tick 1000', zorder=3)
    for xi, v in zip(x - width / 4, n0):
        ax.text(xi, v + 0.004, f'{v:.0%}', ha='center', fontsize=8.5, color=G500)
    for xi, v in zip(x + width / 4, nT):
        ax.text(xi, v + 0.004, f'{v:.0%}', ha='center', fontsize=8.5, color=G700)
    ax.set_xticks(x); ax.set_xticklabels(types)
    ax.set_ylim(0, max(nT.max(), n0.max()) * 1.3)
    ax.set_title('b · With BAS giving first claim on cells, Strivers double\ntheir share; Connectors and Adapters fade',
                 loc='left')
    ax.set_ylabel('share of population')
    ax.legend(loc='upper right')
    clean_axis(ax)
    save(fig, 'fig3_behavioral_niches.png')


# ═══ Figure 4: imitation cascades in valuations (per-seed: conventions are path-dependent) ═══
def fig4():
    def read_metrics(name, seed):
        with open(RES / f'metrics_{name}_s{seed}.csv') as f:
            rows = list(csv.DictReader(f))
        t = np.array([float(r['t']) for r in rows])
        wm = np.array([float(r['w_mean']) for r in rows])
        ws = np.array([float(r['w_sd']) for r in rows])
        return t, wm, ws

    fig, axes = plt.subplots(1, 2, figsize=(13.5, 5), constrained_layout=True)

    ax = axes[0]
    tP, wmP, wsP = read_metrics('personalities', 11)      # no-imitation baseline
    ax.fill_between(tP, wmP - wsP, wmP + wsP, color=G200, alpha=0.5)
    ax.plot(tP, wmP, color=G400, lw=1.6, ls='--', label='no imitation (baseline)')
    for seed, color in [(11, C_AMBER), (22, C_BLUE)]:
        t, wm, ws = read_metrics('imitation', seed)
        ax.plot(t, wm, color=color, lw=2.2, label=f'imitation on — seed {seed}')
        ax.fill_between(t, wm - ws, wm + ws, color=color, alpha=0.10)
    ax.set_title('a · Imitation nudges valuations off the founder mean;\nthe direction is seed-dependent', loc='left')
    ax.set_xlabel('tick'); ax.set_ylabel('population mean valuation w (μ ± 1σ)')
    ax.legend(loc='upper left', bbox_to_anchor=(0.01, 0.99))
    clean_axis(ax)

    ax = axes[1]
    for seed, color in [(11, C_AMBER), (22, C_BLUE)]:
        t, wm, ws = read_metrics('imitation', seed)
        ax.plot(t, ws, color=color, lw=2.2, label=f'imitation — seed {seed}')
    ax.plot(tP, wsP, color=G400, lw=1.6, ls='--', label='no imitation')
    ax.set_title('b · No runaway at rate 0.15: dispersion persists,\nno consensus collapse', loc='left')
    ax.set_xlabel('tick'); ax.set_ylabel('std. dev. of valuations w')
    ax.legend(loc='center right')
    clean_axis(ax)
    save(fig, 'fig4_imitation_cascade.png')


# ═══ Figure 5: designer's curse — the same society under different worlds ═══
def fig5():
    with open(RES / 'sweep.csv') as f:
        rows = list(csv.DictReader(f))
    regrows = sorted({float(r['regrow']) for r in rows})
    metarows = sorted({float(r['metab']) for r in rows})
    gini = np.full((len(metarows), len(regrows)), np.nan)
    pop = np.full((len(metarows), len(regrows)), np.nan)
    for r in rows:
        i = metarows.index(float(r['metab'])); j = regrows.index(float(r['regrow']))
        gini[i, j] = float(r['gini']); pop[i, j] = float(r['pop'])
    from matplotlib.colors import LinearSegmentedColormap
    fig, axes = plt.subplots(1, 2, figsize=(13, 5), constrained_layout=True)
    for ax, arr, title, fmt in [
        (axes[0], gini, 'a · Wealth Gini under the same rules', '{:.2f}'),
        (axes[1], pop, 'b · Carrying capacity under the same rules', '{:,.0f}'),
    ]:
        cmap = LinearSegmentedColormap.from_list('bc', ['#FFFFFF', C_BLUE])
        im = ax.imshow(arr, cmap=cmap, aspect='auto')
        vmax = np.nanmax(arr)
        for i in range(len(metarows)):
            for j in range(len(regrows)):
                v = arr[i, j]
                ax.text(j, i, fmt.format(v), ha='center', va='center', fontsize=10,
                        color='white' if v > vmax * 0.6 else G700)
        ax.set_xticks(range(len(regrows)))
        ax.set_xticklabels([f'{v:g}' for v in regrows])
        ax.set_yticks(range(len(metarows)))
        ax.set_yticklabels([f'{v:g}' for v in metarows])
        ax.set_xlabel('resource regrowth / tick')
        ax.set_ylabel('metabolism ×')
        ax.set_title(title, loc='left')
        cbar = fig.colorbar(im, ax=ax, fraction=0.03, pad=0.06, shrink=0.8)
        cbar.outline.set_visible(False)
        cbar.ax.tick_params(labelsize=8)
        for spine in ax.spines.values():
            spine.set_visible(False)
    fig.suptitle("Designer's-curse check — identical agents, different worlds: your conclusion moves",
                 x=0.02, ha='left', fontsize=13, fontweight='bold')
    save(fig, 'fig5_designers_curse.png')


if __name__ == '__main__':
    fig1(); fig2(); fig3(); fig4(); fig5()
    print('all figures written to', OUT)
