import pytest

from atlas.documents.lifecycle import validate_transition


@pytest.mark.parametrize(
    "current,new",
    [
        ("queued", "processing"),
        ("queued", "cancelled"),
        ("processing", "succeeded"),
        ("processing", "succeeded_with_warnings"),
        ("processing", "needs_ocr"),
        ("processing", "failed"),
        ("processing", "timed_out"),
        ("processing", "cancelled"),
        ("failed", "retrying"),
        ("timed_out", "retrying"),
        ("retrying", "queued"),
        ("retrying", "cancelled"),
    ],
)
def test_valid_transitions(current, new):
    validate_transition(current, new)


@pytest.mark.parametrize(
    "current,new",
    [
        ("queued", "succeeded"),
        ("queued", "failed"),
        ("processing", "queued"),
        ("succeeded", "processing"),
        ("cancelled", "queued"),
        ("needs_ocr", "retrying"),
        ("failed", "succeeded"),
        ("retrying", "processing"),
    ],
)
def test_invalid_transitions(current, new):
    with pytest.raises(ValueError, match="Invalid processing transition"):
        validate_transition(current, new)


def test_unknown_status_is_rejected():
    with pytest.raises(ValueError, match="Unknown new status"):
        validate_transition("queued", "unknown")
