# Applied IoT — Reference Presentation Style Guide

Derived from rendering and inspecting the reference decks:
`module2/ppt1_module2 (1).pptx` (28 slides, "Digital & Analog") and
`module1/Programming_ESP32S3.pptx` (32 slides). Both share one house style.

## Deck skeleton
1. **Welcome** bookend (brand background, logo, "WELCOME").
2. **Module title card** (blue background, white rounded card with logo + module title).
3. Repeating **sections**: a *section divider* (halftone background, centred blue title, e.g.
   "Digital World", "Challenge", "LED Blinking") followed by 3–10 content slides.
4. Closing: a "What You Can Now Build" recap with a **"Next:"** callout, then **THANK YOU** and
   **ALL THE BEST** bookends.

## Content slide anatomy (10 × 5.625 in)
- Small dark-grey label (≈12 pt bold, `#434343`) = the **current section/topic name**.
- Title below it: Montserrat Bold ≈25 pt, `#006DAF`; a vertical blue gradient bar at the left edge.
- Logo bottom-right; thin blue gradient strip along the bottom edge.
- Body occupies y ≈ 1.3–4.9 in, generously centred, lots of white space.

## Titles
- Short (2–6 words), concrete, often a **question** ("What Is a Digital Signal?",
  "What Does pinMode() Do?", "What actually happened??") or a punchy phrase
  ("Two States, One Question", "HIGH and LOW Are Voltages", "Sense → Decide → Act").
- Arrow chains are used for flows ("Build: Button → LED", "Chip → Module → Development Board").
- Continuation slides of the same practical may repeat a title ("Hello Hardware!!" × 5).

## Teaching patterns observed
- **Visual-first**: almost no paragraphs. A slide has one idea, typically ≤ 30 words of text.
- **Two-state comparisons** in tinted side-by-side panels (green/blue = HIGH/digital,
  red/orange = LOW/analog) with coloured pill headers.
- **Pipelines** of 3–4 pill-headed stages joined by arrows (Program → GPIO → Voltage → LED;
  Button → GPIO → Program; Sense → Decide → Act).
- **Insight callout** at the bottom of most slides: pale-blue rounded bar, round icon
  (lightbulb / lightning / arrow / "?") and one sentence with **coloured bold keywords**.
- **Predict prompts**: "What do you predict will happen to the LED?" next to code
  ("Let's Test it", "What should happen when I press the button?").
- **Code**: short snippets (1–8 lines) with syntax colouring; single API calls shown as a header
  chip above a before/after visual (`pinMode(LED_PIN, OUTPUT);`). Dark editor windows with
  traffic-light dots for before/after code changes.
- **Practicals**: "Step N: …" instruction boxes beside a screenshot/circuit, "Design the circuit
  as shown above… Simulate and Observe", a "Challenge" section, Serial Monitor/console output panels.
- **Before → After** panels to show the effect of a call.
- **Recap**: 3–4 numbered, colour-coded cards + "Next:" callout.

## Visual language
- Palette: primary `#006DAF`, sky `#3EB5E4`/`#26A0DD`, accent yellow `#F4B400`; semantic
  green (HIGH/ON/success), red (LOW/OFF/error), amber (decide/warning), purple (extra category).
- Tinted panel backgrounds (very light blue/red/green/amber) with rounded corners; pills for labels.
- Illustrations: glossy 3D-cartoon style — friendly student characters (thinking, pointing),
  ESP32-S3 boards, breadboards, LEDs, buttons; clean white backgrounds; no embedded paragraphs.
- Fonts: Montserrat (titles and labels), monospace for code.

## What the generator should do differently
- The reference bodies are mostly **single flattened images** (text baked in). The generator must
  rebuild these patterns as **native, editable** shapes/text, using generated images only for
  illustrations without text.
