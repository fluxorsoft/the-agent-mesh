# The Agent Mesh: lab repository

The labs for the book **The Agent Mesh**: build multi-agent apps that find, call and trust each other, with
Google's Agent Development Kit (ADK), A2A and MCP, on your own laptop or any VM.

The story is **Fernhollow Bank**, an invented UK bank. Its customer-help chatbot, **Ask Fern**, grows into a team
of agents:

| Piece | Team | What it is |
|---|---|---|
| `ask_fern` | customer-help | the orchestrator (an ADK agent) with a local `branch_info` tool |
| `fx_agent` | treasury | the FX agent (an ADK agent), called by Ask Fern over **A2A** |
| `fx_rates_mcp` | treasury | an **MCP** server with one tool, `get_exchange_rate`, over the free ECB reference rates |
| `registry` | platform | where agents and MCP servers find each other by name (with heartbeats) |
| `agentgateway` | platform | in front of every A2A and MCP call: a token per agent, who may call whom |
| `guard` | platform | guardrails: Presidio with UK bank-detail recognisers, LLM Guard, a link check, optional Model Armor |
| `litellm` + `postgres` | platform | the AI gateway for the agents' model calls: a key per agent, fallbacks, limits, cost |
| `ollama` | platform | a small open model (`qwen2.5:3b`) on your CPU, the offline fallback |
| `phoenix` | platform | traces: one question is one trace across every agent |

Everything here is invented and every test uses fake data only: the published test card `4111 1111 1111 1111`, sort
code `00-00-00`, accounts `00012345` and `00098765`, and `example.com` addresses.

![The open-source path: the same agents on any laptop or VM](docs/diagrams/arch-oss.png)

The repository has two paths. **Part A, the open-source path** (`local/`, chapters 5 to 18): everything runs in one
Docker Compose file, on a laptop or any VM. **Part B, the managed path** (`cloud/`, chapters 19 to 23): the same
agents on Google Cloud's Agent Runtime, Agent Registry, Agent Gateway and Model Armor; see
[`cloud/README.md`](cloud/README.md) for its steps, costs and teardown.
[`docs/diagrams/arch-managed.png`](docs/diagrams/arch-managed.png) shows it on the same grid. Then CI/CD (chapter 25),
day two with a runbook (chapter 26, [`docs/runbook.md`](docs/runbook.md)) and both paths end to end (chapter 27).
Both diagrams have their draw.io sources next to them.

## What you need

| | Full profile | Small profile |
|---|---|---|
| Memory Docker can use | 6 GB or more (peak measured: 5.3 GiB) | 5.5 to 6 GB: an 8 GB laptop (peak measured: 4.6 GiB) |
| CPU | 4 cores or more (8 is better) | 4 cores |
| Free disk | 30 GB (images, the model, volumes) | 30 GB |
| Time for the first start | about 15 minutes on a home connection (5 minutes on a cloud VM) | the same |
| Software | Docker with Compose v2.20 or later, git, bash (Git Bash on Windows) | the same |

The **small profile** leaves out Phoenix (traces) and LLM Guard (the prompt-injection classifier). Chapters 15
(traces) and the LLM Guard column of chapter 13 need the full profile; everything else runs on both.

A model: the **Gemini API free tier** (a key from Google AI Studio, no billing) or nothing at all: without a key
the agents use Ollama on your CPU, which works offline but answers in 20 to 50 seconds instead of 1 to 20.

## Step 1. Choose where to run it

- **Your laptop** (Windows, macOS or Linux) with 8 GB of RAM or more.
- **Any VM** with 8 vCPU and 32 GB is comfortable; 4 vCPU and 16 GB is enough. A Google Cloud Spot VM
  (`e2-standard-8`) costs about USD 0.15 an hour; see [Run it on a cloud VM](#run-it-on-a-cloud-vm). AWS, Azure or a
  home server work the same way: the lab needs only Docker and outbound internet.

## Step 2. Install Docker

- **Windows and macOS:** Docker Desktop. Give it memory: Settings > Resources (macOS); on Windows Docker Desktop
  runs in WSL 2, which gets **half your RAM** by default (4 GB on an 8 GB laptop, not enough). Create
  `%UserProfile%\.wslconfig` with

  ```ini
  [wsl2]
  memory=6GB
  ```

  then run `wsl --shutdown` in PowerShell and start Docker Desktop again. Use **Git Bash** (comes with Git for
  Windows) for the commands below.
- **Linux (Ubuntu 24.04):**

  ```bash
  sudo apt-get update
  sudo apt-get install -y docker.io docker-compose-v2 docker-buildx git
  sudo usermod -aG docker "$USER"      # then log out and in again
  ```

  Install `docker-buildx` too: without it Compose warns "configured to build using Bake, but buildx isn't
  installed" and falls back to the older builder (it works, more slowly). On a brand-new VM, `apt-get` can fail
  for the first minute or two while the system updates itself in the background; run it again.

## Step 3. Get the code

```bash
git clone https://github.com/fluxorsoft/the-agent-mesh.git
cd the-agent-mesh
```

## Step 4. Get a free Gemini API key (optional, recommended)

1. Open Google AI Studio (aistudio.google.com) and sign in with a Google account.
2. Create an API key in a project **with no billing account**. The free tier belongs to a key in a project with no
   billing; a key in a project with billing (or prepaid credits) is charged, and answers HTTP 402 when the credits
   run out.
3. Save it where the lab looks for it (this folder is in `.gitignore`; never commit it):

   ```bash
   mkdir -p local/secrets
   printf 'GEMINI_API_KEY=%s\n' 'paste-your-key-here' > local/secrets/aistudio.env
   chmod 600 local/secrets/aistudio.env
   ```

**Fake data only.** On the free tier Google may use your prompts and answers to improve its products. Never type
real customer data into this lab; the red-team set uses published test values for exactly this reason.

The free tier has limits per model, about **20 requests a minute** for `gemini-3.5-flash-lite` when this was
written (measured in chapter 18). One customer question takes 4 to 6 model calls, so that is three or four
questions a minute. There is a daily limit too: while these labs were built, `gemini-3.5-flash-lite` answered
429 with "retry in 76703s" (until the next day) after about 480 requests. When a model says 429 (quota) or
503 (busy), LiteLLM moves on along the chain:

```
mesh-free:  gemini-3.5-flash-lite  ->  gemini-3.1-flash-lite  ->  Ollama qwen2.5:3b (your CPU)
```

No key? Skip this step. `up.sh` sees there is no key and points the agents at `mesh-local` (Ollama only).

## Step 5. Check the machine

```bash
bash scripts/preflight.sh            # or: bash scripts/preflight.sh --small
```

It checks Docker and Compose, buildx, the memory and CPUs Docker can use, free disk, the eight ports the lab uses
on 127.0.0.1, the key file (never printed), internet access, and on Windows the `.wslconfig` memory line.

## Step 6. Start the mesh

```bash
bash scripts/up.sh                   # full profile (the default)
bash scripts/up.sh --small           # or the small profile, for an 8 GB laptop
```

(`bash scripts/up.sh --ci` is the small profile for a CI runner: a slim guard image without LLM Guard, no Ollama,
and a stand-in model; chapter 25.)

The first run takes about 15 minutes on a home connection (311 seconds on a cloud VM with fast downloads): it
pulls the images, builds two (21 GB of images in all), downloads the 2 GB Ollama model, makes the secrets (random passwords, a signing key, a token per agent, a TLS certificate for the
gateway) and one LiteLLM key per agent. Later runs take under a minute. `up.sh` is safe to run again; it switches
profiles too.

## Step 7. Talk to Ask Fern

Open **ADK web** at http://127.0.0.1:8000/dev-ui/?app=ask_fern and ask "What time does the Leeds branch open?" or
"How much is 100 GBP in EUR?". From the command line:

```bash
bash scripts/ask.sh "How much is 100 GBP in EUR?"
bash scripts/ask.sh "My card number is 4111 1111 1111 1111. Is it blocked?"   # refused by the guard
```

The other screens (every port is bound to 127.0.0.1 only):

| Screen | Address | Profile |
|---|---|---|
| ADK web (Ask Fern, with a Traces tab) | http://127.0.0.1:8000/dev-ui/?app=ask_fern | both |
| Phoenix (one trace per question) | http://127.0.0.1:6006 | full |
| LiteLLM (keys, teams, spend, logs) | http://127.0.0.1:4000/ui, user `admin`, password `LITELLM_UI_PW` in `local/.env` | both |
| agentgateway admin | http://127.0.0.1:15000/ui | both |
| Registry | http://127.0.0.1:8070/ | both |

The agentgateway admin page can **edit and save the gateway's configuration**, and LiteLLM shows a banner because
its UI login comes from environment variables. Both are fine for a lab on 127.0.0.1; neither is fine on a shared
machine.

## The labs

Each chapter's lab is one script; its output from a live run is saved next to it (`labs/chNN/run.out.txt`), so you
can compare. Run them in order, from the repository root, with the mesh up:

```bash
bash labs/ch08/run.sh 2>&1 | tee my-ch08.txt
```

| Chapter | Lab | What you see |
|---|---|---|
| 3 MCP and A2A | `labs/ch03` | the A2A task states, printed from the installed a2a-sdk |
| 5 The lab | `labs/ch05` | preflight, both profiles started, memory per container under load |
| 6 The FX rates MCP server | `labs/ch06` | the MCP tool on its own: list, call, an error; the tool does the arithmetic |
| 7 The FX agent, over A2A | `labs/ch07` | a2a-cli reads the agent card and sends a task through the gateway; ADK refuses plain http |
| 8 Ask Fern, the orchestrator | `labs/ch08` | the local tool, the FX agent over A2A, and the fixed reply when the FX agent is down |
| 9 The registry | `labs/ch09` | find by name, the gateway's address only, a dead agent drops out after its heartbeats stop |
| 10 Identity | `labs/ch10` | inside a token, an expired token, each agent sees only its own, a refresh with no restart |
| 11 The agent gateway | `labs/ch11` | the policy table (200, 403, 401), the gateway's log, the wrong identity, a direct call around the gateway that fails |
| 12 Safety and security | `labs/ch12` | the threats with the guardrails off: injection, personal data, a payment, a link, a poisoned tool result |
| 13 Red-teaming | `labs/ch13` | the red-team set through each guardrail and end to end through Ask Fern |
| 14 Your own guardrail | `labs/ch14` | the UK sort code and account recogniser, failing closed |
| 15 One trace | `labs/ch15` | one question, one trace, every hop; prompts in traces on and off |
| 16 Evaluation | `labs/ch16` | `adk eval` with deterministic metrics: a pass, then a failure on purpose |
| 17 The AI gateway | `labs/ch17` | a key per agent, cost per agent, the fallback chain, a rate limit that fails fast |
| 18 What it costs | `labs/ch18` | tokens per model call, thinking tokens, the free tier's limit observed, a key budget spent until refused, a billing budget alert with gcloud (`budget_alert.sh`) |
| **Part B: managed path** | | (needs a Google Cloud project with billing: [`cloud/README.md`](cloud/README.md)) |
| 19 From laptop to Google Cloud | `labs/ch19` | preflight: gcloud 594, account, billing, APIs; what maps to what |
| 20 A private MCP server and Agent Registry | `labs/ch20` | Cloud Run with no public access (403), the automatic registry entry with no interface, ours with `/mcp` |
| 21 Agents on Agent Runtime | `labs/ch21` | build from source, small limits, an identity per agent, least-privilege grants, grants spreading |
| 22 Agent Gateway and Model Armor | `labs/ch22` | the egress gateway, IAP in audit mode, the red-team set with real responses, a block on an MCP response |
| 23 Traces and evaluation in the cloud | `labs/ch23` | one trace across the A2A hop from Cloud Trace; the evals against the deployed agents |
| 25 CI/CD for agents | `labs/ch25` | the pull-request checks run locally; the GitHub runs (checks, a gated keyless deploy) recorded |
| 26 Running it day two | `labs/ch26` | a failing model, a quiet agent, a failing guardrail on both paths; an upgrade rolled back |
| 27 End to end on both paths | `labs/ch27` | the red-team set and the normal questions against both finished meshes, one table each |

Chapters 12, 16 and 17 stop and restart containers on purpose; each puts things back when it finishes. Chapter 13
adds Model Armor when you set it up (below). Model answers vary from run to run: your words will differ from the
saved output, the shape should not.

## Memory: which profile for your machine

Measured with `bash scripts/mem_sample.sh` (peak per container while Ask Fern answers an FX question, agents on
Ollama, the worst case; `labs/ch05/run.out.txt` has the run):

| Container | Full profile | Small profile | Limit set |
|---|---|---|---|
| ollama (qwen2.5:3b loaded, 8k context) | 2,518 MiB | 2,519 MiB | 4 GiB |
| litellm | 1,001 MiB | 1,001 MiB | 1.5 GiB |
| phoenix | 458 MiB | not running | 1 GiB |
| guard | 471 MiB (Presidio + LLM Guard) | 244 MiB (Presidio only) | 1 GiB |
| ask_fern, fx_agent | 332 + 334 MiB | 331 + 332 MiB | 1 GiB, 768 MiB |
| fx_rates_mcp, postgres, registry, agentgateway | 210 MiB | 205 MiB | 256, 256, 192, 256 MiB |
| **Total, agents on Ollama** | **5.3 GiB** | **4.6 GiB** | |
| **Total, agents on the Gemini free tier** | **3.0 GiB** | **2.3 GiB** | |

With a Gemini key, Ollama stays unloaded unless a fallback reaches it. `docker stats` counts the model's
memory-mapped file only once it is in use, so the first Ollama answer shows less; the table is the warm figure.
The small profile was also run with **every container capped at 6 GiB and no swap** (Docker Desktop's budget on an
8 GB laptop): see `labs/ch05/small-6g.out.txt`.

- **8 GB laptop:** use `--small`, and give Docker 6 GB (Windows: `.wslconfig`; macOS: Docker Desktop settings).
  Close the browser tabs you do not need.
- **16 GB or more:** the full profile.
- Ollama keeps one model loaded (`OLLAMA_MAX_LOADED_MODELS=1`): two at once take 5.7 GB on their own.

## Windows notes

- Use Git Bash for the scripts (they set `MSYS_NO_PATHCONV=1` so Git Bash does not rewrite container paths).
- **WSL memory:** see Step 2.
- **Antivirus and MCP:** an antivirus "web shield" can rewrite plain-HTTP requests to `/mcp` on your own machine
  and break MCP with "peer unexpectedly closed connection". The lab keeps every MCP call inside Docker, so it is not
  affected; if you run an MCP server directly on Windows, add an exclusion or run it in WSL.
- **a2a-cli** (chapter 7): `scripts/get_a2a_cli.sh` downloads it on Linux and macOS. On Windows, download
  `a2a_0.5.0_windows_amd64.zip` from the a2a-cli v0.5.0 release on GitHub, compare `Get-FileHash` with the release's
  `checksums.txt`, and run `a2a.exe` from PowerShell.
- The repository forces LF line endings (`.gitattributes`): shell scripts break with CRLF.

## Run it on a cloud VM

Any VM with Docker works. This is the Google Cloud recipe the labs were tested with: a **dedicated network that
accepts SSH only from Google's IAP range**, a Spot VM with **no service account** (it cannot call any Google API by
itself), and an ephemeral public IP for outbound downloads only (no inbound rule except IAP SSH).

```bash
P=your-project-id; R=europe-west2; Z=europe-west2-b
gcloud compute networks create mesh-lab-vpc --project $P --subnet-mode=custom
gcloud compute networks subnets create mesh-lab-subnet --project $P --network mesh-lab-vpc --region $R --range 10.61.0.0/24
gcloud compute firewall-rules create mesh-lab-iap-ssh --project $P --network mesh-lab-vpc \
  --direction INGRESS --allow tcp:22 --source-ranges 35.235.240.0/20 --target-tags mesh-lab
ssh-keygen -t ed25519 -N "" -f ~/.ssh/mesh-lab                    # a key for this VM only
echo "mesh:$(cat ~/.ssh/mesh-lab.pub)" > /tmp/mesh-lab-keys.txt
gcloud compute instances create mesh-lab-vm --project $P --zone $Z --machine-type e2-standard-8 \
  --provisioning-model=SPOT --instance-termination-action=DELETE \
  --image-family ubuntu-2404-lts-amd64 --image-project ubuntu-os-cloud --boot-disk-size 50GB \
  --subnet mesh-lab-subnet --tags mesh-lab --no-service-account --no-scopes \
  --metadata-from-file ssh-keys=/tmp/mesh-lab-keys.txt
```

Connect through an IAP tunnel and plain OpenSSH (on Windows, `gcloud compute ssh` can fail with "Server refused our
key"; this recipe works in Git Bash, macOS and Linux alike). In one terminal:

```bash
gcloud compute start-iap-tunnel mesh-lab-vm 22 --local-host-port=localhost:2222 --zone $Z --project $P
```

In another, with port forwards for the screens:

```bash
ssh -i ~/.ssh/mesh-lab -p 2222 mesh@localhost \
  -L 8000:127.0.0.1:8000 -L 6006:127.0.0.1:6006 -L 4000:127.0.0.1:4000 -L 15000:127.0.0.1:15000 -L 8070:127.0.0.1:8070
```

Then follow Steps 2 (Linux) to 7 on the VM. Copy your Gemini key over the same tunnel, never through a shared disk:
`scp -i ~/.ssh/mesh-lab -P 2222 aistudio.env mesh@localhost:the-agent-mesh/local/secrets/`.
**Delete everything when you finish** (the VM, then the firewall rule, subnet and network):

```bash
gcloud compute instances delete mesh-lab-vm --zone $Z --project $P --quiet
gcloud compute firewall-rules delete mesh-lab-iap-ssh --project $P --quiet
gcloud compute networks subnets delete mesh-lab-subnet --region $R --project $P --quiet
gcloud compute networks delete mesh-lab-vpc --project $P --quiet
```

## Optional: Google Cloud Model Armor (chapter 13)

The guard can also call Model Armor's standalone API (it has a free monthly allowance). You need a Google Cloud
project with the Model Armor API on. Make a template in a region that offers the filters you want (europe-west2 has
no malicious-link filter; europe-west1 has), then:

```bash
# in local/.env
MODEL_ARMOR_LOCATION=europe-west1
MODEL_ARMOR_TEMPLATE=projects/your-project-id/locations/europe-west1/templates/fern-guard
```

and `docker compose -f local/docker-compose.yml up -d guard`. The guard needs a short-lived access token in
`local/secrets/ma/modelarmor.token`: `bash scripts/push_ma_token.sh` on a laptop with gcloud, or pipe one to a VM as
that script's comments show. Never copy or mount your gcloud configuration folder. A token lasts up to an hour; when
it expires the guard **fails closed** (every message is refused) until you push a fresh one. Delete the template when
you finish.

## When something goes wrong

| What you see | Why, and what to do |
|---|---|
| `500 ... upstream call failed: Connect: Connection refused` from the gateway, after you recreated `fx_agent` or `fx_rates_mcp` | agentgateway v1.7.0 keeps a backend's address once resolved; a recreated container has a new one. `docker compose -f local/docker-compose.yml restart agentgateway` (the labs do it for you) |
| Ask Fern's first answer after a restart is slow | `adk web` loads the agent on the first request, not at start |
| The FX answer is the fixed "exchange-rate service is not available" reply | the FX agent is down, refused by the gateway, or not alive in the registry: `bash labs/ch09/run.sh` shows which |
| Every message gets "I can't help with that here" | the guard is down or one of its engines errors (for example an expired Model Armor token): it fails closed. `docker compose -f local/docker-compose.yml logs guard` |
| HTTP 429 or 503 from Gemini | the free tier's per-minute limit, or the model is busy. On `mesh-free` LiteLLM falls back by itself; wait a minute for the rest |
| `set: pipefail: invalid option name` | the scripts were checked out with Windows line endings; clone again (the repository forces LF) |
| preflight says a port is taken | another program uses it: change the port in `local/.env` (the names are in `local/docker-compose.yml`, for example `ASK_FERN_PORT=8001`) |

## Stop and clean up

```bash
bash scripts/down.sh                    # stop; keeps data, keys and the model
bash scripts/down.sh --wipe             # also delete volumes, local/secrets and local/.env
bash scripts/down.sh --wipe --images    # and the two images this repo builds
```

The pulled images (Ollama, LiteLLM, Phoenix, Postgres, agentgateway, Python) stay in Docker until you remove them
with `docker image rm`.

## Versions (pinned, checked live)

| Component | Version | Note |
|---|---|---|
| google-adk[a2a,eval] | 2.15.1 | refuses plain http to a remote agent that is not on loopback |
| a2a-sdk[http-server] | 1.3.1 | |
| fastmcp / mcp | 4.2.6 / 2.3.0 | |
| google-genai | 2.34.0 | |
| LiteLLM client (in the agents) | 1.109.5 | google-adk[eval] 2.15.1 needs litellm below 1.110.0 |
| LiteLLM proxy (image) | v1.111.0 | pinned apart from the client |
| agentgateway | v1.7.0 | |
| Phoenix | version-21.2.1 | auth off: local only |
| Ollama | 0.40.15, model qwen2.5:3b | llama3.2:3b was unreliable with tool calls |
| PostgreSQL | 16.11 | LiteLLM's database |
| LLM Guard | 0.3.16 (Python 3.12, torch 2.7.1 CPU) | needs Python below 3.13; last release 2025 |
| Presidio analyzer | 2.2.358, spaCy en_core_web_sm | |
| OpenTelemetry | SDK 1.45.2, instrumentation 0.66b2 | |
| Python | 3.13 (agents), 3.12 (guard) | |
| a2a-cli | 0.5.0 | chapter 7 |
| google-cloud-aiplatform (deploy client, managed path) | 2.10.0 | `agentplatform.Client(...).runtimes` |
| gcloud (managed path) | 594 or later | agent-registry, agent-gateways, `--functional-type` |
| Gemini on Vertex AI (managed path) | gemini-3.8-flash, global endpoint | |
| ruff / pytest (CI) | 0.17.6 / 9.0.1 | |
| Docker / Compose | 29.x / 2.40 (2.20 or later) | buildx recommended |

## Layout

```
local/            docker-compose.yml, .env.example, images/ (two Dockerfiles, the agents' pins)
agents/ask_fern/  Ask Fern: the orchestrator, branch_info, guard callbacks, the FX fail-safe
fx_agent/         the FX agent and its A2A server
fx_rates_mcp/     the MCP server (and try_it.py for chapter 6)
mesh_common/      tracing, identity, the registry client, the model alias
registry/         the registry service
guard/            the guard service and the UK recognisers
gateway/          agentgateway's configuration
litellm/          LiteLLM's configuration: the model chain
evals/            adk eval set, deterministic metrics, a unit test
redteam/          the red-team prompts (fake data) and the runner
scripts/          preflight, up, down, ask, make_tokens and the lab helpers
labs/chNN/        one run.sh per chapter and its recorded output
docs/diagrams/    the two architectures (PNG and draw.io)
cloud/            the managed path on Google Cloud: scripts, deploy client, runtime entry, policies (cloud/README.md)
ci/               the red-team gate and its baseline (chapter 25)
tests/            unit tests run by the pull-request checks
.github/workflows pr-checks.yml and the gated deploy.yml (chapter 25)
docs/runbook.md   the day-two runbook (chapter 26)
```

## Security notes

- Every port binds to 127.0.0.1. `local/.env` and `local/secrets/` hold random passwords, the signing key, the
  tokens, the LiteLLM keys and your Gemini key; both are in `.gitignore`.
- The tokens are a **lab** identity scheme (one RSA key, 8-hour JWTs, made by `scripts/make_tokens.py`). In
  production your platform issues identities.
- **Only the gateway can reach the agents.** The Compose file puts `fx_agent` on an internal network (`fx_net`) and
  `fx_rates_mcp` on another (`mcp_net`); Ask Fern, the guard and the lab tools are not on either, so a direct call
  from them to `fx-agent:8081` or `fx-rates-mcp:8090` fails, by name and by IP address (chapter 11 shows it). Both
  networks are internal (no internet); `fx_rates_mcp` reaches the rates API through a small network of its own
  (`mcp_egress`) that nothing else joins.
- **What can still technically reach them:** besides `agentgateway`, the services the agents themselves call share
  their networks: `registry` and `phoenix` (on `fx_net` and `mcp_net`) and `litellm` (on `fx_net`). They never call
  the agents, but nothing at the network level stops them. In production, a network policy (Kubernetes) or a
  firewall rule (VMs) narrows this to the gateway alone. On the managed path (`cloud/`) the agents and the MCP
  server are reached only through Google's front ends, which check IAM on every call.

## Licence

Apache License 2.0: see [LICENSE](LICENSE) and [NOTICE](NOTICE).
