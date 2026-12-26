"""Pairing the two halves of one payment that sit in different accounts.

Moving money between your own accounts leaves a trace in each statement: a
charge in the account it left and a deposit in the one it reached. Imported one
after the other they look like a spend and an unrelated income, and the month's
totals count the same money twice. This module recognises the halves and folds
them into the single ``transfer`` record they really are.

A linked transfer keeps the import hash of *both* statements (``import_hash``
and ``secondary_import_hash``), so importing either file again still knows
that row was already taken care of.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sigma.db.accounts import apply_balance_change, require_account
from sigma.db.connection import connect, now, transaction
from sigma.db.errors import NotFound, ValidationError
from sigma.db.movements import balance_delta, clean_description
from sigma.db.schema import new_id
from sigma.db.transfers import _transfer_deltas, get_transfer
from sigma.services.importer.common import fold_ascii

WINDOW_DAYS = 3

# What banks write on one side of a transfer or a card payment (accents and case
# are folded away before looking).
_HINT = re.compile(
    r"\b(?:tef\b|traspasos?\b|transferencias?\b|monto cancelado\b|pago tarjeta\b"
    r"|pago tc\b|pago t cr)"
)


def has_hint(*texts: str) -> bool:
    """True if any of the texts reads like a transfer or a card payment."""
    return any(_HINT.search(fold_ascii(text or "")) for text in texts)


def _days_apart(first: str, second: str) -> int | None:
    try:
        return abs((dt.date.fromisoformat(first) - dt.date.fromisoformat(second)).days)
    except ValueError:
        return None


# --- Reading the candidates ------------------------------------------------------


def _live_movements(conn: Any) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT m.id, m.kind, m.amount, m.description, m.raw_description, m.date,"
        " m.account_id, m.review_status, m.import_hash, a.name AS account_name,"
        " a.kind AS account_kind"
        " FROM movements m JOIN accounts a ON a.id = m.account_id"
        " WHERE m.deleted_at IS NULL AND m.reconciliation_id IS NULL AND a.deleted_at IS NULL"
        # Something to be paid back is spending, never half of a transfer.
        " AND m.to_claim = 0 AND m.claim_id IS NULL"
    ).fetchall()
    return [dict(row) for row in rows]


def _open_transfers(conn: Any, *, half_linked: bool = False) -> list[dict[str, Any]]:
    """Transfers that could still receive the import hash of their other half.

    ``half_linked`` adds the ones already linked that carry a single hash: a
    payment noted by hand and then recognised in one of the two statements.
    """
    still_open = (
        "(t.linked = 0 OR t.secondary_import_hash IS NULL)" if half_linked else "t.linked = 0"
    )
    rows = conn.execute(
        "SELECT t.id, t.from_account, t.to_account, t.amount, t.description, t.date,"
        " t.review_status, t.import_hash, t.linked, f.name AS from_name, d.name AS to_name,"
        " b.account_id AS batch_account"
        " FROM transfers t"
        " JOIN accounts f ON f.id = t.from_account"
        " JOIN accounts d ON d.id = t.to_account"
        " LEFT JOIN import_batches b ON b.id = t.import_batch_id"
        f" WHERE t.deleted_at IS NULL AND {still_open}"
    ).fetchall()
    return [dict(row) for row in rows]


def _transfer_takes(transfer: dict[str, Any], account_id: str, kind: str) -> bool:
    """Could a statement row of ``kind`` on ``account_id`` be the other half of this transfer?

    The row must sit on the end the transfer leaves open — the charge on the
    origin, the deposit on the destination — and must not come from the very
    statement the transfer's own hash already belongs to: that would be a
    second, separate payment of the same amount.
    """
    end = transfer["from_account"] if kind == "expense" else transfer["to_account"]
    if end != account_id:
        return False
    return transfer["import_hash"] is None or transfer["batch_account"] != account_id


def _side(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "description": row["description"],
        "date": row["date"],
        "account_id": row["account_id"],
        "account_name": row["account_name"],
    }


# --- Suggestions for movements already in the database -----------------------------


def find_suggestions(db_path: Path) -> list[dict[str, Any]]:
    """Every pair (or movement + transfer) that looks like one payment counted twice.

    A pair needs the same exact amount, opposite signs, two different accounts
    and dates at most :data:`WINDOW_DAYS` apart; at least one of the two must
    still be waiting for review, so settled history is left alone. A hint in
    the descriptions raises it from "possible" to "high". Each movement is
    offered once, to its best partner.
    """
    with connect(db_path) as conn:
        movements = _live_movements(conn)
        transfers = _open_transfers(conn)

    expenses = [m for m in movements if m["kind"] == "expense" and m["account_kind"] != "credit"]
    incomes = [m for m in movements if m["kind"] == "income"]
    edges: list[tuple[int, int, dict[str, Any], dict[str, Any]]] = []
    for out in expenses:
        for into in incomes:
            if out["account_id"] == into["account_id"] or out["amount"] != into["amount"]:
                continue
            gap = _days_apart(out["date"], into["date"])
            if gap is None or gap > WINDOW_DAYS:
                continue
            if "to_review" not in (out["review_status"], into["review_status"]):
                continue
            score = int(has_hint(out["raw_description"], out["description"])) + int(
                has_hint(into["raw_description"], into["description"])
            )
            edges.append((-score, gap, out, into))
    edges.sort(key=lambda e: (e[0], e[1], e[2]["date"], e[2]["id"], e[3]["id"]))

    used: set[str] = set()
    found: list[dict[str, Any]] = []
    for negative_score, _gap, out, into in edges:
        if out["id"] in used or into["id"] in used:
            continue
        used.update((out["id"], into["id"]))
        found.append(
            {
                "type": "pair",
                "id": f"{out['id']}:{into['id']}",
                "amount": out["amount"],
                "date": out["date"],
                "confidence": "high" if negative_score < 0 else "possible",
                "from_account": out["account_name"],
                "to_account": into["account_name"],
                "expense": _side(out),
                "income": _side(into),
            }
        )

    found.extend(_absorbable(movements, transfers, used))
    found.sort(key=lambda item: (item["confidence"] != "high", item["date"]), reverse=False)
    return found


def _absorbable(
    movements: list[dict[str, Any]], transfers: list[dict[str, Any]], used: set[str]
) -> list[dict[str, Any]]:
    """Movements that repeat a transfer the user (or a rule) already recorded."""
    found: list[dict[str, Any]] = []
    taken: set[str] = set()
    for move in movements:
        if move["id"] in used:
            continue
        for transfer in transfers:
            if transfer["id"] in taken or transfer["amount"] != move["amount"]:
                continue
            if not _transfer_takes(transfer, move["account_id"], move["kind"]):
                continue
            gap = _days_apart(move["date"], transfer["date"])
            if gap is None or gap > WINDOW_DAYS:
                continue
            if "to_review" not in (move["review_status"], transfer["review_status"]):
                continue
            taken.add(transfer["id"])
            found.append(
                {
                    "type": "absorb",
                    "id": f"{transfer['id']}:{move['id']}",
                    "amount": move["amount"],
                    "date": transfer["date"],
                    "confidence": "high",
                    "from_account": transfer["from_name"],
                    "to_account": transfer["to_name"],
                    "transfer_id": transfer["id"],
                    "movement": _side(move),
                }
            )
            break
    return found


# --- Linking ---------------------------------------------------------------------


def _insert_transfer(
    conn: Any,
    *,
    from_id: str,
    to_id: str,
    to_kind: str,
    amount: int,
    description: str,
    notes: str,
    date: str,
    primary_hash: str | None,
    secondary_hash: str | None,
) -> str:
    transfer_id = new_id()
    conn.execute(
        "INSERT INTO transfers"
        " (id, from_account, to_account, amount, description, notes, review_status, date,"
        "  created_at, import_hash, secondary_import_hash, linked)"
        " VALUES (?, ?, ?, ?, ?, ?, 'confirmed', ?, ?, ?, ?, 1)",
        (
            transfer_id,
            from_id,
            to_id,
            amount,
            clean_description(description, required=False),
            notes,
            date,
            now(),
            primary_hash,
            secondary_hash,
        ),
    )
    from_delta, to_delta = _transfer_deltas(to_kind, amount)
    apply_balance_change(conn, from_id, from_delta)
    apply_balance_change(conn, to_id, to_delta)
    return transfer_id


def _retire_movement(conn: Any, movement: dict[str, Any]) -> None:
    """Soft-delete a movement and take its effect off the account."""
    conn.execute("UPDATE movements SET deleted_at = ? WHERE id = ?", (now(), movement["id"]))
    delta = balance_delta(movement["kind"], movement["account_kind"], movement["amount"])
    apply_balance_change(conn, movement["account_id"], -delta)


def _hashes(expense_hash: str | None, income_hash: str | None) -> tuple[str | None, str | None]:
    """The charge's hash leads; the deposit's follows. Either may be missing."""
    if expense_hash:
        return expense_hash, income_hash
    return income_hash, None


def _fetch_movement(conn: Any, movement_id: str) -> dict[str, Any]:
    row = conn.execute(
        "SELECT m.*, a.kind AS account_kind, a.name AS account_name"
        " FROM movements m JOIN accounts a ON a.id = m.account_id"
        " WHERE m.id = ? AND m.deleted_at IS NULL",
        (movement_id,),
    ).fetchone()
    if row is None:
        raise NotFound("Uno de los movimientos ya no existe.")
    movement = dict(row)
    if movement["reconciliation_id"]:
        raise ValidationError("Uno de los movimientos ya fue conciliado y no se puede vincular.")
    if movement["to_claim"] or movement["claim_id"]:
        raise ValidationError(
            f"'{movement['description']}' está en una rendición o por rendir, así que no se puede "
            "vincular como traspaso. Quítale esa marca primero."
        )
    return movement


def link_movements(db_path: Path, expense_id: str, income_id: str) -> dict[str, Any]:
    """Fold a charge and a deposit into one transfer, balances untouched.

    Each movement already moved its account's balance by exactly what the
    transfer will, so undoing the two and applying the transfer nets to zero.
    """
    with transaction(db_path) as conn:
        out = _fetch_movement(conn, expense_id)
        into = _fetch_movement(conn, income_id)
        if out["kind"] != "expense" or into["kind"] != "income":
            raise ValidationError("Vincula un gasto con un ingreso.")
        if out["account_id"] == into["account_id"]:
            raise ValidationError("Los dos movimientos están en la misma cuenta.")
        if out["amount"] != into["amount"]:
            raise ValidationError(
                f"Los montos no coinciden ({out['amount']} y {into['amount']}); "
                "un traspaso mueve el mismo monto en ambos lados."
            )
        if out["account_kind"] == "credit":
            raise ValidationError("No se puede transferir desde una tarjeta de crédito.")

        primary, secondary = _hashes(out["import_hash"], into["import_hash"])
        _retire_movement(conn, out)
        _retire_movement(conn, into)
        transfer_id = _insert_transfer(
            conn,
            from_id=out["account_id"],
            to_id=into["account_id"],
            to_kind=into["account_kind"],
            amount=out["amount"],
            description=out["description"],
            notes="\n".join(note for note in (out["notes"], into["notes"]) if note),
            date=out["date"],
            primary_hash=primary,
            secondary_hash=secondary,
        )
    return get_transfer(db_path, transfer_id)


def absorb_movement(db_path: Path, transfer_id: str, movement_id: str) -> dict[str, Any]:
    """Drop a movement that repeats a transfer, keeping its import hash on the transfer."""
    with transaction(db_path) as conn:
        transfer = conn.execute(
            "SELECT * FROM transfers WHERE id = ? AND deleted_at IS NULL", (transfer_id,)
        ).fetchone()
        if transfer is None:
            raise NotFound("El traspaso ya no existe.")
        if transfer["linked"]:
            raise ValidationError("Ese traspaso ya está vinculado con otro movimiento.")
        movement = _fetch_movement(conn, movement_id)
        end = transfer["from_account"] if movement["kind"] == "expense" else transfer["to_account"]
        if movement["account_id"] != end or movement["amount"] != transfer["amount"]:
            raise ValidationError("Ese movimiento no corresponde a ese traspaso.")

        _retire_movement(conn, movement)
        primary, secondary = (
            (transfer["import_hash"], movement["import_hash"])
            if transfer["import_hash"]
            else (movement["import_hash"], None)
        )
        conn.execute(
            "UPDATE transfers SET import_hash = ?, secondary_import_hash = ?, linked = 1,"
            " review_status = 'confirmed' WHERE id = ?",
            (primary, secondary, transfer_id),
        )
    return get_transfer(db_path, transfer_id)


def unlink_transfer(db_path: Path, transfer_id: str) -> dict[str, str]:
    """Undo a link: the transfer becomes the charge and the deposit it came from."""
    transfer = get_transfer(db_path, transfer_id)
    if not transfer["linked"]:
        raise ValidationError("Este traspaso no se creó vinculando dos movimientos.")

    source = require_account(db_path, transfer["from_account"], active=False)
    target = require_account(db_path, transfer["to_account"], active=False)
    label = clean_description(
        transfer["description"] or f"Traspaso a {target['name']}", required=False
    )
    stamp = now()
    ids = {"expense_id": new_id(), "income_id": new_id()}

    with transaction(db_path) as conn:
        conn.execute("UPDATE transfers SET deleted_at = ? WHERE id = ?", (stamp, transfer_id))
        from_delta, to_delta = _transfer_deltas(target["kind"], transfer["amount"])
        apply_balance_change(conn, source["id"], -from_delta)
        apply_balance_change(conn, target["id"], -to_delta)

        for kind, account, key, digest in (
            ("expense", source, "expense_id", transfer["import_hash"]),
            ("income", target, "income_id", transfer["secondary_import_hash"]),
        ):
            conn.execute(
                "INSERT INTO movements"
                " (id, kind, amount, description, raw_description, account_id, date, pending,"
                "  review_status, notes, created_at, import_hash)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, 1, 'to_review', ?, ?, ?)",
                (
                    ids[key],
                    kind,
                    transfer["amount"],
                    label,
                    label,
                    account["id"],
                    transfer["date"],
                    transfer["notes"],
                    stamp,
                    digest,
                ),
            )
            apply_balance_change(
                conn, account["id"], balance_delta(kind, account["kind"], transfer["amount"])
            )
    return ids


# --- The other half of a row that is about to be imported ----------------------------


@dataclass(slots=True)
class CounterpartIndex:
    """What an import preview compares each statement row against.

    Built once per preview for the account the statement is going into. Each
    record found is handed out once, so two identical rows cannot claim the
    same counterpart.
    """

    account: dict[str, Any]
    movements: list[dict[str, Any]]
    transfers: list[dict[str, Any]]
    used: set[str]

    @classmethod
    def load(cls, db_path: Path, account: dict[str, Any]) -> CounterpartIndex:
        with connect(db_path) as conn:
            movements = [m for m in _live_movements(conn) if m["account_id"] != account["id"]]
            transfers = _open_transfers(conn, half_linked=True)
        return cls(account, movements, transfers, set())

    def find(
        self,
        *,
        kind: str,
        amount: int,
        date: str,
        text: str,
        card_payment: bool = False,
        own_hashes: frozenset[str] = frozenset(),
    ) -> dict[str, Any] | None:
        """The best existing record that is the other half of this statement row.

        A transfer already recorded from the other statement wins over a loose
        movement: it is the same payment, only waiting for this row's hash.

        Card payments also look at half-linked transfers, since they are recorded
        by default and would otherwise count twice. ``own_hashes`` are those of the
        statement being read: a transfer holding one of them already has this side.
        """
        if kind == "expense" and self.account["kind"] == "credit":
            return None  # money cannot leave a card as a transfer

        hinted = card_payment or has_hint(text)
        best: tuple[int, int, dict[str, Any]] | None = None

        for transfer in self.transfers:
            if transfer["id"] in self.used or transfer["amount"] != amount:
                continue
            if transfer["linked"] and (
                not card_payment or transfer["import_hash"] in own_hashes
            ):
                continue
            if not _transfer_takes(transfer, self.account["id"], kind):
                continue
            gap = _days_apart(date, transfer["date"])
            if gap is not None and gap <= WINDOW_DAYS and (best is None or gap < best[1]):
                best = (0, gap, self._as_transfer(transfer))

        if best is None:
            for move in self.movements:
                if move["id"] in self.used or move["amount"] != amount or move["kind"] == kind:
                    continue
                if kind == "income" and move["account_kind"] == "credit":
                    continue  # the charge would have left a card
                gap = _days_apart(date, move["date"])
                if gap is None or gap > WINDOW_DAYS or (best is not None and gap >= best[1]):
                    continue
                confident = hinted or has_hint(move["raw_description"], move["description"])
                best = (1, gap, self._as_movement(move, kind, confident))

        if best is None:
            return None
        self.used.add(best[2]["id"])
        return best[2]

    def _as_transfer(self, transfer: dict[str, Any]) -> dict[str, Any]:
        return {
            "type": "transfer",
            "id": transfer["id"],
            "description": transfer["description"],
            "date": transfer["date"],
            "confidence": "high",
            "from_account": transfer["from_name"],
            "to_account": transfer["to_name"],
        }

    def _as_movement(self, move: dict[str, Any], kind: str, confident: bool) -> dict[str, Any]:
        mine, theirs = self.account["name"], move["account_name"]
        return {
            "type": "movement",
            "id": move["id"],
            "description": move["description"],
            "date": move["date"],
            "confidence": "high" if confident else "possible",
            "from_account": mine if kind == "expense" else theirs,
            "to_account": theirs if kind == "expense" else mine,
        }


def link_row(
    conn: Any,
    *,
    account: dict[str, Any],
    kind: str,
    amount: int,
    date: str,
    description: str,
    import_hash: str,
    counterpart_type: str,
    counterpart_id: str,
) -> bool:
    """Take a statement row as the other half of an existing record, inside the
    import's transaction. Returns False when the record is no longer a fit (it
    changed since the preview), so the caller can import the row normally.

    Nothing is created for the row itself: its hash goes onto the transfer.
    """
    if counterpart_type == "transfer":
        row = conn.execute(
            "SELECT t.*, b.account_id AS batch_account FROM transfers t"
            " LEFT JOIN import_batches b ON b.id = t.import_batch_id"
            " WHERE t.id = ? AND t.deleted_at IS NULL"
            " AND (t.linked = 0 OR t.secondary_import_hash IS NULL)",
            (counterpart_id,),
        ).fetchone()
        if row is None or row["amount"] != amount or not _transfer_takes(
            dict(row), account["id"], kind
        ):
            return False
        primary, secondary = (
            (row["import_hash"], import_hash) if row["import_hash"] else (import_hash, None)
        )
        conn.execute(
            "UPDATE transfers SET import_hash = ?, secondary_import_hash = ?, linked = 1"
            " WHERE id = ?",
            (primary, secondary, counterpart_id),
        )
        return True

    row = conn.execute(
        "SELECT m.*, a.kind AS account_kind FROM movements m"
        " JOIN accounts a ON a.id = m.account_id"
        " WHERE m.id = ? AND m.deleted_at IS NULL AND m.reconciliation_id IS NULL"
        " AND m.to_claim = 0 AND m.claim_id IS NULL",
        (counterpart_id,),
    ).fetchone()
    if (
        row is None
        or row["amount"] != amount
        or row["kind"] == kind
        or row["account_id"] == account["id"]
    ):
        return False

    other = dict(row)
    if kind == "expense":
        origin, destination = account, {"id": other["account_id"], "kind": other["account_kind"]}
        primary, secondary = _hashes(import_hash, other["import_hash"])
    else:
        origin, destination = {"id": other["account_id"], "kind": other["account_kind"]}, account
        primary, secondary = _hashes(other["import_hash"], import_hash)
    if origin["kind"] == "credit":
        return False

    _retire_movement(conn, other)
    _insert_transfer(
        conn,
        from_id=origin["id"],
        to_id=destination["id"],
        to_kind=destination["kind"],
        amount=amount,
        description=description if kind == "expense" else other["description"],
        notes=other["notes"],
        date=date if kind == "expense" else other["date"],
        primary_hash=primary,
        secondary_hash=secondary,
    )
    return True
