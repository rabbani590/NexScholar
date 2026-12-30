"""Short database sessions of their own, for work that outlives or runs beside a request."""

from __future__ import annotations

from app import db


def session_scope():
    return db.SessionLocal()
