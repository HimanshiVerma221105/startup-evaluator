import pytest
from pydantic import ValidationError
from app.schemas import IdeaInput, MarketReport, Verdict

GOOD = dict(
    title="PlantPal",
    description="An app that identifies houseplant diseases from photos and suggests treatments for urban apartment dwellers.",
    target_customer="Urban millennials with houseplants",
)

def test_valid_idea():
    assert IdeaInput(**GOOD).geography == "Global"

def test_rejects_short_description():
    with pytest.raises(ValidationError):
        IdeaInput(**{**GOOD, "description": "too short"})

def test_rejects_api_key():
    bad = {**GOOD, "description": GOOD["description"] + " my key is sk-abcdefghijklmnopqrstuvwx"}
    with pytest.raises(ValidationError):
        IdeaInput(**bad)

def test_rejects_email():
    bad = {**GOOD, "description": GOOD["description"] + " contact me at a@b.com"}
    with pytest.raises(ValidationError):
        IdeaInput(**bad)

def test_market_funnel_order():
    with pytest.raises(ValidationError):
        MarketReport(tam_usd=10, sam_usd=100, som_usd=5,
                     assumptions=["x"], trends=["y"], confidence="low")

def test_verdict_requires_all_dimensions():
    with pytest.raises(ValidationError):
        Verdict(scores={"market": 5}, recommendation="go",
                rationale="r", assumptions_to_validate=["a"])