"""Shared test isolation: tests act as a person (PPT_AGENT_ACTOR=human) unless a test says otherwise, and never read
the real human-authorisation file."""
import pytest


@pytest.fixture(autouse=True)
def _isolate_actor_and_authorisations(monkeypatch, tmp_path_factory):
    from ppt_agent import provenance
    monkeypatch.setenv("PPT_AGENT_ACTOR", "human")
    monkeypatch.setattr(provenance, "AUTH_FILE", tmp_path_factory.mktemp("auth") / "authorisations.json")
