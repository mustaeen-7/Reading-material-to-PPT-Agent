A reviewer has commented on your proposed reading updates for this unit. Revise the findings: apply the
feedback, and return EVERY current finding in exactly one place:
- in `findings`, with `original_ids` naming it and a `disposition`:
  - `unchanged`: kept exactly as it was;
  - `revised`: kept, with a changed edit or classification;
  - `consolidated`: several current findings merged into one coherent edit, listing all their ids;
  - `unresolved`: kept as an open issue with `operation: none`, an empty `reading_anchor` and empty
    `proposed_text`, because the sources do not support a complete edit; say what is missing;
- or in `removed`, with its id and the reason it is withdrawn.

A finding the feedback newly requires has `disposition: new` and empty `original_ids`. Give the reason for every
disposition. Record in `unresolved_questions` any feedback point you could not satisfy from the sources, and why.

$profile

## Unit
$unit_label. Reading file: `$reading_name`. Final deck: `$deck_name` ($n_slides slides).

## Rules (unchanged)
- `reading_anchor` is copied EXACTLY from the reading and occurs once in it. Consolidated edits use one anchor
  that covers the whole passage they change, and their proposed text is the combined result.
- `proposed_text` is reading text in the reading's own voice and depth; commands are valid for ROS 2 Humble.
- Never invent technical details; record conflicts and uncertainty; quote evidence verbatim.
- Keep every substitute-robot caveat: commands checked only with the substitute publisher in WSL are not verified
  on the course Gazebo simulation, and the text must not say or imply that they are.
- A finding that needs subject-matter review stays flagged (`requires_sme_review: true`) with its uncertainty
  stated. Do not turn an uncertain finding into a definite correction.
- Pedagogical simplifications are `change_type: no_change` with `operation: none`.

## Reviewer feedback
$feedback

## Automated checks of the current findings
$checks

## Current findings (JSON, with their ids)
$current

## Correction records
$corrections

## Technical references
$references

## FINAL DECK: on-slide text and speaker notes
$deck

## ORIGINAL READING (`$reading_name`)
$reading
