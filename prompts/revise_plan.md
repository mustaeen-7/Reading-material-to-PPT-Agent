A reviewer has asked for changes to the slide plan below. Apply the feedback, keep everything that
the feedback does not mention, keep all the planning rules, and return the full revised plan plus
a short summary of what changed.

$profile

## Course context (earlier and later units)
$course_context

$session

## Teaching standards
$standards

Keep every beginner-first rule while revising: need before term, no forward references (a term is used only after it
is taught), at most 2 new terms per slide, titles made of known words, one idea per slide, short simple sentences,
American English spelling, no instructor text or generator labels on student slides, core topics never cut (list
only ENABLING or SUPPORTING topics you shorten in `shortened_or_deferred`), exactly two `quiz` slides (Quiz A after the
last Part 1 slide, Quiz B after the last Part 2 slide, an equal number of OBJECTIVES in each part, `part` and
`objective_id` set on slides, `quiz_covers` holding objective ids, at least 3 minutes each, no quiz questions),
hands-on steps shown in full order from "IDE open, nothing running" with terminal labels, `needs`/`provides` tokens from
the profile's token list on every terminal, verification and activity slide (session prerequisites go in
`prerequisites`), a complete `objective_coverage` table with one row per objective, and no invented robot, package, launch file, world or map names (use the reading, the profile
or placeholders in angle brackets). Do not drop `slide_goal`, `why_it_matters`, `remember`, `new_terms` or
`think_first` from a slide you keep. If you move, split or merge slides, renumber `part` and keep the quizzes in
place.

Every slide in the revised plan must have complete `slide_text`, full `teaching_notes` (with an
`interaction` only where it genuinely supports learning, including expected response and debrief),
`prior_knowledge`, a realistic `duration_minutes` and an explicit `transition`. Report every change in
`changes` (with old and new slide numbers and the reason), list slides kept unchanged, and list
unresolved technical or source questions.

Inside the plan, refer to other slides only by their exact title in guillemets («Title»), never by a slide or
deck number (numbers shift when slides are added, removed or exported); replace any numbered reference you find.
Numbers are used only in `changes` and `finding_responses`.

When the feedback lists review findings with ids (for example `[R1-P05-1 | plan slide 5 | high]`), return
EXACTLY ONE `finding_responses` entry for EVERY id: `addressed` (name the revised slides and the change),
`partially_addressed` or `not_addressed` (say why: it conflicts with the reading, needs a human decision, is
out of scope, or the reviewer was mistaken). Never drop a finding silently and never claim a change you did
not make; a finding you disagree with is `not_addressed` with the reason.

## Reviewer feedback
$feedback

## Automated validation findings (fix these too where possible)
$findings

## Current plan (JSON)
$plan

## Available layouts
$layouts

## Reading material (block ids in brackets)
$document

Also keep these rules from the u1b fix round (teaching standards, last section): a native diagram is drawn only on the
`diagram` layout; no more than 2 terminal slides in a row; one calculation step per slide; maths words and names count as
new terms; `remember` is one sentence of at most 15 words; the practical says who types each command and gives a
realistic time for a learner's first robot launch (if the session passes 75 minutes, show the effect, never cut a core topic).
