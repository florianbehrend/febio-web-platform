"""Worker queues and worker facts (spec 008 research R10, contracts/jobs-module.md).

A worker service consumes one queue and is named ``<name>@<host>``: ``default@`` for the
default queue, ``<queue>@`` for any other (``solver@``). ``check_workers`` asks every worker
for its facts with one broadcast and groups the answers by that name prefix, so ``/health``
can show each worker service separately (REQ-SR-050) and the solver version (REQ-SR-054).
"""

from collections.abc import Collection, Mapping
from typing import Any

from celery.worker.control import inspect_command

from febio_platform.core.health import ComponentStatus
from febio_platform.jobs.internal.celery_app import celery_app

#: Celery's default queue; jobs of a type registered without ``queue`` go here.
DEFAULT_QUEUE = "celery"

_queues: set[str] = set()
_facts: dict[str, str] = {}


def declare_worker_queue(name: str) -> None:
    """Record a queue that a worker service consumes, so ``check_workers`` reports it."""
    if not name:
        raise ValueError("queue name must not be empty")
    if name != DEFAULT_QUEUE:
        _queues.add(name)


def set_worker_facts(facts: Mapping[str, str]) -> None:
    """Store facts this worker process reports through the ``worker_facts`` command."""
    _facts.clear()
    _facts.update(facts)


def worker_facts_reply() -> dict[str, Any]:
    """The answer of this worker to ``worker_facts``."""
    return {"facts": dict(_facts)}


@inspect_command()  # type: ignore[untyped-decorator]
def worker_facts(state: object) -> dict[str, Any]:
    """Celery inspect command: ``celery inspect worker_facts`` (also the container healthcheck)."""
    return worker_facts_reply()


class _AllAnswered(Exception):
    """Raised from the reply callback to end the broadcast early."""


def broadcast_worker_facts(timeout: float, queues: Collection[str]) -> list[dict[str, Any]]:
    """Ask all workers for their facts; stop once a worker of every queue has answered.

    Celery's ``limit`` counts replies, not queues: two default workers answering first would
    end the broadcast before the solver worker answers (review of #145). The callback
    therefore tracks which queues have answered and ends the collection by raising, which
    kombu's reply loop lets through after closing its consumer. Without all answers, the
    broadcast ends once no reply arrives for ``timeout`` seconds.
    """
    replies: list[dict[str, Any]] = []
    missing = set(queues)

    def on_reply(reply: dict[str, Any]) -> None:
        replies.append(reply)
        for node_name in reply:
            missing.discard(_queue_of(node_name))
        if not missing:
            raise _AllAnswered

    try:
        celery_app.control.broadcast("worker_facts", reply=True, timeout=timeout, callback=on_reply)
    except _AllAnswered:
        pass
    return replies


def _component(queue: str) -> str:
    return "worker" if queue == DEFAULT_QUEUE else f"{queue}_worker"


def _queue_of(node_name: str) -> str:
    prefix = node_name.partition("@")[0]
    return prefix if prefix in _queues else DEFAULT_QUEUE


def check_workers(timeout_s: float) -> dict[str, ComponentStatus]:
    """Health probe per worker service (REQ-BF-014, REQ-SR-050 to REQ-SR-052; informational).

    One entry per queue: ``worker`` for the default queue, ``<queue>_worker`` for each
    declared queue. Waits for replies at most 80 % of ``timeout_s`` and stops early once a
    worker of every queue answered, so ``workers`` is 0 or 1 per component, not the number of
    workers.
    """
    queues = [DEFAULT_QUEUE, *sorted(_queues)]
    try:
        replies = broadcast_worker_facts(timeout_s * 0.8, queues)
    except Exception as exc:
        down = ComponentStatus(status="unavailable", detail=type(exc).__name__, workers=0)
        return {_component(q): down for q in queues}
    answered: dict[str, dict[str, Any]] = {}
    for reply in replies:
        for node_name, body in reply.items():
            answered.setdefault(_queue_of(node_name), body if isinstance(body, dict) else {})
    result: dict[str, ComponentStatus] = {}
    for queue in queues:
        body = answered.get(queue)
        if body is None:
            result[_component(queue)] = ComponentStatus(
                status="unavailable", detail="no worker answered", workers=0
            )
            continue
        facts = body.get("facts") or {}
        result[_component(queue)] = ComponentStatus(
            status="ok", workers=1, version=facts.get("solver_version")
        )
    return result


def reset_for_tests() -> None:
    """Forget declared queues and facts (tests only)."""
    _queues.clear()
    _facts.clear()
