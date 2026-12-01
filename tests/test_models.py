"""Tests for the device model."""

from custom_components.miele_plus.models import MieleDevice


def _dev(status: int, elapsed: list[int]) -> dict:
    return {"state": {"status": {"value_raw": status}, "elapsedTime": elapsed}}


def test_elapsed_survives_end_blip() -> None:
    """Final elapsed time is kept through ended -> programmed -> ended."""
    dev = MieleDevice(serial="1", raw=_dev(5, [1, 58]))
    dev.track_elapsed()
    for status in (7, 3, 7):
        dev.raw = _dev(status, [0, 0])
        dev.track_elapsed()
        assert dev.display_elapsed_minutes == 118
    # Switching off forgets it; a new program starts from scratch
    dev.raw = _dev(1, [0, 0])
    dev.track_elapsed()
    assert dev.last_elapsed_minutes is None
    dev.raw = _dev(3, [0, 0])
    assert dev.display_elapsed_minutes == 0
