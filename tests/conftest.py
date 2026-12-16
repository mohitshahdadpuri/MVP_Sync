from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def portfolio() -> Path:
    return FIXTURES / "portfolio"


@pytest.fixture
def app(portfolio):
    """Return the folder of one fixture app by name."""
    return lambda name: portfolio / name
