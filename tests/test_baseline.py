from unittest.mock import patch
from app.schemas import IdeaInput
from eval import baseline

IDEA = IdeaInput(
    title="PlantPal",
    description="An app that identifies houseplant diseases from photos and suggests treatments for apartment dwellers.",
    target_customer="Urban millennials",
)

def test_baseline_survives_api_failure():
    with patch.object(baseline, "_call_llm", side_effect=RuntimeError("boom")):
        rec = baseline.run_baseline(IDEA)
    assert rec["ok"] is False and "boom" in rec["error"]

def test_baseline_retries_on_invalid_json():
    with patch.object(baseline, "_call_llm", return_value=("{}", 10)):
        rec = baseline.run_baseline(IDEA)
    assert rec["ok"] is False and rec["retries"] == 2