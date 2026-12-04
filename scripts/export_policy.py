#!/usr/bin/env python3
"""Export a trained SB3 policy (BC or BC+PPO zip) to the JSON file thesis_robot/policy_runner.py reads, and
check the numpy forward pass reproduces SB3's own deterministic action on every train/test state.

usage: ../.venv/bin/python export_policy.py MODEL.zip POLICY_ID OUT.json [wide]
('wide' = the policy was trained over the full safety-checked ranges, exploration.HARD_LIMITS)
"""
import json
import sys
import numpy as np
import torch
from stable_baselines3 import PPO
import train_ensemble as te
import policies as P


def main(model_path, policy_id, out, wide=False):
    d = te.load()
    S = d[d.pool == 'train_pool'][P.STATE].values.astype(float)         # same normalisation the env used
    mu, sd = S.mean(0), S.std(0) + 1e-6
    m = PPO.load(model_path, device='cpu')
    pn = m.policy.mlp_extractor.policy_net
    lin = [l for l in pn if isinstance(l, torch.nn.Linear)] + [m.policy.action_net]
    layers = [[l.weight.detach().numpy().tolist(), l.bias.detach().numpy().tolist()] for l in lin]
    assert all(isinstance(x, (torch.nn.Linear, torch.nn.Tanh)) for x in pn), 'unexpected activation'
    spec = {'policy_id': policy_id, 'obs_mean': mu.tolist(), 'obs_std': sd.tolist(), 'layers': layers,
            'grasp_offset_range': [-0.03, 0.03] if wide else [-0.015, 0.015],
            'hover_above_range': [0.04, 0.20] if wide else [0.08, 0.16], 'source': model_path}
    # verify numpy == SB3
    Wb = [(np.array(w), np.array(b)) for w, b in layers]
    worst = 0.0
    for s in d[P.STATE].values.astype(float):
        h = (s - mu) / sd
        for i, (w, b) in enumerate(Wb):
            h = w @ h + b
            if i < len(Wb) - 1:
                h = np.tanh(h)
        ref = m.predict(((s - mu) / sd).astype(np.float32), deterministic=True)[0]
        worst = max(worst, float(np.abs(np.clip(h, -1, 1) - ref).max()))
    assert worst < 1e-4, f'numpy forward differs from SB3 by {worst}'
    json.dump(spec, open(out, 'w'))
    print(f'wrote {out} (max |numpy - SB3| = {worst:.2e})')


if __name__ == '__main__':
    main(*sys.argv[1:4], wide=len(sys.argv) > 4 and sys.argv[4] == 'wide')
