"""US4 ownership transfer command: arguments, messages and exit codes without a database
(specs/006-resource-ownership/contracts/ownership-cli.md, REQ-OW-040 to REQ-OW-042,
REQ-OW-052)."""

import json
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from sqlalchemy.exc import OperationalError

from febio_platform import identity, materials
from febio_platform.app import ownership
from febio_platform.core.ownership import FromAccount, OwnerSource, SingleItem, Unowned

ANNA = identity.AccountRef(account_id=uuid.uuid4(), is_active=True)
BERT = identity.AccountRef(account_id=uuid.uuid4(), is_active=True)
OLD = identity.AccountRef(account_id=uuid.uuid4(), is_active=False)
ACCOUNTS = {"anna@example.com": ANNA, "bert@example.com": BERT, "old@example.com": OLD}
ITEM = uuid.uuid4()


class FakeDatabase:
    """Stands in for the identity lookups, the session and ``transfer_setups``."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, moved: int = 5) -> None:
        self.moved = moved
        self.calls: list[tuple[uuid.UUID, OwnerSource]] = []
        self.material_ids: set[uuid.UUID] = set()
        # Accounts deactivated after the lookup, before the transfer's transaction.
        self.deactivated_meanwhile: set[uuid.UUID] = set()
        monkeypatch.setattr(ownership.identity, "find_account", self.find_account)
        monkeypatch.setattr(ownership.identity, "account_is_active", self.account_is_active)
        monkeypatch.setattr(ownership.identity, "display_names", self.display_names)
        monkeypatch.setattr(ownership.simulation_setup, "transfer_setups", self.transfer)
        monkeypatch.setattr(ownership.materials, "get_material", self.get_material)
        monkeypatch.setattr(ownership, "session_scope", self.session_scope)

    @staticmethod
    def find_account(sign_in_name: str) -> identity.AccountRef:
        name = sign_in_name.strip().casefold()
        if name not in ACCOUNTS:
            raise identity.AccountNotFound(name)
        return ACCOUNTS[name]

    @staticmethod
    def display_names(account_ids: Any) -> dict[uuid.UUID, str]:
        names = {ANNA.account_id: "Anna", BERT.account_id: "Bert", OLD.account_id: "Old"}
        return {i: names[i] for i in account_ids}

    @staticmethod
    @contextmanager
    def session_scope() -> Iterator[object]:
        yield object()

    def account_is_active(self, *, session: object, account_id: uuid.UUID) -> bool:
        if account_id in self.deactivated_meanwhile:
            return False
        return any(a.account_id == account_id and a.is_active for a in ACCOUNTS.values())

    def transfer(self, *, session: object, to: uuid.UUID, source: OwnerSource) -> int:
        self.calls.append((to, source))
        return self.moved

    def get_material(self, material_id: uuid.UUID) -> object:
        if material_id not in self.material_ids:
            raise materials.MaterialNotFound(str(material_id))
        return object()


def _run(argv: list[str]) -> int:
    return ownership.main(["transfer", *argv])


def _events(stderr: str) -> list[dict[str, Any]]:
    return [json.loads(line) for line in stderr.splitlines() if line.startswith("{")]


def _messages(stderr: str) -> str:
    return "".join(line for line in stderr.splitlines(keepends=True) if not line.startswith("{"))


@pytest.mark.parametrize(
    "argv",
    [
        ["--to", "anna@example.com"],
        ["--to", "anna@example.com", "--unowned", "--from", "bert@example.com"],
        ["--to", "anna@example.com", "--unowned", "--item", str(ITEM)],
        ["--to", "anna@example.com", "--item", str(ITEM), "--only", "setups"],
        ["--to", "anna@example.com", "--item", "not-a-uuid"],
        ["--to", "anna@example.com", "--unowned", "--only", "projects"],
        ["--unowned"],
    ],
    ids=[
        "no-source",
        "two-sources",
        "unowned-and-item",
        "only-with-item",
        "bad-id",
        "bad-only",
        "no-to",
    ],
)
def test_req_ow_040_argument_errors_exit_2_and_change_nothing(
    argv: list[str], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = FakeDatabase(monkeypatch)
    assert _run(argv) == 2
    assert "usage:" in capsys.readouterr().err
    assert db.calls == []


@pytest.mark.parametrize(
    ("argv", "source"),
    [
        (["--unowned"], Unowned()),
        (["--unowned", "--only", "setups"], Unowned()),
        (["--from", "old@example.com"], FromAccount(OLD.account_id)),
        (["--item", str(ITEM)], SingleItem(ITEM)),
    ],
    ids=["unowned", "unowned-setups", "from-deactivated", "item"],
)
def test_req_ow_041_done_reports_counts_and_exits_0(
    argv: list[str],
    source: OwnerSource,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db = FakeDatabase(monkeypatch, moved=1 if "--item" in argv else 5)
    assert _run(["--to", "Bert@Example.com ", *argv]) == 0
    captured = capsys.readouterr()
    setups = "1 setup" if "--item" in argv else "5 setups"
    assert captured.out == f"Transferred 0 materials and {setups} to Bert.\n"
    assert db.calls == [(BERT.account_id, source)]


def test_req_ow_041_nothing_matched_is_still_done(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    FakeDatabase(monkeypatch, moved=0)
    assert _run(["--to", "anna@example.com", "--unowned"]) == 0
    assert capsys.readouterr().out == "Transferred 0 materials and 0 setups to Anna.\n"


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (
            ["--to", "nobody@example.com", "--unowned"],
            "No account with this sign-in name: nobody@example.com. Nothing was changed.",
        ),
        (
            ["--to", "old@example.com", "--unowned"],
            "The account old@example.com is deactivated. Reactivate it or choose another "
            "account. Nothing was changed.",
        ),
        (
            ["--to", "anna@example.com", "--from", "nobody@example.com"],
            "No account with this sign-in name: nobody@example.com. Nothing was changed.",
        ),
        (
            ["--to", "anna@example.com", "--item", str(ITEM)],
            f"No setup or material has the ID {ITEM}. Nothing was changed.",
        ),
        (
            ["--to", "anna@example.com", "--unowned", "--only", "materials"],
            "Materials get owners with a later update. Nothing was changed.",
        ),
    ],
    ids=["to-missing", "to-deactivated", "from-missing", "item-missing", "only-materials"],
)
def test_req_ow_042_refusals_exit_1_with_the_reason(
    argv: list[str],
    message: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    FakeDatabase(monkeypatch, moved=0)
    assert _run(argv) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert _messages(captured.err) == message + "\n"


def test_req_ow_042_material_item_is_left_for_pr_2(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = FakeDatabase(monkeypatch, moved=0)
    db.material_ids.add(ITEM)
    assert _run(["--to", "anna@example.com", "--item", str(ITEM)]) == 1
    message = "Materials get owners with a later update. Nothing was changed.\n"
    assert _messages(capsys.readouterr().err) == message


def test_req_ow_042_database_unreachable_exits_1(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    FakeDatabase(monkeypatch)

    def unreachable(_name: str) -> identity.AccountRef:
        raise OperationalError("SELECT 1", {}, Exception("connection refused"))

    monkeypatch.setattr(ownership.identity, "find_account", unreachable)
    assert _run(["--to", "anna@example.com", "--unowned"]) == 1
    captured = capsys.readouterr()
    assert _messages(captured.err) == "The database is unreachable. Nothing was changed.\n"
    assert _events(captured.err)[-1]["outcome"] == "database_unavailable"


def test_req_ow_052_one_event_with_ids_and_counts_and_no_names(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    FakeDatabase(monkeypatch, moved=4)
    assert _run(["--to", "bert@example.com", "--from", "old@example.com"]) == 0
    err = capsys.readouterr().err
    events = [e for e in _events(err) if e["event"] == "ownership_transferred"]
    assert len(events) == 1
    assert events[0] | {"timestamp": None} == events[0] | {
        "timestamp": None,
        "source": f"account:{OLD.account_id}",
        "target_account_id": str(BERT.account_id),
        "only": "all",
        "materials": 0,
        "setups": 4,
        "outcome": "ok",
        "level": "info",
    }
    for name in ("bert@example.com", "old@example.com", "Bert", "Old"):
        assert name not in _events_text(err)


def test_req_ow_052_refusal_is_a_warning_without_target_when_not_found(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    FakeDatabase(monkeypatch)
    assert _run(["--to", "nobody@example.com", "--unowned"]) == 1
    err = capsys.readouterr().err
    (event,) = [e for e in _events(err) if e["event"] == "ownership_transferred"]
    assert event["level"] == "warning"
    assert event["outcome"] == "target_not_found"
    assert event["source"] == "unowned"
    assert "target_account_id" not in event
    assert (event["materials"], event["setups"]) == (0, 0)
    assert "nobody@example.com" not in _events_text(err)


def _events_text(stderr: str) -> str:
    return "".join(line for line in stderr.splitlines() if line.startswith("{"))


@pytest.mark.parametrize(
    ("argv", "outcome", "source"),
    [
        (["--to", "nobody@example.com", "--from", "old@example.com"], "target_not_found", "old"),
        (["--to", "old@example.com", "--from", "anna@example.com"], "target_inactive", "anna"),
        (["--to", "anna@example.com", "--from", "nobody@example.com"], "source_not_found", None),
        (
            ["--to", "anna@example.com", "--from", "old@example.com", "--only", "materials"],
            "materials_pending",
            None,
        ),
    ],
    ids=["target-missing", "target-inactive", "source-missing", "only-materials"],
)
def test_req_ow_052_from_runs_always_log_the_source(
    argv: list[str],
    outcome: str,
    source: str | None,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    FakeDatabase(monkeypatch)
    assert _run(argv) == 1
    err = capsys.readouterr().err
    (event,) = [e for e in _events(err) if e["event"] == "ownership_transferred"]
    assert event["outcome"] == outcome
    ids = {"old": OLD.account_id, "anna": ANNA.account_id}
    assert event["source"] == (f"account:{ids[source]}" if source else "account:unknown")
    assert "nobody@example.com" not in _events_text(err)


def test_req_ow_042_target_deactivated_after_the_lookup_gets_nothing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # The target is checked again in the transfer's transaction (review of pull request 69).
    db = FakeDatabase(monkeypatch)
    db.deactivated_meanwhile.add(ANNA.account_id)
    assert _run(["--to", "anna@example.com", "--unowned"]) == 1
    assert db.calls == []
    err = capsys.readouterr().err
    assert "is deactivated" in _messages(err)
    (event,) = [e for e in _events(err) if e["event"] == "ownership_transferred"]
    assert event["outcome"] == "target_inactive"
