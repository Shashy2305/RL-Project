#!/usr/bin/env python3
"""Reward model: ensemble of 5 success predictors P(label_clean | state, action) on picks_v1.csv.

Run with .venv/bin/python. Bootstrap-resampled train scenes, small MLPs, binary cross-entropy.
Writes models/ensemble.pt and analysis/ensemble/report.md (test-pool accuracy, calibration,
whether member disagreement tracks error).
"""
import json
import os
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from sklearn.metrics import roc_auc_score, brier_score_loss

ROOT = '/mnt/ros_workspace/reward_model_rlproject'
OUT = f'{ROOT}/analysis/ensemble'
FEATS = ['is_mouse', 'x', 'y', 'obj_z', 'n_other', 'nearest_other_m', 'machine_m', 'is_top', 'g_off', 'h_above']
N_MEMBERS, EPOCHS, SEED = 5, 400, 0


def load():
    d = pd.read_csv(f'{ROOT}/analysis/dataset/picks_v1.csv')
    d = d[d['method'].isin(['top', 'side'])].copy()
    d['is_mouse'] = (d['label'] == 'mouse').astype(float)
    d['is_top'] = (d['method'] == 'top').astype(float)
    d['nearest_other_m'] = d['nearest_other_m'].fillna(1.0).clip(upper=1.0)
    d['machine_m'] = d['machine_m'].fillna(1.0).clip(upper=1.0)
    d['obj_z'] = d['obj_z'].fillna(d['obj_z'].median())
    return d


def make_net(n_in):
    return nn.Sequential(nn.Linear(n_in, 32), nn.ReLU(), nn.Linear(32, 32), nn.ReLU(), nn.Linear(32, 1))


def train_member(X, y, seed):
    torch.manual_seed(seed)
    net = make_net(X.shape[1])
    opt = torch.optim.Adam(net.parameters(), lr=3e-3, weight_decay=1e-3)
    Xt, yt = torch.tensor(X, dtype=torch.float32), torch.tensor(y, dtype=torch.float32)
    for _ in range(EPOCHS):
        opt.zero_grad()
        loss = nn.functional.binary_cross_entropy_with_logits(net(Xt).squeeze(1), yt)
        loss.backward()
        opt.step()
    return net


def predict(nets, X, mu, sd):
    Xt = torch.tensor((X - mu) / sd, dtype=torch.float32)
    with torch.no_grad():
        p = torch.stack([torch.sigmoid(n(Xt)).squeeze(1) for n in nets]).numpy()
    return p  # (members, n)


def main():
    d = load()
    tr, te = d[d['pool'] == 'train_pool'], d[d['pool'] == 'test_pool']
    Xtr, ytr = tr[FEATS].values.astype(float), tr['label_clean'].values.astype(float)
    Xte, yte = te[FEATS].values.astype(float), te['label_clean'].values.astype(float)
    mu, sd = Xtr.mean(0), Xtr.std(0) + 1e-6
    rng = np.random.default_rng(SEED)
    scenes = tr['scene_id'].unique()
    nets = []
    for m in range(N_MEMBERS):
        pick = rng.choice(scenes, size=len(scenes), replace=True)
        idx = np.concatenate([np.where(tr['scene_id'].values == s)[0] for s in pick])
        nets.append(train_member((Xtr[idx] - mu) / sd, ytr[idx], seed=m))
    p = predict(nets, Xte, mu, sd)
    mean, std = p.mean(0), p.std(0)
    auc = roc_auc_score(yte, mean)
    brier = brier_score_loss(yte, mean)
    base = brier_score_loss(yte, np.full_like(yte, ytr.mean()))
    err = np.abs(mean - yte)
    rho = pd.Series(std).corr(pd.Series(err), method='spearman')
    bins = pd.cut(mean, [0, .2, .4, .6, .8, .9, 1.0], include_lowest=True)
    cal = pd.DataFrame({'bin': bins, 'pred': mean, 'real': yte}).groupby('bin', observed=True).agg(
        n=('real', 'size'), pred=('pred', 'mean'), real=('real', 'mean')).round(3)
    q = np.quantile(std, [0, .5, 1.0])
    hi = std >= q[1]
    lines = [f'# Ensemble ({N_MEMBERS} MLPs) on picks_v1', '',
             f'train {len(tr)} picks / test {len(te)} picks (scene-level pools)',
             f'- test AUC {auc:.3f}; Brier {brier:.3f} (constant-rate baseline {base:.3f})',
             f'- disagreement vs |error|: Spearman {rho:.3f}',
             f'- mean |error| low-disagreement half {err[~hi].mean():.3f}, high-disagreement half {err[hi].mean():.3f}',
             '', 'Calibration (test pool):', '', cal.to_markdown(), '']
    for lab in ('cup', 'mouse'):
        for meth in ('top', 'side'):
            s = (te['label'].values == lab) & (te['method'].values == meth)
            if s.sum():
                lines.append(f'- {lab}/{meth}: n={s.sum()}, predicted {mean[s].mean():.2f}, real {yte[s].mean():.2f}')
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(f'{ROOT}/models', exist_ok=True)
    open(f'{OUT}/report.md', 'w').write('\n'.join(lines) + '\n')
    torch.save({'nets': [n.state_dict() for n in nets], 'mu': mu, 'sd': sd, 'feats': FEATS},
               f'{ROOT}/models/ensemble.pt')
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
