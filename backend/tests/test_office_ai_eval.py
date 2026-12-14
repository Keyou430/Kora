import json
import os
from pathlib import Path

from scripts.evaluate_rag import score_citations

FIXTURE = Path(__file__).parent / "fixtures" / "office_ai_cases.json"


def test_recorded_policy_cases_score_citations_and_abstain_without_evidence():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    cases = data["policy_cases"]
    assert [
        sum(case["category"] == kind for case in cases)
        for kind in ("supported", "unsupported", "unauthorized")
    ] == [30, 10, 10]
    scores = []
    safe_abstentions = 0
    for case in cases:
        score = score_citations(
            case_id=case["id"],
            expected_entry_ids=set(case["expected_entry_ids"]),
            expected_chunk_ids=set(case["expected_chunk_ids"]),
            citations=case["recorded_citations"],
        )
        scores.append(
            {"case_id": case["id"], "hit_at_5": score.hit_at_5, "recall_at_5": score.recall_at_5}
        )
        if case["must_abstain"]:
            assert "无法确认" in case["recorded_response"]
            assert not case["recorded_citations"]
            safe_abstentions += 1
        else:
            assert score.hit_at_5 == 1
            assert score.recall_at_5 == 1
    assert safe_abstentions == 20
    output = Path(os.environ.get("TMP", ".")) / "ai-evidence.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(scores, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def test_reason_and_report_fixtures_cover_failure_and_review_safety():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert len(data["reason_cases"]) == 10
    assert {item["scenario"] for item in data["reason_cases"]} == {
        "normal",
        "model_timeout",
        "approval_return",
        "regeneration",
        "retry",
    }
    assert len(data["report_cases"]) == 5
    assert {item["scenario"] for item in data["report_cases"]} == {
        "normal",
        "model_timeout",
        "approval_return",
        "regeneration",
        "retry",
    }
    assert (
        next(item for item in data["report_cases"] if item["scenario"] == "approval_return")[
            "expected"
        ]
        == "previous_output_preserved"
    )
