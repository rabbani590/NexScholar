"""Operator commands, for someone with access to the server.

python -m app.cli create-admin --super --email you@example.org --name "Your Name"
python -m app.cli create-admin --email colleague@example.org
python -m app.cli reset-mfa --email you@example.org --reason "Lost phone and recovery codes"

There is no default password: a new account's password is typed in, or read from the ADMIN_PASSWORD
variable. An existing account keeps its password unless --set-password is given. Administrators must turn
on two-step sign-in after the first login before the admin area opens.
"""

import argparse
import asyncio
import getpass
import os
import sys

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import select

from app.db import SessionLocal, engine
from app.errors import AppError
from app.models import User
from app.modules.auth import service
from app.modules.auth.schemas import Email, Password
from app.security import audit, hash_password


def ask_password() -> str:
    given = os.environ.get("ADMIN_PASSWORD")
    if not given:
        given = getpass.getpass("New password (10 or more characters): ")
        if getpass.getpass("Repeat it: ") != given:
            raise SystemExit("The passwords differ. Nothing was changed.")
    try:
        return TypeAdapter(Password).validate_python(given)
    except ValidationError:
        raise SystemExit("The password must have 10 to 128 characters. Nothing was changed.") from None


async def create_admin(address: str, name: str, super_admin: bool = False, set_password: bool = False) -> str:
    try:
        address = TypeAdapter(Email).validate_python(address)
    except ValidationError:
        raise SystemExit("This is not a valid email address.") from None
    async with SessionLocal() as session:
        first = await session.scalar(select(User.id).where(User.is_super_admin).limit(1)) is None
        if first and not super_admin:
            raise SystemExit("There is no super administrator yet. Create one first with --super.")
        user = await service.by_email(session, address)
        created = user is None
        if created:
            user = User(email=address, name=name)
            session.add(user)
        if created or set_password or not (user.password_hash and user.email_verified):
            user.password_hash = await hash_password(ask_password())
        user.role, user.email_verified, user.is_active = "admin", True, True
        user.is_super_admin = user.is_super_admin or super_admin
        await session.flush()
        await service.close_sessions(session, user.id)
        await audit(session, None, "admin.created" if created else "admin.promoted", user.id,
                    {"via": "command line", "super": user.is_super_admin})
        await session.commit()
        level = "super administrator" if user.is_super_admin else "administrator"
        return f"{'new' if created else 'existing'} account, now {level}"


async def reset_mfa(address: str, reason: str) -> str:
    async with SessionLocal() as session:
        user = await service.by_email(session, address.strip().lower())
        if user is None:
            raise SystemExit("No account has this address.")
        try:
            await service.reset_mfa(session, None, user, f"{reason} (command line)")
        except AppError as exc:
            raise SystemExit(exc.message) from None
        await session.commit()
    return "two-step sign-in is off; every device is signed out"


async def _run(args) -> str:
    try:
        if args.command == "reset-mfa":
            return await reset_mfa(args.email, args.reason)
        return await create_admin(args.email, args.name, args.super, args.set_password)
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(prog="app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create-admin", help="create an administrator or promote an account")
    create.add_argument("--email", required=True)
    create.add_argument("--name", default="Administrator")
    create.add_argument("--super", action="store_true", help="may save provider keys and manage administrators")
    create.add_argument("--set-password", action="store_true", help="replace an existing account's password")
    reset = commands.add_parser("reset-mfa", help="for an administrator who is locked out")
    reset.add_argument("--email", required=True)
    reset.add_argument("--reason", required=True)
    args = parser.parse_args()
    print(f"{args.email}: {asyncio.run(_run(args))}")


if __name__ == "__main__":
    sys.exit(main())
