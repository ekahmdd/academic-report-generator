import json
from pathlib import Path
import pytest
from academic_report.models import Report, Preset

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def report():
    return Report.model_validate_json((ROOT / "examples/report.json").read_text(encoding="utf-8"))


@pytest.fixture
def preset():
    return Preset()


@pytest.fixture
def assets():
    return ROOT / "examples"
