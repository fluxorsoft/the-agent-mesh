"""This agent's identity at the gateway: a short-lived JWT, read from a file on every call.

scripts/make_tokens.py writes local/secrets/id/<agent>/token.jwt. Compose mounts only that agent's folder at
/run/mesh/id, so an agent can never read another agent's token. Reading the file on every call means a
refreshed token is used at once, with no restart.
"""
import os
import pathlib

TOKEN_FILE = pathlib.Path(os.getenv("GATEWAY_TOKEN_FILE", "/run/mesh/id/token.jwt"))


def token() -> str:
    return TOKEN_FILE.read_text(encoding="utf-8").strip()


def auth_header() -> dict[str, str]:
    return {"Authorization": f"Bearer {token()}"}
