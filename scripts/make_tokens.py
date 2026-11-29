"""Make the mesh's identities: a signing key, the gateway's JWKS, one short-lived JWT per agent, and the lab CA.

python scripts/make_tokens.py [--out local/secrets] [--hours 8] [--new-tls] [--expired NAME]

Writes (under --out):
  signing/mesh-signing.pem     the private signing key (stays on this machine; kept between runs)
  gateway/jwks.json            the public half, for agentgateway
  id/<agent>/token.jwt         one identity per agent: sub=<agent>, team=<team>, lifetime --hours
  gateway/gw.crt, gw.key       the gateway's TLS certificate, signed by the lab CA
  trust/ca.crt, ca-bundle.pem  the lab CA, and public CAs + the lab CA (what the agents trust)

A lab identity scheme, not a production identity provider: in production the platform issues the tokens.
--expired NAME writes id/NAME-expired/token.jwt, a token that expired an hour ago (chapter 10).
"""
import argparse
import base64
import datetime
import json
import pathlib
import time

import certifi
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

AGENTS = {"ask_fern": "customer-help", "fx_agent": "treasury", "intruder": "none"}
ISSUER, AUDIENCE, KID = "fernhollow-mesh", "agent-mesh", "mesh-1"

ap = argparse.ArgumentParser()
ap.add_argument("--out", default="local/secrets")
ap.add_argument("--hours", type=float, default=8.0)
ap.add_argument("--new-tls", action="store_true")
ap.add_argument("--expired")
a = ap.parse_args()
out = pathlib.Path(a.out)
for d in ("signing", "gateway", "trust", "id"):
    (out / d).mkdir(parents=True, exist_ok=True)


def b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def write(path: pathlib.Path, data: bytes, mode: int = 0o644) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(data)
    tmp.chmod(mode)
    tmp.replace(path)  # atomic: a container reading the folder never sees half a file


key_file = out / "signing" / "mesh-signing.pem"
if key_file.exists():
    key = serialization.load_pem_private_key(key_file.read_bytes(), password=None)
else:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    write(key_file, key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                      serialization.NoEncryption()), 0o600)
pub = key.public_key().public_numbers()
jwk = {"kty": "RSA", "kid": KID, "use": "sig", "alg": "RS256",
       "n": b64(pub.n.to_bytes((pub.n.bit_length() + 7) // 8, "big")), "e": b64(pub.e.to_bytes(3, "big"))}
write(out / "gateway" / "jwks.json", json.dumps({"keys": [jwk]}, indent=2).encode())


def mint(sub: str, team: str, iat: int, exp: int) -> str:
    header = {"alg": "RS256", "typ": "JWT", "kid": KID}
    claims = {"iss": ISSUER, "aud": AUDIENCE, "sub": sub, "team": team, "iat": iat, "exp": exp}
    signing_input = f"{b64(json.dumps(header).encode())}.{b64(json.dumps(claims).encode())}"
    return f"{signing_input}.{b64(key.sign(signing_input.encode(), padding.PKCS1v15(), hashes.SHA256()))}"


now = int(time.time())
for agent, team in AGENTS.items():
    (out / "id" / agent).mkdir(exist_ok=True)
    write(out / "id" / agent / "token.jwt", mint(agent, team, now, now + int(a.hours * 3600)).encode())
    print(f"identity {agent:9} sub={agent} team={team} lifetime={a.hours:g} h")
if a.expired:
    d = out / "id" / f"{a.expired}-expired"
    d.mkdir(exist_ok=True)
    write(d / "token.jwt", mint(a.expired, AGENTS.get(a.expired, "none"), now - 7200, now - 3600).encode())
    print(f"identity {a.expired} (expired an hour ago) -> {d}/token.jwt")

# ---- TLS for the gateway: ADK refuses plain http to a remote agent that is not on loopback ----
if not (out / "gateway" / "gw.crt").exists() or a.new_tls:
    now_dt = datetime.datetime.now(datetime.timezone.utc)
    ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Fernhollow mesh lab CA")])
    ca = (x509.CertificateBuilder().subject_name(ca_name).issuer_name(ca_name).public_key(ca_key.public_key())
          .serial_number(x509.random_serial_number()).not_valid_before(now_dt)
          .not_valid_after(now_dt + datetime.timedelta(days=30))
          .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
          .add_extension(x509.KeyUsage(digital_signature=True, key_cert_sign=True, crl_sign=True,
                                       content_commitment=False, key_encipherment=False, data_encipherment=False,
                                       key_agreement=False, encipher_only=False, decipher_only=False), critical=True)
          .add_extension(x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()), critical=False)
          .sign(ca_key, hashes.SHA256()))
    gw_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    gw = (x509.CertificateBuilder()
          .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "agentgateway")]))
          .issuer_name(ca_name).public_key(gw_key.public_key()).serial_number(x509.random_serial_number())
          .not_valid_before(now_dt).not_valid_after(now_dt + datetime.timedelta(days=30))
          .add_extension(x509.SubjectAlternativeName([x509.DNSName("agentgateway"), x509.DNSName("localhost")]),
                         critical=False)
          .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
          .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
          .add_extension(x509.SubjectKeyIdentifier.from_public_key(gw_key.public_key()), critical=False)
          # Python 3.13 verifies strictly (VERIFY_X509_STRICT): without an Authority Key Identifier it refuses
          .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
          .sign(ca_key, hashes.SHA256()))
    pem = serialization.Encoding.PEM
    write(out / "trust" / "ca.crt", ca.public_bytes(pem))
    write(out / "gateway" / "gw.crt", gw.public_bytes(pem))
    write(out / "gateway" / "gw.key", gw_key.private_bytes(pem, serialization.PrivateFormat.PKCS8,
                                                         serialization.NoEncryption()))
    write(out / "trust" / "ca-bundle.pem", pathlib.Path(certifi.where()).read_bytes() + ca.public_bytes(pem))
    print("gateway TLS: lab CA (30 days), gateway certificate for agentgateway and localhost")
