# Fernhollow agent mesh: runbook (chapter 26)

For whoever is on call for Ask Fern. Each entry: what you see, how to confirm it, what to do, how to check the fix.
The open-source path is `local/` (Docker Compose); the managed path is `cloud/` (Agent Runtime, Agent Registry,
Agent Gateway, Model Armor). Commands run from the repository root; `cloud/lib.sh` holds the managed path's
settings and the `mask` filter for anything you paste into a ticket.

## Where to look first

| Question | Open-source path | Managed path |
|---|---|---|
| Is every piece up? | `docker compose -f local/docker-compose.yml ps` | `.venv-cloud/bin/python cloud/deploy.py show`; `gcloud run services list --region europe-west1` |
| Can Ask Fern find the FX agent? | registry page http://127.0.0.1:8070/ (alive, seconds since heartbeat) | `gcloud agent-registry agents list --location europe-west1` |
| What did one question do? | Phoenix: one trace per question | Cloud Trace; `cloud/trace_cloud.py --since-minutes 10` |
| Why did a call fail? | `docker compose ... logs fx_agent ask_fern agentgateway guard` | `gcloud logging read 'resource.type="aiplatform.googleapis.com/ReasoningEngine" AND resource.labels.reasoning_engine_id="ID"' --freshness 15m` |
| Is the guardrail working? | `tools python redteam/run_redteam.py --engines presidio,urls --runs 1` | `cloud/redteam_cloud.py --ids card,malicious_url,control_branch` |

## 1. Upgrading a pinned version (ADK, A2A, google-genai, a model)

**Rule:** a version changes in a pull request, never on a live system. The pins live in
`local/images/requirements-mesh.txt` and `cloud/runtime/requirements.txt` (they must agree; `tests/test_pins.py`).

1. Change the pin on a branch. `pr-checks` resolves the pins (`pip install --dry-run`), runs the unit tests, and runs
   the red-team set against the small profile.
2. If the pins do not resolve, stop: the upgrade needs a matching release of the package that constrains it.
   Seen live: `google-genai==3.6.1` with `google-cloud-aiplatform==2.10.0`, which requires `google-genai<3`.
3. Merge, then run the `deploy` workflow for one agent at a time (fx_agent first: it has one caller).
4. After each deploy: the smoke test in the workflow, then `cloud/eval_cloud.py`.
5. **Roll back** = revert the pull request and deploy again. An update is a new revision of the same engine: the
   identity and its grants stay.

## 2. A model is retired

**What you see:** FX questions get "our exchange-rate service is not available" (the FX agent's model is gone) or
every question gets "Sorry, I'm having trouble answering right now" (Ask Fern's own model is gone). Never an error
page, never an invented rate.

**Confirm:** the runtime log of the agent shows `404 ... Publisher model ... was not found`. Open-source path: LiteLLM's
spend log shows the failing deployment, and the alias falls back by itself (`mesh-free -> mesh-free-2 -> mesh-local`).

**Fix:** set a current model and deploy: `cloud/deploy.py set-env fx_agent MODEL=gemini-3.8-flash` (a new revision,
about 2.5 minutes), then run the evals. Open-source path: change the alias's model in `litellm/config.yaml` and
restart `litellm`; the agents never name a model, so they need no change. Watch model retirement dates and move
before them: a model in an alias is one line, a model named in every agent is a release.

## 3. An agent goes quiet

**What you see:** FX questions get the fixed reply within a second; branch and how-to questions still work.

**Confirm:** open-source path: the registry shows `fx_agent` not alive (no heartbeat for over 30 s). Managed path:
`gcloud agent-registry agents list` no longer lists `fx_agent` (Agent Runtime removes the entry when the engine
is deleted; Ask Fern checks the registry before every call).

**Fix:**
- open-source path: `docker compose -f local/docker-compose.yml up -d --wait fx_agent`, then restart `agentgateway`
  (v1.7.0 keeps a backend's old address).
- managed path: a deleted engine cannot come back. `cloud/deploy.py create fx_agent` makes a **new engine with a new
  identity**, so every grant is made again: `agentregistry.viewer`, `run.invoker` on the MCP service, Ask Fern's
  `grant-invoke ask_fern fx_agent`, and the gateway binding. Wait for the grants to spread (`cloud/ask.py --wait`).
  Then **update ask_fern**: it resolved the old engine's address when it started and keeps calling it until it
  starts again.

## 4. A guardrail starts failing

**What you see:** open-source path: harmless questions get "I can't help with that here". Managed path: every
question gets "Sorry, I'm having trouble answering right now" within a second (recorded: 0.5 s), because the gateway
refuses the agent's model call. That is the design: the guardrails fail closed. A guardrail that fails open would let
every attack through while looking healthy.

**Do not confuse it with a retired model:** both show up in the runtime log as a failed model call with 404. A retired
model says `Publisher model ... was not found`; a gateway that cannot reach its Model Armor template answers a bare
`404 Not Found` (`{"error":{"code":404,"message":"Not Found"}}`) for every call, from every agent bound to it.

**Confirm:** open-source path: `docker compose ... logs guard` (an engine error, an expired Model Armor token:
`BLOCK HTTP_401`). Managed path: the Model Armor template still exists (`gcloud model-armor templates list
--location europe-west1`, with `CLOUDSDK_API_ENDPOINT_OVERRIDES_MODELARMOR` set as in `cloud/lib.sh`), and the
gateway's service-extensions account still has `modelarmor.calloutUser`, `serviceusage.serviceUsageConsumer` and
`modelarmor.user`.

**Fix:** restore the template or the roles (`cloud/22_gateway.sh` steps 1 and 3 show the exact commands), then the
red-team check above: the attacks must be refused again and the normal question answered.

## 5. After any change

```bash
.venv-cloud/bin/python cloud/eval_cloud.py               # 3 deterministic cases against the deployed Ask Fern
.venv-cloud/bin/python cloud/redteam_cloud.py --direct    # the red-team set with Model Armor's own verdicts
```

## 6. Clean-up at the end of a lab day

`bash cloud/teardown.sh` (its last listing must show 0 everywhere) and, on the open-source path,
`bash scripts/down.sh --wipe`.
