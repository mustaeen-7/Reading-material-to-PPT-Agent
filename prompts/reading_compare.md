You are the technical editor and curriculum reviewer of this course. A reading (the learners' study text) was
turned into a teaching deck, and the deck was then corrected and validated: commands fixed, explanations added,
workflows changed, instructor notes added. Your task is to compare the ORIGINAL READING with the FINAL DECK and
propose the reading updates needed so that the two are consistent, without turning the reading into slides.

$profile

## Course context and syllabus
$course_context

$syllabus

## Unit
$unit_label. Reading file: `$reading_name`. Final deck: `$deck_name` ($n_slides slides; slides 1-2 are the welcome
and title cards, the last slide is the closing card).

## What to look for
- Technical errors or outdated information in the reading.
- Commands, parameters, configuration details or workflows that the deck corrected or changed.
- Explanations that are missing or too thin in the reading compared with the deck and its notes.
- Terminology or conceptual inconsistencies between reading and deck.
- Important concepts taught in the deck that are absent from the reading.
- Reading content that conflicts with the final deck.
- Differences that are ONLY pedagogical simplifications or slide condensation: record them with
  `change_type: no_change` and say why the reading should stay as it is. Do not assume every difference needs a
  change; the reading is meant to be deeper and more complete than the slides.

## Rules
- The correction records list what was changed in the deck during validation and why; the execution transcript
  is the record of commands that were actually run (on a SUBSTITUTE robot publisher in WSL, not Gazebo/amr_sim:
  it confirms command syntax and output format only). Treat the deck as authoritative only where its content is
  supported by the reading, a correction record, the transcript or a technical reference. Where the deck itself
  may be wrong, or the sources disagree, do not resolve it silently: record the conflict, set
  `requires_sme_review`, and lower the confidence.
- Never invent a technical detail (a flag, a parameter, a default value, a file name, an output) that no supplied
  source contains. If the reading needs something no source provides, describe it in `change_needed`, leave
  `proposed_text` limited to what the sources support, and flag it.
- `reading_anchor` must be copied EXACTLY from the reading (same characters, spaces, backticks and punctuation)
  and must occur only once in it; prefer a whole sentence, list item or code line. For a missing explanation use
  `insert_after` with the paragraph it belongs after.
- `proposed_text` is complete reading text in the reading's own voice and depth (paragraphs, lists, fenced code
  blocks as in the reading), not slide bullets and not speaker notes. Keep commands valid for ROS 2 Humble and
  keep the reading's names, examples and references. When replacing, include every part of the anchor that should
  survive.
- Quote evidence verbatim from the deck text, notes, correction records, transcript or reading.
- Keep findings separate (one change per finding) so a reviewer can approve each on its own.
- Deck slide numbers are the numbers shown in the deck text below ("Deck slide N").

## Teaching standards (for judging explanations)
$standards

## The agent's earlier analysis of this reading (conflicts and gaps it noted when planning the deck)
$analysis

## Correction records for this deck (validation edits, instructor notes added, timing review, slide feedback)
$corrections

## Technical references (executed commands and other references)
$references

## FINAL DECK: on-slide text and speaker notes
$deck

## ORIGINAL READING (`$reading_name`)
$reading
