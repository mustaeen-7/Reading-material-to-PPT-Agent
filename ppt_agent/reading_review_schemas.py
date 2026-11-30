"""Schemas for the reading review-and-update workflow (LLM output, strict-mode compatible: every field required)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Category = Literal["technical_error", "outdated_information", "command_or_configuration", "workflow_change",
                   "missing_or_insufficient_explanation", "terminology_inconsistency", "concept_missing_from_reading",
                   "conflict_with_ppt", "pedagogical_simplification_only"]
ChangeType = Literal["technical_correction", "missing_explanation", "terminology_alignment", "optional_enhancement",
                     "no_change"]
EvidenceSource = Literal["ppt_slide", "ppt_notes", "correction_record", "execution_transcript", "reading",
                         "syllabus", "technical_reference", "agent_analysis"]


class Evidence(BaseModel):
    source: EvidenceSource
    reference: str = Field(description="Where: 'deck slide 13', 'notes of deck slide 21', 'correction record: "
                                       "content edit slide 16', 'transcript step 7', 'reading §5'")
    quote: str = Field(description="Short verbatim quote from that source (copy exactly; empty only if none exists)")


class ReadingFinding(BaseModel):
    category: Category
    change_type: ChangeType = Field(description="'no_change' for differences that need no reading update")
    reading_section: str = Field(description="The reading heading the finding belongs to, copied exactly")
    ppt_slides: list[int] = Field(description="Deck slide numbers (as in the final PPTX) involved; empty if none")
    current_reading_content: str = Field(description="What the reading says now: an exact quote, or a precise "
                                                     "description when the problem is something absent")
    change_needed: str = Field(description="What must change (or, for no_change, why nothing should change)")
    rationale: str = Field(description="Why: the error, the inconsistency or the learner need")
    operation: Literal["replace", "insert_after", "insert_before", "none"]
    reading_anchor: str = Field(description="EXACT verbatim text copied from the reading, unique in it: the text to "
                                            "replace, or the text after/before which new text is inserted. Empty "
                                            "for operation 'none'")
    proposed_text: str = Field(description="The replacement or additional reading text, in the reading's own style, "
                                            "Markdown, complete and ready to paste. Empty for 'none'")
    evidence: list[Evidence]
    confidence: Literal["high", "medium", "low"]
    uncertainty: str = Field(description="What is not established by the sources (empty if nothing)")
    requires_sme_review: bool = Field(description="True when a subject-matter expert must confirm a technical detail")


class UnitReadingReview(BaseModel):
    summary: str = Field(description="How well the reading and the final deck agree, in 3-5 sentences")
    findings: list[ReadingFinding]
    unresolved_questions: list[str]


class RevisedFinding(ReadingFinding):
    original_ids: list[str] = Field(description="Id(s) of the current finding(s) this one continues; several ids = "
                                                "consolidated; empty only for a new finding")
    disposition: Literal["unchanged", "revised", "consolidated", "unresolved", "new"] = Field(
        description="unresolved = kept as an open issue with operation 'none' (no edit can be supported yet)")
    disposition_reason: str = Field(description="Why it was kept, revised, merged, left unresolved or added")


class RemovedFinding(BaseModel):
    id: str
    reason: str = Field(description="Why it is withdrawn (e.g. classroom-delivery content, no learning value)")


class UnitReadingRevision(BaseModel):
    summary: str
    findings: list[RevisedFinding]
    removed: list[RemovedFinding] = Field(description="Current finding ids withdrawn, each with the reason")
    unresolved_questions: list[str]


class AlignmentItem(BaseModel):
    topic: str
    ppt_slides: list[int]
    reading_section: str
    status: Literal["aligned", "acceptable_simplification", "still_different", "reading_only_detail"]
    note: str


class FindingCheck(BaseModel):
    finding_id: str
    resolved: bool
    note: str


class UnitAlignment(BaseModel):
    summary: str
    finding_checks: list[FindingCheck] = Field(description="One entry per applied finding id given")
    items: list[AlignmentItem]
    unresolved: list[str]
