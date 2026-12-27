"""The requests of a run: its bound, and its journal of raw answers.

Each request has one line in `answers.jsonl`. A run that continues reads the
lines and asks only what has none.
"""

import asyncio
import hashlib
import json
import time
from collections.abc import Awaitable, Callable, Coroutine, Sequence
from pathlib import Path

from pydantic import BaseModel, ValidationError

from evals.cases import Record
from evals.models import JUDGE, Model, Reply, Request, Status, cost, highest_cost

JOURNAL = "answers.jsonl"
# No answer came, so a run that continues asks again.
NO_ANSWER: frozenset[Status] = frozenset({"service_error", "timed_out", "rejected"})
# The wait before a request that the service did not take is sent again.
PAUSES = (5.0, 20.0)
# Requests that run at the same time.
AT_ONCE = 4


class BoundReachedError(Exception):
    """The next request could take the cost of the run above its bound."""


async def together[Done](tasks: Sequence[Coroutine[object, object, Done]]) -> list[Done]:
    """Run the tasks, and leave out those that the bound stopped."""

    async def one(task: Coroutine[object, object, Done]) -> list[Done]:
        try:
            return [await task]
        except BoundReachedError:
            return []

    return [done for held in await asyncio.gather(*map(one, tasks)) for done in held]


class Row(Record):
    key: str
    label: str
    model: str
    status: Status
    served_model: str
    stop_reason: str
    text: str
    input_tokens: int
    output_tokens: int
    cost: float
    seconds: float

    def parsed[Answer: BaseModel](self, answer: type[Answer]) -> Answer | None:
        return answer.model_validate_json(self.text) if self.status == "ok" else None


def key_of(request: Request, repetition: int) -> str:
    parts = [
        request.model,
        request.effort,
        request.instructions,
        request.content,
        request.schema(),
        request.max_tokens,
        repetition,
    ]
    # Only where there is one, so that the keys of earlier runs stay.
    if request.image is not None:
        parts.append(hashlib.sha256(request.image).hexdigest())
    return hashlib.sha256(json.dumps(parts).encode()).hexdigest()


def status_of(reply: Reply, request: Request) -> Status:
    if reply.status != "ok":
        return reply.status
    try:
        _ = request.answer.model_validate_json(reply.text)
    except ValidationError:
        return "malformed"
    return "ok"


class Session:
    def __init__(
        self,
        model: Model,
        directory: Path,
        bound: float,
        *,
        clock: Callable[[], float] = time.monotonic,
        pause: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.bound: float = bound
        self.stopped: bool = False
        # What the service said to a request that it rejected.
        self.rejected: str = ""
        self.spent: float = 0.0
        self.rows: dict[str, Row] = {}
        self._model: Model = model
        self._clock: Callable[[], float] = clock
        self._pause: Callable[[float], Awaitable[None]] = pause
        self._reserved: float = 0.0
        self._free: asyncio.Semaphore = asyncio.Semaphore(AT_ONCE)
        self._locks: dict[str, asyncio.Lock] = {}
        self._asked: set[str] = set()
        directory.mkdir(parents=True, exist_ok=True)
        self._journal: Path = directory / JOURNAL
        if self._journal.exists():
            # Not `splitlines`: an answer can hold a separator of Unicode.
            for line in filter(None, self._journal.read_text(encoding="utf-8").split("\n")):
                row = Row.model_validate_json(line)
                self.rows[row.key] = row
                self.spent += row.cost

    async def ask(self, label: str, request: Request, repetition: int = 1) -> Row:
        key = key_of(request, repetition)
        async with self._locks.setdefault(key, asyncio.Lock()):
            held = self.rows.get(key)
            if held and (key in self._asked or self._keeps(held)):
                return held
            async with self._free:
                return await self._send(key, label, request)

    def _keeps(self, row: Row) -> bool:
        """Whether a run that continues takes the answer of before.

        What a candidate answers is its behaviour, broken or not. The judge is
        asked until it answers.
        """
        if row.model == JUDGE:
            return row.status == "ok"
        return row.status not in NO_ANSWER

    async def _send(self, key: str, label: str, request: Request) -> Row:
        highest = highest_cost(request)
        if self.stopped or self.spent + self._reserved + highest > self.bound:
            self.stopped = True
            raise BoundReachedError
        self._reserved += highest
        reply, seconds = await self._answered(request)
        self._reserved -= highest
        if reply.status == "rejected":
            self.stopped = True
            self.rejected = reply.stop_reason
        charged = (
            highest
            if reply.status == "timed_out"
            else cost(request.model, reply.input_tokens, reply.output_tokens)
        )
        row = Row(
            key=key,
            label=label,
            model=request.model,
            status=status_of(reply, request),
            served_model=reply.served_model,
            stop_reason=reply.stop_reason,
            text=reply.text,
            input_tokens=reply.input_tokens,
            output_tokens=reply.output_tokens,
            cost=charged,
            seconds=seconds,
        )
        self.spent += charged
        self.rows[key] = row
        self._asked.add(key)
        with self._journal.open("a", encoding="utf-8") as journal:
            _ = journal.write(row.model_dump_json() + "\n")
        return row

    async def _answered(self, request: Request) -> tuple[Reply, float]:
        """Send until the service takes the request; the time is that of the last one."""
        pauses = iter(PAUSES)
        while True:
            started = self._clock()
            reply = await self._model.ask(request)
            seconds = self._clock() - started
            pause = next(pauses, None) if reply.status == "service_error" else None
            if pause is None:
                return reply, seconds
            await self._pause(pause)

    def failures(self) -> list[Row]:
        return [row for row in self.rows.values() if row.status != "ok"]
