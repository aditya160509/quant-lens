"""A kept set of strategies (P-20)."""

import pytest

from app.services.studio_v3.core import book
from app.services.studio_v3.core.backtest import Refusal


def test_freeze_needs_two_members_and_positive_weights():
    with pytest.raises(Refusal):
        book.freeze([{"strategy_id": "x", "version": 1, "weight": 1}], "", None, "human")
    with pytest.raises(Refusal):
        book.freeze([{"strategy_id": "x", "version": 1, "weight": 0}, {"strategy_id": "y", "version": 1, "weight": 0}], "", None, "human")
