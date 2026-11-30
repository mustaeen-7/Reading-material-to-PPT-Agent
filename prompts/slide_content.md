Write the on-slide content for ONE slide of an approved lecture plan.

$profile

## Style benchmark
$golden_example

## Writing for a beginner with basic English
- The slide must work on its own, without the notes. Short sentences (aim for 12-15 words, never above 20), one idea
  per sentence, active voice, simple words, no idioms, no hedging, simple connectors (because, so, then). Every number
  has a unit. Define a technical word in one short sentence the first time it appears. Use **American English
  spelling** (localization, color, visualize).
- Show the need or an everyday picture BEFORE the technical term; the name comes after. Use only terms already taught
  (see the previous slides) or defined on this slide. At most 2 new terms; list them in `new_terms` with a simple
  meaning (<= 14 words).
- Fill the learner fields: `why_it_matters` (ONE line, <= 14 words), `remember` (exactly ONE sentence, <= 15 words, the rule
  to remember; it is shown in the same place on every slide, so leave `insight` null), `think_first` (optional: ONE
  question before the key answer, <= 14 words) and `narration_notes`. Use the plan's `why_it_matters`, `remember`,
  `new_terms` and `think_first` when given (they were reviewed), only fitting the wording.
- `narration_notes` are STUDENT notes: 2-5 short sentences of simple spoken explanation in the same simple English as
  the slide. No instructor directions (no "point to", "ask the class", timing, fallbacks), no source ids, no labels
  such as "Supplementary" or "NOT EXECUTED".
- Terminal and verification slides: commands WITHOUT the `$` prompt; one short note per option of each command (for
  example "`--once`: print one message, then stop"); label sample output "Example output (your result may differ)";
  never use the words Illustrative, Typed, Documented or "verify locally". Keep all text at 10 pt or larger by
  writing less. Put no setup list (Ubuntu version, LTS, colcon, workspace path) on the slide: the IDE is ready.
- A node, plugin or robot name is a term: introduce it or leave it out. Maths words (radians, cos, sin, axes aligned,
  counterclockwise) count as terms: define them in `new_terms` or use plain words. One calculation step per slide.
- Never name or point to a drawing, diagram, figure or picture unless this slide really has one (a `diagram` layout, or
  an illustration in the plan). On a section divider write only the title and one line.
- Never put instructor text or generator labels on the slide: no "Supplementary", "NOT EXECUTED", "Sources", "INTENTION".
- Hands-on slides: show ONE main path, at most about 4 steps, each command labeled with its terminal ("Terminal 2:");
  say when a terminal must stay open; if the plan marks the hands-on `proposed`, begin the goal with "Proposed: needs
  IDE test". Never invent a robot, package, launch file, world or map name: use a name from the cited blocks or the
  profile, or a placeholder in angle brackets such as `<robot_launch_file>` (say once what it means). A launch command
  that is not in the reading is the profile's example, labeled "Example".

## Writing rules
- On-slide text is short, plain, beginner-friendly and respects the word limits in the schema.
  The presenter explains the detail; put the instructor's detail in `speaker_notes` (instructor guide, 2-6 sentences)
  and the student's spoken explanation in `narration_notes`.
- Use **bold** sparingly to highlight 1-3 keywords per slide; use `code` for identifiers.
- Every fact, number, pin, command and identifier must come from the cited source blocks. Do not
  invent values. Analogies are allowed only if this slide's plan lists them as supplementary or they
  are generic and obviously correct.
- Code: reference source code by `block_id` (and optional 1-based line range); never retype or
  "improve" source code. Use `custom_code` only for a tiny snippet that does not exist in the
  material, and only if the plan's `supplementary` field allows it.
- Illustration prompts describe a concrete scene relevant to THIS slide (no text, labels, numbers,
  code or UI text inside the image). Use `source_image` when the plan names a source image.
- Do not repeat the slide title inside the body.
- Never write reading block ids (B0001 etc.) in learner-facing text; cite them only in speaker_notes.
- If the plan provides `slide_text`, use that wording (it was reviewed and approved); only fit it to the layout.
  When you shorten it, NEVER drop a command, file/topic/frame/parameter name, number, unit, prerequisite or the
  'documented expectation / observed / not checked' distinction - shorten connecting words instead. Commands a
  learner must run appear on the slide exactly as in the reading.
- If the plan provides `teaching_notes`, its intention, explanation, interaction and transition are added to the notes
  to the instructor guide automatically. Then write `speaker_notes` (instructor guide) as the "point to" guidance for THIS slide exactly as you have built it
  (1-3 sentences): what to point at and in which order, naming only elements that are actually on the slide (its
  cards, rows, steps, terminal lines, diagram boxes, arrows and labels). Use the plan's `visual_guidance` only where it
  matches what you built; never describe a visual, legend, line style, letter label, reveal or worksheet that is not
  on the slide. Refer to another slide only by its title, never by a slide number.
- Setup / prerequisite notes on a practical slide are ONE short line (at most 14 words). The full environment list
  (Ubuntu, ROS 2 distribution, simulator, packages, workspace, map) is written once, on the section's first practical
  slide; later slides say "Setup as on «Title»". Never put a markdown table inside a list item or note.
- Layout for this slide: **$layout** - $layout_guide

$extra

## This slide's plan
$slide_plan

## Neighbouring slides (for flow; do not repeat their content)
$neighbours

## Source blocks for this slide
$sources
