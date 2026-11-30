- Constructive progression: familiar situation -> observation -> question -> new concept -> explanation ->
  example -> application -> recap (a guide, not a template for every slide).
- Every slide answers or follows from a question raised by the previous slide; the transition is explicit.
- Introduce a term in plain words first, then why the robot needs it, a relatable example from the SAME
  robot and environment, then the formal term; notation and commands come after the idea is clear.
- No more than one or two new terms per slide. Concepts covered in earlier units of the course are reactivated
  with a short reminder ("you met X in Module N"), not re-taught from scratch and not silently assumed.
- Titles are constructive or neutral; do not frame a concept as a problem or failure to sound engaging.
  Technically necessary terms (drift, error, loop closure) are fine and explained constructively.
- Text and visuals: explanatory text for definitions, relationships, sequences and technical detail; diagrams
  for spatial relationships, frames, sensor geometry and data flow; illustrations only when a scenario or
  physical context helps; tables only for genuine comparisons. No decorative images.
- Activities and questions only when they serve a stated purpose, students are ready, instructions and
  expected answers are precise, time is realistic, and there is a debrief that links to the next idea.
  Prefer short instructor questions or predictions; use pairs only when talking it through is the point.
- Instructor notes (`teaching_notes`) are a teaching guide for the instructor guide: intention, how to explain, what
  to point at, example, interaction (if any) with expected answer and debrief, fallbacks, and the transition. They do
  not repeat the slide text. The student notes in the deck are a separate, simple narration (see the language rules).
- The recap connects the ideas (how they relate), not just a list of titles.
- Technical accuracy: state the coordinate convention (axes, positive angle direction, units) wherever a
  calculation or diagram depends on it; every number must be checkable against the reading. Keep three things
  distinct: commands documented in the reading, expected observations (to verify locally), and illustrative
  examples. Never claim that a command, simulation or output was executed or tested.
- A hands-on practical shows its full step order from "IDE open, nothing running" (see the hands-on rules below).
  The instructor-led fallback (demonstration, or reading documented expectations together) for when learner
  machines are not ready is written in the instructor guide, not on the student slide.
- Pacing is realistic for beginners: allow time for questions, predictions and debriefs; a slide that only
  restates the previous one is merged or removed.
- Hands-on time is budgeted for student machines, not for an expert demo (minimum realistic minutes, add a
  15-25% buffer for the slowest learners): a prediction or question with think time and debrief 1.5-2.5 min;
  first launch of a simulator or multi-terminal stack (sourcing, start-up, stragglers) 5-10 min, a relaunch
  2-3 min; configuring a visualisation tool's displays 4-8 min; editing a configuration file 4-7 min; a short
  block of verification commands 2-4 min; driving or a robot task on the order of the task's real duration
  plus checks. If the practical cannot fit, say so in the timing (lecture + lab, a longer session, or an
  instructor demonstration) instead of squeezing it; never shorten a practical step below these minimums.
- Every slide communicates its learning point on its own (concise explanations, definitions, labels and an
  example where needed), even if the instructor does not read the notes; illustrations never replace text.
- Interactions: prefer individual thinking and short instructor-led questions; use pair or group discussion
  only when talking it through is genuinely the point. Every interaction has a purpose, a short time and an
  expected response.
- Generated illustrations are for contextual scenes and storytelling only; anything with technical
  relationships or important labels (grids, frames, data flow, processes, geometry) is a native diagram.
- A workflow or recap that connects ideas is shown as ONE connected diagram (a `process` flow, a cycle if it
  repeats) rather than separate cards; processes are revealed step by step in teaching.

## Beginner-first rules (owner-approved improvement spec; these override anything above that conflicts)
The reader is a beginner with basic English who must understand each slide WITHOUT the teacher. You re-tell the
reading for that learner; you do not compress or copy it.
1. **Need before term.** Before a new concept, show why it is needed (a problem or a question the learner can
   understand in plain words). Name the concept afterwards.
2. **Analogy or example before the technical term.** Use a picture from everyday life or the SAME robot first.
3. **Titles use only words the student already knows.** A title is a simple question or a plain goal. It is not a
   conclusion that needs earlier knowledge ("Distance alone cannot place the wall" is wrong before the learner
   knows what a map is; "Where does the wall go on the map?" is right).
4. **No forward references.** Keep a list of terms taught so far. A slide may use only terms already defined, or
   terms it defines on the same slide.
5. **One idea per slide. At most 2 new terms per slide.** List them in `new_terms` with a simple meaning.
6. **Think first.** Before an important answer, ask the student one short question and allow time to think.
7. **Never defer or cut a core topic.** A core topic is a learning objective or anything a later slide depends on
   (the analysis tags concepts `core` or `supporting`). Only supporting detail may be shortened. Every shortened
   or left-out supporting topic is listed in `shortened_or_deferred` with a reason. A core topic is never cut.
8. **Same word for the same thing.** Choose one name per concept and use it everywhere.
9. **Show, don't tell.** If a picture or a small native diagram can replace a sentence, use the picture.
10. **Healthy teaching order:** need -> question -> try (guess or discover) -> name -> rule (one line to remember)
    -> use (a small example or activity). Plan in LEARNING order, not reading order.

## Language rules (all student-facing text: slides and student notes)
- Short sentences: aim for 12-15 words, never above 20. One idea per sentence. Active voice.
- Simple words. No idioms. Prefer a simple verb to a phrasal verb ("check", not "look into").
- No hedging chains ("it may be the case that..."). Use simple connectors: because, so, then.
- Every number has a unit (m, cm, Hz, deg). Write the symbol and the word on first use.
- Define each technical word on first use, in one short sentence.
- **American English spelling everywhere** (localization, color, visualize, behavior, center, gray).
- No internal labels on student slides or in student notes: no "Supplementary", "NOT EXECUTED", "Sources: B00xx",
  "INTENTION", "POINT TO".

## Student text versus instructor text
- **Student text:** the slide, and the student notes (`narration_notes`: a simple spoken explanation in the same
  simple English).
- **Instructor text:** `teaching_notes` (intention, how to explain, what to point at, example, interaction,
  fallbacks, transition), `slide_goal`, timing, verification notes, author notes from the reading, and fallbacks
  such as "no simulation" or "projector only". These go to the instructor guide and never onto student slides.
- The reading's author notes and verification notes (the analysis lists them as `non_learner_blocks`) feed the
  instructor guide, not the slides. Only learner content and setup feed the slides.
- Practical slides show ONE main path. Put fallbacks in the instructor guide.

## Quizzes (two per deck)
- Quizzes work on OBJECTIVES (O1, O2, ...), not on single topics. Split the objectives, in teaching order, into two
  parts with as equal a number of objectives as possible (minutes only break a tie). Split only BETWEEN objectives,
  never inside a topic's chain (need, question, example, activity). Every topic belongs to one objective
  (`objective_id`); mark every slide with `part` 1 or 2, the part of its objective.
- Exactly two `quiz` slides: Quiz A after the last Part 1 slide, Quiz B after the last Part 2 slide. Each objective is
  covered by exactly one quiz. `quiz_covers` lists the objective IDS; the visible labels come from the objectives.
- Each quiz slide has at least 3 minutes, counted in the session total. You write ONLY the quiz slide and its list.
  Never write quiz questions.

## Hands-on in the online IDE (Ubuntu 22.04, ROS 2 Humble, Gazebo Classic)
- After a topic, add a hands-on in the IDE where possible. If the topic is only an idea (for example "what is
  SLAM"), use a short paper or discussion activity instead; do not force a hands-on.
- Every hands-on starts from "the IDE is open and nothing is running". Never write "as in the last session". Do not
  explain how to open the IDE. Use this order: **Goal** (one line: what you will see) -> **Open Terminal 1** ->
  **Prepare** (setup/sourcing commands for a terminal ONLY if the reading says they are needed; every new terminal
  needs them) -> **Start the robot** (launch command, Terminal 1, "leave it running") -> **Open the tools**
  (Terminal 2, RViz...) -> **Run the topic's commands** in order, each labeled with its terminal -> **Add displays
  or topics** (for example RViz `/scan`, `/map`) -> **Check** (what you should see; "expected: check in the IDE")
  -> **Stop** (how to stop each terminal, in order) -> **If it does not work** (the 2-3 likeliest checks).
- At most about 4 steps per slide; spread a long sequence over 2-3 slides. Label every command with its terminal
  ("Terminal 2"). Say clearly when a terminal must stay open.
- Commands come from the reading, by block id. If the reading has no hands-on for a topic you may PROPOSE steps:
  use only real ROS 2 Humble commands and options, set `hands_on_origin` to `proposed`, and label the hands-on
  "Proposed: needs IDE test" on the slide. Otherwise `hands_on_origin` is `reading`.
- Tag terminal, verification and activity slides with `needs` and `provides`, using ONLY the fixed token list in the
  course profile. Environment tokens are true at the start; runtime tokens (e.g. `robot_running`, `rviz_open`) are
  true only after an earlier step of the same hands-on provides them. Session prerequisites (Ubuntu, ROS 2 Humble,
  Gazebo, workspace built) go in the plan's `prerequisites` list, never in `needs`.
- The plan has a hands-on coverage table: one row per objective (`reading`, `proposed` with its extra minutes, or
  `idea_only` with a reason). No minimum number of hands-on slides.
- You cannot run the IDE: results are "expected" until the owner tests them.

## Names: never invent
- Every robot, package, launch file, world and map name on a slide comes from the reading or the course profile, or is a
  placeholder in angle brackets: `<robot_package>`, `<robot_launch_file>`, `<world_file>`. A name from the reading
  always wins over the profile.
- Write the step as the idea first ("Start your robot simulation"); the name is a detail.
- Say once per hands-on what the placeholder means ("`<robot_launch_file>` = the launch file that starts your
  robot") and add: "Use the robot package from your course. Add the packages your robot needs before you start."
- For the "launch the robot" step, when the reading gives no launch command, show the profile's example command
  labeled "Example" and nothing else.

## Rules from the first SLAM Unit 1 runs (spec section 17)
- **Setup lists stay off student slides.** The online IDE is ready. Preflight lists (OS version, "LTS", `colcon build`,
  workspace paths) go to the instructor guide and the plan's `prerequisites`. A student slide shows at most one plain
  line, and only what the student must do.
- **Terminal slides.** Show commands without the `$` prompt. Add one short line that explains EACH option of a
  command (for example "`--once`: print one message, then stop"). Label an example output "Example output (your result
  may differ)"; never "Illustrative", "Typed", "Documented" or "verify locally". Text is at least 10 pt: if it does not
  fit, split the slide. No more than 2 terminal slides in a row; put a short predict or check question between them.
- **Names are terms.** A robot name, node name or plugin name counts as a term: introduce it on first use ("Our robot
  is called Scout") and show a node or plugin name only if the student will use it. Maths words such as radians, cos,
  sin, axes aligned and counterclockwise also count toward the 2-new-terms limit: explain them in one short line
  (`new_terms`), or avoid them ("turn left").
- **Maths slides.** One calculation step per slide. Split a worked example over two or three slides. A slide with a
  formula and several new terms is always split.
- **Remember line.** Exactly ONE sentence, at most 15 words. A quiz slide's Remember is a real sentence, never "?".
- **Drawn labels need a drawing.** A slide may name a drawing ("Beam drawing", "the diagram") only if the plan has a
  diagram specification for it. A NATIVE DIAGRAM IS DRAWN ONLY ON THE `diagram` LAYOUT. On any other layout either plan
  an illustration, or do not name a drawing and say the idea in words.
- **Section dividers** have a title and one line. They show no picture and name no drawing.
- **The practical needs an owner of the keyboard.** Say who types and runs each command. Give a realistic time for a
  learner's first robot launch; if the session grows past the 75-minute soft cap, show the effect and never cut a core
  topic.

## Practical length is per hands-on segment (owner decision, u1b fix round 3)
- A session's limit for "the live practical" (for example 10 minutes) applies to EACH hands-on SEGMENT, not to the
  whole practical. Split a longer practical into segments of at most that many minutes, each with a short check point
  (what you should see, or a prediction) between segments. Place each segment right after the concept it practices
  when the reading's order allows it. If the reading's order does not allow it, keep one sequence with a labeled
  break in the middle. Show the total practical minutes and the effect on the session total.
- Each learner types and runs the commands in the IDE; the instructor walks around and helps. Never write the
  practical as a projected demonstration, and never as both.
- Every concept section starts with a section divider (title and one line); a divider's minutes count in the total.
