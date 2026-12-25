"""The EU261 calculator must pass every case in backend/rules/eu261/test_cases.yaml."""

from datetime import date
from pathlib import Path

import pytest
import yaml

from app.rights.eu261 import Situation, evaluate

CASES = yaml.safe_load(
    (Path(__file__).resolve().parents[2] / "rules" / "eu261" / "test_cases.yaml").read_text()
)["cases"]

INPUT_FIELDS = set(Situation.__dataclass_fields__)


def situation(case: dict) -> Situation:
    kwargs = {k: v for k, v in case.items() if k in INPUT_FIELDS}
    if isinstance(kwargs.get("scheduled_departure"), str):
        kwargs["scheduled_departure"] = date.fromisoformat(kwargs["scheduled_departure"])
    return Situation(**kwargs)


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_case(case):
    r = evaluate(situation(case))
    expect = case["expect"]
    if "error" in expect:
        assert r.error == expect["error"]
        return
    assert r.covered == expect["covered"]
    for key in ("compensation_eur", "compensation_max_eur", "eligibility"):
        if key in expect:
            assert getattr(r, key) == expect[key], key
    for key in ("rule", "care"):
        if key in expect:
            got = r.rules if key == "rule" else r.care
            assert set(expect[key]) <= set(got), f"{key}: expected {expect[key]} in {got}"
