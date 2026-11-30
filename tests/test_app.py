"""Smoke tests for the Streamlit UI and the agent CLI, using the offline planner (no network)."""

import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from streamlit.testing.v1 import AppTest  # noqa: E402

import agent_cli  # noqa: E402


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    monkeypatch.setenv("PAWPAL_PROVIDER", "offline")
    monkeypatch.setenv("PAWPAL_LOG_DIR", str(tmp_path))
    monkeypatch.chdir(ROOT)


def button(at, label):
    return next(b for b in at.button if b.label == label)


def test_planner_proposal_is_applied_only_after_approval():
    at = AppTest.from_file(os.path.join(ROOT, "app.py"), default_timeout=20).run()
    assert not at.exception
    at.text_area[0].input("I got a puppy named Biscuit, walk him at 7am daily")
    button(at, "Propose changes").click().run()
    assert not at.exception
    assert any("Ready for your review" in s.value for s in at.success)
    assert at.session_state.owner.pets == []  # proposal only, nothing applied yet

    button(at, "✅ Approve changes").click().run()
    assert not at.exception
    pet = at.session_state.owner.get_pet("Biscuit")
    assert pet.species == "dog" and pet.tasks[0].time == "07:00"


def test_discard_leaves_the_schedule_alone():
    at = AppTest.from_file(os.path.join(ROOT, "app.py"), default_timeout=20).run()
    at.text_area[0].input("I have a cat named Luna, feed her at 8:00")
    button(at, "Propose changes").click().run()
    button(at, "Discard proposal").click().run()
    assert not at.exception
    assert at.session_state.owner.pets == []
    assert "agent_result" not in at.session_state


def test_cli_applies_with_yes(capsys):
    code = agent_cli.main(["--provider", "offline", "--date", "2026-11-01", "--yes", "Move Luna's breakfast to 8:30"])
    out = capsys.readouterr().out
    assert code == 0
    assert "[move_task] Luna: Breakfast -- 07:45-07:55 → 08:30-08:40" in out
    assert "08:30-08:40  Luna: Breakfast" in out


def test_cli_refuses_empty_request(capsys):
    assert agent_cli.main(["--provider", "offline", " "]) == 0
    assert "refused" in capsys.readouterr().out
