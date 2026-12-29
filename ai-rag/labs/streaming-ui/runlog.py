"""A run is a durable, append-only event log. Connections are just readers of it.

This is the whole idea of chapter 32 §5: the producer writes to the log and never
touches a socket; a client that drops reconnects with the last sequence number it
saw. In production the list becomes a Redis stream or a table; the contract stays.
"""

from __future__ import annotations

import threading
import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

TERMINAL = frozenset({"run.finished", "run.cancelled", "run.error"})


@dataclass(frozen=True)
class Event:
    seq: int
    type: str
    data: dict


@dataclass
class Run:
    owner: str
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    _events: list[Event] = field(default_factory=list)
    _changed: threading.Condition = field(default_factory=threading.Condition)
    _cancel: threading.Event = field(default_factory=threading.Event)

    @property
    def done(self) -> bool:
        return bool(self._events) and self._events[-1].type in TERMINAL

    def append(self, type_: str, data: dict | None = None) -> None:
        """Append one event. Nothing may follow a terminal event."""
        with self._changed:
            if self.done:
                raise RuntimeError("run already ended")
            self._events.append(Event(len(self._events) + 1, type_, data or {}))
            self._changed.notify_all()

    def read_after(self, seq: int, timeout: float) -> list[Event]:
        """Events with a sequence number above `seq`; waits up to `timeout` for one."""
        with self._changed:
            self._changed.wait_for(lambda: len(self._events) > seq or self.done, timeout)
            return self._events[max(seq, 0):]

    def cancel(self) -> None:
        """Ask the producer to stop. Idempotent. Not the same as a disconnect."""
        self._cancel.set()

    def pause(self, seconds: float) -> bool:
        """Sleep between steps; returns True as soon as the run is cancelled."""
        return self._cancel.wait(seconds)


Step = tuple[str, dict]


def produce(run: Run, script: Iterable[Step], delay: float) -> None:
    """Play a scripted "model" into the log. Always ends with exactly one terminal event."""
    try:
        run.append("run.started")
        for type_, data in script:
            if run.pause(delay):
                run.append("run.cancelled")
                return
            run.append(type_, data)
        run.append("run.finished")
    except Exception:  # noqa: BLE001 - the client must see an ending, never the details
        if not run.done:
            run.append("run.error", {"message": "The run failed."})


class RunStore:
    """In-memory store. A run is only visible to the session that created it."""

    def __init__(self, script: Callable[[], Iterable[Step]], delay: float) -> None:
        self._script, self._delay = script, delay
        self._runs: dict[str, Run] = {}

    def start(self, owner: str) -> Run:
        run = Run(owner)
        self._runs[run.id] = run
        threading.Thread(target=produce, args=(run, self._script(), self._delay), daemon=True).start()
        return run

    def get(self, run_id: str, owner: str) -> Run | None:
        run = self._runs.get(run_id)
        return run if run and run.owner == owner else None
