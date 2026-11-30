"""Schemas for the whole-deck pedagogical/technical review (LLM output, strict-mode compatible)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

ChangeType = Literal["content", "speaker_notes", "visual", "timing", "order", "title", "activity", "remove", "merge", "split"]


class ReviewIssue(BaseModel):
    issue: str
    reason: str = Field(description="Pedagogical or technical reason")
    recommendation: str
    priority: Literal["high", "medium", "low"]
    change_types: list[ChangeType]


class TransitionReview(BaseModel):
    student_just_learned: str
    natural_question: str = Field(description="The question a student would naturally ask next")
    answered_by_next_slide: bool
    missing_link: str | None = Field(description="What explanation/example is missing, if any")


class ActivityReview(BaseModel):
    description: str
    purpose: str
    students_ready: bool = Field(description="Have students learned enough to attempt it?")
    instructions_clear: bool
    expected_response_clear: bool
    realistic_minutes: float
    recommendation: Literal["keep", "improve", "convert_to_instructor_question", "remove"]


class SlideReview(BaseModel):
    deck_slide: int
    plan_slide: int
    current_title: str
    learning_objective: str = Field(description="The specific objective of this slide")
    prerequisites: str = Field(description="What students must already understand; note if earlier units cover it")
    introduces_term_too_early: bool
    effective: bool = Field(description="True if the slide needs no change")
    title_framing: Literal["constructive", "neutral", "negative_or_problem_framed"]
    notes_quality: Literal["good", "needs_improvement", "poor"]
    visual_helps: bool
    issues: list[ReviewIssue]
    transition_to_next: TransitionReview | None
    activity: ActivityReview | None


class DeckReview(BaseModel):
    overall_assessment: str
    sequence_issues: list[ReviewIssue] = Field(description="Issues spanning several slides (order, gaps, repetition)")
    slides: list[SlideReview]
    timing_assessment: str
    practical_assessment: str
    unresolved_questions: list[str]


# ------------------------------------------------------------------ cold-read learner review

class LearnerSlideReview(BaseModel):
    """One beginner's cold read of ONE slide (sees only the earlier slides plus this one)."""
    about: str = Field(description="What the slide is about, one plain sentence ('' if the reader cannot tell)")
    about_answerable: bool
    why_it_matters: str = Field(description="Why it matters to the reader, one plain sentence ('' if unclear)")
    why_answerable: bool = Field(description="False if neither this slide nor the earlier slides make it clear")
    remember: str = Field(description="What to remember, one short line ('' if there is no clear takeaway)")
    remember_answerable: bool
    not_understood: list[str] = Field(description="Words or terms the reader did not understand, plus too-hard words "
                                                  "and over-long sentences; empty if none")
    severity: Literal["critical", "major", "minor", "none"] = Field(
        description="critical ONLY when neither 'about' nor 'why it matters' can be answered even with the earlier slides")
    suggestion: str | None = Field(description="One short suggestion, or null")


def is_blocking(r: LearnerSlideReview) -> bool:
    """Owner decision 3: block approval only for a critical finding where the slide gives no context (both 'what is
    this about' and 'why does it matter' are missing, and earlier slides do not help). Everything else is advisory."""
    return r.severity == "critical" and not r.about_answerable and not r.why_answerable
