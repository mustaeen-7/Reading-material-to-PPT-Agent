## Golden example: how a beginner-friendly deck reads (style benchmark, PWM deck)

Excerpts from the owner's reference deck "Pulse Width Modulation (PWM): Principles and Embedded Control" (35 slides,
about 59 words per slide on average, at most about 110). Copy its STYLE, not its topic or its wording.

What makes it work:
- Each concept starts with an everyday picture (light dimmer, tally counter, running track, traffic light), THEN the
  technical term.
- Most slides repeat one pattern: a **Predict** question, one line to **Remember** (or a **Rule**), one worked example.
- One idea per slide. Small steps in the maths.
- Titles are plain questions or plain goals made of known words.
- The notes read like simple narration a student can follow.
- The deck ends in a clear lab with a visible result.

Slide "A Light Switch vs a Dimmer" (section: WHY PWM)
- SWITCH: only ON or OFF
- DIMMER: any brightness
- Big idea: A microcontroller pin is the switch. PWM makes it act like the dimmer.
- Notes: "Start with two objects every student knows. A normal switch has two states: ON or OFF. A dimmer gives any
  brightness. A microcontroller pin is like the switch. PWM is the trick that lets a pin behave like a dimmer."

Slide "A Pin Only Knows ON or OFF"
- Pin = a boolean. HIGH = true (3.3 V). LOW = false (0 V).
- No "half true": a pin cannot output 1.65 V by itself.
- But we need levels: brightness, speed, angle, loudness: 0 to 100 %.

Slide "The Trick: Flick the Switch Really Fast"
- Like a movie: still pictures at 24 per second look smooth.
- ON half the time: looks half as bright.
- Remember: PWM = switching ON and OFF so fast that it looks like in-between. Your eye averages it.

Slide "What Is PWM?" (the NAME comes after the picture and the trick)
- PWM = Pulse Width Modulation: same speed, different ON-width.
- Idea: wide pulse = lamp looks bright. Narrow pulse = lamp looks dim.

Slide "A Counter That Starts Over" (analogy first, then the name)
- Counter 0 1 2 ... 9, then jump back to 0 and repeat forever.
- Predict: what comes after 9? Answer: 0 again.
- Name it: the top number is where the counter stops and goes back to 0. We call it ARR (Auto-Reload Register).

Slide "CCR: Switch-Off Number"
- Table: CCR 0 / 100 / 250 / 500 / 1000 -> duty 0 % / 10 % / 25 % / 50 % / 100 %.
- Predict: ARR = 999, CCR = 100: duty? Answer: 100 / 1000 = 10 %.
- Rule: CCR is the switch-off number. The pin stays ON while the counter is below CCR.

Quiz slide: "Class Room / Quiz". Notes: "Quiz 1 covers PWM, frequency, duty cycle, average voltage and the flicker idea."
