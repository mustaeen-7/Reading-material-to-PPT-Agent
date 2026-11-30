"""Pydantic schemas for every LLM-produced artifact.

All LLM-facing models are compatible with OpenAI strict structured outputs: every field is
required (use `X | None` for optional values), no defaults, no free-form dicts. Length limits
are stated in descriptions and enforced afterwards by validators/renderer fitting.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

# --------------------------------------------------------------------------- analysis


class SourcedItem(BaseModel):
    id: str = Field(description="Short id, e.g. LO1, P1")
    text: str
    explicit: bool = Field(description="True if stated in the material, False if inferred")
    source_refs: list[str] = Field(description="Block ids, e.g. ['B0019']")


class Concept(BaseModel):
    @model_validator(mode="before")
    @classmethod
    def _backfill(cls, data):
        if isinstance(data, dict):
            data.setdefault("tier", "core")   # analyses written before tier tagging: treat as core
            data.setdefault("objective_id", "")
        return data

    tier: Literal["core", "enabling", "supporting"] = Field(
        description="core = the DIRECT subject of its objective: the student must be able to explain or do it (never "
                    "cut, may only move whole). enabling = needed to understand a core topic but not what the objective "
                    "asks (never removed, may be shortened). supporting = extra depth, extra examples, side notes (may "
                    "be shortened or moved). Core is a small group: about one to two topics per objective")
    objective_id: str = Field(description="The ONE objective (O1, O2, ...) this topic belongs to")
    id: str = Field(description="C1, C2, ... in teaching order")
    name: str
    importance: Literal["major", "minor"]
    definition: str = Field(description="One-sentence definition grounded in the material")
    why_it_matters: str
    depends_on: list[str] = Field(description="Concept ids that must be understood first")
    jargon: list[str] = Field(description="Technical terms a beginner must have explained for this concept")
    source_refs: list[str]


class Objective(BaseModel):
    id: str = Field(description="O1, O2, ... in teaching order")
    label: str = Field(description="Short plain-English label, <= 6 words (shown on the quiz slide)")
    text: str = Field(description="The objective in full: what the student can explain or do after the unit")
    explicit: bool = Field(description="True if the reading states it, False if you wrote it")
    source_refs: list[str]


class Example(BaseModel):
    id: str = Field(description="E1, E2, ...")
    title: str
    description: str
    code_block_ids: list[str]
    source_refs: list[str]


class Activity(BaseModel):
    id: str = Field(description="A1, A2, ...")
    title: str
    kind: Literal["observe", "predict", "build", "modify", "debug", "design", "reflect"]
    summary: str
    source_refs: list[str]


class VisualReference(BaseModel):
    id: str = Field(description="V1, V2, ...")
    description: str
    suggested_form: Literal["native_diagram", "illustration", "source_image", "table", "code"]
    source_refs: list[str]


class Issue(BaseModel):
    description: str
    source_refs: list[str]


class Section(BaseModel):
    title: str = Field(description="Short section name usable as a slide header label (2-4 words)")
    source_refs: list[str] = Field(description="Heading block ids covered by this section")
    concept_ids: list[str]


BlockTagKind = Literal["setup", "instructor_note", "author_note", "verification_note"]


class BlockTag(BaseModel):
    block_id: str
    tag: BlockTagKind = Field(description="setup = environment/prerequisite steps for the learner; instructor_note = "
                                          "text addressed to the teacher; author_note = the author's remarks about "
                                          "the reading; verification_note = how/whether the content was checked")
    reason: str = Field(description="<= 12 words")


class LearnerStoryStep(BaseModel):
    id: str = Field(description="S1, S2, ... in teaching order")
    need: str = Field(description="Why a beginner should care, in plain words")
    question: str = Field(description="The plain-words question this step answers")
    terms: list[str] = Field(description="Technical terms this step introduces (name them AFTER the need and question)")
    concept_ids: list[str]
    source_refs: list[str]


class SupportingCandidate(BaseModel):
    concept_id: str = Field(description="A concept with tier supporting; never a core concept")
    suggestion: Literal["shorten", "optional_self_study"]
    reason: str


class LearnerStory(BaseModel):
    steps: list[LearnerStoryStep] = Field(description="The chain of needs and questions, in LEARNING order "
                                                      "(which may differ from the reading's order)")
    term_order: list[str] = Field(description="Every technical term a beginner meets, in the order it should be taught")
    shortening_candidates: list[SupportingCandidate] = Field(
        description="Supporting topics that could be shortened if time is short. Core topics are never listed.")


class HandsOnGap(BaseModel):
    concept_id: str
    description: str = Field(description="A concept that could be practised in the online IDE but has no hands-on in "
                                         "the reading, and what a practice would show")
    source_refs: list[str]


class DocumentAnalysis(BaseModel):
    @model_validator(mode="before")
    @classmethod
    def _backfill(cls, data):
        if isinstance(data, dict):
            data.setdefault("non_learner_blocks", [])
            data.setdefault("learner_story", {"steps": [], "term_order": [], "shortening_candidates": []})
            data.setdefault("hands_on_gaps", [])
            if "objectives" not in data:   # analyses written before objectives: one per learning objective
                data["objectives"] = [{"id": f"O{i}", "label": " ".join(str(o.get("text", "")).split()[:6]),
                                       "text": o.get("text", ""), "explicit": bool(o.get("explicit", False)),
                                       "source_refs": o.get("source_refs", [])}
                                      for i, o in enumerate(data.get("learning_objectives") or [], 1)]
        return data

    title: str
    short_title: str = Field(description="Module title for the title card, <= 5 words")
    summary: str
    environment: str = Field(description="Hardware/software/tools used, as stated in the material")
    learning_objectives: list[SourcedItem]
    objectives: list[Objective] = Field(
        description="The objectives the unit teaches, with ids O1, O2, ... Use the reading's stated objectives; if it has "
                    "none, write 5 to 10. Every topic (concept) belongs to exactly one of them")
    prerequisites: list[SourcedItem]
    sections: list[Section] = Field(description="3-7 teaching sections in order")
    concepts: list[Concept]
    examples: list[Example]
    activities: list[Activity]
    visual_references: list[VisualReference]
    repeated_content: list[Issue]
    conflicts: list[Issue]
    gaps: list[Issue] = Field(description="Places where the material is too thin to teach a concept to beginners")
    non_learner_blocks: list[BlockTag] = Field(
        description="Blocks that are NOT learner content (setup, instructor notes, author notes, verification notes). "
                    "Every block not listed here is learner content.")
    learner_story: LearnerStory
    hands_on_gaps: list[HandsOnGap] = Field(description="Topics with no hands-on in the reading")


# --------------------------------------------------------------------------- plan

LAYOUTS = (
    "section", "objectives", "scenario", "concept", "explanation", "process", "architecture",
    "comparison", "code", "terminal", "activity", "verification", "troubleshooting", "table",
    "predict", "recap", "knowledge_check", "diagram", "quiz",
)
Layout = Literal[
    "section", "objectives", "scenario", "concept", "explanation", "process", "architecture",
    "comparison", "code", "terminal", "activity", "verification", "troubleshooting", "table",
    "predict", "recap", "knowledge_check", "diagram", "quiz",
]
Stage = Literal["problem", "context", "concept", "explanation", "example", "visualisation", "activity",
                "verification", "recap", "knowledge_check", "objectives", "section"]


# Fixed list of dependency tokens for hands-on steps. The same list, with the environment/runtime split and a
# description of each, is kept in the course profile ([hands_on_tokens]); a test keeps the two equal.
ENV_TOKENS = ("ide_open", "ubuntu_22_04", "ros2_humble_installed", "gazebo_classic_installed", "workspace_built",
              "slam_toolbox_installed", "rviz_installed")
RUNTIME_TOKENS = ("terminal_1_open", "terminal_2_open", "terminal_3_open", "robot_running", "rviz_open",
                  "teleop_running", "slam_running", "map_saved")
HandsOnToken = Literal["ide_open", "ubuntu_22_04", "ros2_humble_installed", "gazebo_classic_installed", "workspace_built",
                       "slam_toolbox_installed", "rviz_installed", "terminal_1_open", "terminal_2_open",
                       "terminal_3_open", "robot_running", "rviz_open", "teleop_running", "slam_running", "map_saved"]


class PlannedVisual(BaseModel):
    kind: Literal["native_diagram", "illustration", "source_image", "code", "table", "none"]
    description: str = Field(description="What the visual shows and why it helps")
    source_image_block: str | None = Field(description="Block id of an image in the material, if kind=source_image")


TeachingMethod = Literal["explanation", "worked_example", "demonstration", "learner_activity", "discussion",
                         "recap", "knowledge_check", "transition"]


class Interaction(BaseModel):
    mode: Literal["instructor_question", "prediction", "show_of_hands", "pair_discussion", "individual_task", "quiz"]
    prompt: str = Field(description="Exactly what the instructor says or shows")
    purpose: str = Field(description="Which concept it reinforces and why it is placed here")
    instructions: str = Field(description="Precise instructions to students (who, what, how long); for pairs say why pairs")
    expected_response: str = Field(description="The answer(s) the instructor should expect")
    minutes: float
    debrief: str = Field(description="How the instructor concludes it and links to the next idea")


class NewTerm(BaseModel):
    term: str
    meaning: str = Field(description="One short, simple sentence (<= 14 words)")


class TeachingNotes(BaseModel):
    """The INSTRUCTOR's facilitation script. It goes to the instructor guide, never onto student slides or the
    student notes."""

    @model_validator(mode="before")
    @classmethod
    def _backfill(cls, data):
        if isinstance(data, dict):
            data.setdefault("fallbacks", [])
        return data

    fallbacks: list[str] = Field(description="What the instructor does if the activity or demo cannot run (no "
                                             "simulation, no projector...); empty if none needed")
    intention: str = Field(description="What students should understand by the end of the slide")
    explanation: str = Field(description="How to explain it in beginner-friendly language (not a copy of the slide text)")
    visual_guidance: str | None = Field(description="What to point at in the visual/diagram, in order")
    example: str | None = Field(description="A concrete example to use, if useful")
    interaction: Interaction | None = Field(description="Only if it genuinely supports learning")
    transition: str = Field(description="The sentence(s) that lead into the next slide's question")


class PlannedSlide(BaseModel):
    @model_validator(mode="before")
    @classmethod
    def _backfill(cls, data):
        # plans written before timing support lack these keys
        if isinstance(data, dict):
            data.setdefault("duration_minutes", None)
            data.setdefault("teaching_method", None)
            data.setdefault("session_segment", None)
            data.setdefault("slide_text", [])
            data.setdefault("teaching_notes", None)
            data.setdefault("prior_knowledge", [])
            for k in ("slide_goal", "why_it_matters", "remember", "think_first", "part", "hands_on_origin",
                      "objective_id", "needs", "provides"):
                data.setdefault(k, None)
            for k in ("new_terms", "quiz_covers"):
                data.setdefault(k, [])
        return data

    slide_goal: str | None = Field(description="Instructor field: 'After this slide the student can say: ...'")
    why_it_matters: str | None = Field(description="Student field: ONE short line (<= 14 words) saying why this matters")
    remember: str | None = Field(description="Student field: ONE line (<= 12 words), the rule to remember; null on "
                                             "section and quiz slides")
    new_terms: list[NewTerm] = Field(description="Terms taught for the first time on this slide: AT MOST 2, each with "
                                                 "a simple meaning. Empty if none.")
    think_first: str | None = Field(description="Optional student question asked before the key answer")
    part: Literal[1, 2] | None = Field(description="Quiz part this slide belongs to (1 = covered by Quiz A, 2 = by "
                                                   "Quiz B); null for opening slides before the first topic")
    objective_id: str | None = Field(description="The objective (O1, O2, ...) this slide teaches; null on opening, "
                                                 "section, quiz and recap slides")
    quiz_covers: list[str] = Field(description="On a quiz slide only: the OBJECTIVE IDS (O1, O2, ...) it covers, never "
                                               "names. Every objective is in exactly one quiz")
    hands_on_origin: Literal["reading", "proposed"] | None = Field(
        description="On hands-on slides: 'reading' if the steps are in the reading, 'proposed' if the agent proposes "
                    "them (labelled 'Proposed: needs IDE test'); null on other slides")
    needs: list[HandsOnToken] | None = Field(
        description="Terminal, verification and activity slides: tokens that must be true for this step, from the fixed "
                    "token list (an empty list is allowed but must be written). Null on all other slides")
    provides: list[HandsOnToken] | None = Field(
        description="Terminal, verification and activity slides: tokens this step makes true for later steps (an empty "
                    "list is allowed but must be written). Null on all other slides")
    duration_minutes: float | None = Field(description="Estimated teaching time for this slide in minutes "
                                                        "(include learner interaction); null only if no session length is set")
    teaching_method: TeachingMethod | None = Field(description="How this slide is taught")
    session_segment: str | None = Field(description="Name of the session segment this slide belongs to, if segments are given")
    slide_text: list[str] = Field(description="The complete learner-facing text of the slide, line by line (headings, "
                                              "bullets, labels, questions), concise and beginner-friendly")
    teaching_notes: TeachingNotes | None = Field(description="Structured instructor guide for this slide")
    prior_knowledge: list[str] = Field(description="What students must already understand (earlier slides or earlier "
                                                   "course units) before this slide")
    number: int
    title: str = Field(description="Short (2-7 words), concrete; questions encouraged")
    section: str = Field(description="Section name shown as the small label above the title")
    layout: Layout
    stage: Stage
    purpose: str
    learning_objectives: list[str] = Field(description="LO ids addressed")
    concepts: list[str] = Field(description="Concept ids covered")
    key_points: list[str] = Field(description="2-5 teaching points (what learners must take away)")
    explanation: str = Field(description="Detailed beginner-friendly explanation the presenter gives")
    visual: PlannedVisual
    code_block_ids: list[str] = Field(description="Source code block ids shown on the slide (verbatim)")
    speaker_notes: str
    source_refs: list[str] = Field(description="Block ids this slide is based on")
    supplementary: str | None = Field(description="Content NOT in the material that was added for clarity, or null")
    transition: str = Field(description="One sentence leading into the next slide")


class DeferredTopic(BaseModel):
    topic: str
    tier: Literal["enabling", "supporting"] = Field(
        description="Only enabling topics (shortened, never removed) and supporting topics (shortened, trimmed or moved) "
                    "may be listed. Core topics never appear here")
    source_refs: list[str]
    reason: str


class ObjectiveHandsOn(BaseModel):
    """One row of the hands-on coverage table: how an objective is practised."""
    objective_id: str
    mode: Literal["reading", "proposed", "idea_only"] = Field(
        description="reading = hands-on from the reading; proposed = the agent proposes one (marked 'Proposed: needs IDE "
                    "test'); idea_only = a paper or discussion activity, with a reason")
    slide: int | None = Field(description="Number of the hands-on slide (reading or proposed); null for idea_only")
    reason: str = Field(description="Required for idea_only: why no hands-on. Empty otherwise")
    extra_minutes: float | None = Field(description="Proposed hands-on only: the minutes it adds to the session; else null")


class SlidePlan(BaseModel):
    @model_validator(mode="before")
    @classmethod
    def _backfill(cls, data):
        if isinstance(data, dict):
            data.setdefault("shortened_or_deferred", [])
            data.setdefault("quiz_split_note", "")
            data.setdefault("prerequisites", [])
            data.setdefault("objective_coverage", [])
        return data

    deck_title: str
    module_title: str = Field(description="<= 5 words for the module title card")
    planning_rationale: str = Field(description="How the teaching flow was designed (3-5 sentences)")
    coverage_notes: str = Field(description="Which parts of the material were merged/omitted and why")
    shortened_or_deferred: list[DeferredTopic] = Field(
        description="Every supporting topic that was shortened or left out, with the reason. Core topics are never "
                    "listed here: they are always taught.")
    quiz_split_note: str = Field(description="How the objectives were split into Part 1 (Quiz A) and Part 2 (Quiz B): "
                                             "the objectives in each part, and a reason if the parts differ by more than 1")
    prerequisites: list[str] = Field(
        description="Facts the course environment already provides for the hands-on (for example 'Ubuntu 22.04', 'ROS 2 "
                    "Humble', 'workspace built'), shown to students as 'Before you start'. Free text; not matched "
                    "against steps")
    objective_coverage: list[ObjectiveHandsOn] = Field(
        description="Hands-on coverage table: exactly one row per objective")
    slides: list[PlannedSlide]


class SlideChange(BaseModel):
    new_slide: int | None = Field(description="Slide number in the revised plan (null if removed)")
    old_slide: int | None = Field(description="Slide number in the previous plan (null if new)")
    change: str = Field(description="What changed")
    reason: str = Field(description="Why (pedagogical or technical reason)")


class FindingResponse(BaseModel):
    finding_id: str = Field(description="The review finding id exactly as given in the feedback, e.g. R1-P05-1")
    status: Literal["addressed", "partially_addressed", "not_addressed"]
    revised_slides: list[int] = Field(description="Revised slide numbers where the change was made (empty if none)")
    change: str = Field(description="What was changed to address the finding (empty if not addressed)")
    reason: str = Field(description="For partially/not addressed: why (e.g. conflicts with the reading, needs a "
                                    "decision, out of scope). For addressed: one short confirmation")


class PlanRevision(BaseModel):
    """Used when the reviewer asks for changes to the plan."""
    change_summary: str
    changes: list[SlideChange]
    retained_without_changes: list[int] = Field(description="Revised slide numbers kept unchanged")
    unresolved_questions: list[str] = Field(description="Technical or source questions the revision could not resolve")
    finding_responses: list[FindingResponse] = Field(
        description="Exactly one entry per review finding id listed in the feedback (none when the feedback has no ids)")
    plan: SlidePlan


# --------------------------------------------------------------------------- slide content

Tone = Literal["blue", "green", "red", "amber", "purple", "teal", "grey"]
Icon = Literal["idea", "question", "warning", "next", "action", "check", "info"]

class LearnerFields(BaseModel):
    """Fields every learner-facing slide carries (improvement spec, section 4)."""

    @model_validator(mode="before")
    @classmethod
    def _backfill_learner(cls, data):
        if isinstance(data, dict):
            data.setdefault("why_it_matters", "")
            data.setdefault("remember", "")
            data.setdefault("new_terms", [])
            data.setdefault("think_first", None)
            data.setdefault("narration_notes", "")
        return data

    why_it_matters: str = Field(description="ONE short line, <= 14 words, in simple words: why this matters to the learner")
    remember: str = Field(description="ONE line, <= 12 words: the rule to remember. It is shown in the same place on "
                                      "every slide (it replaces the separate insight callout).")
    new_terms: list[NewTerm] = Field(description="Terms defined on this slide for the first time: AT MOST 2, each with a "
                                                 "simple meaning. Empty if none.")
    think_first: str | None = Field(description="Optional: ONE question for the student to think about before the key "
                                                "answer, <= 14 words; null if none")
    narration_notes: str = Field(description="Student-friendly spoken explanation in the same simple English as the "
                                             "slide (2-5 short sentences, <= 15 words each). No instructor directions.")


RICH = ("Inline markup allowed: **bold keyword** (rendered in accent colour) and `code`. "
        "No other markdown.")


class Callout(BaseModel):
    icon: Icon
    text: str = Field(description="One sentence, <= 22 words. " + RICH)


class Visual(BaseModel):
    kind: Literal["illustration", "source_image", "none"]
    illustration_prompt: str | None = Field(
        description="If illustration: a concrete scene description (subject, objects, action, mood). "
                    "Never ask for text, labels or code inside the image.")
    source_image_block: str | None = Field(description="If source_image: the image block id")
    alt: str = Field(description="Alt text describing the visual")


class SectionContent(BaseModel):
    title: str
    subtitle: str | None = Field(description="Optional <= 10 words")
    speaker_notes: str


class ObjectiveItem(BaseModel):
    text: str = Field(description="<= 14 words, starts with a verb. " + RICH)
    lo_id: str


class ObjectivesContent(LearnerFields):
    title: str
    intro: str | None = Field(description="<= 16 words")
    objectives: list[ObjectiveItem] = Field(description="3-6 items")
    speaker_notes: str


class ScenarioContent(LearnerFields):
    title: str
    scenario: str = Field(description="Relatable real-world situation, <= 40 words. " + RICH)
    question: str = Field(description="The problem/question this lesson answers, <= 16 words")
    visual: Visual
    speaker_notes: str


class ConceptContent(LearnerFields):
    title: str
    term: str = Field(description="The concept name, <= 4 words")
    definition: str = Field(description="<= 26 words, plain language. " + RICH)
    analogy: str = Field(description="Relatable everyday comparison, <= 26 words. " + RICH)
    key_facts: list[str] = Field(description="0-3 facts, each <= 12 words. " + RICH)
    visual: Visual
    insight: Callout | None
    speaker_notes: str


class Point(BaseModel):
    lead: str = Field(description="1-4 word lead-in")
    text: str = Field(description="<= 20 words. " + RICH)


class ExplanationContent(LearnerFields):
    title: str
    points: list[Point] = Field(description="2-4 points")
    visual: Visual
    insight: Callout | None
    speaker_notes: str


class ProcessStep(BaseModel):
    label: str = Field(description="1-3 words")
    detail: str = Field(description="<= 12 words. " + RICH)
    tone: Tone


class ProcessContent(LearnerFields):
    title: str
    steps: list[ProcessStep] = Field(description="3-6 steps in order")
    loop_back: bool = Field(description="True if the last step returns to the first (a cycle)")
    insight: Callout | None
    speaker_notes: str


class ArchNode(BaseModel):
    id: str
    label: str = Field(description="1-3 words")
    sublabel: str | None = Field(description="<= 3 short words or one identifier, max 20 characters (longer detail goes in speaker notes)")
    tier: int = Field(description="Column index 0-3, left to right")
    tone: Tone


class ArchEdge(BaseModel):
    from_id: str
    to_id: str
    label: str | None = Field(description="<= 3 words")


class ArchitectureContent(LearnerFields):
    title: str
    nodes: list[ArchNode] = Field(description="3-8 nodes")
    edges: list[ArchEdge]
    insight: Callout | None
    speaker_notes: str


class ComparisonColumn(BaseModel):
    heading: str = Field(description="1-3 words")
    tagline: str = Field(description="<= 8 words")
    points: list[str] = Field(description="2-3 points, each <= 12 words. " + RICH)
    tone: Tone


class ComparisonContent(LearnerFields):
    title: str
    columns: list[ComparisonColumn] = Field(description="2 or 3 columns")
    insight: Callout | None
    speaker_notes: str


class CodeRef(BaseModel):
    block_id: str | None = Field(description="Source code block id; null only when custom_code is used")
    line_start: int | None = Field(description="1-based first line to show, null for whole block")
    line_end: int | None = Field(description="1-based last line to show, null for whole block")
    custom_code: str | None = Field(
        description="Only when the code is not in the material (marked as supplementary). Keep <= 8 lines.")
    language: str


class Annotation(BaseModel):
    line: int = Field(description="1-based line number within the SHOWN snippet")
    note: str = Field(description="<= 12 words. " + RICH)


class CodeContent(LearnerFields):
    title: str
    code: CodeRef
    annotations: list[Annotation] = Field(description="2-4 annotations on key lines")
    insight: Callout | None
    speaker_notes: str


class TerminalLine(BaseModel):
    kind: Literal["command", "output", "comment"]
    text: str


class TerminalContent(LearnerFields):
    @model_validator(mode="before")
    @classmethod
    def _backfill(cls, data):
        if isinstance(data, dict):
            data.setdefault("expectations", [])
            data.setdefault("illustrative_output", [])
            data.setdefault("illustrative_source", None)
        return data

    title: str
    window_title: str = Field(description="e.g. 'Terminal 2' or 'Serial Monitor'")
    lines: list[TerminalLine] = Field(description="<= 12 lines, copied from the material. For learner practicals "
                                                  "use ONLY the commands to execute here (no outputs).")
    notes: list[str] = Field(description="0-3 short explanations of what each command shows, each <= 14 words. " + RICH)
    expectations: list[str] = Field(description="Documented expectations from the reading (to verify locally), "
                                                "each <= 14 words; empty if none")
    illustrative_output: list[str] = Field(description="Only an output sample that the READING itself labels "
                                                       "illustrative, copied verbatim (<= 8 lines); else empty")
    illustrative_source: str | None = Field(description="Block id of that illustrative sample, or null")
    insight: Callout | None
    speaker_notes: str


class ActivityStep(BaseModel):
    text: str = Field(description="<= 18 words, imperative. " + RICH)


class ActivityContent(LearnerFields):
    title: str
    tool: str = Field(description="Tool/environment, e.g. 'Wokwi'")
    goal: str = Field(description="<= 18 words")
    steps: list[ActivityStep] = Field(description="3-6 steps")
    visual: Visual
    insight: Callout | None
    speaker_notes: str


class Check(BaseModel):
    observation: str = Field(description="What the learner sees, <= 12 words. " + RICH)
    meaning: str = Field(description="What it means / what to do, <= 14 words. " + RICH)
    ok: bool = Field(description="True if this is the expected/correct result")


class VerificationContent(LearnerFields):
    title: str
    expected_output: list[str] = Field(description="0-6 lines of expected output copied from the material")
    output_label: str | None = Field(description="e.g. 'Serial Monitor', null if no output")
    checks: list[Check] = Field(description="2-4 checks")
    insight: Callout | None
    speaker_notes: str


class TroubleCheck(BaseModel):
    question: str = Field(description="<= 10 words")
    action: str = Field(description="<= 14 words. " + RICH)


class TroubleshootingContent(LearnerFields):
    title: str
    symptom: str = Field(description="<= 14 words")
    checks: list[TroubleCheck] = Field(description="3-5 checks in the order to try them")
    insight: Callout | None
    speaker_notes: str


class TableContent(LearnerFields):
    title: str
    table_block_id: str | None = Field(description="Source table block id, if based on one")
    header: list[str] = Field(description="2-5 column headings")
    rows: list[list[str]] = Field(description="2-6 rows; cells <= 8 words; may use `code`")
    highlight_column: int | None = Field(description="0-based column to emphasise, or null")
    insight: Callout | None
    speaker_notes: str


class PredictContent(LearnerFields):
    title: str
    question: str = Field(description="<= 18 words")
    code: CodeRef | None
    context: str | None = Field(description="Short setup if no code, <= 25 words. " + RICH)
    hint: str | None = Field(description="<= 14 words")
    answer: str = Field(description="The answer, revealed in speaker notes only")
    speaker_notes: str


class RecapItem(BaseModel):
    title: str = Field(description="<= 5 words")
    text: str = Field(description="<= 14 words. " + RICH)


class RecapContent(LearnerFields):
    title: str
    items: list[RecapItem] = Field(description="3-5 items")
    next_up: str | None = Field(description="What comes next, <= 16 words. " + RICH)
    speaker_notes: str


class QuizOption(BaseModel):
    text: str = Field(description="<= 12 words. " + RICH)


class KnowledgeCheckContent(LearnerFields):
    title: str
    question: str = Field(description="<= 24 words. " + RICH)
    options: list[QuizOption] = Field(description="3-4 options")
    correct_index: int = Field(description="0-based index of the correct option")
    explanation: str = Field(description="Why the answer is correct (speaker notes)")
    speaker_notes: str


class QuizContent(BaseModel):
    """The QUIZ TIME slide. The agent writes only this slide and its topic list, never quiz questions."""
    title: str = Field(description="'Quiz Time!'")
    quiz_name: str = Field(description="'Classroom Quiz A' or 'Classroom Quiz B'")
    covers: list[str] = Field(description="The labels of the objectives this quiz covers, in simple English, exactly "
                                          "the labels of the plan's quiz_covers objective ids")
    remember: str = Field(default="", description="One real sentence, at most 15 words (never '?')")
    speaker_notes: str = Field(description="One or two lines for the instructor, e.g. which topics to revisit")


# ----------------------------------------------------------------- native technical diagrams
# The model only chooses the scenario values (taken from the reading); all geometry and cell states
# are computed deterministically in ppt_agent/diagram_engine.py and drawn as editable shapes.

class GridWall(BaseModel):
    col0: int
    row0: int
    col1: int = Field(description="inclusive")
    row1: int = Field(description="inclusive")


class GridSpec(BaseModel):
    @model_validator(mode="before")
    @classmethod
    def _backfill(cls, data):
        if isinstance(data, dict):
            data.setdefault("obstacle_label", None)   # content written before the legend label existed
        return data

    obstacle_label: str | None = Field(description="Legend name of the dashed real-obstacle outline as the slide calls "
                                                   "it (e.g. 'Box', 'Wall'); null = 'Real obstacle'")
    cols: int = Field(description="6-16 cells wide")
    rows: int = Field(description="5-10 cells high; row 0 is the bottom row")
    robot_col: int
    robot_row: int
    heading_deg: float = Field(description="0 = facing +x (right), counter-clockwise positive")
    walls: list[GridWall] = Field(description="Obstacle cells in the world (ground truth the LiDAR can hit)")
    beam_angles_deg: list[float] = Field(description="Beam directions relative to the heading, CCW positive (left)")
    max_range_cells: float
    mode: Literal["single", "before_after"] = Field(description="before_after: all-unknown grid, then after one scan")
    emphasis: Literal["none", "beam_regions", "behind_wall"] = Field(
        description="beam_regions: label free/occupied/unknown along one beam; behind_wall: highlight cells behind a wall")


class BeamSpec(BaseModel):
    distance_m: float
    angle_deg: float = Field(description="Beam angle from straight ahead, CCW positive (left)")
    robot_x: float
    robot_y: float
    heading_deg: float
    sensor_offset_x: float = Field(description="LiDAR position ahead of the robot centre in metres (0 if at the centre)")


class FrameLink(BaseModel):
    parent: str
    child: str
    provider: str = Field(description="Who publishes it, <= 4 words, from the reading")
    state: Literal["dynamic", "static", "missing"]


class ChainSpec(BaseModel):
    links: list[FrameLink] = Field(description="Links in order from the root frame")


class DriftSpec(BaseModel):
    distance_m: float
    heading_error_deg: float
    show_loop_closure: bool = Field(description="Add a second panel: revisiting a known place corrects the error")


class PoseCase(BaseModel):
    label: str = Field(description="e.g. 'Original pose', 'Moved', 'Turned'")
    x: float
    y: float
    theta_deg: float = Field(description="Orientation, CCW from +x")


class PoseEffectSpec(BaseModel):
    distance_m: float = Field(description="The same straight-ahead LiDAR reading used in every panel")
    poses: list[PoseCase] = Field(description="2-3 poses")


class DiagramContent(LearnerFields):
    @model_validator(mode="before")
    @classmethod
    def _backfill(cls, data):
        if isinstance(data, dict):
            data.setdefault("lead", None)
            data.setdefault("pose_effect", None)
        return data

    title: str
    lead: str | None = Field(description="Optional one-sentence lead line above the diagram. " + RICH)
    diagram_kind: Literal["occupancy_grid", "beam_geometry", "frame_chain", "drift", "loop_closure", "pose_effect"]
    grid: GridSpec | None
    beam: BeamSpec | None
    chain: ChainSpec | None
    drift: DriftSpec | None
    pose_effect: PoseEffectSpec | None
    notes: list[str] = Field(description="0-3 short side notes, each <= 14 words. " + RICH)
    insight: Callout | None
    speaker_notes: str


CONTENT_MODELS: dict[str, type[BaseModel]] = {
    "section": SectionContent, "objectives": ObjectivesContent, "scenario": ScenarioContent,
    "concept": ConceptContent, "explanation": ExplanationContent, "process": ProcessContent,
    "architecture": ArchitectureContent, "comparison": ComparisonContent, "code": CodeContent,
    "terminal": TerminalContent, "activity": ActivityContent, "verification": VerificationContent,
    "troubleshooting": TroubleshootingContent, "table": TableContent, "predict": PredictContent,
    "recap": RecapContent, "knowledge_check": KnowledgeCheckContent, "diagram": DiagramContent,
    "quiz": QuizContent,
}

LAYOUT_GUIDE = {
    "section": "Section divider: only a title (+ optional subtitle).",
    "objectives": "Learning objectives as 3-6 numbered items.",
    "scenario": "Real-world problem/scenario + the question it raises + an illustration.",
    "concept": "Introduce ONE concept: term, plain definition, everyday analogy, <=3 facts, a visual.",
    "explanation": "Explain how/why something works in 2-4 short points + optional visual.",
    "process": "A sequence/workflow of 3-6 steps rendered as a flow diagram (optionally a cycle).",
    "architecture": "Blocks and connections (system/data-flow diagram), nodes arranged in tiers.",
    "comparison": "2-3 things side by side (e.g. HIGH vs LOW, pull-up vs pull-down).",
    "code": "A code snippet from the material with 2-4 line annotations.",
    "terminal": "Terminal commands or Serial Monitor output from the material.",
    "activity": "Hands-on practical: tool, goal, 3-6 numbered steps, optional circuit image.",
    "verification": "Expected output and how to tell whether it worked.",
    "troubleshooting": "A symptom and an ordered list of checks.",
    "table": "A compact data table (from a source table where possible).",
    "predict": "A predict-before-you-test question, optionally with code; answer goes in notes.",
    "recap": "3-5 numbered takeaway cards and what comes next.",
    "knowledge_check": "A multiple-choice question with 3-4 options; answer in notes.",
    "quiz": "QUIZ TIME slide (Quiz A after Part 1, Quiz B after Part 2): title, quiz name and the list of topics it "
            "covers. No questions are written.",
    "diagram": "A precise, editable technical diagram computed from given values: occupancy_grid (cells, robot, "
               "LiDAR beams; free/occupied/unknown computed by ray casting), beam_geometry (beam end point in the "
               "sensor frame and in the map frame), frame_chain (map -> odom -> base_link -> lidar_link links with "
               "their providers), drift (heading error over distance, optional loop-closure correction), loop_closure "
               "(conceptual: a drifting estimate is pulled back when a known place is revisited; needs no numbers). "
               "Use this layout ONLY when the slide's idea IS one of these diagrams; for any other idea (timelines, "
               "QoS, file formats, lifecycle states) use process, comparison, architecture or table instead.",
}
