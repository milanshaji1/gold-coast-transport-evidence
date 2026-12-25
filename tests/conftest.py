"""The committed data files that the published-number checks share."""

import json
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def results():
    return json.loads((ROOT / "evidence/results.json").read_text())


@pytest.fixture(scope="session")
def roads():
    return json.loads((ROOT / "exports/roads.json").read_text())


@pytest.fixture(scope="session")
def forward():
    return json.loads((ROOT / "evidence/forward-2025.json").read_text())


@pytest.fixture(scope="session")
def sensitivity():
    return json.loads((ROOT / "evidence/sensitivity.json").read_text())


@pytest.fixture(scope="session")
def events():
    """Every 2020–2024 casualty crash, with the road manager."""
    events = pd.read_csv(ROOT / "exports/cloud/events.csv")
    managers = pd.read_csv(ROOT / "exports/road-authority.csv")
    return events.merge(managers, on="crash_id", how="left", validate="one_to_one")
