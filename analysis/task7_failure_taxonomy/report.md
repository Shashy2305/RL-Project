# Task 7: failure taxonomy

Every distinct `(failed_step, reason)` combination seen in live, `ok==False` picks and places, plus the command-level failures that have no per-skill CSV of their own (`go_to_location`, `stage_object`, `coffee_tray_grasp`, `go_home` -- these only show up in `episodes.csv`), mapped into the doc's five categories: **123 failures total** (79 pick + 28 place + 16 command-only). Full table with per-row reasoning: `failure_mapping.csv`.

## Category totals (scenario A: low-confidence rows keep their assigned category)

| category | count | % |
|---|---|---|
| parameter-related | 37 | 30% |
| perception-related | 3 | 2% |
| planning-or-kinematics | 68 | 55% |
| hardware-or-system | 3 | 2% |
| other | 12 | 10% |

## Sensitivity check: what if the 7 low-confidence failures are parameter-related instead?

Per the review: keep each ambiguous row's assigned category (never drop it -- it still counts against every policy at real-arm evaluation time either way), but check whether the conclusion would change if the ambiguity broke the other way. Scenario B forces every low-confidence row to parameter-related:

| category | scenario A (assigned) | scenario B (low-conf -> parameter) | changes the picture? |
|---|---|---|---|
| parameter-related | 37 (30%) | 44 (36%) | yes, 37 -> 44 (30% -> 36%) |
| perception-related | 3 (2%) | 2 (2%) | no |
| planning-or-kinematics | 68 (55%) | 64 (52%) | yes, 68 -> 64 (55% -> 52%) |
| hardware-or-system | 3 (2%) | 3 (2%) | no |
| other | 12 (10%) | 10 (8%) | yes, 12 -> 10 (10% -> 8%) |

**Conclusion**: only 7 of 123 failures (6%) are low-confidence. Forcing all of them to parameter-related moves parameter-related from 37 (30%) to 44 (36%) -- a small shift. The ambiguity does not change which category dominates (planning-or-kinematics either way), so it does not matter for the headline picture, but it does matter later for which specific failure modes the learned reward model should expect the policy to influence, and all low-confidence rows stay individually flagged (`category_confidence=low`) in the export rather than silently resolved.

## How blank-reason steps were resolved

`failed_step` alone (no `reason` text) covers 66 of the 123 failures. Each distinct blank-reason step name was checked against one raw JSONL record (its `steps` timing, `grip` readings and `events`), and for the one recategorized below, against the actual code path (`_align_for_handle`), before being categorized -- not guessed from the name alone:

| step | what the raw record / code shows | category | confidence |
|---|---|---|---|
| hover | the move to the hover pose itself aborted with no MoveIt-level detail; a motion-execution failure, not a parameter choice | planning-or-kinematics | high |
| raise | the lift move aborted immediately (seconds=0.1, no events) -- same class as hover | planning-or-kinematics | high |
| descend | the final descend aborted after a normal centering/alignment sequence; the move itself had no path, not a bad parameter | planning-or-kinematics | high |
| check the grip | grip reading shows fingers fully closed (e.g. 0.676-0.693): the grasp missed the object -- a grasp height/approach choice, not perception or hardware | parameter-related | high |
| check the grip (3 cm up) | held through the first check, slipped by the 3cm-lift re-check -- grasp did not hold through a small motion: grasp-quality parameter | parameter-related | high |
| check it is still held | finger reading climbs toward fully-closed across the extended check sequence: object slipped out -- grasp-quality parameter | parameter-related | high |
| turn the fingers away from any handle | code-confirmed: only path here is "wrist camera cannot see it" (perception) or the wrist-rotate move itself failing (kinematics) -- never the explicit turn-limit refusal, which has its own distinct reason and is absent from these records; method is not yet chosen at this step so parameter-related is ruled out | planning-or-kinematics | low |
| lift | place's 'lift' == _move_verified(...) (arm_controller_node.py:2885) -- a plain motion-execution step, same class as pick's hover/raise/descend | planning-or-kinematics | high |
| carry | place's 'carry' == _move_verified(...) (line 2902) -- plain motion execution, no parameter choice involved | planning-or-kinematics | high |
| lower | place's 'lower' == _touch_down(...) (line 2939) -- plain motion execution (the touch-down descent itself), not a parameter | planning-or-kinematics | high |
| place | the literal string 'place' is _place()'s fallback failed_step label when self._attempt.data['failed_in'] is unset (line 2775) -- a generic catch-all for a failure that did not go through the normal named-step list; genuinely ambiguous without more logging | other | low |
| centre on the object (wrist camera) | events show repeated re-centring attempts with offset oscillating 2-11cm and confidence stuck at 0.1-0.29, never converging -- the wrist camera could not get a stable fix, a perception failure, not a parameter choice | perception-related | high |

## Full mapping (for Shashwat to confirm)

| kind | failed_step | reason | count | category | confidence |
|---|---|---|---|---|---|
| pick | check the grip |  | 19 | parameter-related | high |
| pick | descend |  | 12 | planning-or-kinematics | high |
| pick | hover |  | 8 | planning-or-kinematics | high |
| pick | raise |  | 8 | planning-or-kinematics | high |
| pick | descend | pick: no side grasp of the cup is reachable from here | 8 | planning-or-kinematics | high |
| command (go_to_location/stage_object/coffee_tray_grasp/go_home) | n/a (no per-skill record) | pick: the gripper is already holding something — put it down first ("p... | 6 | other | high |
| pick | check the open fingers are clear of its neighbours | pick: the bottle is too close to grip the mouse across its short side,... | 4 | parameter-related | high |
| pick | turn the fingers away from any handle |  | 4 | planning-or-kinematics | low |
| place | lower |  | 4 | planning-or-kinematics | high |
| place | place | place: do not know how the object is held (no pick in this run) — give... | 4 | other | high |
| place | carry |  | 4 | planning-or-kinematics | high |
| place | check the opening fingers are clear of the neighbours | place: the opening fingers would hit the cup next to the target spot | 3 | parameter-related | high |
| pick | choose how to grasp it | pick: no way to grasp the cup here (side grasp only, and none fits) | 2 | planning-or-kinematics | high |
| place | check the opening fingers are clear of the neighbours | place: the opening fingers would hit the mouse next to the target spot | 2 | parameter-related | high |
| place | check the opening fingers are clear of the neighbours | place: the opening fingers would hit the red_obj next to the target sp... | 2 | parameter-related | high |
| place | lift |  | 2 | planning-or-kinematics | high |
| place | place |  | 2 | other | low |
| pick | centre on the object (wrist camera) |  | 1 | perception-related | high |
| pick | check the open fingers are clear of its neighbours | pick: the open fingers would hit the cup next to the cup | 1 | parameter-related | high |
| pick | check the open fingers are clear of its neighbours | pick: the open fingers would hit the cup next to the bowl | 1 | parameter-related | high |
| pick | check the grip (3 cm up) |  | 1 | parameter-related | high |
| pick | descend | move_to (0.558,0.135,0.225) unsafe: left_inner_finger_pad would be at ... | 1 | planning-or-kinematics | high |
| pick | descend | move_to (0.555,0.131,0.225) unsafe: left_inner_finger_pad would be at ... | 1 | planning-or-kinematics | high |
| pick | hover | move_to (0.580,0.061,0.368) unsafe: forearm_link would be at x=-0.144,... | 1 | planning-or-kinematics | high |
| pick | hover | move_to (0.579,0.060,0.368) unsafe: forearm_link would be at x=-0.144,... | 1 | planning-or-kinematics | high |
| pick | hover | move_to (0.536,-0.242,0.381) unsafe: forearm_link would be at x=-0.144... | 1 | planning-or-kinematics | high |
| pick | check it is still held |  | 1 | parameter-related | high |
| pick | descend | side: swing to the high pre-pose unsafe: forearm_link would be at z=0.... | 1 | planning-or-kinematics | high |
| pick | descend | move_to (0.419,-0.150,0.087) [joint space, orientation kept] unsafe: f... | 1 | planning-or-kinematics | high |
| pick | descend | move_to (0.381,-0.324,0.102) [joint space, orientation kept] unsafe: f... | 1 | planning-or-kinematics | high |
| pick | descend | move_to (0.438,-0.134,0.087) [joint space, orientation kept] unsafe: s... | 1 | planning-or-kinematics | high |
| place | place | place: the carry path passes within 12 cm of a bottle | 1 | parameter-related | high |
| place | carry | move_to (0.511,0.031,0.378) unsafe: left_inner_finger_pad would be at ... | 1 | planning-or-kinematics | high |
| place | check the opening fingers are clear of the neighbours | place: the opening fingers would hit the blue_obj next to the target s... | 1 | parameter-related | high |
| place | lift | move_to (0.247,0.001,0.207) unsafe: end_effector_link would be at z=0.... | 1 | planning-or-kinematics | high |
| place | lower | move_to (0.247,0.001,0.091) [joint space, orientation kept] unsafe: le... | 1 | planning-or-kinematics | high |
| command (go_to_location/stage_object/coffee_tray_grasp/go_home) | n/a (no per-skill record) | go_home unsafe: left_inner_finger_pad would be at z=0.035, below the t... | 1 | planning-or-kinematics | high |
| command (go_to_location/stage_object/coffee_tray_grasp/go_home) | n/a (no per-skill record) | go_home unsafe: left_inner_finger_pad would be at z=0.037, below the t... | 1 | planning-or-kinematics | high |
| command (go_to_location/stage_object/coffee_tray_grasp/go_home) | n/a (no per-skill record) | planning scene not ready: 2 move_group nodes are running (need exactly... | 1 | hardware-or-system | high |
| command (go_to_location/stage_object/coffee_tray_grasp/go_home) | n/a (no per-skill record) | go_to_location: the carry to the tray passes within 12 cm of a cup | 1 | parameter-related | high |
| command (go_to_location/stage_object/coffee_tray_grasp/go_home) | n/a (no per-skill record) | go_to_location: coffee_tray_grasp: no way to reach the approach pose (... | 1 | planning-or-kinematics | high |
| command (go_to_location/stage_object/coffee_tray_grasp/go_home) | n/a (no per-skill record) | coffee_tray_grasp: swing to the high pre-pose unsafe: forearm_link wou... | 1 | planning-or-kinematics | high |
| command (go_to_location/stage_object/coffee_tray_grasp/go_home) | n/a (no per-skill record) | stage_object: the cup still is not inside the window around (0.45,+0.0... | 1 | perception-related | low |
| command (go_to_location/stage_object/coffee_tray_grasp/go_home) | n/a (no per-skill record) | stage_object: no fresh white cup in the scene | 1 | perception-related | high |
| command (go_to_location/stage_object/coffee_tray_grasp/go_home) | n/a (no per-skill record) | planning scene not ready: move_group did not accept the table/wall col... | 1 | hardware-or-system | high |
| command (go_to_location/stage_object/coffee_tray_grasp/go_home) | n/a (no per-skill record) | planning scene not ready: 0 move_group nodes are running (need exactly... | 1 | hardware-or-system | high |

**On double-counting**: `episodes.csv`'s `failed_step` is a step *index* into that command's plan (e.g. '1', '2'); where its `reason` text matches a pick/place row's own `reason`, that command row is skipped here (it is the same failure, already counted once). The 16 `command (go_to_location/...)` rows above are the ones with genuinely no pick/place counterpart -- failures of plan steps that have no CSV of their own.

**No failures were dropped.** Every row above (regardless of category or confidence) is a real attempt the robot made and should stay in the dataset -- parameter-related failures are what the policy can learn to avoid; the rest become a baseline failure rate the learned simulator must still reflect, since every real policy (including the baseline) will hit them at evaluation time.
