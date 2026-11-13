#!/usr/bin/env python3
"""Task 7 (handoff doc): failure taxonomy.

Lists every distinct (failed_step, reason) in live, ok==False picks and places,
with its count, and maps each into one of the doc's five categories:
parameter-related, perception-related, planning-or-kinematics, hardware-or-system, other.

Each row also gets a category_confidence (high/low). Low-confidence rows are run
through the taxonomy twice -- once kept as assigned (non-parameter), once forced
to parameter-related -- so a reader can see whether the ambiguity actually
changes anything (2026-11-05, per Shashwat's review of the first pass).
"""
import csv
from collections import Counter, defaultdict
from pathlib import Path

CSV_DIR = Path('/mnt/ros_workspace/handoff_2026-11-05/data/csv')
OUT_DIR = Path('/mnt/ros_workspace/reward_model_rlproject/analysis/task7_failure_taxonomy')
OUT_DIR.mkdir(parents=True, exist_ok=True)

PARAMETER = 'parameter-related'
PERCEPTION = 'perception-related'
PLANNING = 'planning-or-kinematics'
HARDWARE = 'hardware-or-system'
OTHER = 'other'
HIGH, LOW = 'high', 'low'

# Exact (failed_step, reason) matches first; reason='' entries were resolved by reading
# the raw outcome record for a sample of that step (see report.md section 2 for the evidence).
# Values: (category, confidence, why)
EXACT_RULES = {
    ('hover', ''): (PLANNING, HIGH, 'the move to the hover pose itself aborted with no MoveIt-level detail; a motion-execution failure, not a parameter choice'),
    ('raise', ''): (PLANNING, HIGH, 'the lift move aborted immediately (seconds=0.1, no events) -- same class as hover'),
    ('descend', ''): (PLANNING, HIGH, 'the final descend aborted after a normal centering/alignment sequence; the move itself had no path, not a bad parameter'),
    ('check the grip', ''): (PARAMETER, HIGH, 'grip reading shows fingers fully closed (e.g. 0.676-0.693): the grasp missed the object -- a grasp height/approach choice, not perception or hardware'),
    ('check the grip (3 cm up)', ''): (PARAMETER, HIGH, 'held through the first check, slipped by the 3cm-lift re-check -- grasp did not hold through a small motion: grasp-quality parameter'),
    ('check it is still held', ''): (PARAMETER, HIGH, 'finger reading climbs toward fully-closed across the extended check sequence: object slipped out -- grasp-quality parameter'),
    # Recategorized 2026-11-05 after code review of _align_for_handle() (arm_controller_node.py:2317):
    # its only two failure returns are (a) det is None -- "the wrist camera cannot see the {label}"
    # (perception) and (b) self._rotate_wrist(dq) returning False (the wrist turn move itself failed --
    # planning/kinematics). Neither is the explicit joint-7-limit refusal (_align_quarter_turn's
    # "cannot turn the wrist 90 degrees inside the joint-7 limit"), which carries its own non-blank
    # reason and does not appear in any of these 4 records -- so the turn-angle-limit hypothesis is
    # checked and ruled out specifically. In all 4 raw records `method` is still blank: grasp-method
    # selection (_choose_how_to_grasp) runs AFTER this step, so switching top/side could not have
    # avoided it -- parameter-related is ruled out on that basis. No clustering by position or
    # neighbour count (x,y and n_neighbours differ every time; see report.md). Left LOW confidence
    # because (a) vs (b) above aren't distinguishable from the logged fields alone.
    ('turn the fingers away from any handle', ''): (PLANNING, LOW, 'code-confirmed: only path here is "wrist camera cannot see it" (perception) or the wrist-rotate move itself failing (kinematics) -- never the explicit turn-limit refusal, which has its own distinct reason and is absent from these records; method is not yet chosen at this step so parameter-related is ruled out'),
    ('check the open fingers are clear of its neighbours', 'pick: the open fingers would hit the cup next to the cup'): (PARAMETER, HIGH, "doc's own category list: 'collision with a neighbour'"),
    ('check the open fingers are clear of its neighbours', 'pick: the open fingers would hit the cup next to the bowl'): (PARAMETER, HIGH, 'collision with a neighbour'),
    # Added on the second pass (category_confidence column surfaced these as silently-LOW/"other"
    # fallbacks that were never actually investigated the first time -- same standard applied now):
    ('lift', ''): (PLANNING, HIGH, "place's 'lift' == _move_verified(...) (arm_controller_node.py:2885) -- a plain motion-execution step, same class as pick's hover/raise/descend"),
    ('carry', ''): (PLANNING, HIGH, "place's 'carry' == _move_verified(...) (line 2902) -- plain motion execution, no parameter choice involved"),
    ('lower', ''): (PLANNING, HIGH, "place's 'lower' == _touch_down(...) (line 2939) -- plain motion execution (the touch-down descent itself), not a parameter"),
    ('place', ''): (OTHER, LOW, "the literal string 'place' is _place()'s fallback failed_step label when self._attempt.data['failed_in'] is unset (line 2775) -- a generic catch-all for a failure that did not go through the normal named-step list; genuinely ambiguous without more logging"),
    ('centre on the object (wrist camera)', ''): (PERCEPTION, HIGH, 'events show repeated re-centring attempts with offset oscillating 2-11cm and confidence stuck at 0.1-0.29, never converging -- the wrist camera could not get a stable fix, a perception failure, not a parameter choice'),
}

SUBSTRING_RULES = [
    ('too close to grip', PARAMETER, HIGH, 'collision with a neighbour (named in the doc’s own parameter-related examples)'),
    ('would hit the', PARAMETER, HIGH, 'collision with a neighbour'),
    ('passes within', PARAMETER, HIGH, 'collision with a neighbour (carry path)'),
    ('no side grasp of the cup is reachable', PLANNING, HIGH, 'a reachability/IK limit for that approach, not a retunable parameter'),
    ('no way to grasp the cup here', PLANNING, HIGH, 'every reachable grasp option for this geometry was exhausted -- kinematic limit'),
    ('no way to reach the approach pose', PLANNING, HIGH, 'explicit: no collision-free IK solution'),
    ('unsafe:', PLANNING, HIGH, 'the safety-limit / workspace-boundary refusal on a specific move -- a kinematic/geometric limit, not a free parameter'),
    ('planning scene not ready', HARDWARE, HIGH, 'move_group process count / collision-object acceptance -- infrastructure, not the pick itself'),
    ('move_group did not accept', HARDWARE, HIGH, 'infrastructure (planning scene setup), not the grasp or the object'),
    ('already holding something', OTHER, HIGH, 'a plan-sequencing mistake (bad step order from the planner), not a pick/place failure mode'),
    ('do not know how the object is held', OTHER, HIGH, 'a manual/scripted plan referencing a place with no prior pick in the same run -- an input error, not a robot failure'),
    # Recategorized 2026-11-05 after code review of _stage_object() (arm_controller_node.py:1048):
    # each retry calls self._pick(oid, approach_z) and self._place(cx, cy) with a LEARNED (x,y)
    # correction, not any of the policy's tunable grasp parameters (method/grasp_z/hover_z) -- so
    # parameter-related is ruled out on the same basis as above. The loop's stopping condition is
    # purely a re-detected position matching the target window; a failure after `tries` attempts means
    # the measured position kept disagreeing with the target. LOW confidence: the logs don't keep a
    # per-attempt before/after position trail for this one record (stage_object isn't its own CSV kind),
    # so "noisy detection" vs "placement physically imprecise" can't be told apart from what's logged.
    ('not inside the window around', PERCEPTION, LOW, "stage_object's retries use a learned xy correction, not the policy's grasp parameters; the loop fails only when repeated position *measurements* disagree with the target -- parameter-related is ruled out by code inspection, but no per-attempt position trail is logged to confirm perception noise specifically"),
    ('no fresh white cup in the scene', PERCEPTION, HIGH, 'object not detected / stale detection'),
]


def categorize(step, reason):
    key = (step, reason or '')
    if key in EXACT_RULES:
        return EXACT_RULES[key]
    r = reason or ''
    for pat, cat, conf, why in SUBSTRING_RULES:
        if pat in r:
            return cat, conf, why
    if not r:
        return OTHER, LOW, f"blank reason, step '{step}' not seen in the sampled cases -- needs a human look"
    return OTHER, LOW, 'no rule matched; needs a human look'


def load(name):
    with open(CSV_DIR / name) as f:
        return list(csv.DictReader(f))


def main():
    picks = load('picks.csv')
    places = load('places.csv')
    episodes = load('episodes.csv')

    rows = []
    for kind, data in (('pick', picks), ('place', places)):
        c = Counter((r['failed_step'], r['reason']) for r in data if r['live'] == 'True' and r['ok'] == 'False')
        for (step, reason), count in c.items():
            cat, conf, why = categorize(step, reason)
            rows.append({'kind': kind, 'failed_step': step, 'reason': reason, 'count': count,
                         'category': cat, 'category_confidence': conf, 'why': why})

    # Command-level (episodes.csv) reasons whose text has no pick/place counterpart: these are
    # go_to_location / stage_object / coffee_tray_grasp / go_home failures, which have no per-skill
    # CSV of their own, so they would otherwise be silently dropped from the taxonomy.
    known_reasons = {r['reason'] for r in rows}
    cmd_fail = Counter(r['reason'] for r in episodes
                        if r['live'] == 'True' and r['ok'] == 'False' and r['reason'])
    for reason, count in cmd_fail.items():
        if reason in known_reasons:
            continue  # already counted via its pick/place row (same reason text)
        cat, conf, why = categorize('command', reason)
        rows.append({'kind': 'command (go_to_location/stage_object/coffee_tray_grasp/go_home)',
                     'failed_step': 'n/a (no per-skill record)', 'reason': reason, 'count': count,
                     'category': cat, 'category_confidence': conf, 'why': why})

    rows.sort(key=lambda r: -r['count'])

    with open(OUT_DIR / 'failure_mapping.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=['kind', 'failed_step', 'reason', 'count', 'category',
                                           'category_confidence', 'why'])
        w.writeheader()
        w.writerows(rows)

    by_cat = defaultdict(int)
    by_cat_kind = defaultdict(lambda: defaultdict(int))
    for r in rows:
        by_cat[r['category']] += r['count']
        by_cat_kind[r['category']][r['kind']] += r['count']

    total = sum(by_cat.values())
    n_pick = sum(by_cat_kind[c]['pick'] for c in by_cat)
    n_place = sum(by_cat_kind[c]['place'] for c in by_cat)
    n_cmd_only = total - n_pick - n_place

    # Sensitivity analysis on the LOW-confidence rows (handoff-doc review, 2026-11-05):
    # scenario A = keep each row's assigned (non-parameter) category; scenario B = force every
    # low-confidence row to parameter-related. Compare category totals both ways.
    low_rows = [r for r in rows if r['category_confidence'] == LOW]
    n_low = sum(r['count'] for r in low_rows)
    by_cat_B = dict(by_cat)
    for r in low_rows:
        by_cat_B[r['category']] = by_cat_B.get(r['category'], 0) - r['count']
    by_cat_B[PARAMETER] = by_cat_B.get(PARAMETER, 0) + n_low

    report = ['# Task 7: failure taxonomy\n']
    report.append(
        "Every distinct `(failed_step, reason)` combination seen in live, `ok==False` picks and places, "
        "plus the command-level failures that have no per-skill CSV of their own "
        "(`go_to_location`, `stage_object`, `coffee_tray_grasp`, `go_home` -- these only show up in "
        f"`episodes.csv`), mapped into the doc's five categories: **{total} failures total** "
        f"({n_pick} pick + {n_place} place + {n_cmd_only} command-only). "
        "Full table with per-row reasoning: `failure_mapping.csv`.\n"
    )
    report.append('## Category totals (scenario A: low-confidence rows keep their assigned category)\n')
    report.append('| category | count | % |\n|---|---|---|')
    for cat in [PARAMETER, PERCEPTION, PLANNING, HARDWARE, OTHER]:
        n = by_cat.get(cat, 0)
        report.append(f"| {cat} | {n} | {100*n/total:.0f}% |")
    report.append('')
    report.append(
        f"## Sensitivity check: what if the {n_low} low-confidence failures are parameter-related instead?\n\n"
        "Per the review: keep each ambiguous row's assigned category (never drop it -- it still counts "
        "against every policy at real-arm evaluation time either way), but check whether the conclusion "
        "would change if the ambiguity broke the other way. Scenario B forces every low-confidence row "
        "to parameter-related:\n"
    )
    report.append('| category | scenario A (assigned) | scenario B (low-conf -> parameter) | changes the picture? |\n|---|---|---|---|')
    for cat in [PARAMETER, PERCEPTION, PLANNING, HARDWARE, OTHER]:
        a, b = by_cat.get(cat, 0), by_cat_B.get(cat, 0)
        verdict = 'no' if abs(a - b) <= 1 else f'yes, {a} -> {b} ({100*a/total:.0f}% -> {100*b/total:.0f}%)'
        report.append(f"| {cat} | {a} ({100*a/total:.0f}%) | {b} ({100*b/total:.0f}%) | {verdict} |")
    report.append(
        f"\n**Conclusion**: only {n_low} of {total} failures ({100*n_low/total:.0f}%) are low-confidence. "
        "Forcing all of them to parameter-related moves parameter-related from "
        f"{by_cat.get(PARAMETER,0)} ({100*by_cat.get(PARAMETER,0)/total:.0f}%) to "
        f"{by_cat_B.get(PARAMETER,0)} ({100*by_cat_B.get(PARAMETER,0)/total:.0f}%) -- a small shift. "
        "The ambiguity does not change which category dominates (planning-or-kinematics either way), so "
        "it does not matter for the headline picture, but it does matter later for which specific failure "
        "modes the learned reward model should expect the policy to influence, and all low-confidence "
        "rows stay individually flagged (`category_confidence=low`) in the export rather than silently "
        "resolved.\n"
    )
    n_blank = sum(r['count'] for r in rows if not r['reason'])
    report.append('## How blank-reason steps were resolved\n')
    report.append(
        f"`failed_step` alone (no `reason` text) covers {n_blank} of the {total} failures. Each distinct "
        "blank-reason step name was checked against one raw JSONL record (its `steps` timing, `grip` "
        "readings and `events`), and for the one recategorized below, against the actual code path "
        "(`_align_for_handle`), before being categorized -- not guessed from the name alone:\n"
    )
    report.append('| step | what the raw record / code shows | category | confidence |\n|---|---|---|---|')
    for (step, reason), (cat, conf, why) in EXACT_RULES.items():
        if reason == '':
            report.append(f"| {step} | {why} | {cat} | {conf} |")
    report.append('')
    report.append('## Full mapping (for Shashwat to confirm)\n')
    report.append('| kind | failed_step | reason | count | category | confidence |\n|---|---|---|---|---|---|')
    for r in rows:
        reason_disp = (r['reason'][:70] + '...') if len(r['reason']) > 70 else r['reason']
        report.append(f"| {r['kind']} | {r['failed_step']} | {reason_disp} | {r['count']} | {r['category']} | {r['category_confidence']} |")
    report.append(
        "\n**On double-counting**: `episodes.csv`'s `failed_step` is a step *index* into that command's "
        "plan (e.g. '1', '2'); where its `reason` text matches a pick/place row's own `reason`, that "
        f"command row is skipped here (it is the same failure, already counted once). The {n_cmd_only} "
        "`command (go_to_location/...)` rows above are the ones with genuinely no pick/place counterpart "
        "-- failures of plan steps that have no CSV of their own."
    )
    report.append(
        "\n**No failures were dropped.** Every row above (regardless of category or confidence) is a real "
        "attempt the robot made and should stay in the dataset -- parameter-related failures are what the "
        "policy can learn to avoid; the rest become a baseline failure rate the learned simulator must "
        "still reflect, since every real policy (including the baseline) will hit them at evaluation time."
    )

    (OUT_DIR / 'report.md').write_text('\n'.join(report) + '\n')
    print('scenario A:', dict(by_cat))
    print('scenario B:', dict(by_cat_B))
    print('n_low', n_low, 'total', total)
    print('wrote', OUT_DIR)


if __name__ == '__main__':
    main()
