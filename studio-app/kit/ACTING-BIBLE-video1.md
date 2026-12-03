# Acting Bible, Video 1 "Perfectionist vs Consistency"

Blender authors every movement. Wan only repaints the look (master stickman) and copies the motion.
Nothing is left to Wan's imagination: block, tape, level, wall and heap are drawn by the kit, not by the AI.
Each action below is a timed script. You edit this file; I build exactly what it says.

## 1. Rig controls I'm adding (what we can direct)

| Part | Controls |
|---|---|
| Body | x position, facing (yaw), pelvis tilt and side shift, weight on left or right foot, knee bend, breathing (chest rise) |
| Spine | lower bend, upper bend, twist, side lean |
| Head | pitch, yaw, roll, and a look-at target (looks at the block, the tape, the camera, the heap) |
| Shoulders | shrug left, shrug right, forward and back |
| Arms | upper arm on 3 axes, elbow, forearm twist, wrist on 3 axes, per side |
| Hands | poses: relaxed, fist, open, grip-block (2 hands), pinch (tape end), hold-level, push (heel of palm), point |
| Legs | hip, knee, ankle, foot roll, walk cycle with stride length, speed and arm swing as parameters |
| Props (kit draws them, Blender only tracks them) | block position and rotation, tape (end point and case), level (position, tilt, bubble), heap size, wall slots |

## 2. Timing rules I apply to every action

1. Anticipation: a small move the opposite way before each big move (0.1 to 0.2 s).
2. Action: eased, never linear, with different speed for each emotion.
3. Overshoot and settle: go slightly past, return in 0.15 to 0.3 s.
4. Follow-through: head lags the body by 0.1 s, hands lag the forearms by 0.05 s.
5. Holds: pause 0.3 to 1.0 s on key poses so the eye can read them.
6. Idle life: breathing (0.3 Hz) and micro-sway whenever he's standing, so he never freezes.
7. Weight: knees bend to lift, heel lands first on each step.

## 3. Perfectionist (top panel, 30 s)

Personality: careful, tight, small movements, constant doubt. Head tilts and double-checks. Never rushes.

### Beat 1 (0 to 6 s) pick up, place, measure
- 0.0 to 0.3: stands at the heap facing left, breathing, head looks at the top block.
- 0.3 to 0.9: bends the knees and lower spine, both hands reach down. Head leads, eyes on the block.
- 0.9 to 1.1: grips the block with both hands (grip-block), a short hold, checks it by tilting it 10 degrees.
- 1.1 to 1.5: straightens, turns right (head turns first, then shoulders, then hips).
- 1.5 to 2.5: walks to the wall carrying the block at chest height, short careful steps, elbows tucked.
- 2.5 to 3.0: stops, lowers the block into the middle slot slowly, lets go one hand at a time, steps back half a step.
- 3.0 to 6.0: MEASURE 1.
  - 3.0 to 3.4: bends forward from the hips, head close to the block, right hand takes the tape end (pinch), left hand holds the case.
  - 3.4 to 4.2: pulls the tape slowly along the top edge from left to right.
  - 4.2 to 4.7: hold. Leans in 5 cm closer, squints (head pitches down).
  - 4.7 to 5.4: slides the tape back, taps the block with the tape end.
  - 5.4 to 6.0: straightens a little, head tilts 15 degrees (unsure).

### Beat 2 (6 to 12 s) level and nudge
- 6.0 to 6.6: puts the tape down, lifts the level in both hands.
- 6.6 to 7.4: lays the level on the block, head bends down to read the bubble.
- 7.4 to 8.4: bubble drifts left (the kit animates it). He holds still, then breathes out.
- 8.4 to 9.0: NUDGE. Anticipation (draws the right hand back 4 cm), pushes the block's right side with the heel of the palm (1 cm of block movement), overshoot, pulls the hand back.
- 9.0 to 9.6: steps back a half step, head tilts left, hand on chin.
- 9.6 to 11.4: LEVEL 2. Lays it again, slower. The bubble swings the other way. His shoulders rise.
- 11.4 to 12.0: shoulders drop, a short shake of the head.

### Beat 3 (12 to 18 s) sigh and measure
- 12.0 to 13.5: SIGH. Straightens fully, turns to face the camera, a big breath in (chest rises, shoulders up), a long breath out (shoulders drop, head hangs, a slight sag in the knees).
- 13.5 to 14.2: slow turn back toward the wall.
- 14.2 to 18.0: MEASURE 2. Same pose as beat 1 but tighter and quicker. Measures the width, then the height (a vertical pull). Taps twice. Frowns (head shakes slightly).

### Beat 4 (18 to 24 s) measure and frown
- 18.0 to 21.0: MEASURE 3 (frustrated). Yanks the tape out fast (a sharp pull, the arm snaps back), the head shakes, one hand goes to the back of his head, the tape case drops to his side.
- 21.0 to 24.0: FROWN. Faces the camera, brows down (the kit face), shoulders tense and up, hands in fists at his sides, small head shake, one foot taps.

### Beat 5 (24 to 30 s) pick up and slump
- 24.0 to 25.6: turns left, walks to the heap, heavy steps, head down.
- 25.6 to 26.6: reaches for a block, picks it up half-heartedly, doesn't lift it, lets it drop back.
- 26.6 to 30.0: SLUMP. Spine rounds, shoulders fall, arms hang, knees soften, the head sinks slowly. A long still hold at the end.

## 4. Consistency (bottom panel, 30 s)

Personality: relaxed, rhythmic, efficient, small smiles. Smooth steady movement. Never stops.

### The repeating cycle (2.6 s), done 9 times
- 0.0 to 0.5: walks back to the heap facing left, relaxed arm swing.
- 0.5 to 1.1: PICK UP. Bends knees and spine in one smooth move, both hands grip the block, straightens in one motion.
- 1.1 to 1.4: turns right (head, shoulders, hips).
- 1.4 to 1.7: CARRY. Walks 3 quick steps, block at chest height, a slight lean back for the weight.
- 1.7 to 2.4: PLACE. Reaches the slot height (row 1 low, row 2 mid, row 3 high), sets the block, releases both hands together, a small satisfied nod.
- 2.4 to 2.6: arms relax, already turning left for the next block.

Rows: blocks 1 to 3 go low, 4 to 6 mid, 7 to 9 high. For the high row he rises on his toes.
Emotion changes: calm (beats 1 to 4) then satisfied then happy. Happy = more bounce in the steps and a bigger nod.

### Special moments
- Beat 4, after the 4th block (about 10 s of cycle time): SHRUG. Faces the camera, both shoulders up, hands out palms up, a slight head tilt, holds 0.4 s, then back to work.
- Beat 5, after the 9th block: PROUD POSE. Faces the camera, hands on hips, chest out, a small rocking on his heels, a slow nod. Holds to the end.

## 5. End card (kit, not AI)
2 s, text "Consistency beats perfection. Just start." and the channel logo or watermark. Drawn by the kit as a fixed overlay.

## 6. What I need from you
Edit anything above in plain words. Specifically:
1. Perfectionist: how many times does he actually measure, and which edges?
2. Perfectionist: does the block move when he nudges it, and does he fix it or make it worse?
3. Consistency: where exactly does he smile or nod?
4. Any extra gestures or props I've missed.
