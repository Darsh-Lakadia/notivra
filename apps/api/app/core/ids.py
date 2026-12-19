import uuid


def new_id() -> uuid.UUID:
    """Return a time-ordered UUIDv7, the primary key format for every table."""
    return uuid.uuid7()
