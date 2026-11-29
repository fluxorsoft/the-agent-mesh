"""Every Python dependency the agents run with is pinned exactly (chapter 25): no '>=', no bare names."""
import pathlib
import re

ROOT = pathlib.Path(__file__).parents[1]
FILES = ["local/images/requirements-mesh.txt", "cloud/runtime/requirements.txt", "cloud/mcp/requirements.txt"]


def test_exact_pins():
    for f in FILES:
        for line in (ROOT / f).read_text(encoding="utf-8").splitlines():
            line = line.split("#")[0].strip()
            if not line or line.startswith("-r"):
                continue
            assert re.fullmatch(r"[A-Za-z0-9_.\-]+(\[[A-Za-z0-9_,\-]+\])?==[0-9][A-Za-z0-9.\-]*", line), (f, line)


def test_runtime_and_local_agree():
    def pins(f):
        out = {}
        for line in (ROOT / f).read_text(encoding="utf-8").splitlines():
            line = line.split("#")[0].strip()
            if "==" in line:
                name, ver = line.split("==")
                out[re.sub(r"\[.*\]", "", name).lower()] = ver
        return out
    local, cloud = pins(FILES[0]), pins(FILES[1])
    for pkg in ("google-adk", "a2a-sdk", "google-genai", "mcp", "httpx"):
        assert local[pkg] == cloud[pkg], pkg
