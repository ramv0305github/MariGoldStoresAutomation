"""Checks the agent plumbing with a stand-in for Claude (no API key, no browser)."""
from types import SimpleNamespace as NS

from qa import agents
from qa.cases import CASES


def fake(*turns):
    replies = [NS(content=[NS(type="tool_use", id=f"{i}", name=n, input=a)]) for i, (n, a) in enumerate(turns)]
    return NS(messages=NS(create=lambda **_: replies.pop(0)))


def test_planner_orders_cases_and_never_runs_nothing():
    assert [c["id"] for c in agents.plan(fake(("submit_plan", {"ids": ["TC14", "TC01", "nope"]})), CASES, "x")] == ["TC14", "TC01"]
    assert agents.plan(fake(("submit_plan", {"ids": []})), CASES, "x") == CASES


def test_executor_reports_after_a_tool_error():
    page = NS()  # has no methods, so the click fails and the agent is told
    client = fake(("click", {"selector": "#x"}), ("report", {"actual_result": "seen"}))
    assert agents.execute(client, page, CASES[0], "a@b.com", lambda p: None) == "seen"


def test_judge_rejects_an_invalid_verdict():
    assert agents.judge(fake(("verdict", {"status": "pass", "reason": "ok"})), CASES[0], "a", "t") == ("PASS", "ok")
    assert agents.judge(fake(("verdict", {"status": "maybe", "reason": ""})), CASES[0], "a", "t")[0] == "BLOCKED"
