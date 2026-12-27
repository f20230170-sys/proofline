"""Local synthetic identities. Never take role, spending limit or company from an invoice."""

import os
import secrets
from contextvars import ContextVar
from decimal import Decimal
from pathlib import Path
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, SecretStr, TypeAdapter


class Member(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    org: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,39}$")
    user: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,39}$")
    role: Literal["maker", "reviewer", "manager", "demo"]
    limit_inr: int = Field(ge=0, le=10**12)

    def require_manager(self, provided):
        if self.role == "demo":
            expected = os.getenv("MANAGER_KEY", "")
            if not expected or secrets.compare_digest(
                str(provided).encode(), expected.encode()
            ):
                return
        elif self.role == "manager":
            return
        raise HTTPException(403, "Manager permission required")

    def can_sign(self, job):
        return self.role == "demo" or (
            self.role in {"reviewer", "manager"} and self.user not in job["makers"]
        )

    def within_limit(self, amount, currency):
        return self.role == "demo" or (
            currency == "INR"
            and 0 < amount <= Decimal(self.limit_inr)
            and (amount < 1_000_000 or self.role == "manager")
        )

    def check_limit(self, amount, currency):
        if not self.within_limit(amount, currency):
            raise HTTPException(
                403, "Beyond your INR gross limit. Refer to an authorised manager."
            )


class Credential(Member):
    key: SecretStr


LOCAL = Member(org="local", user="demo", role="demo", limit_inr=0)
current = ContextVar("current_principal", default=LOCAL)


def load_directory():
    filename = os.getenv("PROOFLINE_ACCESS_FILE")
    if filename is None:
        return ()
    try:
        records = TypeAdapter(list[Credential]).validate_json(
            Path(filename).read_bytes()
        )
        identities = set()
        keys = set()
        if not records:
            raise ValueError()
        for record in records:
            secret = record.key.get_secret_value()
            ident = record.org, record.user
            if (
                record.org == "local"
                or record.role == "demo"
                or len(secret) < 24
                or not secret.isascii()
                or secret.strip() != secret
                or ident in identities
                or secret in keys
                or (record.role == "maker" and record.limit_inr != 0)
            ):
                raise ValueError()
            identities.add(ident)
            keys.add(secret)
        return tuple(records)
    except (OSError, ValueError):
        raise RuntimeError(
            "Invalid workspace access file. Check local setup; no fallback to demo."
        ) from None


def authenticate(value, directory):
    if directory:
        for record in directory:
            if secrets.compare_digest(
                value.encode(), record.key.get_secret_value().encode()
            ):
                return Member.model_validate(record.model_dump(exclude={"key"}))
        raise HTTPException(401, "Individual workspace key required")
    expected = os.getenv("WORKSPACE_KEY", "")
    if expected and not secrets.compare_digest(value.encode(), expected.encode()):
        raise HTTPException(401, "Workspace key required")
    return LOCAL
