#!/usr/bin/env python3
"""Figures from analysis/sweep/results.csv: exploitation gap and independent-judge score versus penalty strength,
mean and 95% interval over seeds. One panel per penalty type with its own correct axis (lambda for ensemble
disagreement, mu for data distance), one row per action range.  usage: ../.venv/bin/python plot_sweep.py [results.csv]"""
import sys
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = '/mnt/ros_workspace/reward_model_rlproject'
src = sys.argv[1] if len(sys.argv) > 1 else f'{ROOT}/analysis/sweep/results.csv'
df = pd.read_csv(src)
CURVES = {  # panel -> [(penalty key, label, colour)]
    'ensemble disagreement (lambda)': [('std', '8 members', '#1f77b4'), ('std_big', '20 members', '#2ca02c')],
    'data distance, kNN (mu)': [('knn', 'kNN penalty', '#d62728')],
}


def ci(x):
    x = np.asarray(x, float)
    return 1.96 * x.std(ddof=1) / np.sqrt(len(x)) if len(x) > 1 else 0.0


for metric, title, fn in (('gap', 'Exploitation gap = trained-against minus independent judge (lower is better)', 'sweep_gap.png'),
                          ('predB', 'Independent-judge predicted success (higher is better)', 'sweep_judge.png')):
    fig, axes = plt.subplots(2, 2, figsize=(11, 7), sharey='row')
    for i, rng in enumerate(('narrow', 'wide')):
        sub = df[df['range'] == rng]
        bc = sub[sub.penalty == 'bc'][metric]
        for j, (panel, curves) in enumerate(CURVES.items()):
            ax = axes[i][j]
            for kind, label, colour in curves:
                g = sub[sub.penalty == kind].groupby('strength')[metric]
                if len(g) == 0:
                    continue
                m, e = g.mean(), g.apply(ci)
                x = m.index.values.astype(float)
                ax.errorbar(np.where(x == 0, 0.1, x) if kind != 'knn' else x, m.values, yerr=e.values, marker='o', capsize=3,
                            color=colour, label=label)
            ax.set_xscale('log')
            if len(bc):
                ax.axhline(bc.mean(), color='gray', ls='--', label='BC (no PPO)')
            xt = sorted({v for k, _, _ in curves for v in sub[sub.penalty == k].strength.unique()})
            ax.set_xticks([0.1 if v == 0 else v for v in xt])
            ax.set_xticklabels([f'{v:g}' for v in xt], fontsize=8)
            ax.minorticks_off()
            ax.set_title(f'{rng} range: {panel}', fontsize=10)
            ax.set_xlabel('penalty strength' + (' (0 plotted at 0.1)' if j == 0 else ''))
            ax.grid(alpha=0.3)
            if j == 0:
                ax.set_ylabel(metric)
            ax.legend(fontsize=7)
    fig.suptitle(f'{title}\n(mean and 95% interval over {df.seed.nunique()} seeds)', fontsize=11)
    fig.tight_layout()
    fig.savefig(f'{ROOT}/analysis/sweep/{fn}', dpi=140)
    print('wrote', f'{ROOT}/analysis/sweep/{fn}')
