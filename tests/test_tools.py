import pytest
from app.tools import (UnitEconomicsTool, MarketSizeCalculator, PageFetchTool, SearchTool)

def test_unit_economics_known_answer():
    out = UnitEconomicsTool()._run(price_per_month=100, gross_margin=0.8,
                                   monthly_churn=0.05, cac=400, fixed_costs_per_month=4000)
    assert out == {"ltv": 1600.0, "ltv_cac_ratio": 4.0, "payback_months": 5.0, "breakeven_customers": 50}

def test_market_funnel_is_ordered():
    out = MarketSizeCalculator()._run(1_000_000, 120, 0.3, 0.05)
    assert out["tam_usd"] >= out["sam_usd"] >= out["som_usd"]
    assert out["tam_usd"] == 120_000_000

@pytest.mark.parametrize("url", [
    "http://example.com",                       # not https
    "https://localhost/admin",
    "https://127.0.0.1/",
    "https://169.254.169.254/latest/meta-data", # cloud metadata endpoint
    "https://10.0.0.5/",
    "ftp://example.com/file",
])
def test_fetch_blocks_unsafe_urls(url):
    assert PageFetchTool()._run(url).startswith("ERROR")

def test_budget_is_enforced():
    t = PageFetchTool(max_calls=2)
    for _ in range(2):
        t._run("http://blocked.example")
    assert "budget exhausted" in t._run("http://blocked.example")

def test_search_fault_injection(monkeypatch):
    monkeypatch.setenv("FAULT_MODE", "500")
    out = SearchTool(max_calls=3)._run("test query")
    assert out.startswith("ERROR")              # structured error, no exception