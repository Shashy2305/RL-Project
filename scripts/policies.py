#!/usr/bin/env python3
"""One-step grasp-selection policies: BC, BC+PPO, BC+PPO+ensemble-disagreement penalty.

State  s = (is_mouse, x, y, n_other, nearest_other_m, machine_m)       (known before the pick)
Action a = (method top/side, grasp_z_offset, hover_above_m): the controller's own parameters, clipped to the exploration ranges
Reward = ensemble mean P(success) - lambda * ensemble std, one step per episode.

Ensembles: train scenes are split in two halves. Ens_A is the reward model PPO trains against;
Ens_B (other half of the scenes) is an independent judge for the exploitation gap.
Run with .venv/bin/python scripts/policies.py
"""
import json
import numpy as np
import pandas as pd
import torch
import gymnasium as gym
from gymnasium import spaces
from stable_baselines3 import PPO
import train_ensemble as te

ROOT = te.ROOT
OUT = f'{ROOT}/analysis/policies'
STATE = ['is_mouse', 'x', 'y', 'obj_z', 'n_other', 'nearest_other_m', 'machine_m']
NOMINAL_GZ = {0.0: None, 1.0: None}  # filled per label from data
LAMBDAS = [0.0, 1.0, 3.0]
PPO_STEPS, SEEDS = 60_000, [0, 1, 2]


def fit_ensemble(d, scenes, seed0):
    """5-member bootstrap ensemble on the given scene list -> predict(X)->(5,n)."""
    sub = d[d['scene_id'].isin(scenes)]
    X, y = sub[te.FEATS].values.astype(float), sub['label_clean'].values.astype(float)
    mu, sd = X.mean(0), X.std(0) + 1e-6
    rng, nets = np.random.default_rng(seed0), []
    sc = sub['scene_id'].values
    for m in range(te.N_MEMBERS):
        pick = rng.choice(scenes, size=len(scenes), replace=True)
        idx = np.concatenate([np.where(sc == s)[0] for s in pick])
        nets.append(te.train_member((X[idx] - mu) / sd, y[idx], seed=seed0 * 100 + m))
    return lambda Z: te.predict(nets, Z, mu, sd)


class GraspEnv(gym.Env):
    def __init__(self, states, ens, lam, lo, hi, nominal):
        self.states, self.ens, self.lam, self.lo, self.hi, self.nominal = states, ens, lam, lo, hi, nominal
        self.observation_space = spaces.Box(-5, 5, shape=(len(STATE),), dtype=np.float32)
        self.action_space = spaces.Box(-1, 1, shape=(3,), dtype=np.float32)
        self.mu, self.sd = states.mean(0), states.std(0) + 1e-6
        self.s = None

    def norm(self, s):
        return ((s - self.mu) / self.sd).astype(np.float32)

    def reset(self, seed=None, options=None):
        super().reset(seed=seed)
        self.s = self.states[self.np_random.integers(len(self.states))]
        return self.norm(self.s), {}

    def to_model_input(self, s, a):
        a = np.clip(a, -1, 1)
        top = 1.0 if a[0] > 0 else 0.0
        goff = self.lo[0] + (a[1] + 1) / 2 * (self.hi[0] - self.lo[0])
        hab = self.lo[1] + (a[2] + 1) / 2 * (self.hi[1] - self.lo[1])
        return np.array([*s, top, goff, hab])

    def step(self, a):
        p = self.ens(self.to_model_input(self.s, a)[None, :])
        r = float(p.mean() - self.lam * p.std())
        return self.norm(self.s), r, True, False, {}


def evaluate(name, act_fn, states, ensA, ensB, env):
    X = np.stack([env.to_model_input(s, act_fn(env.norm(s))) for s in states])
    pa, pb = ensA(X), ensB(X)
    return {'policy': name, 'predA': pa.mean(), 'predB': pb.mean(), 'gap': pa.mean() - pb.mean(),
            'stdA': pa.std(0).mean(), 'top_share': (X[:, 7] == 1).mean(),
            'mouse_top': (X[states[:, 0] == 1][:, 7] == 1).mean(),
            'hover_above': X[:, 9].mean()}


def bc_train(model, obs, acts, epochs=300):
    opt = torch.optim.Adam(model.policy.parameters(), lr=1e-3)
    o, a = torch.tensor(obs), torch.tensor(acts, dtype=torch.float32)
    for _ in range(epochs):
        opt.zero_grad()
        _, logp, _ = model.policy.evaluate_actions(o, a)
        loss = -logp.mean()
        loss.backward()
        opt.step()


def main():
    d = te.load()
    nominal = None
    d['goff'], d['hab'] = d['g_off'], d['h_above']
    lo, hi = (-0.015, 0.08), (0.015, 0.16)   # exploration ranges (inside the plan-checked hard limits)
    tr, tst = d[d.pool == 'train_pool'], d[d.pool == 'test_pool']
    scenes = tr.scene_id.unique()
    rng = np.random.default_rng(7)
    rng.shuffle(scenes)
    half = len(scenes) // 2
    ensA, ensB = fit_ensemble(d, list(scenes[:half]), 1), fit_ensemble(d, list(scenes[half:]), 2)
    S_tr, S_te = tr[STATE].values.astype(float), tst[STATE].values.astype(float)
    mk = lambda lam: GraspEnv(S_tr, ensA, lam, lo, hi, nominal)  # noqa: E731
    env_eval = mk(0.0)
    rows = []
    # heuristic: what the default controller actually did on the test states
    hd = tst[tst['mode'] == 'default']
    for nm, sub in (('default (logged)', hd), ('exploration (logged, random)', tst[tst['mode'] == 'exploration'])):
        X = sub[te.FEATS].values.astype(float)
        pa, pb = ensA(X), ensB(X)
        rows.append({'policy': nm, 'predA': pa.mean(), 'predB': pb.mean(), 'gap': pa.mean() - pb.mean(),
                     'stdA': pa.std(0).mean(), 'top_share': sub.is_top.mean(),
                     'mouse_top': sub[sub.is_mouse == 1].is_top.mean(),
                     'hover_above': sub.hab.mean(), 'real_success': sub.label_clean.mean()})
    # BC data: successful grasps, actions mapped into [-1,1]
    suc = tr[tr.label_clean == 1]
    def to_a(r):
        return [0.8 if r.is_top else -0.8,
                2 * (r.goff - lo[0]) / (hi[0] - lo[0]) - 1, 2 * (r.hab - lo[1]) / (hi[1] - lo[1]) - 1]
    A = np.array([to_a(r) for r in suc.itertuples()])
    O = np.stack([env_eval.norm(s) for s in suc[STATE].values.astype(float)])
    for seed in SEEDS:
        torch.manual_seed(seed)
        base = PPO('MlpPolicy', mk(0.0), seed=seed, policy_kwargs=dict(net_arch=[64, 64]), verbose=0, device='cpu', n_steps=512, batch_size=128)
        bc_train(base, O, A)
        rows.append({**evaluate(f'BC (seed {seed})', lambda o, m=base: m.predict(o, deterministic=True)[0],
                                S_te, ensA, ensB, env_eval)})
        base.save(f'{ROOT}/models/bc_seed{seed}')
        for lam in LAMBDAS:
            m = PPO.load(f'{ROOT}/models/bc_seed{seed}', env=mk(lam), seed=seed, device='cpu')
            m.learn(PPO_STEPS)
            m.save(f'{ROOT}/models/ppo_lam{lam}_seed{seed}')
            rows.append({**evaluate(f'BC+PPO lambda={lam} (seed {seed})',
                                    lambda o, mm=m: mm.predict(o, deterministic=True)[0], S_te, ensA, ensB, env_eval)})
    df = pd.DataFrame(rows)
    import os
    os.makedirs(OUT, exist_ok=True)
    df.to_csv(f'{OUT}/results_per_seed.csv', index=False)
    df['group'] = df.policy.str.replace(r' \(seed \d\)', '', regex=True)
    g = df.groupby('group', sort=False).mean(numeric_only=True).round(3)
    open(f'{OUT}/summary.md', 'w').write('# Policies on test-pool states (model-predicted success)\n\n' + g.to_markdown() + '\n')
    print(g.to_string())


if __name__ == '__main__':
    main()
