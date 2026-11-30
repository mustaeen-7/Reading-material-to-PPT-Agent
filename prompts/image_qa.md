Inspect the FIRST image: a generated illustration that will be inserted into an educational slide.

Intended category: $category
Intended main subject: $subject
Intended scene: $scene
Technical details that must be right: $details
Must be fully visible (not cut by the image border): $visible
Should the image contain a person: $person
$reference

Judge SUBJECT and STYLE separately; a correct subject in the wrong style is a failure.

Subject:
- Does the image show the intended subject and scene?
- List in `unrequested_objects` every prominent object that the scene description does not ask for
  (extra robots, robot arms, rovers, gadgets, books, icons, floating decorations). Parts that a real
  version of a requested object normally has (a robot's antenna, cables, screws, status LEDs; a
  laptop's keyboard; a backpack strap on a student) are NOT unrequested objects.
- Is every required element fully inside the canvas? Look at all four borders: is any hair, head,
  hand, finger, device, cable, connector, wheel or sensor cut off?
- Is there any text, letters, numbers, label or logo (including garbled pseudo-text)? Report it in
  `text_seen` with its location only if you can actually see glyph-like marks; vents, grilles, ports,
  screws and abstract screen shapes are NOT text. Leave `text_seen` empty otherwise.
- Is the hardware/robot technically plausible? Classify each technical issue:
  `misleading` only if a learner would learn something FALSE (wrong part shape, impossible
  connection, a part that contradicts the scene); `minor` for omissions and normal illustration
  simplifications (no visible power cable, wiring not shown in full, simplified board details).
  Do not demand that an illustration show a complete working circuit.
- Do robots, boards, sensors and laptops look detailed and believable (not generic or toy-like)?

Style (compare with the course STYLE REFERENCES when attached):
- `style_match` 1-5: 5 = indistinguishable from the reference set (polished stylized 3D animated
  rendering, glossy materials, vibrant controlled colours, soft shadows); 3 = similar family but
  noticeably different; 1 = different style (photographic, flat vector, sketch, clip art).
- `photorealistic_human`: TRUE if any person looks like a real photograph or a semi-realistic AI
  portrait (realistic skin texture, realistic facial proportions, photographic lighting). Stylized 3D
  animated characters with large expressive eyes and smooth skin are FALSE.
- `character_matches_reference`: if a reference character is attached, does the person share its
  design (hair, eyes, glasses, clothing colours, proportions)? null if no person or no character reference.
- Does it look childish, clip-art-like, blurry or low-detail?
- Score 1-5 for a premium educational presentation.

Your `correction` must stay within the brief (same subject, hardware, character and background);
never ask to remove the main hardware. Be specific about what to change in the style or subject.
Verdict: `pass` if it is ready to use (minor issues are acceptable); `regenerate` if a concrete,
fixable problem exists (give a specific `correction`); `human_review` only for subjective doubts that
regeneration is unlikely to fix.
