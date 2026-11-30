# Visual style for generated illustrations

All generated images follow one course visual identity: **polished stylized 3D educational
illustration** with vibrant, controlled colour, matching the course reference images. This file explains
the rules and where they live, so a new course profile can reuse or extend them.

## Where the rules live
| What | File |
|---|---|
| Style, character style, composition, effects, negatives, category templates | `config/image_styles.toml` |
| Recurring characters (shared by all profiles) | `[[characters]]` in `config/image_styles.toml` |
| Style reference images | `config/themes/nxtwave/style_refs/` |
| Course-specific context (subjects, environment) | `image_style` and `[image_subjects]` in `config/profiles/<course>.toml` |
| Prompt assembly | `ppt_agent/image_director.py` (`build_prompt`, `reference_images`) |
| Image QA rules | `ppt_agent/image_qa.py`, `prompts/image_qa.md`, `[image_qa]` in `config/settings.toml` |

## Look
- White or very light backgrounds; vibrant royal blue, cyan, purple/lavender, orange and green accents.
- High-quality 3D-animated rendering: smooth glossy materials, clean rounded shapes, soft studio light,
  soft contact shadows, subtle glows on LEDs/screens/sensors.
- Technical objects are detailed and believable (PCBs, connectors, LiDAR, wheels, standoffs, laptops);
  never toy-like or clip art.
- Never: photographs, stock-photo or corporate people, semi-realistic AI portraits, flat vector art,
  childish clip art, text/labels/logos in the image.

## Characters
Characters are **stylized 3D animated students**, never realistic people: slightly larger head, large
glossy expressive eyes, smooth simplified skin, sculpted hair, expressive poses, modern student clothing.
The explicit `[character_style]` block is inserted into every prompt that contains a person.

| id | Character | Reference |
|---|---|---|
| `maya` | girl: long wavy dark-brown hair, warm brown eyes, lavender hoodie | `character_girl.png` |
| `arjun` | boy: messy dark-brown hair, round black glasses, royal-blue hoodie | `character_boy.png`, `character_boy_2.png` |

Use a character only when it helps the explanation (the image director decides; diagrams never use
generated images). Poses, expressions and activities vary; the design stays the same.

## Reference-image conditioning
Text alone does not reproduce a visual style reliably, so every generation sends reference images
through the Images API **edits** endpoint (`images.edit(image=[refs...])`), where input images act as
references. The prompt tells the model to copy the *style* only, never the references' composition,
objects or text. References are chosen per brief: the character's own references, plus the
category's references (`[references.by_category]`). `input_fidelity` is sent when supported and dropped
automatically otherwise. Reference image tokens are billed as image input and appear in the cost report.

Adding a course: put 1-3 clean, text-free reference crops in a `style_refs` folder, list them under
`[references.by_category]`, and (optionally) add characters with their own references.

## Composition rules
- Landscape 3:2; subject inside the central 80% with at least 10% margin; medium-shot characters may
  only be cut at the waist.
- Only the objects named in the brief: no extra robots, arms, gadgets, books, icons or decorations
  copied from the references.
- Effects stay inside the frame and are technically consistent (a 2D LiDAR scans in one horizontal
  plane at sensor height).
- No wiring diagrams as images; circuits use the material's own images or native diagrams.

## Image QA (applied before insertion)
Deterministic: size, aspect ratio, subject touching an edge, sharpness, background.
Vision (with the style references attached): subject match, cropping, embedded text (must name where),
misleading technical details, unrequested objects, `style_match` 1-5 against the references
(minimum `min_style_match`, default 4), `photorealistic_human` (a realistic person is a **style
failure**), character consistency with its reference, technical objects convincing, quality 1-5.
A correct subject in the wrong style fails. Failures regenerate with a concrete correction, capped by
`max_regenerations`; generated hardware images always need human sign-off.

## Pilot results (2026-11-19)
`runs/style_pilot/final_comparison.png`: boy, girl and robotics images each passed with style match
5/5, 5/5 and 4/5 against the references, no photorealism, no text, no unrequested objects.
