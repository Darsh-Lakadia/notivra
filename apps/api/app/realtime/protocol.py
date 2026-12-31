"""The messages between browsers and the gateway.

This is the y-websocket protocol with three additions. They let the editor say "Saved" only when it
is true, stop typing when somebody may not edit (any longer), and notice a dead connection.
The other side is apps/web/src/features/editor/connection.ts.
"""

from collections.abc import Iterable
from enum import IntEnum

from pycrdt import Decoder, YMessageType, write_message, write_var_uint

from app.core.authz import AccessLevel


class MessageType(IntEnum):
    SYNC = YMessageType.SYNC
    AWARENESS = YMessageType.AWARENESS
    # How many messages with edits the server has stored since the connection was opened.
    ACK = 100
    # What the person may do. Sent first, and whenever it changes.
    ACCESS = 101
    # Sent back as it is.
    PING = 102


class CloseCode(IntEnum):
    """Why the server ends a connection."""

    # Trying again later can help after these two.
    RESTARTING = 1012
    UNAVAILABLE = 1013
    # And after these it cannot.
    MALFORMED = 4400
    UNAUTHENTICATED = 4401
    WRONG_ORIGIN = 4403
    NOT_FOUND = 4404


class MalformedMessage(Exception):
    pass


# The number of awareness entries (who is here, and where their cursor is), and their bytes.
type Awareness = tuple[int, bytes]


def ack_message(count: int) -> bytes:
    return bytes([MessageType.ACK]) + write_var_uint(count)


def access_message(access: AccessLevel) -> bytes:
    return bytes([MessageType.ACCESS]) + write_message(access.value.encode())


def split_awareness(payload: bytes, clocks: dict[int, int]) -> Awareness:
    """Also notes the clock of each entry in `clocks`."""
    decoder = Decoder(payload)
    count = decoder.read_var_uint()
    body = payload[decoder.i0 :]
    for _ in range(count):
        client_id, clock = decoder.read_var_uint(), decoder.read_var_uint()
        decoder.read_message()
        clocks[client_id] = clock
    return count, body


def join_awareness(parts: Iterable[Awareness]) -> bytes:
    counts, bodies = zip(*parts, strict=True)
    return write_var_uint(sum(counts)) + b"".join(bodies)


def farewell(clocks: dict[int, int]) -> Awareness:
    """Entries that tell the others at once that somebody left."""
    entries = [
        write_var_uint(client_id) + write_var_uint(clock + 1) + write_message(b"null")
        for client_id, clock in clocks.items()
    ]
    return len(entries), b"".join(entries)
