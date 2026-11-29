# cloud/: the managed path on Google Cloud (chapters 19 to 23, and 25 to 27)

The same Fernhollow agents on Google Cloud's managed services, in one region (`europe-west1`):

| Piece | Open-source path (`local/`) | Managed path (`cloud/`) |
|---|---|---|
| `fx_rates_mcp` | a container behind agentgateway | **Cloud Run**, no public access, functional type `mcp-server`, stateless MCP |
| `fx_agent`, `ask_fern` | containers (ADK, A2A JSON-RPC) | **Agent Runtime**, built from this repository's source, A2A over HTTP+JSON |
| finding each other | the mesh registry (heartbeats) | **Agent Registry** (agents listed by Agent Runtime; the MCP server's `/mcp` entry added by us) |
| identity | lab JWTs, one per agent | **Agent Identity**, one per deployed agent, issued by the platform |
| who may call whom | agentgateway's rules | IAM grants per identity, and the **egress Agent Gateway** with IAP authorization (audit mode) |
| guardrails | the guard service | **Model Armor** on the gateway (prompt injection, malicious links, sensitive data) |
| the model | LiteLLM -> Gemini free tier / Ollama | **Gemini on Vertex AI**, `gemini-3.8-flash` on the global endpoint, with each agent's identity |
| traces | Phoenix | **Cloud Trace** (Agent Runtime exports the spans; one trace across the A2A hop) |

![The managed path](../docs/diagrams/arch-managed.png)

## Before you start: billing, a budget, and what it costs

- You need an **existing project with billing**. The scripts never create a project. They name it on every command
  (`CLOUDSDK_CORE_PROJECT`, set by `cloud/lib.sh` from `cloud/.env`) and never change your gcloud configuration.
- **On a new Google Cloud Free Trial, Gemini platform services need a paid billing account.** The console says so in
  a banner on the Agent Registry and Agent Gateway pages ("Free Trial Welcome credit no longer applies to Gemini
  platform usage"). Upgrade the billing account, then **set a budget alert first**: Billing > Budgets & alerts, for
  example USD 10 with alerts at 50, 90 and 100 percent. (These labs were recorded on an older trial whose credit
  still covered Gemini platform services.)
- **Cost of the recorded run** (chapters 19 to 23 and 25 to 27, about 2 hours of resources, list prices): under
  USD 1.50 in all; see [the table](#what-the-recorded-run-cost). The agents use 1 vCPU and 2 GiB and **scale to
  zero**: at the platform defaults (4 vCPU, 4 GiB, one instance always on) two idle agents cost about USD 0.75 an
  hour.
- **Delete everything the same day**: `bash cloud/teardown.sh` (step 8).

## Step 1. Tools and preflight (chapter 19)

The tested path is the same Linux VM as the open-source path (Ubuntu 24.04 on a Google Cloud Spot VM with no service
account, see the main README). On it:

```bash
# gcloud 594 or later: older versions have no agent-registry or agent-gateways commands
sudo install -d -m 0755 /etc/apt/keyrings
curl -fsSL https://packages.cloud.google.com/apt/doc/apt-key.gpg | sudo gpg --dearmor -o /etc/apt/keyrings/cloud.google.gpg
echo "deb [signed-by=/etc/apt/keyrings/cloud.google.gpg] https://packages.cloud.google.com/apt cloud-sdk main" \
  | sudo tee /etc/apt/sources.list.d/google-cloud-sdk.list
sudo apt-get update && sudo apt-get install -y google-cloud-cli python3-venv
gcloud auth login --no-launch-browser                       # your account, on this VM only
gcloud auth application-default login --no-launch-browser   # the deploy client and the lab tools use it
cp cloud/.env.example cloud/.env                            # then set PROJECT_ID in cloud/.env
bash cloud/setup_venv.sh                                    # the pinned deploy client in .venv-cloud (about 1 minute)
bash labs/ch19/run.sh                                       # = cloud/preflight.sh (add --enable to turn on missing APIs)
```

The VM has no service account (`--no-service-account --no-scopes`): it can call Google Cloud only with the login you
give it. When you finish: `gcloud auth revoke --all; gcloud auth application-default revoke`.

**Laptops** (written instructions; not run separately): the same commands work in a macOS terminal and in Git Bash on
Windows with gcloud 594 or later from Google's installer, and Python 3.11 or later. On Windows, an antivirus that
inspects TLS breaks Python's HTTPS: point `SSL_CERT_FILE` and `REQUESTS_CA_BUNDLE` at a bundle that includes its
root. Nothing heavy runs locally on this path: builds happen in Cloud Build and Agent Runtime.

## Step 2. The private MCP server and its registry entry (chapter 20)

```bash
bash labs/ch20/run.sh         # = cloud/20_mcp.sh, about 2 minutes
```

1. `roles/run.builder` for the Compute Engine default service account: projects made since 2024 no longer give it
   Editor, and the first source deploy fails on the source bucket without it.
2. Cloud Run from `cloud/mcp/Dockerfile`: `--no-allow-unauthenticated`, `--functional-type=mcp-server`, at most one
   instance, and **stateless MCP** (`MCP_STATELESS=true`): Cloud Run starts new instances and revisions at will, and a
   session held in one instance's memory is unknown to the next ("Session not found").
3. No token: **403** (send a JSON body; an empty POST gets 411).
4. What Cloud Run registered by itself in Agent Registry has **no interface** (it cannot be called from the
   registry). The script adds the explicit entry `fx_rates_mcp` with the `/mcp` JSON-RPC interface.

## Step 3. The agents on Agent Runtime (chapter 21)

```bash
bash labs/ch21/run.sh         # = cloud/21_agents.sh, about 8 minutes
```

`cloud/deploy.py` builds each agent **from source** (no pickling, no staging bucket): it uploads `mesh_common/`,
`fx_agent/`, `agents/` and `cloud/runtime/`; Agent Runtime installs `cloud/runtime/requirements.txt` (exact pins) and
serves `cloud.runtime.entry:fx_agent_app` or `ask_fern_app` over A2A HTTP+JSON. Limits from `cloud/.env`: 1 vCPU,
2 GiB, min 0, max 1, concurrency 3. The agent code is imported on the first request, not at start-up, so a call made
before the grants have spread can be retried.

- **Identity:** printed by the deploy and saved in `cloud/.state/` (git-ignored). Never type it: its form depends on
  whether the project sits in an organisation.
- **Least privilege:** fx_agent gets `agentregistry.viewer` and `run.invoker` on the MCP service; ask_fern gets
  `agentregistry.viewer` and `aiplatform.user` **on the fx_agent engine only**. The platform also grants every agent
  in the project `roles/aiplatform.agentDefaultAccess` (models, logs, traces).
- **Grants take a minute or two to spread:** recorded, Ask Fern's first four calls failed over about 80 seconds
  (`403 agentregistry.agents.list` in its log). `cloud/ask.py --wait` retries for up to 4 minutes.
- **The registry card fix:** Agent Registry stores Agent Runtime's card with `http://localhost:9999/` as the address
  (a placeholder written at deploy time). `mesh_common/cloud_registry.py` rebuilds the engine's real `/a2a` address
  before Ask Fern calls the FX agent (`tests/test_cloud_registry.py`).
- **Calls with the agent's identity:** to `*.googleapis.com` through the `*.mtls.googleapis.com` host with the agent's
  certificate (its tokens are bound to it); to Cloud Run with an OIDC ID token for the service URL.

Ask an agent yourself:

```bash
.venv-cloud/bin/python cloud/ask.py ask_fern "How much is 100 GBP in EUR?"
.venv-cloud/bin/python cloud/ask.py --card fx_agent
```

## Step 4. Agent Gateway and Model Armor (chapter 22)

```bash
bash labs/ch22/run.sh         # = 22_gateway.sh, the red-team set, 22_poison.sh; about 18 minutes
bash cloud/22_uk_gap.sh       # optional: UK sort codes and account numbers for Model Armor (about 3 minutes)
```

1. A Model Armor template: prompt injection and jailbreak (medium and above), malicious links, basic sensitive data.
   Its regional endpoint is set with `CLOUDSDK_API_ENDPOINT_OVERRIDES_MODELARMOR` in the script's shell, never with
   `gcloud config set`.
2. The egress Agent Gateway (Agent-to-Anywhere) for this project's Agent Registry. Its service-extensions account is
   read from `describe` and gets the three Model Armor roles.
3. IAP authorization in **audit mode** (`iapPolicyVersion: V2`, `iamEnforcementMode: DRY_RUN`): decisions are logged,
   nothing is refused. Enforcing needs an allow rule for every Google API the agents use, or their calls fail.
4. Model Armor as a CONTENT_AUTHZ policy with `failOpen: false` (fail closed).
5. Both agents bound to the gateway: every outbound call, model calls included, now goes through it.
6. The red-team set (`redteam/prompts.yaml`, the same fake data as chapter 13) with real responses and Model Armor's
   own verdict per prompt. Recorded: 4 of 5 attacks refused in 0.4 to 0.6 s with the friendly hand-over reply (from
   `on_model_error_callback`, not an error); the **UK sort code and account were answered**: basic sensitive-data
   protection does not know them. `cloud/22_uk_gap.sh` adds them with a Sensitive Data Protection inspect template.
7. **A block at another step:** the MCP server's lab switch `FX_POISON` puts something in every tool result while the
   customer's question stays clean. An injected instruction (`true`) was **not** stopped (the model ignored it); a
   malicious link (`link`) was refused **on the MCP response**: Cloud Run answered 200 and the FX agent received 403
   from the gateway 0.16 s later. Ask Fern gave its fixed FX reply.

## Step 5. Traces and evaluation (chapter 23)

```bash
bash labs/ch23/run.sh
```

One question, then its spans read back from Cloud Trace as a tree: **one trace** across Ask Fern, the A2A hop and the
FX agent (our `traceparent` on the A2A client), 174 spans of which 130 are A2A bookkeeping. Then the eval set
(`evals/ask_fern.evalset.json`) against the deployed Ask Fern with the same deterministic checks as chapter 16:
3 of 3 passed in 15 s.

## Step 6. CI/CD (chapter 25)

`.github/workflows/pr-checks.yml` runs on every push and pull request: ruff, shell syntax, a scan for keys, a
dependency-resolution check of the pins, the unit tests (pins, network layout, card fix, eval metrics), and the
red-team set against the small profile on the runner (`scripts/up.sh --ci`: slim guard, no Ollama, a stand-in
model; `ci/redteam_gate.py`). `labs/ch25/run.sh` runs the same checks on your own machine.

`.github/workflows/deploy.yml` updates one agent on Agent Runtime with **Workload Identity Federation**: GitHub's OIDC
token is exchanged for a short-lived credential, only for this repository's `main` branch; no key exists anywhere.
Set it up with `bash cloud/25_wif.sh OWNER/REPO` (a pool, a provider, a deploy service account with
`aiplatform.user`, and the repository variables). The **gate**: on GitHub Free, a private repository cannot require
reviewers on an environment, so the workflow's first job checks that the person who started it is listed in the
`DEPLOYERS` variable, that it runs on `main`, and that every check on that commit passed. On GitHub Team or
Enterprise, use an environment with required reviewers and branch protection instead. Recorded runs:
`labs/ch25/github-pr-checks.out.txt` and `labs/ch25/github-deploy.out.txt`.

## Step 7. Day two (chapter 26)

```bash
bash labs/ch26/run.sh cloud   # = cloud/26_day_two.sh, about 35 minutes
```

An upgrade that does not resolve (google-genai 3.6.1 with google-cloud-aiplatform 2.10.0, which requires google-genai < 3), a retired model, an agent that goes
quiet (and comes back with a new identity), a guardrail that fails (closed). The runbook is
[`docs/runbook.md`](../docs/runbook.md).

## Step 8. Delete everything

```bash
bash cloud/teardown.sh                    # about 10 minutes; its last listing must show 0 on every line
bash cloud/25_wif.sh OWNER/REPO --remove  # if you set up chapter 25: the deploy account, provider and variables
```

The teardown deletes, in an order that works: both engines, the two authorization policies and their extensions,
the gateway, the Model Armor template and the inspect template, the registry entry, the Cloud Run service, the
grants this run made, and the Artifact Registry repository and source bucket that the first Cloud Run source deploy
creates (only if they did not exist before). The platform's own grant to every agent in the project
(`roles/aiplatform.agentDefaultAccess` on a principalSet) stays as the platform made it; it gives nothing while no
agent exists. The APIs stay on (free while unused).

## The console screens

| Page | What to look at |
|---|---|
| Agent Platform > Agents > Deployments | `fx_agent` and `ask_fern`; open one for its identity, revisions, gateway binding and Traces tab |
| Agent Registry > Agents, MCP servers | the two agents; the two MCP entries (Cloud Run's, with no interface, and ours with `/mcp`) |
| Network services > Agent Gateways | `fern-egress-gateway` and its two authorization policies |
| Security > Model Armor > Templates | `fern-gateway-guard` |
| Trace explorer | one question's trace |
| Cloud Run > fx-rates-mcp > Security | "Require authentication", and fx_agent's identity as Cloud Run Invoker |

## When something goes wrong

| What you see | Why, and what to do |
|---|---|
| `Invalid choice: 'agent-registry'` | gcloud older than 594: update it |
| first MCP deploy: `does not have storage.objects.get access` | the build permission (step 2.1) |
| `HTTP 400 ... A2A version '0.3' is not supported` | a client without the header `A2A-Version: 1.0` |
| `Agent execution failed` for a minute or two after a deploy | the new identity's grants have not spread: `cloud/ask.py --wait` |
| `ModuleNotFoundError: google.cloud.agentidentitycredentials_v1` in the runtime log | `google-adk` without the `agent-identity` extra |
| FX calls fail every other time with `Session not found` | an MCP server on Cloud Run holding sessions in memory: make it stateless |
| `iapPolicyVersion is a required key` | the IAP extension needs `iapPolicyVersion: "V2"` in its metadata |
| Ask Fern says the exchange-rate service is not available | fx_agent is gone from the registry, failed, or was refused: its runtime log says which |
| "I can't help with that here" for a harmless question | Model Armor blocked it, or cannot answer (fail closed): `cloud/redteam_cloud.py --direct` |
| "Sorry, I'm having trouble answering right now" | Ask Fern's own model call failed (a retired model, a quota): its runtime log has the error |

Runtime logs: `gcloud logging read 'resource.type="aiplatform.googleapis.com/ReasoningEngine" AND
resource.labels.reasoning_engine_id="ENGINE_ID"' --freshness 15m`.

## What the recorded run cost

List prices, europe-west1, the recorded run of 2026-11-29 (about 1 h 45 min with both agents deployed, plus the
lab VM for the open-source path and as the place the scripts ran). The billing export lags, so these are estimates.

| Item | Usage | USD |
|---|---|---|
| Gemini 3.8 Flash on Vertex AI | about 90 customer questions on the managed path (4 to 6 model calls each, about USD 0.004 per FX question at $0.75 / $3.75 per 1M tokens) | about 0.40 |
| Agent Runtime | two agents at 1 vCPU / 2 GiB, scale to zero; upper bound if both were busy the whole time | at most 0.40 |
| Agent Gateway | a few hundred calls | under 0.01 |
| Model Armor, Sensitive Data Protection | a few hundred short checks (free monthly allowance) | under 0.01 |
| Cloud Run, Cloud Build, Artifact Registry | three builds of the MCP server, a few hundred requests, images for 2 hours | under 0.01 |
| Spot VM e2-standard-8 + 50 GB disk (London) | about 2.7 hours | about 0.40 |
| GitHub Actions | about 20 minutes (a private repository's free allowance) | 0.00 |
| **Total** | | **about 1.20 (at most 1.30)** |

Gemini 3.8 Flash costs $0.75 / $3.75 per million input / output tokens until 31 December 2026, then $1.50 / $7.50:
double the first line after that date.
