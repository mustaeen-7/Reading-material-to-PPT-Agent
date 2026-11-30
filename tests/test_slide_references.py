"""Plans refer to other slides by title: numbered references are flagged by the deterministic validator."""
from ppt_agent.pedagogical_validator import _NUMBERED_REF


def _hits(text):
    return [m.group(0) for m in _NUMBERED_REF.finditer(text)]


def test_numbered_references_flagged():
    assert _hits("see deck slide 11 for the preflight") == ["deck slide 11"]
    assert _hits("reuse the marker from deck 14") == ["deck 14"]
    assert _hits("Make slides 23-26 one practical") == ["slides 23-26"]
    assert _hits("as on plan slide 4") == ["plan slide 4"]


def test_titles_and_ids_not_flagged():
    assert _hits("Reuse the panel from «Trace a Laser Beam»") == []
    assert _hits("B0085 documents the delete command; Unit 2 covers bringup") == []
    assert _hits("the slideshow 3 times") == []
