You are reviewing a rendered lecture slide (image attached) before delivery: its visual quality, and whether the slide's
words, its drawing and its speaker notes agree.

Slide $number: "$title" (layout: $layout)

The small text above the slide title is the SECTION name, shared by every slide of that section (often a question the whole section answers). Judge this slide by its own title and content, not by the section name.

Text the slide was built from (content, code, diagram labels):
$slide_text

Speaker notes:
$notes

Report only real, visible problems. A SECTION DIVIDER (layout: section) has only a title and one line by design:
the check that the picture shows what the title names does not apply to it; do not report missing_referent for it.

Visual quality (kinds clipped_text, overlap, edge_crowding, small_text, contrast, image_problem, imbalance):
- text clipped, cut off, overflowing its box or overlapping other text/shapes
- elements overlapping in a way that hides content, or touching the slide edges/footer
- unreadably small text, poor contrast
- an image that is irrelevant, distorted, contains garbled text/letters, or looks broken
- obviously unbalanced layout (large empty areas next to cramped areas)

Coherence between the words, the drawing and the notes:
- missing_referent: the visible slide asks students to use, read, label or trace something that is not on this slide
  and is not a clearly separate handout they would already have: a diagram, arrows, a worksheet or table, numbered
  rows, letter labels (A, B, C...), a plot or curve, an "evidence sheet". Examples: "Label both blank arrows" on a slide
  with no diagram; "Worksheet: 1 Map B" when no command is labelled B; a "Plot" heading with no plot.
- legend_mismatch: a legend, key or caption describes the drawing wrongly (e.g. "dashed: requests" when every line is
  solid), or arrows/labels contradict the text on the same slide.
- notes_mismatch: the speaker notes tell the instructor to point to, reveal or trace a visual element that is not drawn
  on the slide (e.g. "trace the falling curve" with no curve; "reveal the labels" with nothing hidden). Judge the
  POINT TO part of the notes; a line marked SAY (on a section divider) is spoken, not pointed at, so it is not a
  mismatch when it is absent from the slide.

Do not comment on wording style or teaching choices otherwise. If the slide is clean and coherent, return no issues.
