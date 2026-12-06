#!/usr/bin/env python3
"""Is there a sequential effect? Powered test on all top-grasp picks (the grasp used for almost every pick).

Question behind the one-step formulation: does the outcome of a pick depend on what else is on the table or on where in a
scene the pick happens? Three views:
  1. success by number of neighbours and by pick order, Wilson 95% intervals;
  2. logistic regression with controls (object, position, distance to the coffee machine, grasp parameters), standardised
     coefficients with scene-clustered bootstrap intervals;
  3. does adding the sequential terms improve held-out log-loss under scene-grouped cross-validation (paired, 200 repeats)?
Also the smallest difference in success this sample could detect (80% power), so a null result is read for what it is worth.
usage: ../.venv/bin/python sequential_test.py     writes analysis/sequential/{report.md,coefs.csv} and report/figures/fig16_sequential.png
"""
import math
import os
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = '/mnt/ros_workspace/reward_model_rlproject'
OUT = f'{ROOT}/analysis/sequential'
BLUE, ORANGE, AQUA, GREY, INK, MUTED = '#2a78d6', '#eb6834', '#1baf7a', '#9a9a96', '#0b0b0b', '#52514e'
CONTROLS = ['is_mouse', 'x', 'y', 'g_off', 'h_above']   # machine_m is a function of (x, y): left out to avoid collinearity
SEQ = ['n_other', 'nearest_other_m', 'order']


def wilson(k, n, z=1.96):
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def load():
    d = pd.read_csv(f'{ROOT}/analysis/dataset/picks_v1.csv')
    d = d[d.method == 'top'].copy().sort_values('ts')
    d['is_mouse'] = (d.label == 'mouse').astype(float)
    d['nearest_other_m'] = d.nearest_other_m.fillna(1.0).clip(upper=1.0)
    d['machine_m'] = d.machine_m.fillna(1.0).clip(upper=1.0)
    d['order'] = d.groupby('scene_id').cumcount().astype(float)
    d[['g_off', 'h_above']] = d[['g_off', 'h_above']].fillna(0.0)
    return d


def fit(X, y, C=1e6):
    return LogisticRegression(C=C, max_iter=2000).fit(X, y)


def mde(p0, n1, n2, z_a=1.96, z_b=0.84):
    """Smallest absolute difference in success (two-sided alpha 0.05, 80% power) between two groups of sizes n1, n2 around p0."""
    se = lambda p: math.sqrt(p * (1 - p) * (1 / n1 + 1 / n2))   # noqa: E731
    delta = 0.0
    for _ in range(200):
        delta += 0.001
        if delta > (z_a + z_b) * se(min(0.99, p0 + delta / 2)) * 1.0:
            return delta
    return float('nan')


def main():
    os.makedirs(OUT, exist_ok=True)
    d = load()
    y = d.label_clean.values.astype(float)
    lines = [f'# Sequential-effect test, {len(d)} top-grasp picks in {d.scene_id.nunique()} scenes\n']

    # 1. bins
    nb = d.assign(nb=d.n_other.clip(upper=3)).groupby('nb').label_clean.agg(['sum', 'count'])
    ob = d.assign(ob=d.order.clip(upper=4)).groupby('ob').label_clean.agg(['sum', 'count'])
    for name, tab in (('neighbours', nb), ('pick order', ob)):
        lines.append(f'## Success by {name}\n\n| level | picks | success | 95% Wilson |\n|---|---|---|---|')
        for k, r in tab.iterrows():
            lo, hi = wilson(r['sum'], r['count'])
            lines.append(f'| {int(k)}{"+" if k == tab.index.max() else ""} | {int(r["count"])} | {r["sum"] / r["count"]:.3f} | [{lo:.2f}, {hi:.2f}] |')
        lines.append('')

    # 2. logistic regression, standardised, scene-clustered bootstrap
    cols = CONTROLS + SEQ
    X = d[cols].values.astype(float)
    mu, sd = X.mean(0), X.std(0) + 1e-9
    Z = (X - mu) / sd
    beta = fit(Z, y).coef_[0]
    scenes = d.scene_id.values
    idx_by = {s: np.where(scenes == s)[0] for s in np.unique(scenes)}
    keys = list(idx_by)
    rng = np.random.default_rng(0)
    boots = []
    for _ in range(400):
        pick = rng.choice(keys, size=len(keys), replace=True)
        i = np.concatenate([idx_by[k] for k in pick])
        if y[i].min() == y[i].max():
            continue
        boots.append(fit(Z[i], y[i]).coef_[0])
    boots = np.array(boots)
    lo, hi = np.percentile(boots, [2.5, 97.5], axis=0)
    coefs = pd.DataFrame({'term': cols, 'beta_per_sd': beta, 'lo': lo, 'hi': hi})
    coefs.to_csv(f'{OUT}/coefs.csv', index=False)
    lines.append('## Logistic regression (log-odds per standard deviation, scene-clustered bootstrap 95%)\n\n| term | beta | 95% interval | excludes 0 |\n|---|---|---|---|')
    for r in coefs.itertuples():
        lines.append(f'| {r.term} | {r.beta_per_sd:+.2f} | [{r.lo:+.2f}, {r.hi:+.2f}] | {"yes" if r.lo > 0 or r.hi < 0 else "no"} |')
    lines.append('')

    # 3. held-out log-loss with and without the sequential terms
    gain = []
    rng = np.random.default_rng(1)
    for rep in range(200):
        perm = rng.permutation(keys)
        fold_of = {s: i % 5 for i, s in enumerate(perm)}
        f = np.array([fold_of[s] for s in scenes])
        p_full, p_ctrl = np.zeros(len(d)), np.zeros(len(d))
        for k in range(5):
            tr, te_ = f != k, f == k
            nc = len(CONTROLS)
            p_ctrl[te_] = fit(Z[tr][:, :nc], y[tr], C=1.0).predict_proba(Z[te_][:, :nc])[:, 1]
            p_full[te_] = fit(Z[tr], y[tr], C=1.0).predict_proba(Z[te_])[:, 1]
        gain.append(log_loss(y, p_ctrl) - log_loss(y, p_full))
    gain = np.array(gain)
    lines.append(f'## Held-out log-loss, scene-grouped 5-fold, 200 repeats\n\nImprovement from adding the sequential terms: {gain.mean():+.4f} '
                 f'(positive = helps); it helps in {np.mean(gain > 0) * 100:.0f}% of repeats.\n')

    # power
    n0, n2 = int((d.n_other == 0).sum()), int((d.n_other >= 2).sum())
    lines.append(f'## What this sample could detect\n\nWith {n0} picks with no neighbour and {n2} with 2 or more, a difference of about '
                 f'{mde(d.label_clean.mean(), n0, n2) * 100:.0f} points in success would be detected with 80% power; '
                 f'for pick order, first pick ({int((d.order == 0).sum())}) against later picks ({int((d.order > 0).sum())}): '
                 f'{mde(d.label_clean.mean(), int((d.order == 0).sum()), int((d.order > 0).sum())) * 100:.0f} points.\n')
    open(f'{OUT}/report.md', 'w').write('\n'.join(lines))
    print('\n'.join(lines))

    # figure
    plt.rcParams.update({'font.size': 8, 'axes.spines.top': False, 'axes.spines.right': False, 'axes.edgecolor': MUTED, 'axes.grid': True,
                         'grid.color': '#e6e6e3', 'grid.linewidth': 0.6, 'axes.axisbelow': True, 'savefig.dpi': 300, 'font.family': 'DejaVu Sans'})
    fig, axes = plt.subplots(1, 3, figsize=(7.16, 2.5))
    for ax, tab, title, xl in ((axes[0], nb, '(a) By number of neighbours', 'other objects on the table'),
                               (axes[1], ob, '(b) By pick order in the scene', 'picks before this one')):
        xs = np.arange(len(tab))
        for x, (k, r) in zip(xs, tab.iterrows()):
            lo_, hi_ = wilson(r['sum'], r['count'])
            ax.plot([x, x], [lo_, hi_], color=BLUE, lw=2)
            ax.scatter([x], [r['sum'] / r['count']], color=BLUE, s=30, zorder=3, edgecolor='white')
            ax.text(x, 0.525, f'n={int(r["count"])}', ha='center', fontsize=6.2, color=MUTED)
        ax.set_xticks(xs)
        ax.set_xticklabels([f'{int(k)}{"+" if k == tab.index.max() else ""}' for k in tab.index])
        ax.set_ylim(0.5, 1.02)
        ax.set_xlabel(xl)
        ax.set_title(title, fontsize=7.6)
    axes[0].set_ylabel('success (95% Wilson)')
    ax = axes[2]
    ys = np.arange(len(cols))[::-1]
    for y_, r in zip(ys, coefs.itertuples()):
        c = ORANGE if r.term in SEQ else GREY
        ax.plot([r.lo, r.hi], [y_, y_], color=c, lw=2)
        ax.scatter([r.beta_per_sd], [y_], color=c, s=26, zorder=3, edgecolor='white')
    ax.axvline(0, color=MUTED, lw=0.8)
    ax.set_yticks(ys)
    ax.set_yticklabels(cols, fontsize=6.6)
    ax.set_xlabel('log-odds per SD')
    ax.set_title('(c) Regression', fontsize=7.6)
    ax.grid(axis='y', visible=False)
    fig.tight_layout()
    fig.savefig(f'{ROOT}/report/figures/fig16_sequential.png')
    print('wrote fig16_sequential')


if __name__ == '__main__':
    main()
