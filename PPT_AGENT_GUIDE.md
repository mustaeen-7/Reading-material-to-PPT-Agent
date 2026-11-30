# The PPT Agent: A Beginner's Guide

*How we turn course reading material into finished, checked PowerPoint decks with an AI agent: what it is, how it works, and why it is built this way.*

---

## Contents

1. [What we built, in one page](#1-what-we-built-in-one-page)
2. [The basics: AI, LLMs, agents and workflows](#2-the-basics-ai-llms-agents-and-workflows)
3. [Who does what in our system](#3-who-does-what-in-our-system)
4. [What goes in: the inputs](#4-what-goes-in-the-inputs)
5. [Workflow 1: Planning a whole module](#5-workflow-1-planning-a-whole-module)
6. [Workflow 2: Building one deck](#6-workflow-2-building-one-deck)
7. [Workflow 3: Bringing the readings in line with the decks](#7-workflow-3-bringing-the-readings-in-line-with-the-decks)
8. [How the slides are designed](#8-how-the-slides-are-designed)
9. [How quality is checked](#9-how-quality-is-checked)
10. [Where people stay in control](#10-where-people-stay-in-control)
11. [A real example from start to finish](#11-a-real-example-from-start-to-finish)
12. [What comes out: the outputs](#12-what-comes-out-the-outputs)
13. [Tools and technologies](#13-tools-and-technologies)
14. [Current status and limits](#14-current-status-and-limits)
15. [Glossary](#15-glossary)

---

## 1. What we built, in one page

**The problem.** Our courses (ROS2 Essentials, Applied IoT) have long reading materials: one per unit, often 5,000 words or more, full of commands, code and tables. Every unit also needs a classroom slide deck. Making that deck by hand means:

- reading the whole document,
- deciding what to teach and in what order,
- writing 30 or more slides with speaker notes,
- drawing diagrams,
- copying commands without typos,
- checking that nothing overflows the slide,
- and making sure the timing fits the class.

That takes days per unit, and mistakes slip in easily.

**What the PPT Agent does.** You give it the reading material. It produces an editable PowerPoint deck in our house style, together with:

- speaker notes for every slide,
- an instructor timing guide,
- a quality report,
- a picture of every slide on one page (a "contact sheet"),
- a cost report,
- a record of who or what produced each part.

**What makes it trustworthy.**

- The agent does not just "ask an AI for slides". It plans, gets its own plan reviewed, fixes what the review found, and gets the fix reviewed again.
- Every slide is checked by code and by an AI that looks at the finished picture of the slide.
- A person approves at the key points, and the system refuses to continue without that approval.

```mermaid
flowchart LR
    A["Reading material"] --> B["Plan the deck"]
    B --> C["Review and improve the plan"]
    C --> D{"Person approves?"}
    D -- yes --> E["Write slides, draw diagrams, make images"]
    E --> F["Build the PowerPoint"]
    F --> G["Check every slide"]
    G -- problems --> E
    G -- passes --> H["Finished deck and reports"]
```

**Where it is used so far.**

| Course | Status |
|---|---|
| ROS2 Essentials Module 4 (SLAM) | 6 decks |
| ROS2 Essentials Module 5 (Nav2) | 5 of 6 decks |
| Applied IoT | A pilot deck |
| ROS2 Essentials Module 3 (Robot Simulation) | Planning stage (see [Section 14](#14-current-status-and-limits)) |

---

## 2. The basics: AI, LLMs, agents and workflows

This section assumes you have never worked with AI tools. Skip it if you have.

### What is AI?

**Artificial Intelligence (AI)** is software that does tasks we normally think need human judgement: understanding a sentence, summarising a document, recognising what is in a picture.

Ordinary software follows exact rules a programmer wrote ("if the total is above 100, add a discount"). AI software instead learns patterns from a huge number of examples.

> **Everyday example:** a spam filter. Nobody wrote a rule for every spam email. The filter learned from millions of examples what spam usually looks like.

### What is an LLM?

A **Large Language Model (LLM)** is an AI that has read an enormous amount of text and learned how language works. You give it text (a question, a document, instructions) and it writes text back.

> **Analogy:** a very well-read assistant who has read millions of books and can write in any style. They are fast and knowledgeable. But they can be confidently wrong, they forget everything between conversations unless you remind them, and they cannot *do* anything (open files, run programs, click buttons) on their own.

Examples of LLMs are OpenAI's GPT models and Anthropic's Claude models.

### What is Claude?

**Claude** is an LLM made by the company Anthropic. **Claude Code** is a version of Claude that works on a computer: it can read files, write code, and run commands in a terminal.

In this project, Claude plays **two specific roles**, and it is important not to mix them up:

1. **Builder.** Claude Code wrote the PPT Agent's program code and its instruction files (prompts).
2. **Orchestrator.** Claude Code *runs* the agent's commands for us, watches the results, and reports back. Section 3 explains this role.

**The PPT Agent itself does its thinking with OpenAI's GPT models, not with Claude.** When the agent plans slides or reviews a plan, it is a GPT model doing that work. The project's private settings file chooses which model; the Module 5 cost reports show `gpt-6.2-sol` for text and `gpt-image-2.6-sunburst` for images.

### What is an AI agent?

A plain LLM answers one message at a time. An **AI agent** is a program built around an LLM that can **work through a multi-step task towards a goal**. It decides what to do next, uses tools, checks its own results, and keeps going until the job is done.

> **Analogy:**
> - **An LLM is a brilliant consultant you can phone.** You ask a question and they answer it.
> - **An agent is that same consultant hired onto a project.** They get a goal ("produce the Unit 5 slide deck"), a desk with tools (files, a PowerPoint builder, a checklist), and a process to follow. They work step by step, check their work, and hand over a finished result.

### Chatbot vs AI agent

| | A normal chatbot | An AI agent |
|---|---|---|
| What you give it | A question | A goal and some material |
| What it does | Replies once | Works through many steps |
| Uses tools? | No | Yes: reads files, builds PowerPoint, measures slides |
| Checks its own work? | No | Yes: reviews, tests, fixes |
| Remembers progress? | Only within the chat | Saves every step to files, can resume later |
| Result | A message | A finished product (here: a deck plus reports) |

If you asked a chatbot "make slides from this reading", you would get slide *text* in a chat window. You would then still do all the checking, formatting and building yourself.

### What is an agentic workflow?

An **agentic workflow** is a fixed sequence of stages in which AI does the thinking at some stages and ordinary code does the rest. The output of each stage becomes the input of the next.

> **Analogy:** a restaurant kitchen. One station preps, one cooks, one plates, and the head chef inspects every plate before it goes out. Each station has a clear job, and the plate passes from one to the next.

Our deck workflow is exactly this:

**plan → review → revise → review again → approve → write → build → check → fix → deliver.**

### Why "multiple agents"?

You will hear about "multi-agent systems", where several AIs each have their own job. In our PPT Agent, the separate jobs are **separate roles inside one program**: the same GPT model is called with different instructions for each role.

| Role inside the PPT Agent | Its one job |
|---|---|
| **Analyser** | Read the document; list objectives, concepts, activities and any gaps |
| **Planner** | Design the slide-by-slide plan |
| **Reviewer** | Criticise the whole plan like a strict teaching expert |
| **Reviser** | Fix the plan, answering every point the reviewer made |
| **Content writer** | Write the text and speaker notes for one slide |
| **Image director** | Decide which slides need a picture and describe it |
| **Image checker** | Look at a generated picture and judge if it is usable |
| **Slide inspector** (vision review) | Look at the finished slide picture and check it matches its text and notes |
| **Module planner** | Split a whole module into units with durations |
| **Reading reviewer** | Compare a reading with its final deck and propose corrections |

Splitting the work this way helps because:

- **Focus.** A model that only has to review is a much better critic than one asked to "write and also check yourself".
- **Independence.** The reviewer did not write the plan, so it is less likely to excuse its mistakes.
- **Control.** Each role's output is saved and checked before the next role starts.

### What is an orchestrator?

An **orchestrator** is whoever runs the workflow: starts each stage, watches the results, deals with problems and reports progress.

> **Analogy:** a project manager. They don't write the slides themselves. They assign the work, check it got done, chase what is stuck, and tell the boss when a decision is needed.

In our project, **Claude Code is the orchestrator**. It runs commands such as "plan Unit 3" or "generate the deck", reads the reports, and comes back to the course owner with results and questions. By rule, Claude Code is **not allowed to write slide content or plans itself**: all of that must come from the agent (see [Section 10](#10-where-people-stay-in-control)).

### What are tools, APIs and API keys?

- **A tool** is anything the agent can use besides "thinking": reading a file, running the PowerPoint builder, opening a deck in PowerPoint to measure text, saving a result.
- **An API** (Application Programming Interface) is how one program asks another program for a service over the internet. Our agent sends a request like "here are instructions and a reading, reply with a slide plan" to OpenAI's API and gets the reply back.
  > **Analogy:** a restaurant's order window. You don't walk into the kitchen; you pass your order through the window in an agreed format, and the food comes back through it.
- **An API key** is a secret password that identifies who is making the request, so the service knows whom to bill. Ours is kept in a private file (`.env`) that is never shared, printed or uploaded. Anyone holding the key could spend money on our account.

### What is the role of prompts and instructions?

A **prompt** is the written instruction sent to the LLM. The quality of the output depends heavily on it.

Our agent has a **folder of prompt files** (`prompts/`), one per role. Each file is a detailed brief, for example:

- `plan.md` tells the planner how to design a slide plan.
- `deck_review.md` tells the reviewer what to look for.
- `teaching_standards.md` holds the teaching rules every role must follow, such as "a hands-on activity after each concept, introduced by a section divider slide".

> **Analogy:** a job description plus a style guide. A new employee given a vague brief ("make some slides") produces vague work. One given a precise brief, with rules and examples, produces consistent work.

When we find a recurring problem, we often fix it by improving a prompt, so the agent never makes that mistake again in *any* deck. For example, after a review round we added the rule "refer to another slide by its title, never by its number". Every prompt change is logged automatically.

The agent also asks the model to reply in a **fixed structure** (a "schema"). For example, a slide plan must contain a title, a layout, minutes, objectives and source references for each slide. Replies that don't fit the structure are rejected, so the next stage always receives well-formed input.

---

## 3. Who does what in our system

Three parties are involved. Keeping them separate is the core design idea.

```mermaid
flowchart TB
    H["Course owner<br/>gives instructions, makes approvals"]
    O["Claude Code - the orchestrator<br/>runs the agent's commands, reports back"]
    A["PPT Agent<br/>plans, reviews, writes, builds, checks"]
    M["OpenAI models<br/>text, images, vision"]
    H -- "instructions and approvals" --> O
    O -- "commands" --> A
    A -- "requests via API" --> M
    M -- "replies" --> A
    A -- "decks, reports, questions" --> O
    O -- "results and decisions needed" --> H
```

| Party | Does | Does **not** do |
|---|---|---|
| **Course owner** (a person) | Supplies readings and context, gives feedback, approves proposals and plans | Doesn't need to type commands (Claude Code runs them) |
| **Claude Code** (orchestrator) | Runs agent commands, watches results, repairs the agent's code when something breaks, reports | Doesn't write plans, slide text or notes; doesn't approve on its own initiative |
| **PPT Agent** | All planning, reviewing, writing, building and checking | Doesn't approve its own work |

**How information passes between stages.** The agent's roles don't "chat" with each other. Each stage **writes its result to a file in the run folder**, and the next stage reads that file. For example:

- The planner writes `03_plan/slide_plan.json`.
- The reviewer reads it and writes `03_plan/reviews/round1_findings.json`.
- The reviser reads both and writes a new plan plus a list of answers to each finding.

Because everything is saved, any stage can be inspected, repeated or resumed later.

---

## 4. What goes in: the inputs

| Input | Example | Why it is needed |
|---|---|---|
| **Reading material** (Markdown, Word or PDF) | `Unit_5_Sending_Navigation_Goals.md`: 5,253 words, 25 headings, 15 code blocks, 8 tables | The source of every fact on the slides |
| **Syllabus** | `ROS2_Essentials_Topic_Sequence.xlsx` and the course brochure | So units match the official course sequence |
| **Course profile** | `config/profiles/ros2_essentials.toml` | Who the learners are, the lab environment, the image style |
| **Theme** | `config/themes/nxtwave/` | Colours, fonts, logo, welcome and closing slides |
| **Context notes** (optional) | The owner's standing instructions, e.g. "we have online IDE where it has ubuntu 22 ros2 humble gazebo classic" | Facts the reading doesn't contain |
| **Owner feedback** (optional, at any stage) | "students send the goals themselves in the IDE" | To steer a revision |

When the agent reads a document, it gives every paragraph, code block and table a **stable ID** (such as `B0042`).

- Every slide must say which IDs it is based on, so any statement can be traced back to the reading.
- Code on slides is copied from the reading by ID, character for character. The AI never retypes it, so commands can't pick up typos.

---

## 5. Workflow 1: Planning a whole module

*Used when a module (6 units) is started from scratch: Module 5 and now Module 3.*

**Goal:** decide how the module's readings become units, how long each unit takes, and what each unit's sessions contain. Until now this was decided by hand; the agent now proposes it, and a person approves it.

```mermaid
flowchart TD
    I["All readings + syllabus + context"] --> P["Agent proposes units, durations,<br/>segments, objectives, gaps"]
    P --> V{"Automatic structure checks pass?"}
    V -- no --> F["Agent fixes the errors once"]
    F --> R
    V -- yes --> R["Proposal document for the owner"]
    R --> D{"Owner decision"}
    D -- "feedback" --> P2["Agent revises the proposal"]
    P2 --> R
    D -- "approve" --> S["Session specifications<br/>written for each unit"]
```

**Step by step:**

1. **Propose** *(AI)*. The agent reads every reading, the syllabus and context notes, and writes a proposal. It covers:
   - the units and which readings each one uses;
   - learning objectives;
   - a recommended duration with the reasoning ("why 95 minutes");
   - timed segments;
   - the theory/hands-on split;
   - what each unit builds on;
   - a syllabus coverage table;
   - a list of **gaps**: missing files, contradictions in the readings, things the owner must decide.
2. **Check** *(code)*.
   - Do the segment minutes add up to the unit total?
   - Is every reading used?
   - Are units numbered correctly, and are dependencies in order?

   If not, the agent gets **one** automatic attempt to fix it.
3. **Owner review** *(person)*. The owner reads `proposal.md` and either gives feedback (the agent revises) or approves.
4. **Session specifications** *(code)*. After approval, the agent writes one specification file per unit: title, target minutes, segments and rules. The system **refuses** to produce these without approval, and refuses if the proposal was edited after approval.

**Real example (Module 3, 2026-11-25).** We supplied 15 reading files, the syllabus and the owner's standing instructions. In about 4 minutes the agent proposed:

| Unit | Title | Minutes | Theory / hands-on |
|---|---|---:|---|
| 1 | Gazebo Architecture, Worlds and Models | 95 | 35 / 60 |
| 2 | Building a Custom SDF World | 125 | 49 / 76 |
| 3 | Spawning a URDF Robot in Gazebo | 132 | 54 / 78 |
| 4 | Differential-Drive Control and Odometry | 145 | 58 / 87 |
| 5 | LiDAR and IMU Plugins and First Sensor Checks | 138 | 49 / 89 |
| 6 | RGB-D Camera, Frame Audit and End-to-End Verification | 166 | 67 / 99 |

It also found real problems in the source readings, for example:

- One reading calls the LiDAR publisher "reliable" in one place and "best-effort" in another.
- A tilt test expects "TILTED" at 8° while the code's threshold is 10°.

These are listed for the owner to decide, not silently "fixed".

---

## 6. Workflow 2: Building one deck

*The main workflow. Used for every unit.*

```mermaid
flowchart TD
    A["Reading + session specification"] --> B["1. Read and split into blocks"]
    B --> C["2. Analyse: objectives, concepts, activities"]
    C --> D["3. Plan the slides"]
    D --> E["4. Automatic plan checks"]
    E --> F["5. Expert review of the plan"]
    F --> G["6. Revise: answer every finding"]
    G --> H["7. Second review"]
    H --> I{"8. Approval<br/>no high-priority issue open?"}
    I -- "issues remain" --> F
    I -- approved --> J["9. Write each slide and its notes"]
    J --> K["10. Diagrams and images"]
    K --> L["11. Build the PowerPoint"]
    L --> M["12. Open in PowerPoint and measure"]
    M --> N["13. Check every slide, code + AI vision"]
    N -- "errors" --> O["14. Rewrite only the failing slides"]
    O --> L
    N -- "pass" --> P["15. Reports and delivery"]
```

### Stages 1–2: Read and analyse

- **Read** *(code)*. The reading is split into numbered blocks (paragraphs, code, tables, headings).
- **Analyse** *(AI)*. The analyser lists:
  - learning objectives;
  - key concepts and their prerequisites;
  - hands-on activities;
  - gaps and contradictions in the reading.

  Any block ID the AI mentions that doesn't exist is thrown out.

*Why:* the planner should work from a clear map of the material, not from 5,000 raw words.

### Stage 3: Plan the slides *(AI)*

The planner designs every slide. For each one it chooses:

- the title and layout (section divider, concept, process, code, terminal, diagram, activity, recap, knowledge check…);
- the minutes;
- the objective it serves;
- the reading blocks it uses.

It follows the session specification's timed segments and the teaching standards.

*Real excerpt* (from the Module 5 Unit 5 plan's rationale):
> "Each concept section opens with a divider and progresses from explanation to individual application and debrief. Learners in a ready IDE check localisation and send and verify the two documented goals in sequence…"

### Stage 4: Automatic plan checks *(code)*

These need no AI:

- **Teaching structure.** Is every objective covered? Are concepts introduced before they are used? Is there a recap and a knowledge check? Are there too many slides of the same layout in a row?
- **Grounding.** Does every slide point to real reading blocks? (A slide with no source is an error.)
- **Timing.** Do the slide minutes add up to the target? Is any single slide longer than 8 minutes?
- **Technical.** Are the ROS 2 commands written with options that really exist? Are numbers the same as in the reading?
- **References.** Does any slide say "see slide 12" instead of using a title? That breaks as soon as slides move.

### Stages 5–7: Review, revise, review again *(AI)*

This is the most important part of the design.

1. **The reviewer** reads the whole plan like a strict teaching expert and lists findings. Each finding has:
   - an ID (e.g. `R1-S02`: round 1, sequence finding 2),
   - a priority (high, medium, low),
   - the issue,
   - a recommendation.
2. **The reviser** must answer **every** finding: *addressed*, *partially addressed* or *not addressed*, with the slides it changed or its reason. Code builds a ledger. If a finding gets no answer, it is reported as `no_response`, so nothing is silently ignored.
3. **The reviewer reviews the revised plan.** A fix can create new problems, so the revised version is checked too.

*Real example from Module 5 Unit 5, round 1* (27 findings: 23 addressed, 4 partially addressed, 0 ignored):

| | |
|---|---|
| **Finding** | `R1-S02` · **high** · "Several live decision gates ask for evidence without providing a complete collection method." |
| **Another finding** | `R1-S01` · medium · "The first concept section begins before its divider." |
| **Agent's answer to R1-S01** | *addressed*, slides 2–4: "Objectives remain first; the divider asks the question, the discussion elicits the missing fields, and the grids answer how to locate the stop." |

*Why:* the first version of any plan, human or AI, has weaknesses. A second pair of eyes plus a written answer to every point is how good editors work.

### Stage 8: Approval *(person)*

The plan is approved only if all of these hold:

- the **current** version was reviewed;
- no high-priority finding is still open;
- there are no validation errors.

If high-priority issues remain, up to two more review rounds are run. If they still remain, the unit stops and the owner decides.

### Stages 9–10: Write, draw, illustrate

- **Content** *(AI, one call per slide, in parallel)*. For each slide, the content writer produces:
  - the on-slide text (short, within the layout's limits);
  - **speaker notes**, split into what to *say* and what to *point to*.
- **Diagrams** *(AI chooses, code draws)*. For technical drawings, the AI only picks the scenario, such as "robot at this position, obstacle here". Ordinary code then calculates the drawing exactly: laser beams hitting walls, grid cells, frame transforms. So the geometry is *correct*, not just plausible-looking.
- **Images** *(AI)*. The image director decides which few slides benefit from a picture and writes a description. The image model creates it in our house style, using reference images. The image checker then looks at the picture and rejects it if it is blurry, cropped, off-style or wrong. It gets one retry before the image is dropped or flagged for a person. Pictures of real hardware always need a person's sign-off.

### Stages 11–14: Build, measure, check, fix

1. **Build** *(code)*. A builder program (Node.js with the *pptxgenjs* library) creates the PowerPoint from native, editable text boxes, tables and shapes. Code blocks are copied from the reading by ID.
2. **Measure** *(code + PowerPoint)*. The deck is opened in real Microsoft PowerPoint, which reports exactly where every piece of text ended up and exports a picture of each slide. Estimates are not trusted; only the real rendering counts.
3. **Check** *(code + AI vision)*. See [Section 9](#9-how-quality-is-checked). In short, it looks for:
   - text that overflows or overlaps;
   - fonts that are too small;
   - slides that are too wordy;
   - slides whose picture doesn't match their text or notes.
4. **Fix** *(AI)*. Only the failing slides are rewritten, with the problem as feedback (e.g. "make it about 35% shorter"). They are then rebuilt and re-checked, up to two rounds. If errors remain, the file is named `…_NEEDS_REVIEW.pptx` and is not exported as final.

### Stage 15: Reports and delivery *(code)*

The agent writes:

- the quality report;
- the cost report;
- the contact sheet (all slides on one image);
- the instructor timing guide.

The deck is then copied to `deliverables/moduleN/` with its final name, e.g. `Module5_Unit5_Sending_Navigation_Goals.pptx`.

---

## 7. Workflow 3: Bringing the readings in line with the decks

*Used after a module's decks are final (done for Module 4).*

During deck building, reviewers often catch errors or unclear passages in the *reading*. A wrong flag, a missing step, an inconsistent value. The deck gets corrected, but then the reading and the deck disagree. This workflow fixes that.

```mermaid
flowchart LR
    A["Original readings<br/>+ final decks<br/>+ correction records"] --> B["Agent compares,<br/>proposes exact edits"]
    B --> C["Code checks every<br/>proposed edit"]
    C --> D{"Person approves<br/>which edits"}
    D --> E["Code applies them<br/>to copies only"]
    E --> F["Validate: edits present,<br/>commands checked,<br/>re-compare with deck"]
    F --> G["Updated readings<br/>in deliverables"]
```

1. **Compare** *(AI, one call per unit)*. The agent reads the original reading, the final deck's text and notes, and the correction records. It proposes findings like `U3-F7`, each with:
   - the section;
   - the current text and the exact replacement;
   - the reason and the evidence;
   - a confidence level;
   - a flag if a subject-matter expert must decide.

   Differences that are only simplifications on a slide are recorded as "no change".
2. **Automatic checks** *(code)*. A proposed edit is **blocked** if:
   - the text it would replace doesn't appear exactly once in the reading;
   - a slide number doesn't exist;
   - its evidence quote isn't really in the deck.
3. **Approve** *(person)*. All, some, or none. Findings flagged for expert review need the owner's explicit resolution.
4. **Apply** *(code)*. Only the approved edits are applied, and only to **copies**: originals are never touched.
5. **Validate** *(code + AI)*.
   - Every approved edit is present.
   - ROS 2 commands are syntax-checked, **not run**.
   - The updated reading is re-compared with the deck.
6. **Export.** The updated readings go to `deliverables/moduleN/readings/`, named after their decks.

---

## 8. How the slides are designed

| Design element | How it works |
|---|---|
| **House style** | The NxtWave theme supplies the colours, fonts, logo, header and footer. The welcome, module-title and closing slides are added automatically. |
| **Layouts** | 18 layouts, each with fixed word and item limits: section divider, objectives, scenario, concept, explanation, process steps, architecture, comparison, code, terminal, activity, verification, troubleshooting, table, predict, recap, knowledge check and diagram. The planner picks one per slide. |
| **Section dividers** | The owner's rule: each concept section starts with a divider slide and is followed by a hands-on activity. |
| **Text fitting** | The builder measures text with real font sizes and shrinks it within limits. PowerPoint's own measurement then confirms it fits. Below 10 pt (8.5 pt for code) a warning is raised. |
| **Code and terminals** | Copied character for character from the reading, in a terminal-style box. |
| **Native diagrams** | Architecture diagrams with labelled arrows, occupancy grids, laser-beam traces and frame trees are drawn as real PowerPoint shapes. They stay editable and the geometry is calculated, not guessed. |
| **Images** | Few and purposeful, in a consistent flat illustration style, checked by the image checker. |
| **Speaker notes** | Every content slide has notes saying what to *say* and what to *point to* on the slide. |
| **References** | A slide refers to another slide by its exact title in «quotes», never by number. |
| **Honesty labels** | If a command or result was only checked on paper, the slide and notes call it a prediction for students to verify. The agent may not claim something was tested when it wasn't. |

---

## 9. How quality is checked

Checks happen at three levels: **the plan**, **each finished slide**, and **the reports**.

### Plan checks (before any slide is written)

| Check | Done by | Example of what it catches |
|---|---|---|
| Structure and grounding | Code | A slide with no source in the reading |
| Timing | Code | Minutes don't add up to the session target |
| Technical | Code | A ROS 2 command option that doesn't exist in Humble |
| Expert review (two rounds or more) | AI | "The first concept section begins before its divider" |

### Slide checks (after the deck is built)

| Check | Done by | Severity |
|---|---|---|
| Text overflow, out of bounds, overlap | Code + PowerPoint measurement | Error → slide is rewritten |
| Too many words (above 78) | Code | Error → slide is rewritten |
| Title too long, code too large, missing image | Code | Error → slide is rewritten |
| Font below 10 pt | Code | Warning |
| Same layout too often, near-duplicate slides | Code | Warning |
| **Missing referent:** the slide asks students to use a diagram or worksheet that isn't on the slide | AI looking at the slide picture | Error → slide is rewritten |
| **Legend mismatch:** a legend contradicts the drawing | AI looking at the slide picture | Error → slide is rewritten |
| **Notes mismatch:** the notes describe something not drawn | AI looking at the slide picture | Warning |

**The pass rule:** a deck **passes** only with **zero errors and a confirmed PowerPoint rendering**. Warnings are allowed but listed in the report. A person can accept a specific warning with a written reason, which is then shown in the report.

### Why so many checks?

AI output usually *looks* right. The checks are there to catch what only *looks* right:

- a slide that refers to a picture that isn't there;
- a command with a wrong option;
- text that overflows by a few millimetres.

---

## 10. Where people stay in control

### The approval points

| Decision | Who | What the system enforces |
|---|---|---|
| Approve the module proposal | Course owner | No session specifications without it. Any change after approval cancels it. |
| Approve each unit's slide plan | Course owner | Refused if the current version wasn't reviewed, if a high-priority finding is open, or if there are validation errors. A later change cancels the approval. |
| Approve reading corrections | Course owner | Edits flagged for expert review need the owner's explicit decision. |
| Accept a QA warning | Course owner | Recorded with the reason in the QA report. |

The owner doesn't have to type commands. They can tell Claude Code to run an approval. Claude Code then passes the owner's **exact words** to the agent, which stores them in the approval record. These instruction-based approvals have *stricter* rules than a person's own. For example, Claude Code can never use the option that skips the review requirement, and never resolves expert questions.

### The guard hook

A small guard program checks **every** file change and command that Claude Code makes. It:

- blocks Claude Code from directly editing plans, slide content, module proposals and approval records (these may only be changed through the agent's own commands);
- blocks direct changes to the original readings and the final decks;
- blocks approval commands that don't carry the owner's instruction;
- logs every change to prompts, settings or the agent's code in a change log, with the runs it affects.

> This is a safety rail against accidents, not a security system. It checks command text, and it lets a command through if the guard itself fails.

### Provenance: a receipt for everything

Every file the agent produces gets a line in a `provenance.jsonl` log saying:

- **who produced it:** the AI model, the agent's code, a person, or Claude Code;
- **with which model request:** with request IDs, so the cost and the exact call can be found;
- **from which inputs:** prompt files, readings, settings, with fingerprints (hashes), so any later change to an input is detected.

When Claude Code corrects a slide by hand (only through the agent's `edit-content` command), that edit is recorded **as Claude Code's**, never as the agent's.

### When the owner is away

The owner sometimes leaves long jobs running overnight. The rules are:

| | Situations |
|---|---|
| **Keep going, note it for the report** | Temporary API errors (retried); medium or low review findings; QA warnings |
| **Repair through the agent, limited attempts** | High-priority review findings: 2 extra rounds. QA errors: 2 targeted rewrites. Then skip that unit and report it. |
| **Stop and report** | Budget or quota errors; missing inputs; anything that would need Claude Code to write content; subject-matter decisions |

---

## 11. A real example from start to finish

**Module 5, Unit 5: "Sending Navigation Goals"** (ROS2 Essentials, autonomous navigation with Nav2).

| Step | What happened |
|---|---|
| **Input** | Reading `Unit_5_Sending_Navigation_Goals.md`: 5,253 words, 25 headings, 15 code blocks, 8 tables. Session specification from the approved Module 5 proposal: 101 minutes. |
| **Analyse and plan** | 32 content slides in 9 timed segments (12.5 + 6 + 8 + 18.5 + 9 + 20 + 4 + 15 + 8 = 101 minutes). |
| **Review rounds** | 4 rounds. Round 1 raised 27 findings; the reviser addressed 23 and partially addressed 4. |
| **Owner feedback** | "Students send the goals themselves in the IDE" was given to the agent as revision feedback. |
| **Approval** | Approved on the owner's instruction once no high-priority finding was open. |
| **Generate** | Content for every slide, native diagrams, 1 illustration, built and measured in PowerPoint. |
| **QA** | **PASS**: 0 errors, 25 warnings (mostly 8–9 pt text in dense terminal panels). |
| **Deck** | 35 slides (32 content + welcome, title, closing), editable, with speaker notes. |
| **Timing guide** | A table per segment: suggested vs planned minutes, and which slides belong to it. |
| **Cost** | 380 text-model requests + 1 image, **about $6.40** for the generation run. Compute time about 2 hours, mostly waiting for model replies. |
| **Honesty** | No command was run in Gazebo or Nav2. Every expected result is labelled a prediction for students to verify in the IDE. |

Across all of Module 5 (planning, several review rounds, generation and fixes), the model cost was **about $48.67**.

---

## 12. What comes out: the outputs

Each unit gets a **run folder** in `runs/` (e.g. `runs/ros2_m5n_u5/`):

| Folder or file | Contents |
|---|---|
| `01_document.json`, `02_analysis.json` | The parsed reading and the analysis |
| `03_plan/` | The slide plan (readable `.md` and data `.json`), check results, every review round, the revision answers, `review_checkpoint.md`, `instructor_timing_guide.md`, the approval record |
| `04_content/` | Text and notes of each slide; any recorded edits |
| `05_visuals/` | Generated images and their descriptions |
| `06_render/deck.pptx` | The built deck |
| `07_qa/` | A picture of each slide, measurements, the QA result, `contact_sheet.png` |
| `report/` | `quality_report.md`, `cost_report.md` |
| `provenance.jsonl` | The receipt for every file |

What the owner receives:

- `deliverables/moduleN/ModuleN_UnitK_<Title>.pptx`: the decks only.
- `deliverables/moduleN/readings/`: the updated readings, when Workflow 3 has been run.
- `runs/_module_reports/moduleN/`: per-unit QA reports, contact sheets, timing guides and the module's final validation report.

---

## 13. Tools and technologies

| Piece | Technology | Purpose |
|---|---|---|
| The agent | Python program (`ppt_agent/`) with a command-line interface | Runs every workflow stage |
| AI models | OpenAI API: a text model, an image model, and the text model for vision checks | Thinking, writing, reviewing, images, slide inspection |
| Structured replies | Pydantic schemas | Every AI reply must match a fixed structure |
| Prompts | Markdown files in `prompts/` | Instructions for each role |
| Slide builder | Node.js with **pptxgenjs** | Creates native, editable PowerPoint |
| Measurement | Microsoft PowerPoint, controlled from Python (Windows only) | Real text positions and slide pictures |
| Cost tracking | SQLite database `runs/costs.sqlite` | Every request's tokens and calculated cost |
| Provenance | `provenance.jsonl` per run and module | Who and what produced each file |
| Guard | `tools/claude_guard.py`, run before and after every Claude Code action | Keeps the orchestrator inside its role |
| Orchestrator | Claude Code (in VS Code) | Runs commands, monitors, reports |
| Tests | 127 automated tests | Check the agent's own code, using a stand-in model, so they cost nothing |

---

## 14. Current status and limits

### Status

| Item | Status |
|---|---|
| Module planning (Workflow 1) | Built and used for Module 5 and Module 3 |
| Deck building (Workflow 2) | Built. Module 4: 6 decks; Module 5: 5 decks |
| Module 5 Unit 6 | Plan reviewed through 10 rounds; 2 high-priority findings open; waiting for the owner's decision |
| Module 3 | Proposal ready (6 units, 801 minutes); waiting for the owner's approval |
| Reading alignment (Workflow 3) | Built and used for Module 4; not yet run for Module 5 |
| Applied IoT | A pilot deck; the main focus so far has been ROS2 Essentials |

### Limits to know about

- **Nothing is run in the real lab environment.** Commands are checked against the readings and for correct syntax, not executed in Gazebo or Nav2. The decks say so; classroom testing in the online IDE is still needed.
- **Windows and PowerPoint are required** for a verified (passing) deck.
- **Quality depends on the reading.** If the reading contradicts itself, the agent reports it but can't decide the right answer; a subject expert must.
- **Some slides end up with small text** (8–9 pt) in dense terminal panels. These are warnings the owner sees in the report.
- **Reviews can loop.** A strict reviewer may keep finding new high-priority issues (as with Module 5 Unit 6). The limits on extra rounds stop this from running forever and hand the decision to a person.
- **The guard is a safety rail, not a lock.** It relies on recognising command text.
- **Costs are calculated**, not invoices. They are computed from token counts and published prices, and the rupee figure uses a placeholder exchange rate.
- **"Agent ownership" means the decisions come from the agent's model calls.** The agent's code and prompts were themselves written by Claude Code under the owner's direction.

---

## 15. Glossary

| Term | Plain meaning |
|---|---|
| **AI** | Software that does tasks needing judgement, learned from examples |
| **LLM** | An AI that reads and writes text, trained on huge amounts of text |
| **Claude / Claude Code** | Anthropic's LLM / its version that works on a computer. Here: the builder and orchestrator. |
| **GPT** | OpenAI's LLMs. Here: the agent's "brain". |
| **Agent** | A program that uses an LLM to work through a multi-step task, with tools and self-checks |
| **Agentic workflow** | A fixed series of stages, some done by AI and some by code |
| **Orchestrator** | Whoever runs the workflow and reports back (here: Claude Code) |
| **Prompt** | The written instruction sent to the LLM |
| **Schema** | The required structure of an AI reply |
| **API / API key** | How programs request services over the internet / the secret password for it |
| **Token** | A piece of a word; AI usage is counted and billed in tokens |
| **Block ID** | The label (e.g. `B0042`) given to each paragraph or code block of a reading |
| **Slide plan** | The agent's slide-by-slide design, before any slide is written |
| **Finding** | One issue raised by the reviewer, with an ID and a priority |
| **Ledger** | The table of every finding and how the reviser answered it |
| **Review checkpoint** | The summary a person reads before approving a plan |
| **Session specification** | The per-unit file with title, minutes and timed segments |
| **Proposal** | The agent's suggested split of a module into units |
| **QA** | Quality assurance: the automatic checks on the finished deck |
| **Vision review** | An AI looking at the picture of a finished slide to check it makes sense |
| **Contact sheet** | One image showing small pictures of all slides |
| **Fix loop** | Rewrite failing slides, rebuild, re-check (limited rounds) |
| **Provenance** | The record of who or what produced each file, from which inputs |
| **Guard hook** | The program that checks every action of the orchestrator |
| **Deliverables** | The final files for the course team |

---

*This guide describes the system as of 2026-11-25. It is based on the project's code, documentation and run records in `rm to ppt/`.*
