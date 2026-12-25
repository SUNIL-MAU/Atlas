from atlas.db.models.processing import PROCESSING_STATUSES

TERMINAL_STATUSES = {
    "succeeded",
    "succeeded_with_warnings",
    "needs_ocr",
    "failed",
    "cancelled",
    "timed_out",
}

ALLOWED_TRANSITIONS = {
    "queued": {
        "processing",
        "cancelled",
    },
    "processing": {
        "succeeded",
        "succeeded_with_warnings",
        "needs_ocr",
        "failed",
        "timed_out",
        "cancelled",
    },
    "failed": {
        "retrying",
    },
    "timed_out": {
        "retrying",
    },
    "retrying": {
        "queued",
        "cancelled",
    },
    "succeeded": set(),
    "succeeded_with_warnings": set(),
    "needs_ocr": set(),
    "cancelled": set(),
}


def validate_transition(
    current_status: str,
    new_status: str,
) -> None:

    if current_status not in PROCESSING_STATUSES:
        raise ValueError(f"Unknown current status: {current_status}")

    if new_status not in PROCESSING_STATUSES:
        raise ValueError(f"Unknown new status: {new_status}")

    allowed = ALLOWED_TRANSITIONS.get(current_status, set())

    if new_status not in allowed:
        raise ValueError(f"Invalid processing transition: {current_status} -> {new_status}")
