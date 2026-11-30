"""Schemas for the module-level planning stage (`propose-session`): LLM output, strict-mode compatible
(every field required; nullable where optional)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

SegmentKind = Literal["concept", "worked_example", "demonstration", "discussion", "guided_practical", "lab",
                      "assessment", "recap"]
PRACTICAL_KINDS = ("guided_practical", "lab")


class ReadingScope(BaseModel):
    file: str = Field(description="Exact file name of a supplied reading")
    sections: list[str] = Field(description="Section headings of that reading used by this unit; empty = the whole reading")


class ProposedSegment(BaseModel):
    name: str
    minutes: float
    kind: SegmentKind
    source_sections: list[str] = Field(description="Reading section headings this segment teaches")


class UnitProposal(BaseModel):
    number: int
    title: str
    readings: list[ReadingScope]
    syllabus_units: list[str] = Field(description="Syllabus units/topics this unit covers, as named in the syllabus")
    learning_objectives: list[str]
    recommended_minutes: float
    duration_reasoning: str = Field(description="The main time drivers: content volume, new concepts, worked examples, "
                                                "hands-on steps with their minimum minutes, buffer")
    delivery_format: str = Field(description="e.g. 'one session', 'lecture + lab block', 'two sessions'")
    theory_minutes: float
    practical_minutes: float = Field(description="Sum of guided_practical and lab segments")
    segments: list[ProposedSegment]
    builds_on: list[str] = Field(description="Concepts/artefacts from earlier units or modules, with where they were taught")
    depends_on_units: list[int] = Field(description="Earlier units of THIS module that must come first")
    practical_prerequisites: list[str]
    before_class: list[str]
    fallback: list[str] = Field(description="Instructor-led fallback when learner machines are not ready")
    scope_exclusions: list[str]
    unit_rules: list[str] = Field(description="Teaching rules for this unit only, each grounded in the sources")
    risks: list[str]


class CoverageRow(BaseModel):
    syllabus_item: str
    source: str = Field(description="Where the item comes from, e.g. 'syllabus table, U3' or 'brochure outcome'")
    covered_by_units: list[int]
    coverage: Literal["full", "partial", "read_only", "not_covered"]
    evidence: str = Field(description="Which reading sections teach it, or why it is not covered")


class DependencyItem(BaseModel):
    item: str
    needed_by_units: list[int]
    comes_from: str
    status: Literal["taught_earlier", "optional_earlier", "external", "missing", "unknown"]
    risk: Literal["high", "medium", "low"]
    note: str


class GapItem(BaseModel):
    kind: Literal["missing_resource", "ambiguity", "scope_gap", "source_error", "assumption"]
    description: str
    affects_units: list[int]
    evidence: str = Field(description="Quote or reference from the sources")
    decision_needed: bool


class ModuleProposal(BaseModel):
    module_title: str
    summary: str
    structure_rationale: str = Field(description="Why this unit count and these boundaries; every difference from the "
                                                 "syllabus structure and why")
    audience_note: str
    environment: str = Field(description="Software/hardware environment as stated by the sources")
    module_rules: list[str] = Field(description="Teaching rules for every unit, each grounded in the sources or standards")
    units: list[UnitProposal]
    coverage_matrix: list[CoverageRow]
    dependencies: list[DependencyItem]
    gaps: list[GapItem]
    delivery_notes: str = Field(description="How the units map onto the delivery constraint, if one was given")
    open_questions: list[str]


class FeedbackResponse(BaseModel):
    feedback_point: str
    response: str = Field(description="What was changed, or why it was not changed")


class ProposalRevision(BaseModel):
    change_summary: str
    responses: list[FeedbackResponse] = Field(description="One entry per point of the reviewer feedback")
    proposal: ModuleProposal
