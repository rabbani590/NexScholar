"""Operator commands.

python -m app.cli create-admin --email you@example.org --name "Your Name"

The password is asked for, or read from the ADMIN_PASSWORD variable. The administrator must turn on
two-step sign-in after the first login before the admin area opens.
"""

import argparse
import asyncio
import getpass
import os
import sys

from pydantic import TypeAdapter

from app.db import SessionLocal, engine
from app.models import User
from app.modules.auth.schemas import Email, Password
from app.modules.auth.service import by_email, close_sessions
from app.security import audit, hash_password


async def create_admin(address: str, name: str, password: str) -> str:
    address = TypeAdapter(Email).validate_python(address)
    password = TypeAdapter(Password).validate_python(password)
    async with SessionLocal() as session:
        user = await by_email(session, address)
        created = user is None
        if created:
            user = User(email=address, name=name)
            session.add(user)
        user.role, user.email_verified, user.is_active = "admin", True, True
        user.password_hash = await hash_password(password)
        await session.flush()
        await close_sessions(session, user.id)
        await audit(session, None, "admin.created", user.id, {"via": "cli"})
        await session.commit()
    await engine.dispose()
    return "created" if created else "updated to administrator"


def main() -> None:
    parser = argparse.ArgumentParser(prog="app.cli")
    command = parser.add_subparsers(dest="command", required=True).add_parser("create-admin")
    command.add_argument("--email", required=True)
    command.add_argument("--name", default="Administrator")
    args = parser.parse_args()
    password = os.environ.get("ADMIN_PASSWORD") or getpass.getpass("Password (10 or more characters): ")
    print(f"{args.email}: {asyncio.run(create_admin(args.email, args.name, password))}")


if __name__ == "__main__":
    sys.exit(main())
