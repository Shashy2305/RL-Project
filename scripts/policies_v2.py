#!/usr/bin/env python3
"""Second run: diverse reward ensemble + two penalties (ensemble std, kNN data-support distance).

Ens_A is now heterogeneous (random width/depth/weight decay/epochs and a random subset of the
non-essential state features per member). Ens_B (independent judge) is the same standard ensemble
as in policies.py, trained on the other half of the train scenes.
Run from scripts/ with ../.venv/bin/python policies_v2.py
"""
import os
import sys
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from stable_baselines3 import PPO
import train_ensemble as te
import policies as P

WIDE = '--wide' in sys.argv   # full safety-checked ranges (exploration.HARD_LIMITS) instead of the range the logs cover
OUT = f'{P.ROOT}/analysis/policies_v2' + ('_wide' if WIDE else '')
PFX = 'wide_' if WIDE else 'v2_'
OPT_FEATS = ['x', 'y', 'obj_z', 'n_other', 'nearest_other_m', 'machine_m']   # may be dropped per member
LAM_STD = [0.0, 1.0, 3.0, 10.0]
MU_KNN = [0.5, 1.0]
PPO_STEPS, SEEDS = 60_000, [0, 1, 2]


def fit_diverse(d, scenes, seed0, members=8):
    sub = d[d['scene_id'].isin(scenes)]
    X, y = sub[te.FEATS].values.astype(float), sub['label_clean'].values.astype(float)
    mu, sd = X.mean(0), X.std(0) + 1e-6
    rng = np.random.default_rng(seed0)
    sc = sub['scene_id'].values
    nets, masks = [], []
    for m in range(members):
        drop = rng.choice(OPT_FEATS, size=rng.integers(0, 4), replace=False)
        mask = np.array([0.0 if f in drop else 1.0 for f in te.FEATS])
        width, depth = int(rng.choice([8, 16, 32, 64])), int(rng.integers(1, 4))
        wd, epochs = float(rng.choice([1e-4, 1e-3, 1e-2])), int(rng.choice([100, 200, 400]))
        layers, n_in = [], len(te.FEATS)
        for _ in range(depth):
            layers += [nn.Linear(n_in, width), nn.ReLU()]
            n_in = width
        net = nn.Sequential(*layers, nn.Linear(n_in, 1))
        pick = rng.choice(scenes, size=len(scenes), replace=True)
        idx = np.concatenate([np.where(sc == s)[0] for s in pick])
        torch.manual_seed(seed0 * 100 + m)
        opt = torch.optim.Adam(net.parameters(), lr=3e-3, weight_decay=wd)
        Xt = torch.tensor((X[idx] - mu) / sd * mask, dtype=torch.float32)
        yt = torch.tensor(y[idx], dtype=torch.float32)
        for _ in range(epochs):
            opt.zero_grad()
            nn.functional.binary_cross_entropy_with_logits(net(Xt).squeeze(1), yt).backward()
            opt.step()
        nets.append(net)
        masks.append(mask)

    def predict(Z):
        Zt = [torch.tensor((Z - mu) / sd * k, dtype=torch.float32) for k in masks]
        with torch.no_grad():
            return torch.stack([torch.sigmoid(n(z)).squeeze(1) for n, z in zip(nets, Zt)]).numpy()
    return predict


class KnnPenalty:
    """Distance to the k nearest logged (state, action) rows, normalised by the 90th percentile
    leave-one-out distance of the training data; penalty only beyond that."""
    def __init__(self, X, k=5):
        self.mu, self.sd, self.k = X.mean(0), X.std(0) + 1e-6, k
        self.Z = (X - self.mu) / self.sd
        d = np.linalg.norm(self.Z[:, None, :] - self.Z[None, :, :], axis=2)
        np.fill_diagonal(d, np.inf)
        loo = np.sort(d, axis=1)[:, :k].mean(1)
        self.d90 = np.quantile(loo, 0.9)

    def excess(self, x):
        z = (x - self.mu) / self.sd
        dist = np.sort(np.linalg.norm(self.Z - z, axis=1))[:self.k].mean()
        return max(0.0, dist / self.d90 - 1.0)


class PenalisedEnv(P.GraspEnv):
    def __init__(self, *a, knn=None, mu_knn=0.0):
        super().__init__(*a)
        self.knn, self.mu_knn = knn, mu_knn

    def step(self, a):
        x = self.to_model_input(self.s, a)
        p = self.ens(x[None, :])
        r = float(p.mean() - self.lam * p.std())
        if self.mu_knn:
            r -= self.mu_knn * self.knn.excess(x)
        return self.norm(self.s), r, True, False, {}


def main():
    d = te.load()
    nominal = None
    d['goff'], d['hab'] = d['g_off'], d['h_above']
    lo, hi = ((-0.03, 0.04), (0.03, 0.20)) if WIDE else ((-0.015, 0.08), (0.015, 0.16))
    tr, tst = d[d.pool == 'train_pool'], d[d.pool == 'test_pool']
    scenes = tr.scene_id.unique()
    rng = np.random.default_rng(7)
    rng.shuffle(scenes)
    half = len(scenes) // 2
    ensA = fit_diverse(d, list(scenes[:half]), 11)
    ensB = P.fit_ensemble(d, list(scenes[half:]), 2)
    S_tr, S_te = tr[P.STATE].values.astype(float), tst[P.STATE].values.astype(float)
    knn = KnnPenalty(tr[te.FEATS].values.astype(float))
    mk = lambda lam, mu=0.0: PenalisedEnv(S_tr, ensA, lam, lo, hi, nominal, knn=knn, mu_knn=mu)  # noqa: E731
    env_eval = mk(0.0)
    # does the diverse ensemble disagree more where it matters? std on random off-support actions
    Xoff = np.stack([env_eval.to_model_input(S_tr[i], rng.uniform(-1, 1, 3)) for i in rng.integers(0, len(S_tr), 300)])
    Xin = tr[te.FEATS].values.astype(float)
    rows = [{'policy': 'ensemble-A diversity', 'stdA': ensA(Xin).std(0).mean(), 'predA': ensA(Xoff).std(0).mean()}]
    suc = tr[tr.label_clean == 1]
    A = np.array([[0.8 if r.is_top else -0.8, 2 * (r.goff - lo[0]) / (hi[0] - lo[0]) - 1,
                   2 * (r.hab - lo[1]) / (hi[1] - lo[1]) - 1] for r in suc.itertuples()])
    O = np.stack([env_eval.norm(s) for s in suc[P.STATE].values.astype(float)])
    cfgs = ([(f'std lambda={l}', l, 0.0) for l in (0.0, 3.0, 10.0)] + [('kNN mu=1.0', 0.0, 1.0)]) if WIDE else \
        [(f'std lambda={l}', l, 0.0) for l in LAM_STD] + [(f'kNN mu={m}', 0.0, m) for m in MU_KNN]
    for seed in SEEDS:
        torch.manual_seed(seed)
        base = PPO('MlpPolicy', mk(0.0), seed=seed, policy_kwargs=dict(net_arch=[64, 64]), verbose=0,
                   device='cpu', n_steps=512, batch_size=128)
        P.bc_train(base, O, A)
        base.save(f'{P.ROOT}/models/{PFX}bc_seed{seed}')
        rows.append(P.evaluate(f'BC (seed {seed})', lambda o, m=base: m.predict(o, deterministic=True)[0],
                               S_te, ensA, ensB, env_eval))
        for name, lam, mu in cfgs:
            m = PPO.load(f'{P.ROOT}/models/{PFX}bc_seed{seed}', env=mk(lam, mu), seed=seed, device='cpu')
            m.learn(PPO_STEPS)
            m.save(f'{P.ROOT}/models/{PFX}ppo_{name.replace(" ", "_")}_seed{seed}')
            rows.append(P.evaluate(f'BC+PPO {name} (seed {seed})',
                                   lambda o, mm=m: mm.predict(o, deterministic=True)[0], S_te, ensA, ensB, env_eval))
    df = pd.DataFrame(rows)
    os.makedirs(OUT, exist_ok=True)
    df.to_csv(f'{OUT}/results_per_seed.csv', index=False)
    df['group'] = df.policy.str.replace(r' \(seed \d\)', '', regex=True)
    g = df.groupby('group', sort=False).mean(numeric_only=True).round(3)
    open(f'{OUT}/summary.md', 'w').write('# Diverse ensemble A, penalties compared (test-pool states)\n\n'
                                         + g.to_markdown() + '\n')
    print(g.to_string())


if __name__ == '__main__':
    main()
