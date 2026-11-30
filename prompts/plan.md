Design the slide plan for a lecture deck that teaches the reading material below.

$profile

## Course context (earlier and later units)
$course_context

$session

## Teaching standards
$standards

## House style (learned from the course's reference presentations)
$style_guide

## Style benchmark
$golden_example

## Teaching flow: learning order, not reading order
The audience is a beginner with basic English. Re-tell the reading for them; do not compress it.
Teach every concept in this order: **need** (why should I care?) -> **question** (a problem in plain words) ->
**try** (guess or discover) -> **name** (now the technical term) -> **rule** (one line to remember) -> **use** (a
small example or activity). Plan in the order of the analysis `learner_story` (its steps and `term_order`), which
may differ from the reading's order.
For every new concept make sure the deck covers: why it is needed, a relatable example BEFORE the term, how it
works, a practical use, and how learners can check their understanding.
Introduce prerequisite ideas before the terms that depend on them (respect concept `depends_on`).
Keep a running list of terms already taught. A slide, and especially its title, may use only terms already taught
or defined on that same slide (no forward references). At most 2 new terms per slide.
Use only blocks that are learner content or setup. Blocks listed in the analysis `non_learner_blocks` (instructor
notes, author notes, verification notes) never become slide text; use them only in `teaching_notes`.
Core concepts (`tier: core`) are always taught, each whole, and are never cut. Only `supporting` concepts may be
shortened; list each one you shorten or leave out in `shortened_or_deferred` with a reason.

## Deciding the slides
- You decide how many slides are needed. Do NOT create one slide per heading, and do not pad.
  Merge minor points; split a dense idea across slides when one slide would be crowded.
  Each slide teaches ONE idea and carries little text (the presenter explains the rest).
- Start with: an `objectives` slide, then a hook (`scenario` or `concept`) that motivates the lesson.
  Do NOT plan welcome / module-title / thank-you slides (they are added automatically).
- Group slides into the analysis sections; begin each section (except the very first content) with a
  `section` divider slide. Use 3-6 sections.
- Use `predict` before running code ("what do you think the robot will do?"), `activity` for hands-on
  practicals, `verification` for expected output, `troubleshooting` where the material discusses
  debugging, and a final `recap` slide.
- **Quizzes work on OBJECTIVES** (the analysis `objectives`, ids O1, O2, ...). Exactly two `quiz` slides and no
  `knowledge_check` slides. Split the objectives, in teaching order, into two parts with as equal a number of
  objectives as possible (minutes only break a tie), and only BETWEEN objectives, never inside a topic's chain. If the
  topics of two objectives are mixed in the teaching order, reorder the slides where the learning flow allows it;
  otherwise explain it in `quiz_split_note`. Set `objective_id` on every slide that teaches a topic and `part` (1 or 2)
  on every slide from the first topic onward: a slide's `part` is the part of its objective. Quiz A comes after the
  last Part 1 slide, Quiz B after the last Part 2 slide (Quiz B near the end, before the `recap`). On a quiz slide set
  `quiz_covers` to the OBJECTIVE IDS it covers (for example ["O1", "O2", "O3", "O4"]), never names or topics; every
  objective is in exactly one quiz. `title` "Quiz Time!". Write NO quiz questions. Describe the split in
  `quiz_split_note`. Each quiz slide gets `duration_minutes` of at least 3. Quiz minutes count in the segment totals and
  in the session total.
- **Hands-on:** follow the hands-on rules in the teaching standards: every hands-on starts from "IDE open, nothing
  running" and shows the full step order (goal, open Terminal 1, prepare only if the reading says so, launch the
  robot, open the tools, run the commands in order with terminal labels, add displays or topics, check, stop, if it
  does not work); about 4 steps per slide. Commands come from the reading by block id. For a topic with no hands-on in
  the reading (see the analysis `hands_on_gaps`) you may propose one: set `hands_on_origin` to `proposed`, start the
  `slide_text` with "Proposed: needs IDE test", and use only real ROS 2 Humble commands. Otherwise `hands_on_origin`
  is `reading`. If the topic is only an idea, use a paper or discussion activity instead of forcing a hands-on.
- **Dependency tags.** Every `terminal`, `verification` and `activity` slide carries `needs` and `provides`: lists of
  tokens from the HANDS-ON TOKENS in the course profile above, and nothing else (an empty list is allowed, but it must
  be written; write null on all other layouts). Environment tokens (such as `workspace_built`) are always true when a
  hands-on starts. Runtime tokens (such as `robot_running`, `rviz_open`) are NOT true at the start ("IDE open, nothing
  running"): a step that needs one must come after a step of the same hands-on that provides it. Put session
  prerequisites (Ubuntu, ROS 2 Humble, Gazebo, workspace built) in the plan's `prerequisites` list (free text, shown to
  students as "Before you start"), never in `needs`.
- **Hands-on coverage table.** Fill `objective_coverage` with exactly ONE row per objective: `mode` `reading` (name the
  slide), `proposed` (name the slide, `extra_minutes` = the minutes it adds to the session; mark it "Proposed: needs
  IDE test"), or `idea_only` (give a short `reason`; use a paper or discussion activity). There is no minimum number of
  hands-on slides; do not add one only to fill the table. Use the analysis `hands_on_gaps` to decide.
- **Names:** never invent a robot, package, launch file, world or map name. Use names from the reading or the course
  profile, or a placeholder in angle brackets (`<robot_package>`, `<robot_launch_file>`, `<world_file>`).
- Choose the layout that fits the content; avoid more than 2 consecutive slides with the same layout
  (code slides in a walk-through are the only exception). Prefer visual layouts (process,
  architecture, comparison, table, concept with visual) over text-heavy ones.
- Code: show code ONLY from the material's code blocks, referenced by id in `code_block_ids`. Long
  programs are split across slides or shown partially; never paraphrase code.
- Visuals: use `native_diagram` for flows/blocks/connections, `source_image` for circuit images that
  exist in the material (block ids: $source_images), `illustration` for scenes that help motivation or
  intuition (at most $max_images illustrations in the deck; each must be specific to its slide,
  never decorative filler), `code`/`table` when the visual is the code or a table.
  A `native_diagram` is DRAWN ONLY ON THE `diagram` LAYOUT (or by the structure of a `process` or `comparison`
  layout). On a `concept`, `explanation`, `activity`, `scenario` or `predict` slide, plan an `illustration`, or say the
  idea in words and name no drawing on the slide.
- No more than 2 `terminal` slides in a row: put a predict or check question between them. Say who types each command
  in a hands-on, and give a realistic time for a learner's first robot launch.
- One calculation step per slide; a formula slide has at most 1 new term. Maths words (radians, cos, sin, counterclockwise,
  axes aligned) count as new terms. A robot, node or plugin name is a term too. `remember` is ONE sentence, <= 15 words.
- Titles: short (2-7 words), concrete, a simple question or a plain goal made only of words the student already
  knows ("Why does a robot need a map?"). A title is never a conclusion that needs earlier knowledge. Avoid generic
  titles such as "Introduction" or "Overview". Titles must be unique across the deck.
- Every slide (except `section` and `quiz`) fills these fields: `slide_goal` (instructor: "After this slide the
  student can say: ..."), `why_it_matters` (student: ONE line, <= 14 words), `remember` (student: ONE line, <= 12
  words, the rule to remember), `new_terms` (at most 2, each with a simple meaning), optional `think_first` (one
  question before the key answer). Student text uses short, simple sentences (aim for 12-15 words, never above 20),
  American English spelling, and no internal labels.
- `section` is the small label above the title: the current section's short name.
- `slide_text`: the complete learner-facing text of the slide, line by line (concise, beginner-friendly).
- `teaching_notes`: the INSTRUCTOR guide (intention, explanation, visual guidance, example, interaction with
  expected response and debrief when one is used, `fallbacks` such as "no simulation" or "projector only",
  transition). It goes to the instructor guide only, never onto a student slide. `speaker_notes` is a short version of it.
- `prior_knowledge`: what students must already understand (earlier slides or earlier course units).
- `explanation` and `speaker_notes` carry the detail the presenter says aloud.
- `supplementary`: describe anything you add that is not in the material (analogies, bridging
  explanations); null otherwise.
- Every slide (except section dividers) must cite `source_refs`.
- Refer to another slide only by its exact title in guillemets (for example «Trace a Laser Beam»), never by a
  slide or deck number: the exported deck adds opening slides and revisions renumber the plan, so numbers point
  to the wrong slide. A note, visual specification or transition may only reuse something (a diagram, marker,
  command, table) that the titled slide actually shows.

## Available layouts
$layouts

## Analysis of the material
$analysis

## Reading material (block ids in brackets)
$document
