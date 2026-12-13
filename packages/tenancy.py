"""Bind database and vault paths to the authenticated account, including worker threads."""

import os
from contextlib import contextmanager
from contextvars import ContextVar
from uuid import UUID

current = ContextVar("workspace", default=None)


def hosted():
    return os.getenv("OPENTUBE_ACCOUNTS") == "1"


def scoped(base):
    key = current.get()
    if not hosted():
        return base
    if not key:
        raise RuntimeError("Missing workspace")
    return base / "workspaces" / UUID(key).hex


@contextmanager
def workspace(key):
    token = current.set(key)
    try:
        yield
    finally:
        current.reset(token)
