Analyse the reading material below so that a lecture deck can be planned from it.

$profile

Deterministic inventory already extracted by the parser (trust it):
$inventory

Instructions:
- learning_objectives: use the material's own objectives when it states them (explicit=true);
  otherwise infer them from the content (explicit=false). Cite blocks.
- prerequisites: what learners must already know (stated or clearly implied, e.g. "the previous lesson").
- sections: group the material into 3-7 teaching sections, in order, with short names usable as a
  slide header label (2-4 words, e.g. "Digital World", "Digital Output").
- concepts: every major and minor concept in teaching order. `depends_on` must reflect real
  prerequisite relationships. `jargon` lists terms a beginner needs explained.
- examples, activities: every worked example, code example and learner activity ("Try it",
  challenges, debug/design tasks), with block ids.
- visual_references: diagrams, ASCII diagrams, circuit images, tables or flows in the material that
  should become visuals; choose the best form (native diagram / illustration / source image / table / code).
- repeated_content and conflicts: duplicated explanations, or statements that disagree (e.g. pin
  numbers that change between sections — say whether the change is intentional).
- gaps: concepts that are mentioned but not explained well enough for beginners.
- objectives: the objectives the unit teaches, with ids O1, O2, ... in teaching order. Each has a short plain label
  (at most 6 words) and the full text. Use the reading's stated objectives (explicit=true) one for one; if the reading
  has none, write 5 to 10 (explicit=false). `learning_objectives` keeps the reading's own list as before.
- concepts[].objective_id: every concept (topic) belongs to EXACTLY ONE objective.
- concepts[].tier: tag every concept with one level.
  - `core`: the DIRECT subject of its objective. The student must be able to explain or do it after the unit. Core is
    a SMALL group: about one to two topics per objective, and no more than about 40% of all concepts.
  - `enabling`: needed to understand a core topic, but not what the objective itself asks. Never removed; may be
    shortened.
  - `supporting`: extra depth, extra examples, side notes. May be trimmed or moved.
  Being needed by a later slide does NOT make a topic core: that is what `enabling` means. When unsure between core
  and enabling, choose enabling. If more than about 40% of the concepts are tagged core, the analysis is sent back.
- non_learner_blocks: list every block that is NOT learner content, with its tag: `setup` (environment or prerequisite
  steps for the learner), `instructor_note` (addressed to the teacher), `author_note` (the author's remarks about the
  reading, scope or teaching model), `verification_note` (how or whether the content was checked or run). Every block
  you do not list is learner content. Only learner content and setup feed the slides; the others go to the
  instructor guide.
- learner_story: the chain a BEGINNER needs, in LEARNING order (this may differ from the reading's order). Each step
  gives the `need` (why should I care?), the plain-words `question`, and the technical `terms` it introduces AFTER the
  need and the question, with its concept ids and source blocks. `term_order` lists every technical term in the order it
  should be taught, so no term is used before it is defined. `shortening_candidates` lists only SUPPORTING concepts that
  could be shortened (or made optional self-study); never list a core concept. Enabling concepts may be listed only
  as "shorten".
- hands_on_gaps: concepts that could be practised in the online IDE (Ubuntu 22.04, ROS 2 Humble, Gazebo Classic) but
  have no hands-on in the material; say what a practice would show. Concepts that are only an idea (for example "what is
  SLAM") are not gaps: they use a paper or discussion activity.
- Use American English spelling in everything you write.

READING MATERIAL (each block prefixed with its id):
$document
