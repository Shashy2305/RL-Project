# Teaching our robot arm to pick better from its own experience

*Shashwat Shah, UCR. Kinova Gen3 arm with Robotiq gripper. Draft for review, 2026-11-12.*

## The problem
Our arm already takes a spoken command and does pick-and-place, including the full "give me coffee" routine. But it is not reliable enough: 67% of live picks succeed (163 of 242), and only 45% of long plans of 9 or more steps (13 of 29). Today, when something fails, we find the cause by hand and change a setting ourselves. We want the arm to learn from its own results which settings work for which object and position.

## What we already have (nothing new to buy or build)
- **Results of past runs:** 328 live commands, 242 picks and 187 places. Each one is labelled success or failure, with a reason, and was done by the arm on its own.
- **Motion recordings:** a recorder that saves joint positions, gripper position and hand pose (no camera video). It has already collected 96 hours and is running again now.
- **Why runs fail:** we sorted the 123 failures by cause. 55% were motion-planning problems, 30% were settings problems, and only 2% were camera problems.
- **A safe way to vary settings:** a mode that changes grasp height, hover height, grasp direction and speed at random, but only inside limits we checked against the real motion planner. It asks for a typed confirmation before it starts. It is built and tested but has never been run on the arm.

## The plan (three steps, each useful on its own)
1. **Learn to predict success (about 2 weeks, laptop only).** Train a small model on the old results to predict "will this pick work?" from what is known before the arm moves: the object, where it is, what is next to it, and the settings chosen. We test it on runs it has not seen.
2. **Collect varied data on the real arm (about 2 weeks).** Run 100 to 200 picks with the safe random mode, always with a person next to the arm and only after a dry run. Right now our settings barely change, so no model could learn what they do.
3. **Use it and measure (about 2 weeks).** Let the model choose the settings, then run 30 or more picks against our current fixed settings on the same objects and report both success rates.

## Simulation or real arm?
The real arm, for both collecting data and the final test. Our simulation does not model what happens when the gripper touches an object, so a policy trained there would not carry over, and building a good one would take months. Simulation is an optional extra: checking planned motions for safety before they run, which we can already do with the planner.

## What counts as success
- The model predicts unseen results better than simply guessing the average success rate.
- The pick success rate on cups and mice goes up in the final comparison (our target is from 67% to 80% or more).

## Risks
- **Small data.** About 240 live picks is little, and over half of the failures are planning problems that no setting fixes. The model may mostly learn which positions the arm cannot reach, which is still useful. We will report honestly if the improvement is small.
- **Safety.** The random mode moves a real arm. It stays inside checked limits, needs a typed confirmation, and runs only with a person present.
- **Early labels.** Some early "success" labels were not real grasps (a pinch on the cup rim). We have marked these and will leave them out of training.
