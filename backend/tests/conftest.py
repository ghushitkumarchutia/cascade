from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from app.engine.types import GrantChange, Proposal, Role, Rule, Snapshot


@pytest.fixture
def at():
    return datetime(2026, 12, 1, 10, tzinfo=UTC)


@pytest.fixture
def load_case():
    folder = Path(__file__).parents[1] / "app" / "sources" / "fixtures"
    adapter = TypeAdapter(Snapshot)

    def load(name: str) -> Snapshot:
        if Path(name).name != name or not name.endswith(".json"):
            raise ValueError("Expected a fixture filename")
        return adapter.validate_json((folder / name).read_bytes())

    return load


@pytest.fixture
def lab(load_case):
    return load_case("before.json")


@pytest.fixture
def proposal():
    return Proposal(
        "records", limited=True, changes=(GrantChange("add", "bea", Role.CONTRIBUTOR),)
    )


@pytest.fixture
def rules():
    return (
        Rule("arun-out", "lose", "arun"),
        Rule("sam-out", "lose", "sam"),
        Rule("bea-edit", "minimum", "bea", threshold=Role.CONTRIBUTOR),
    )


@pytest.fixture
def observations(load_case):
    return {
        "planned": load_case("as_planned.json"),
        "extra": load_case("extra_changes.json"),
        "incomplete": load_case("incomplete.json"),
    }
