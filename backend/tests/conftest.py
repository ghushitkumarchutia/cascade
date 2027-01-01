from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from app.engine.types import Snapshot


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
