"""Deploy, update, inspect and delete the two agents on Agent Runtime (google-cloud-aiplatform 2.10.0).

Run from the repository root, with cloud/.env loaded (cloud/lib.sh does it):

  python cloud/deploy.py create fx_agent        build from source, small limits, Agent Identity
  python cloud/deploy.py create ask_fern
  python cloud/deploy.py update NAME            the same source and settings again (a new revision)
  python cloud/deploy.py set-env NAME K=V ...   change environment variables only (a new revision)
  python cloud/deploy.py bind-gateway NAME      send all of NAME's outbound calls through the egress Agent Gateway
  python cloud/deploy.py grant-invoke CALLER TARGET   CALLER's identity may call TARGET (aiplatform.user on it)
  python cloud/deploy.py show [NAME]            resource name, identity, limits, gateway
  python cloud/deploy.py delete NAME

What it records in cloud/.state/NAME.json (git-ignored): the engine's resource name and the identity the platform
gave it. That identity is always read from the deploy output, never typed: its form depends on whether the project
sits in an organisation.
"""
import json
import os
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
STATE = ROOT / "cloud" / ".state"
PROJECT = os.environ["PROJECT_ID"]
REGION = os.getenv("REGION", "europe-west1")
SOURCE = ["mesh_common", "fx_agent", "agents", "cloud/runtime"]

DESCRIPTIONS = {
    "fx_agent": "Fernhollow Treasury FX agent (team treasury)",
    "ask_fern": "Fernhollow Bank customer help, the orchestrator (team customer-help)",
}


def _env(name: str) -> dict:
    env = {
        "MESH_PLATFORM": "cloud",
        "MESH_REGION": REGION,
        "MODEL": os.getenv("MODEL", "gemini-3.8-flash"),
        "MODEL_LOCATION": os.getenv("MODEL_LOCATION", "global"),
        "GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY": "true",
        "OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT": os.getenv("CAPTURE_CONTENT", "false") or "false",
        "MESH_TRACE_DROP": "a2a.server.events",
    }
    if name == "fx_agent":
        env["MCP_SERVER_NAME"] = os.getenv("MCP_DISPLAY_NAME", "fx_rates_mcp")
    else:
        env["FX_AGENT_NAME"] = "fx_agent"
        env["FX_FAILSAFE"] = "true"
    return env


def client():
    import agentplatform

    return agentplatform.Client(project=PROJECT, location=REGION)


def _class_methods(name: str) -> list[dict]:
    """The A2A operations Agent Runtime must expose, generated from our app object (no pickling)."""
    sys.path.insert(0, str(ROOT))
    os.environ.setdefault("GOOGLE_CLOUD_PROJECT", PROJECT)
    from agentplatform._genai import _runtimes_utils as u  # pinned SDK: the same helper the SDK uses itself

    from cloud.runtime.entry import APPS

    app = APPS[name].clone()
    app.set_up()  # builds the request handler locally (the agent itself is not imported: it is lazy)
    specs = u._generate_class_methods_spec_or_raise(agent=app, operations=app.register_operations())
    return [u._to_dict(s) for s in specs]


def _card(name: str) -> dict:
    from google.protobuf import json_format

    from cloud.runtime.entry import APPS

    return json_format.MessageToDict(APPS[name].agent_card)


def _limits() -> dict:
    return {
        "min_instances": int(os.getenv("AR_MIN_INSTANCES", "0")),
        "max_instances": int(os.getenv("AR_MAX_INSTANCES", "1")),
        "resource_limits": {"cpu": os.getenv("AR_CPU", "1"), "memory": os.getenv("AR_MEMORY", "2Gi")},
        "container_concurrency": int(os.getenv("AR_CONCURRENCY", "3")),
    }


def _config(name: str) -> dict:
    return {
        "display_name": name,
        "description": DESCRIPTIONS[name],
        "source_packages": SOURCE,
        "entrypoint_module": "cloud.runtime.entry",
        "entrypoint_object": f"{name}_app",
        # RUNTIME_REQUIREMENTS: try another pin set (chapter 26); it must live under cloud/runtime/
        "requirements_file": os.getenv("RUNTIME_REQUIREMENTS", "cloud/runtime/requirements.txt"),
        "class_methods": _class_methods(name),
        "agent_card": _card(name),
        "agent_framework": "google-adk",  # A2A over ADK; also turns on the platform telemetry
        "python_version": "3.13",
        "env_vars": _env(name),
        "identity_type": "AGENT_IDENTITY",
        "labels": {"app": "fernhollow-mesh", "agent": name.replace("_", "-")},
        **_limits(),
    }


def _save(name: str, resource) -> dict:
    spec = resource.spec
    rec = {
        "name": resource.name,
        "display_name": resource.display_name,
        "identity": getattr(spec, "effective_identity", None),
        "identity_type": str(getattr(spec, "identity_type", "")),
    }
    STATE.mkdir(parents=True, exist_ok=True)
    (STATE / f"{name}.json").write_text(json.dumps(rec, indent=2), encoding="utf-8")
    return rec


def load(name: str) -> dict:
    f = STATE / f"{name}.json"
    if not f.exists():
        sys.exit(f"{name} is not deployed (no {f.relative_to(ROOT)})")
    return json.loads(f.read_text(encoding="utf-8"))


def _principal(identity: str) -> str:
    """The IAM member for an Agent Identity (the platform gives the SPIFFE-style id)."""
    if identity.startswith("principal://"):
        return identity
    if identity.startswith("agents.global."):
        return "principal://" + identity
    return identity


def create(name: str) -> None:
    os.chdir(ROOT)
    t0 = time.time()
    print(f"creating {name} on Agent Runtime in {REGION} (build from source; about 3 to 5 minutes) ...", flush=True)
    rt = client().runtimes.create(config=_config(name))
    rec = _save(name, rt.api_resource)
    print(f"{name} created in {time.time() - t0:.0f} s")
    print(f"  resource  {rec['name']}")
    print(f"  identity  {rec['identity']}")


def update(name: str, extra: dict | None = None, code: bool = True) -> None:
    os.chdir(ROOT)
    rec = load(name)
    t0 = time.time()
    cfg = _config(name) if code else {}
    cfg.update(extra or {})
    rt = client().runtimes.update(name=rec["name"], config=cfg)
    _save(name, rt.api_resource)
    print(f"{name} updated in {time.time() - t0:.0f} s")


def set_env(name: str, *pairs: str) -> None:
    """Change environment variables only (for example MODEL=...): a new revision, same code, same identity."""
    env = _env(name)
    for p in pairs:
        k, v = p.split("=", 1)
        env[k] = v
    print(f"{name}: env {', '.join(pairs)} (a new revision) ...", flush=True)
    update(name, {"env_vars": env}, code=False)


def bind_gateway(name: str) -> None:
    gw = f"projects/{PROJECT}/locations/{REGION}/agentGateways/{os.environ['GATEWAY_NAME']}"
    print(f"binding {name} to the egress gateway (the platform says 3 to 7 minutes) ...", flush=True)
    update(name, {"agent_gateway_config": {"agent_to_anywhere_config": {"agent_gateway": gw}},
                  "identity_type": "AGENT_IDENTITY"}, code=False)
    spec = client().runtimes.get(name=load(name)["name"]).api_resource.spec
    dep = getattr(spec, "deployment_spec", None)
    print("  agent_gateway_config:", getattr(dep, "agent_gateway_config", None))


def _session():
    import google.auth
    from google.auth.transport.requests import AuthorizedSession

    creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    return AuthorizedSession(creds)


def grant_invoke(caller: str, target: str) -> None:
    """Resource-level grant: only CALLER may call TARGET (no project-wide aiplatform.user)."""
    member = _principal(load(caller)["identity"])
    url = f"https://{REGION}-aiplatform.googleapis.com/v1beta1/{load(target)['name']}"
    s = _session()
    policy = s.post(f"{url}:getIamPolicy", json={}).json()
    bindings = policy.setdefault("bindings", [])
    b = next((b for b in bindings if b["role"] == "roles/aiplatform.user"), None)
    if b is None:
        bindings.append({"role": "roles/aiplatform.user", "members": [member]})
    elif member not in b["members"]:
        b["members"].append(member)
    r = s.post(f"{url}:setIamPolicy", json={"policy": policy})
    r.raise_for_status()
    print(f"roles/aiplatform.user on {target} granted to {caller}'s identity")


def show(name: str | None = None) -> None:
    names = [name] if name else [p.stem for p in sorted(STATE.glob("*.json"))]
    for n in names:
        rec = load(n)
        r = client().runtimes.get(name=rec["name"]).api_resource
        dep = r.spec.deployment_spec
        print(f"{n}: {r.name}")
        print(f"  identity      {r.spec.effective_identity}")
        print(f"  limits        cpu={dep.resource_limits.get('cpu') if dep.resource_limits else '?'} "
              f"memory={dep.resource_limits.get('memory') if dep.resource_limits else '?'} "
              f"min={dep.min_instances} max={dep.max_instances} concurrency={dep.container_concurrency}")
        print(f"  gateway       {dep.agent_gateway_config}")


def delete(name: str) -> None:
    rec = load(name)
    t0 = time.time()
    client().runtimes.delete(name=rec["name"], force=True)
    (STATE / f"{name}.json").unlink(missing_ok=True)
    print(f"{name} deleted in {time.time() - t0:.0f} s")


if __name__ == "__main__":
    cmd, *args = sys.argv[1:] or ["show"]
    {"create": create, "update": update, "set-env": set_env, "bind-gateway": bind_gateway, "grant-invoke": grant_invoke,
     "show": show, "delete": delete}[cmd](*args)
