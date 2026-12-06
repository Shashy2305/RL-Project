#!/usr/bin/env python3
"""Is the reward model the bottleneck? Compare the MLP ensemble with simpler predictors under scene-grouped cross-validation,
test calibration (temperature scaling) and ablate feature groups.

Models: constant (base rate), logistic regression, kNN, random forest, gradient boosting, MLP ensemble (as used), MLP ensemble
with temperature scaling fitted on a held-in validation split of scenes. Metrics on held-out scenes: AUC (all picks and without
the trivially predictable mouse side grasps), Brier score, log-loss, expected calibration error (10 bins).
usage: ../.venv/bin/python reward_model_baselines.py [--repeats 3]   -> analysis/ensemble/baselines.csv, baselines.md
"""
import argparse
import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score
from sklearn.neighbors import KNeighborsClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline

import train_ensemble as te
import policies as P

ROOT = te.ROOT
GROUPS = {'object': ['is_mouse', 'obj_z'], 'position': ['x', 'y', 'machine_m'], 'neighbours': ['n_other', 'nearest_other_m'],
          'action': ['is_top', 'g_off', 'h_above']}


def ece(p, y, bins=10):
    edges = np.linspace(0, 1, bins + 1)
    idx = np.clip(np.digitize(p, edges) - 1, 0, bins - 1)
    return sum((idx == b).mean() * abs(p[idx == b].mean() - y[idx == b].mean()) for b in range(bins) if (idx == b).any())


def metrics(p, y, trivial):
    p = np.clip(p, 1e-4, 1 - 1e-4)
    keep = ~trivial
    return {'auc': roc_auc_score(y, p), 'auc_nontrivial': roc_auc_score(y[keep], p[keep]), 'brier': brier_score_loss(y, p),
            'logloss': log_loss(y, p), 'ece': ece(p, y)}


def logit(p):
    p = np.clip(p, 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p))


def fit_models(tr, te_, feats, seed):
    Xtr, ytr, Xte = tr[feats].values.astype(float), tr.label_clean.values.astype(float), te_[feats].values.astype(float)
    out = {'constant': np.full(len(te_), ytr.mean())}
    out['logistic'] = make_pipeline(StandardScaler(), LogisticRegression(C=1.0, max_iter=2000)).fit(Xtr, ytr).predict_proba(Xte)[:, 1]
    out['kNN (k=15)'] = make_pipeline(StandardScaler(), KNeighborsClassifier(15)).fit(Xtr, ytr).predict_proba(Xte)[:, 1]
    out['random forest'] = RandomForestClassifier(300, min_samples_leaf=3, random_state=seed, n_jobs=4).fit(Xtr, ytr).predict_proba(Xte)[:, 1]
    out['gradient boosting'] = GradientBoostingClassifier(n_estimators=150, max_depth=2, learning_rate=0.08, random_state=seed).fit(Xtr, ytr).predict_proba(Xte)[:, 1]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--repeats', type=int, default=3)
    a = ap.parse_args()
    d = te.load()
    d['goff'], d['hab'] = d['g_off'], d['h_above']
    y_all = d.label_clean.values.astype(float)
    trivial_all = ((d.is_mouse == 1) & (d.is_top == 0)).values
    scenes = np.array(sorted(d.scene_id.unique()))
    rows = []
    preds = {}
    for rep in range(a.repeats):
        rng = np.random.default_rng(100 + rep)
        perm = rng.permutation(scenes)
        fold = {s: i % 5 for i, s in enumerate(perm)}
        f = d.scene_id.map(fold).values
        P_ = {}
        for k in range(5):
            tr, te_ = d[f != k], d[f == k]
            res = fit_models(tr, te_, te.FEATS, rep * 10 + k)
            tr_sc = np.array(sorted(tr.scene_id.unique()))
            rng.shuffle(tr_sc)
            cut = int(len(tr_sc) * 0.8)
            ens = P.fit_ensemble(d, list(tr_sc[:cut]), rep * 10 + k)             # as in the project (5 bootstrap MLPs)
            res['MLP ensemble (used)'] = ens(te_[te.FEATS].values.astype(float)).mean(0)
            val = d[d.scene_id.isin(tr_sc[cut:])]
            lv = logit(ens(val[te.FEATS].values.astype(float)).mean(0))
            T = minimize_scalar(lambda t: log_loss(val.label_clean.values, 1 / (1 + np.exp(-lv / t)), labels=[0, 1]), bounds=(0.3, 5), method='bounded').x
            res['MLP ensemble + temperature'] = 1 / (1 + np.exp(-logit(res['MLP ensemble (used)']) / T))
            for name, p in res.items():
                P_.setdefault(name, np.zeros(len(d)))[f == k] = p
            # feature-group ablation with gradient boosting (the best simple model)
            for g, cols in GROUPS.items():
                keep = [c for c in te.FEATS if c not in cols]
                pg = GradientBoostingClassifier(n_estimators=150, max_depth=2, learning_rate=0.08, random_state=rep * 10 + k).fit(
                    tr[keep].values.astype(float), tr.label_clean.values).predict_proba(te_[keep].values.astype(float))[:, 1]
                P_.setdefault(f'(gb without {g})', np.zeros(len(d)))[f == k] = pg
        for name, p in P_.items():
            rows.append({'repeat': rep, 'model': name, **metrics(p, y_all, trivial_all)})
        print('repeat', rep, 'done', flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(f'{ROOT}/analysis/ensemble/baselines.csv', index=False)
    g = df.groupby('model')[['auc', 'auc_nontrivial', 'brier', 'logloss', 'ece']].mean().round(3)
    order = ['constant', 'logistic', 'kNN (k=15)', 'random forest', 'gradient boosting', 'MLP ensemble (used)', 'MLP ensemble + temperature'] + \
        [f'(gb without {k})' for k in GROUPS]
    g = g.loc[order]
    open(f'{ROOT}/analysis/ensemble/baselines.md', 'w').write(
        f'# Reward-model baselines, scene-grouped 5-fold CV x {a.repeats} repeats, {len(d)} picks\n\n' + g.to_markdown() + '\n')
    print(g.to_string())


if __name__ == '__main__':
    main()
