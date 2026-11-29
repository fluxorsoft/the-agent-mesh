"""Chapter 10: open an agent's token and read what is inside (a JWT is signed, not encrypted).

python scripts/jwt_show.py ask_fern [fx_agent ...]
Prints the header and the claims, the lifetime, and whether the signature checks out against the gateway's
JWKS. The token itself is never printed: it is a password for as long as it lives.
"""
import base64
import json
import pathlib
import sys
import time

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

SECRETS = pathlib.Path("local/secrets")


def unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


jwks = json.loads((SECRETS / "gateway" / "jwks.json").read_text())
keys = {k["kid"]: rsa.RSAPublicNumbers(int.from_bytes(unb64(k["e"]), "big"),
                                       int.from_bytes(unb64(k["n"]), "big")).public_key() for k in jwks["keys"]}
for name in sys.argv[1:] or ["ask_fern"]:
    tok = (SECRETS / "id" / name / "token.jwt").read_text().strip()
    h64, c64, s64 = tok.split(".")
    header, claims = json.loads(unb64(h64)), json.loads(unb64(c64))
    try:
        keys[header["kid"]].verify(unb64(s64), f"{h64}.{c64}".encode(), padding.PKCS1v15(), hashes.SHA256())
        sig = f"valid (RS256, key {header['kid']} in jwks.json)"
    except Exception as exc:
        sig = f"INVALID ({type(exc).__name__})"
    now = int(time.time())
    left = claims["exp"] - now
    print(f"--- {name}: {len(tok)} characters, three parts (header.claims.signature)")
    print(f"header: {json.dumps(header)}")
    print(f"claims: {json.dumps(claims)}")
    print(f"  issued  {time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime(claims['iat']))}")
    print(f"  expires {time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime(claims['exp']))} "
          f"(lifetime {(claims['exp'] - claims['iat']) / 3600:g} h; "
          f"{'expired ' + str(-left // 60) + ' min ago' if left < 0 else str(left // 60) + ' min left'})")
    print(f"signature: {sig}")
