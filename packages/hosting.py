"""Ports for an optional managed host. The Community API stays single-user."""

import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Literal, Protocol
from uuid import UUID

from apps.api.storage import copy_database


@dataclass(frozen=True)
class Principal:
    user: UUID
    workspace: UUID


class Memberships(Protocol):
    def role(self, principal: Principal) -> Literal["owner", "editor", "viewer"] | None: ...


class Subscriptions(Protocol):
    def active(self, workspace: UUID) -> bool: ...


class ObjectStore(Protocol):
    def put(self, workspace: UUID, key: UUID, content: bytes) -> None: ...
    def get(self, workspace: UUID, key: UUID) -> bytes: ...


class ManagedQueue(Protocol):
    def enqueue(self, workspace: UUID, run_id: UUID, scheduled: int) -> None: ...


class ManagedMail(Protocol):
    def deliver(self, principal: Principal, report: UUID, delivery: UUID) -> str: ...


class ManagedAI(Protocol):
    def complete(self, principal: Principal, model: str, prompt: str) -> str: ...


@dataclass
class Cost:
    unit: str
    quantity: Decimal
    price: Decimal


def estimate(rows: list[Cost], users: int) -> Decimal:
    if users <= 0 or any(c.quantity < 0 or c.price < 0 for c in rows):
        raise ValueError()
    return sum((c.quantity * c.price for c in rows), Decimal(0)) / users


class WorkspaceStorage:
    """Local contract implementation for testing separately provisioned workspaces."""

    def __init__(self, root: Path, members: Memberships, plans: Subscriptions):
        self.root = root
        self.members = members
        self.plans = plans

    def authorize(self, p: Principal, owner=False):
        role = self.members.role(p)
        if (
            role not in ("owner", "viewer", "editor")
            or owner
            and role != "owner"
            or not self.plans.active(p.workspace)
        ):
            raise PermissionError()
        return role

    @contextmanager
    def connect(self, p: Principal):
        role = self.authorize(p)
        path = self.root / p.workspace.hex / "opentube.db"
        uri = path.as_uri() + ("?mode=ro" if role == "viewer" else "?mode=rw")
        db = sqlite3.connect(uri, uri=True)
        try:
            with db:
                yield db
        finally:
            db.close()

    def backup(self, p: Principal, key: UUID):
        self.authorize(p, owner=True)
        src = self.root / p.workspace.hex / "opentube.db"
        copy_database(src, self.root / "backups" / p.workspace.hex / key.hex)

    def restore(self, p: Principal, key: UUID):
        self.authorize(p, owner=True)
        copy_database(
            self.root / "backups" / p.workspace.hex / key.hex,
            self.root / p.workspace.hex / "opentube.db",
        )
