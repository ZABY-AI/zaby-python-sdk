"""Incremental server-sent event decoding."""

from collections.abc import AsyncIterable, AsyncIterator, Iterable, Iterator
from dataclasses import dataclass


@dataclass(frozen=True)
class SSEEvent:
    data: str
    event: str | None = None
    id: str | None = None
    comments: tuple[str, ...] = ()
    retry: int | None = None


class SSEDecoder:
    def __init__(self) -> None:
        self._data: list[str] = []
        self._comments: list[str] = []
        self._event: str | None = None
        self._id: str | None = None
        self._retry: int | None = None
        self._first = True

    def feed(self, line: str) -> SSEEvent | None:
        if self._first:
            line = line.removeprefix("\ufeff")
            self._first = False
        if line == "":
            return self.finish()
        if line.startswith(":"):
            self._comments.append(line[1:].removeprefix(" "))
            return None
        field, _, value = line.partition(":")
        value = value.removeprefix(" ")
        if field == "data":
            self._data.append(value)
        elif field == "event":
            self._event = value
        elif field == "id" and "\x00" not in value:
            self._id = value
        elif field == "retry" and value.isascii() and value.isdecimal():
            self._retry = int(value)
        return None

    def finish(self) -> SSEEvent | None:
        if (
            not self._data
            and not self._comments
            and self._event is None
            and self._retry is None
        ):
            return None
        event = SSEEvent(
            "\n".join(self._data),
            self._event,
            self._id,
            tuple(self._comments),
            self._retry,
        )
        self._data.clear()
        self._comments.clear()
        self._event = None
        self._retry = None
        return event


def iter_sse(lines: Iterable[str]) -> Iterator[SSEEvent]:
    decoder = SSEDecoder()
    for line in lines:
        event = decoder.feed(line)
        if event is not None:
            yield event
    if (event := decoder.finish()) is not None:
        yield event


async def aiter_sse(lines: AsyncIterable[str]) -> AsyncIterator[SSEEvent]:
    decoder = SSEDecoder()
    async for line in lines:
        event = decoder.feed(line)
        if event is not None:
            yield event
    if (event := decoder.finish()) is not None:
        yield event
