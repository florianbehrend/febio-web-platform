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
    """Stands in for the identity lookups, the session, ``transfer_setups`` and
    ``transfer_materials``."""

    def __init__(
        self, monkeypatch: pytest.MonkeyPatch, moved: int = 5, materials_moved: int = 3
    ) -> None:
        self.moved = moved
        self.materials_moved = materials_moved
        self.calls: list[tuple[uuid.UUID, OwnerSource]] = []
        self.material_calls: list[tuple[uuid.UUID, OwnerSource]] = []
        self.material_ids: set[uuid.UUID] = set()
        self.predefined_ids: set[uuid.UUID] = set()
        # Accounts deactivated after the lookup, before the transfer's transaction.
        self.deactivated_meanwhile: set[uuid.UUID] = set()
        monkeypatch.setattr(ownership.identity, "find_account", self.find_account)
        monkeypatch.setattr(ownership.identity, "account_is_active", self.account_is_active)
        monkeypatch.setattr(ownership.identity, "display_names", self.display_names)
        monkeypatch.setattr(ownership.simulation_setup, "transfer_setups", self.transfer)
        monkeypatch.setattr(ownership.materials, "transfer_materials", self.transfer_materials)
        monkeypatch.setattr(ownership, "session_scope", self.session_scope)
        # Spec 013: the command reads the item before the transfer and records the transfer.
        self.recorded: list[dict[str, Any]] = []
        monkeypatch.setattr(ownership.simulation_setup, "setup_owner_state", self.no_item)
        monkeypatch.setattr(ownership.materials, "material_owner_state", self.no_item)
        monkeypatch.setattr(ownership, "_record", self.record)

    @staticmethod
    def no_item(**_: object) -> None:
        return None

    def record(
        self, session: object, source: OwnerSource, item: object, target: uuid.UUID, **counts: int
    ) -> None:
        self.recorded.append({"source": source, "target": target, **counts})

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

    def transfer_materials(self, *, session: object, to: uuid.UUID, source: OwnerSource) -> int:
        self.material_calls.append((to, source))
        if isinstance(source, SingleItem):
            if source.item_id in self.predefined_ids:
                raise materials.MaterialReadOnly(
                    "Steel is a predefined material and cannot have an owner."
                )
            return int(source.item_id in self.material_ids)
        return self.materials_moved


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
    ("argv", "source", "counts"),
    [
        (["--unowned"], Unowned(), (3, 5)),
        (["--unowned", "--only", "setups"], Unowned(), (0, 5)),
        (["--unowned", "--only", "materials"], Unowned(), (3, 0)),
        (["--from", "old@example.com"], FromAccount(OLD.account_id), (3, 5)),
    ],
    ids=["unowned", "unowned-setups", "unowned-materials", "from-deactivated"],
)
def test_req_ow_041_done_reports_counts_and_exits_0(
    argv: list[str],
    source: OwnerSource,
    counts: tuple[int, int],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db = FakeDatabase(monkeypatch)
    assert _run(["--to", "Bert@Example.com ", *argv]) == 0
    captured = capsys.readouterr()
    assert captured.out == (f"Transferred {counts[0]} materials and {counts[1]} setups to Bert.\n")
    # --only limits which modules are asked at all (REQ-OW-040, acceptance scenario 4.4).
    assert db.calls == ([(BERT.account_id, source)] if counts[1] else [])
    assert db.material_calls == ([(BERT.account_id, source)] if counts[0] else [])


def test_req_ow_040_item_that_is_a_setup_moves_no_material(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = FakeDatabase(monkeypatch, moved=1)
    assert _run(["--to", "bert@example.com", "--item", str(ITEM)]) == 0
    assert capsys.readouterr().out == "Transferred 0 materials and 1 setup to Bert.\n"
    assert db.calls == [(BERT.account_id, SingleItem(ITEM))]
    assert db.material_calls == []


def test_req_ow_040_item_that_is_a_material_moves_it(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = FakeDatabase(monkeypatch, moved=0)
    db.material_ids.add(ITEM)
    assert _run(["--to", "bert@example.com", "--item", str(ITEM)]) == 0
    assert capsys.readouterr().out == "Transferred 1 material and 0 setups to Bert.\n"
    assert db.material_calls == [(BERT.account_id, SingleItem(ITEM))]


def test_req_ow_043_predefined_material_by_id_changes_nothing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = FakeDatabase(monkeypatch, moved=0)
    db.predefined_ids.add(ITEM)
    assert _run(["--to", "bert@example.com", "--item", str(ITEM)]) == 1
    err = capsys.readouterr().err
    assert _messages(err) == (
        "Steel is a predefined material and cannot have an owner. Nothing was changed.\n"
    )
    (event,) = [e for e in _events(err) if e["event"] == "ownership_transferred"]
    assert (event["outcome"], event["materials"], event["setups"]) == ("item_predefined", 0, 0)


def test_req_ow_041_nothing_matched_is_still_done(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    FakeDatabase(monkeypatch, moved=0, materials_moved=0)
    assert _run(["--to", "anna@example.com", "--unowned"]) == 0
    assert capsys.readouterr().out == "Transferred 0 materials and 0 setups to Anna.\n"


def test_req_ad_065_a_transfer_is_recorded_once_and_a_refused_one_is_not(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = FakeDatabase(monkeypatch, moved=2, materials_moved=1)

    assert _run(["--to", "anna@example.com", "--from", "old@example.com"]) == 0
    assert _run(["--to", "old@example.com", "--unowned"]) == 1  # deactivated target

    assert db.recorded == [
        {
            "source": FromAccount(OLD.account_id),
            "target": ANNA.account_id,
            "setups": 2,
            "materials": 1,
        }
    ]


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
    ],
    ids=["to-missing", "to-deactivated", "from-missing", "item-missing"],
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
        "materials": 3,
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
    ],
    ids=["target-missing", "target-inactive", "source-missing"],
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
    assert (db.calls, db.material_calls) == ([], [])
    err = capsys.readouterr().err
    assert "is deactivated" in _messages(err)
    (event,) = [e for e in _events(err) if e["event"] == "ownership_transferred"]
    assert event["outcome"] == "target_inactive"
