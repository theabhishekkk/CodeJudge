# CodeJudge

> **Grade generated code without trusting it.**

CodeJudge is a self-hostable online judge and evaluation harness for AI-generated code. Submit one solution or a full experiment batch; each test runs in a fresh, resource-limited Docker sandbox—not in the API process.

[![CI](https://github.com/theabhishekkk/CodeJudge/actions/workflows/ci.yml/badge.svg)](https://github.com/theabhishekkk/CodeJudge/actions/workflows/ci.yml)

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/API-FastAPI-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/UI-React-61DAFB?logo=react&logoColor=black)
![Docker](https://img.shields.io/badge/Execution-Docker-2496ED?logo=docker&logoColor=white)

**Python 3 · C++17 · JavaScript · Java · Go · Rust · AC / WA / CE / RE / TLE / MLE · batch runs · pass@k model comparison**

![Live batch results](docs/screenshots/batch.png)

CodeJudge answers two questions:

- **Is this code correct?** Submit a solution in the browser and get a verdict with time and memory for every test.
- **Which model writes better code?** Submit hundreds of generated samples in one batch, then compare models by pass rate and pass@k.

<details>
<summary>More screenshots</summary>

| Browse problems | Solve a problem |
|---|---|
| ![Problem list](docs/screenshots/problems.png) | ![Problem workspace](docs/screenshots/problem.png) |
| **Inspect a submission** | **Compare models** |
| ![Submission result](docs/screenshots/submission.png) | ![Model comparison](docs/screenshots/models.png) |
| **Dashboard** | **Light theme** |
| ![Dashboard](docs/screenshots/dashboard.png) | ![Problem list in the light theme](docs/screenshots/light.png) |

</details>

## Contents

- [Features](#features)
- [Choose how to run it](#choose-how-to-run-it)
- [Quickstart](#quickstart)
- [Share a demo from a Windows laptop](#share-a-demo-from-a-windows-laptop)
- [Install on a public server](#install-on-a-public-server)
- [Back up, move, or remove CodeJudge](#back-up-move-or-remove-codejudge)
- [How grading works](#how-grading-works)
- [Architecture](#architecture)
- [Using the application](#using-the-application)
- [Batch input formats](#batch-input-formats)
- [API](#api)
- [Evaluate a code LLM](#evaluate-a-code-llm)
- [Reproduce the paper](#reproduce-the-paper)
- [Seed data and research scripts](#seed-data-and-research-scripts)
- [Configuration](#configuration)
- [Development and verification](#development-and-verification)
- [Security and limitations](#security-and-limitations)
- [Deployment and upgrades](#deployment-and-upgrades)
- [Windows & WSL2 troubleshooting](#windows--wsl2-troubleshooting)
- [License](#license)

## Features

| Area | What you get |
|---|---|
| **Safe execution** | A fresh container per test with no network and limits on CPU, memory, processes, and files |
| **Six languages** | Python 3, C++17, JavaScript (Node.js 22), Java 21, Go 1.24, and Rust; compiled languages build once per submission |
| **Problem catalog** | 110 problems (53 easy, 45 medium, 12 hard) across 19 topics, with 611 tests checked against reference solutions |
| **Coding workspace** | Editor with syntax highlighting and auto-indent, saved drafts, results next to your code, solved tracking, and light and dark themes |
| **Batch runs** | Source files, JSONL, JSON, or CSV; live progress, filters, cancel, re-run failed items, and CSV export |
| **Model comparison** | Pass rate, pass@1/5/10, verdict mix, and median accepted time per model |
| **Code LLM benchmarks** | HumanEval and MBPP graded with their own assertions, and a generator for any OpenAI-compatible model server |
| **Resilience** | Work lost in a worker crash is graded again automatically, and interactive submissions run ahead of batches |
| **Research scripts** | Command-line benchmark, metrics, and load-test tools |
| **Optional AI coach** | Hints, explanations, and reviews from a local Ollama model; off by default |

## Choose how to run it

| Goal | Command | Details |
|---|---|---|
| Use it on your own computer | `make start` | [Quickstart](#quickstart) |
| Show it to others from a Windows laptop, free and without an account | `scripts\demo.ps1` | [Share a demo](#share-a-demo-from-a-windows-laptop) |
| Run it permanently on one Linux server with HTTPS | `sudo bash scripts/setup_server.sh` | [Public server](#install-on-a-public-server) |
| Score a code model on HumanEval or MBPP | `scripts/generate_samples.py`, `scripts/benchmark.py` | [Evaluate a code LLM](#evaluate-a-code-llm) |
| Change the code and test it | `make test`, `make lint`, `make frontend` | [Development](#development-and-verification) |
| Repeat the paper's experiments | `scripts/experiments.py` | [Reproduce the paper](#reproduce-the-paper) |

## Quickstart

**On Windows**, prepare WSL once and then run every command in the Ubuntu terminal:

1. In PowerShell, run `wsl --install -d Ubuntu`, then restart if asked.
2. Install [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/). Under **Settings → Resources → WSL integration**, enable Ubuntu.
3. In Ubuntu, run `sudo apt update && sudo apt install -y git make python3 python3-venv`.
4. Clone into your Ubuntu home folder, not under `/mnt/c`, where file access is slow.

**On every system**, you need [Docker](https://docs.docker.com/get-docker/) with the Compose plugin, `make`, and Bash (Linux, macOS, or WSL). The first run downloads and builds the images, so it takes several minutes.

```bash
git clone https://github.com/theabhishekkk/CodeJudge.git
cd CodeJudge
make start
```

Open <http://localhost:5173> and register, or sign in with the development admin account from `.env` (`admin@example.com` / `change-me-before-deploy` unless you changed it).

| Service | URL |
|---|---|
| Web app | <http://localhost:5173> |
| Interactive API docs | <http://localhost:8000/docs> |
| API health | <http://localhost:8000/api/health> |
| RabbitMQ management | <http://localhost:15672> |

`make start` creates `.env` from `.env.example` if it is missing, builds the six sandbox images, starts every service, applies migrations, adds the admin account and problems, and starts a worker. It is safe to run again. To change passwords, run `cp .env.example .env` and edit the file *before* the first start.

Check the whole pipeline (needs Python 3; it signs in with the admin account from `.env` and adds one 12-submission batch to it):

```bash
make smoke
```

Everyday commands:

```bash
docker compose --profile worker ps               # what is running
docker compose --profile worker logs -f worker   # follow the worker's log (Ctrl+C to leave)
make down                                        # stop everything, keep the data
make start                                       # start again
```

Your data stays in the `postgres_data` volume.

> **Trust boundary:** the worker container mounts `/var/run/docker.sock`, which gives it root-equivalent control of the Docker host. Use this setup on a trusted machine, and read [Deployment](docs/DEPLOYMENT.md) before exposing CodeJudge to the internet.

### Make targets

| Command | Purpose |
|---|---|
| `make start` | Set up and start everything, including a worker |
| `make up` / `make down` | Start the services without a worker / stop everything and keep the data |
| `make images` | Build the six sandbox images |
| `make migrate` / `make seed` | Apply database migrations / add the admin account, problems, and tests |
| `make benchmarks` | Import HumanEval and MBPP |
| `make worker` | Run a worker on the host instead of in Docker |
| `make smoke` | Check six languages and every verdict on the running stack |
| `make test` / `make lint` / `make test-docker` | Backend unit tests / lint / real sandbox tests |
| `make frontend` | Install, type-check, and build the frontend |

### Run the worker on the host

This is useful when developing the worker. It needs Python 3.11+. Start the other services, then run the worker in a virtual environment:

```bash
cp .env.example .env   # only when .env does not already exist
make images
make up migrate seed
python3 -m venv .venv && source .venv/bin/activate
python -m pip install -e 'backend[dev]'
make worker WORKER_POOL=threads WORKER_CONCURRENCY=4
```

`make worker` loads `.env` and includes Celery Beat, so do not run the Compose `worker` and `beat` services at the same time. Stop it with Ctrl+C.

### Vite development frontend

The Compose frontend serves the production build on port 5173. To use Vite hot reload instead, stop that service first, install the locked dependencies, then run:

```bash
docker compose stop frontend
cd frontend
npm ci
npm run dev
```

Vite listens on <http://localhost:5173> and uses `VITE_API_URL`, defaulting to `http://localhost:8000/api`. The API must allow the frontend origin in `CORS_ALLOW_ORIGINS`.

## Share a demo from a Windows laptop

`scripts/demo.ps1` runs the full stack and gives it a temporary public HTTPS address through a [Cloudflare quick tunnel](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/). It needs no Cloudflare account, card, or domain.

**1. Install Docker once.** If you have Docker Desktop, skip this step. Otherwise, this puts Linux and Docker into one folder on a drive of your choice (about 10 GB after the first start). Run it in PowerShell:

```powershell
wsl --install Ubuntu-24.04 --name codejudge --location D:\CodeJudge-docker --no-launch
wsl -d codejudge -u root -- sh -c "apt-get update && apt-get install -y docker.io docker-buildx docker-compose-v2"
```

If Windows does not know these options, run `wsl --update` first. If WSL is new on the computer, restart Windows when asked and repeat the first command.

**2. Run the demo** from the project folder in PowerShell:

```powershell
# Optional: download and build everything in advance, without a public address
powershell -ExecutionPolicy Bypass -File scripts\demo.ps1 -Prepare

# Start: prints the public address and the admin sign-in
powershell -ExecutionPolicy Bypass -File scripts\demo.ps1

# Show the admin password again
Select-String ADMIN_PASSWORD .env.demo

# Stop: takes the address offline and keeps the data
powershell -ExecutionPolicy Bypass -File scripts\demo.ps1 -Stop
```

- Every start creates a new address. It works while the laptop is awake and online.
- Anyone with the address can register and run code in the sandboxes, so stop the demo when you are done.
- The demo has its own database and random passwords, separate from `make start`.
- To remove the Linux from step 1 together with all demo data, run `wsl --unregister codejudge`.

## Install on a public server

One script installs Docker, all services, workers, and HTTPS on an Ubuntu 24.04 server (x86 or ARM). Open TCP ports 80 and 443 in the provider's firewall, connect with SSH, and run:

```bash
sudo git clone https://github.com/theabhishekkk/CodeJudge.git /opt/codejudge
sudo ADMIN_EMAIL=you@example.com bash /opt/codejudge/scripts/setup_server.sh
```

It prints the address, such as `https://203-0-113-7.sslip.io`. To use your own domain, point it to the server first and add `DOMAIN=judge.example.com` before `bash`.

```bash
sudo grep ^ADMIN_ /opt/codejudge/.env      # show the admin sign-in
sudo git -C /opt/codejudge pull && sudo bash /opt/codejudge/scripts/setup_server.sh   # update
```

Use a server without any other purpose, because the worker controls Docker on it. [Deployment](docs/DEPLOYMENT.md) has a step-by-step guide for a free Oracle Cloud machine and for setups with several hosts.

## Back up, move, or remove CodeJudge

GitHub holds the code, the problems, and these instructions. It does **not** hold your accounts, submissions, and batches (they are in the `postgres_data` Docker volume) or your `.env` file. A fresh clone starts with an empty history.

**Back up** the database while CodeJudge is running, then copy the file and your `.env` somewhere safe. Keep both private: the backup contains email addresses and password hashes.

```bash
docker compose exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB"' > codejudge.dump
```

**Restore** on a new computer. Clone the repository, put your `.env` in it, copy `codejudge.dump` next to it, and run:

```bash
make start
docker compose --profile worker stop api worker beat
docker compose exec -T postgres sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner' < codejudge.dump
make start
```

The second `make start` upgrades a backup made by an older version.

**Update** to the latest version with `git pull && make start`.

**Remove everything**, including all accounts and submissions. This cannot be undone:

```bash
docker compose --profile worker --profile ai down --volumes --rmi local
docker image rm codejudge-py:2 codejudge-cpp:2 codejudge-js:2 codejudge-java:2 codejudge-go:2 codejudge-rust:2
```

Then delete the `CodeJudge` folder.

## How grading works

1. The API validates the submission, stores it as `PENDING`, and puts it on the queue.
2. A worker compiles C++, Java, Go, or Rust once, in a separate container with its own limits. A build that fails gets `CE`.
3. Each test runs in a new container that mounts the build read-only. By default grading stops at the first failed test.
4. The worker compares the output outside the sandbox, records time and memory, and stores the verdict.

| Verdict | Meaning |
|---|---|
| `AC` | Accepted: every test passed |
| `WA` | Wrong Answer: the program ran, but its output was incorrect |
| `CE` | Compile Error: the code did not compile |
| `RE` | Runtime Error: the program crashed or exited with an error |
| `TLE` | Time Limit Exceeded: too much CPU time, or elapsed time over three times that allowance plus one second |
| `MLE` | Memory Limit Exceeded |

**pass@k** is the estimated chance that at least one of *k* samples for a problem is accepted. It is averaged over problems that have at least *k* samples.

## Architecture

```text
Browser / API client
        │
        ▼
FastAPI ─── PostgreSQL
   │           ▲
   ├── Redis   │
   ▼           │
RabbitMQ → Celery worker → compile once → fresh Docker sandbox per test
```

- **FastAPI** handles authentication, problems, single and batch submission requests, history, and statistics.
- **PostgreSQL** stores users, problems, test cases, batches, submissions, and per-test metrics.
- **RabbitMQ and Celery** provide asynchronous grading on the priority-enabled `codejudge` queue.
- **Redis** is used as the Celery result backend, for per-host sandbox capacity leases, worker heartbeats, and recovery coordination.
- **Compiled languages** (C++, Java, Go, Rust) are built once per submission in a separate container with its own limits. Every test then mounts that build read-only, so compiler time and memory never count against a solution.
- **Docker** runs each untrusted solution in a short-lived, resource-limited container with networking disabled.
- **Celery Beat** periodically recovers stale queued work and finalizes batches after worker loss.
- **React, TypeScript, and Vite** provide registration/login, problem solving, batch creation/history/live progress, submission polling/history, and the dashboard.

### Project layout

```text
backend/codejudge/api/      FastAPI app: routes, validation, authentication, rate limits
backend/codejudge/bench/    HumanEval and MBPP loading, and assembly of model replies
backend/codejudge/core/     Settings, database models, output comparison, verdict rules
backend/codejudge/worker/   Celery tasks, sandbox control, and the in-container runner
backend/scripts/            Problem catalog, reference solutions, and seeding
backend/tests/              Unit tests and Docker integration tests
frontend/src/               React and TypeScript app
paper/                      Conference paper with its data and analysis
sandbox/                    One Dockerfile per language
scripts/                    Demo, server setup, sample generation, benchmark, metrics, experiments
docs/                       Architecture, design decisions, and deployment
```

More detail: [Architecture](docs/ARCHITECTURE.md), [Design decisions](docs/DECISIONS.md), [Deployment](docs/DEPLOYMENT.md).

## Using the application

1. Register at `/register` or sign in at `/login`.
2. Choose a challenge from `/problems`. Filter by difficulty, topic, or progress, search by title, or let CodeJudge pick an unsolved problem. Problems you solve yourself are ticked off; batch results do not count.
3. Select any supported language, edit its starter code, and submit. Every problem can be solved in Python 3, C++17, JavaScript, Java, Go, or Rust.
4. Press Ctrl+Enter or **Submit solution**. The verdict and each test appear below the editor as they finish. **Full result** opens the submission page with wall and CPU time, peak memory, per-test metrics, and your code. Hidden inputs and expected outputs are never shown. Compiler messages are shown for `CE`; a program's stderr is shown for `RE` only when a public sample failed.
5. Review history at `/submissions` and runtime, memory, pass-rate, and verdict statistics at `/dashboard`.
   The dashboard highlights overall pass rate, accepted submissions, runtime and memory summaries, recent submissions, and verdict distribution.
   Open `/verdict-guide` for the full meanings of `AC`, `WA`, `CE`, `RE`, `TLE`, and `MLE`.
6. Create a batch at `/batch`, then monitor it at `/batches` or `/batch/{id}`. The batch page accepts source files, JSONL, JSON, or CSV; it validates and previews rows before submission. The seeded A+B problem can be used with the 120-sample demo button to exercise correct, wrong, runtime-error, timeout, and memory-limit verdicts.
7. Compare models at `/models`. Every graded submission with a model name counts; the table shows pass rate, pass@1/5/10, verdict mix, and median accepted time. pass@k is averaged over problems with at least k samples.

The frontend stores the JWT access token in local storage and attaches it to authenticated API calls. Unauthorized responses sign the user out; API/network and rate-limit errors appear as notices.

### Optional local AI coach

The problem page includes an optional coach for hints, approach explanations, and code review. It is disabled by default and uses only a locally hosted Ollama service; CodeJudge does not send source code or questions to a hosted AI provider. When enabled, the current solution and optional question are sent to the configured local Ollama instance. Problem statements and public examples may be included in the prompt; hidden tests and expected answers are never queried or sent. The coach reasons about code but does not execute it.

With the Compose stack running:

1. Set `AI_ENABLED=true` in `.env`.
2. Start the optional Ollama service and download the configured model:

   ```bash
   docker compose --profile ai up -d ollama
   docker compose exec ollama ollama pull qwen2.5-coder:3b
   docker compose up -d api
   ```

The model download can be several gigabytes and local inference speed depends on available CPU/GPU memory. To disable the feature, set `AI_ENABLED=false` and recreate the API container. The API accepts only local service URLs (`localhost`, loopback, `ollama`, or `host.docker.internal`), has bounded prompt sizes/timeouts, and limits coach requests per user. Do not enable this feature if the configured Ollama service is not trusted.

The authenticated AI endpoints are `GET /api/ai/status` and `POST /api/ai/coach`. The coach request accepts `problem_id`, `mode` (`hint`, `explain`, or `review`), `language_id`, optional `source_code` (up to 64 KiB), and optional `question` (up to 1,500 characters). It returns the model response as plain text; it does not run code or return tests.

### Batch creation and monitoring

The batch page (`/batch`) provides three input modes:

1. **Source files:** drop or select `.py`, `.cpp`, `.cc`, `.js`, `.java`, `.go`, or `.rs` files. Choose one problem for the selected files; file extensions determine the language, and filenames are used as sample IDs.
2. **Upload data:** upload a `.jsonl`, `.json`, or `.csv` file. Download the six-language A+B CSV template for working sample submissions, or download the separate problem catalog with IDs, public statements, limits, and supported language IDs. The catalog intentionally contains no hidden tests.
3. **Paste JSONL:** enter one submission object per line.

The page validates inputs locally, lists row/line errors, shows a preview, and displays the total number of submissions after repeats. Optional batch and model names are available. The **Load demo batch** button creates 120 samples for the seeded A+B problem. On the live page, view progress and ETA, verdict distribution, timing/memory metrics, filter and sort submissions, export CSV, cancel pending work, re-run failed items, or copy a link. Demo batches additionally show expected-versus-actual verdict checks.

`/batches` lists prior batches; `/batch/{id}` opens a batch. Batch links and all batch endpoints require authentication and are restricted to the owning user (admins can access according to API authorization rules).

## Batch input formats

Every input row has these fields:

| Field | Required | Valid values / limit |
|---|---:|---|
| `problem_id` | Yes | Positive integer for an existing problem |
| `language_id` | Yes | `python3`, `cpp17`, `javascript`, `java`, `go`, or `rust` |
| `source_code` | Yes | Non-empty string, at most 64 KiB UTF-8 |
| `sample_id` | No | String of at most 255 characters |

JSONL contains one object per non-empty line:

```jsonl
{"problem_id":1,"language_id":"python3","source_code":"print(sum(map(int, input().split())))","sample_id":"python-model-a-001"}
{"problem_id":1,"language_id":"cpp17","source_code":"#include <iostream>\nint main(){int a,b; std::cin>>a>>b; std::cout<<a+b<<'\\n';}","sample_id":"cpp-model-b-001"}
```

JSON may be an array of rows or an object with an `items` array:

```json
{
  "items": [
    {
      "problem_id": 1,
      "language_id": "python3",
      "source_code": "print(sum(map(int, input().split())))",
      "sample_id": "sample-001"
    }
  ]
}
```

CSV must include `problem_id`, `language_id`, and `source_code` headers; `sample_id` is optional. Quote source code containing commas, quotes, or newlines using standard CSV quoting:

```csv
problem_id,language_id,source_code,sample_id
1,python3,"print(sum(map(int, input().split())))",sample-001
1,cpp17,"#include <iostream>
int main() { int a, b; std::cin >> a >> b; std::cout << a + b << '\n'; }",sample-002
```

Batch requests support `repeats` from 1 to 10. The server creates a separate submission for each input/repeat pair and assigns zero-based `repeat_index` values. At the default `BATCH_MAX_ITEMS=500`, the number of input rows multiplied by repeats cannot exceed 500. The HTTP request body defaults to 20 MiB; source code has the stricter per-item 64 KiB limit. Validation is performed before the batch is stored; invalid rows return HTTP 422 with item indexes and field-level messages.

The per-user batch creation rate defaults to 20 per hour. The limit on pending and running submissions defaults to 1,000 per user and may reject creation with HTTP 429. Batch jobs use RabbitMQ priority 1, while interactive single submissions use priority 5, so interactive submissions are favored when both are queued.

## API

All routes are under `/api`. Interactive documentation is at <http://localhost:8000/docs>.

| Method and path | Access | Description |
|---|---|---|
| `GET /api/health` | Public | Service health |
| `POST /api/auth/register`, `POST /api/auth/login` | Public | Return an access token |
| `GET /api/problems?dataset=`, `GET /api/problems/{id}` | User | List problems, or one benchmark's tasks / show one with its public samples |
| `POST /api/problems` | Admin | Add a problem with its tests |
| `POST /api/submissions` | User | Submit one solution |
| `GET /api/submissions`, `GET /api/submissions/{id}` | User | List your submissions / show one result |
| `GET /api/stats/summary`, `GET /api/stats/models` | User | Your statistics / model comparison |
| `GET /api/ai/status`, `POST /api/ai/coach` | User | Optional local AI coach |
| `/api/batches...` | User | See the [batch API reference](#batch-api-reference) |

### API examples

Register and capture the access token:

```bash
TOKEN=$(curl -sS -X POST http://localhost:8000/api/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"email":"user@example.com","password":"secret123"}' | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')
```

Get the problem list and public samples:

```bash
curl -sS http://localhost:8000/api/problems \
  -H "Authorization: Bearer $TOKEN"

curl -sS http://localhost:8000/api/problems/1 \
  -H "Authorization: Bearer $TOKEN"
```

Admins can add a problem with its public samples and hidden cases. Sign in as the seeded admin first. The new problem is immediately available in all six languages:

```bash
ADMIN_TOKEN=$(curl -sS -X POST http://localhost:8000/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"admin@example.com","password":"change-me-before-deploy"}' | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')

curl -sS -X POST http://localhost:8000/api/problems \
  -H "Authorization: Bearer $ADMIN_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"title":"Product","statement":"Read two integers and print their product.","difficulty":"easy","topic":"Math","time_limit_ms":1000,"memory_limit_mb":128,"tests":[{"ordinal":1,"input":"3 4\n","expected_output":"12\n","is_hidden":false},{"ordinal":2,"input":"-2 5\n","expected_output":"-10\n","is_hidden":true}]}'
```

Submit an A+B solution. The API responds with HTTP `202` and a submission ID; poll that ID for the result:

```bash
SUBMISSION_ID=$(curl -sS -X POST http://localhost:8000/api/submissions \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"problem_id":1,"language_id":"python3","source_code":"print(sum(map(int, input().split())))"}' \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')

curl -sS "http://localhost:8000/api/submissions/$SUBMISSION_ID" \
  -H "Authorization: Bearer $TOKEN"
```

List submissions and view your statistics:

```bash
curl -sS 'http://localhost:8000/api/submissions?limit=50&offset=0' \
  -H "Authorization: Bearer $TOKEN"

curl -sS http://localhost:8000/api/stats/summary \
  -H "Authorization: Bearer $TOKEN"
```

The UI also accepts `/submissions` as an alias for submission create/read/list routes. Hidden test data is never included in problem details or submission results.

### Batch API

All routes below are under `/api`. Authenticate with a bearer access token, returned by `POST /api/auth/register` or `POST /api/auth/login`. `make seed` creates the admin account; on an unseeded development database, the first registered user becomes the admin instead.

Create a batch with JSON items. CSV and JSONL files can also be uploaded in the UI or passed to the benchmark script:

```bash
BATCH_ID=$(curl -sS -X POST http://localhost:8000/api/batches \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"name":"example","model_name":"model-x","repeats":1,"items":[{"problem_id":1,"language_id":"python3","source_code":"print(sum(map(int, input().split())))","sample_id":"sample-1"}]}' \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')

curl -sS "http://localhost:8000/api/batches/$BATCH_ID" \
  -H "Authorization: Bearer $TOKEN"
curl -sS "http://localhost:8000/api/batches/$BATCH_ID/items?limit=50&offset=0" \
  -H "Authorization: Bearer $TOKEN"
curl -sS "http://localhost:8000/api/batches/$BATCH_ID/export.csv" \
  -H "Authorization: Bearer $TOKEN" -o batch.csv
```

Batch endpoints also support cancellation (`POST /api/batches/{id}/cancel`), re-running failed items (`POST /api/batches/{id}/rerun-failed`), and item filters for status, verdict, problem, language, and sort order. Cancellation stops pending submissions; already-running sandboxes finish normally. `GET /api/stats/summary?batch_id={id}` scopes statistics to an owned batch. All batch endpoints enforce ownership. Hidden test data is never included in problem details or submission results.

### Batch API reference

| Method and path | Description |
|---|---|
| `POST /api/batches` | Create and queue a batch; returns HTTP 202 with batch `id`, expanded `total`, and initial `status` |
| `GET /api/batches?limit=50&offset=0` | List the authenticated user's batches and progress summaries |
| `GET /api/batches/{id}` | Fetch batch status, item counts, verdict distribution, throughput/ETA, and timing/memory summaries |
| `GET /api/batches/{id}/items` | Fetch a page of result rows; defaults to 50 rows, maximum 100 |
| `GET /api/batches/{id}/export.csv` | Download all batch result rows as CSV |
| `POST /api/batches/{id}/cancel` | Cancel pending rows; rows already running are allowed to finish |
| `POST /api/batches/{id}/rerun-failed` | Create a new batch containing errored or non-AC completed items |
| `GET /api/stats/summary?batch_id={id}` | Return regular statistics scoped to an owned batch |
| `GET /api/stats/models?dataset=humaneval` | Compare your models by pass rate and pass@1/5/10, optionally on one benchmark; only `COMPLETED` submissions count |

`GET /api/batches/{id}/items` accepts `limit` (1–100), `offset` (0 or higher), `verdict`, `status`, `problem_id`, `language_id`, `sort`, and `include_code`. Supported sort fields are `created_at`, `status`, `verdict`, `problem_id`, `language_id`, `wall_ms`, and `memory_kb`; prefix a field with `-` for descending order (for example `sort=-wall_ms`). `include_code` defaults to false. CSV export includes submission identifiers, model/sample metadata, repeat index, verdict/status, resource measurements, timestamps, and bounded error detail; it does not export source code or hidden test inputs.

Batch status is `RUNNING`, `COMPLETED`, or `CANCELLED`. Submission status is `PENDING`, `RUNNING`, `COMPLETED`, `ERROR`, or `CANCELLED`. A completed submission has a verdict: `AC`, `WA`, `CE`, `RE`, `TLE`, or `MLE`. Poll the batch summary and items endpoint rather than relying on Celery task result IDs.

Creation validation checks every problem/language/source row before insertion. It also checks the configured batch size, per-user rate limit, and active-submission limit. Typical errors are HTTP 401 for missing/invalid authentication, 403 for a resource not owned by the caller, 404 for a missing batch/problem, 422 for invalid request data, 429 for rate/active-submission limits, and 503 if Redis-backed rate limiting is unavailable. A 429 response may include `Retry-After`.

### Example: cancel or re-run a batch

```bash
# Cancellation leaves running items alone; only pending items are cancelled.
curl -sS -X POST "http://localhost:8000/api/batches/$BATCH_ID/cancel" \
  -H "Authorization: Bearer $TOKEN"

# Re-run failed items creates a distinct new batch and returns its new ID.
curl -sS -X POST "http://localhost:8000/api/batches/$BATCH_ID/rerun-failed" \
  -H "Authorization: Bearer $TOKEN"
```

## Evaluate a code LLM

You need the running stack (`make start`), Python 3, and a model server. For a local model, install [Ollama](https://ollama.com/download) and download one. The scripts need no Python packages.

Import the benchmarks once, generate samples, and grade them:

```bash
ollama pull qwen2.5-coder:1.5b
make benchmarks
export CODEJUDGE_EMAIL=admin@example.com CODEJUDGE_PASSWORD='your-password'

python3 scripts/generate_samples.py --dataset humaneval --model qwen2.5-coder:1.5b \
  --samples 5 --temperature 0.8 --out samples.jsonl
python3 scripts/benchmark.py --dataset humaneval --input samples.jsonl --model-name qwen2.5-coder-1.5b
python3 scripts/metrics.py
```

- **Generate:** `--base-url` accepts any OpenAI-compatible server and defaults to a local Ollama at `http://localhost:11434/v1`. Set `LLM_API_KEY` for a hosted one. Every line records the raw response, seed, and sampling settings, and an interrupted run resumes.
- **Grade:** `--dataset` accepts any JSONL file with `task_id` and `completion`, the format HumanEval uses, so published samples work too. A completion may be a chat reply, a whole function, or only its body.
- **Compare:** choose the benchmark on the `/models` page. `metrics.py` adds 95% bootstrap intervals to each pass@k.

| Dataset | Tasks | Notes |
|---|---:|---|
| `humaneval` | 164 | [HumanEval](https://github.com/openai/human-eval), MIT license |
| `mbpp` | 427 | [Sanitized MBPP](https://github.com/google-research/google-research/tree/master/mbpp), CC BY 4.0. The prompt shows the first assertion; the others stay hidden |

The files are downloaded from the authors' repositories and must match a pinned SHA-256 hash. These tasks support Python only and are kept out of the practice catalog; list them with `GET /api/problems?dataset=humaneval`.

A function passes only if a random token appears after all assertions, so exiting early or printing does not count. The assertions do run in the same process as the solution, as in the original harnesses. That is safe for the host, but code written to cheat could read them.

## Reproduce the paper

The paper ([PDF](paper/main.pdf), [Word](paper/main.docx)) is in [`paper/`](paper/) with its raw data. The simplest way to repeat all experiments is the **Experiments** workflow under **Actions** on GitHub.

To run them yourself, use an idle Linux computer. The experiments replace the running workers, so do not use a stack that others need. Raise the limits for interactive use in `.env`, then start:

```bash
sed -i 's/^BATCH_RATE_PER_HOUR=.*/BATCH_RATE_PER_HOUR=100000/; s/^MAX_ACTIVE_SUBMISSIONS_PER_USER=.*/MAX_ACTIVE_SUBMISSIONS_PER_USER=100000/' .env
make start benchmarks
export CODEJUDGE_EMAIL=admin@example.com CODEJUDGE_PASSWORD='your-password'

python3 scripts/experiments.py correctness --out correctness-1.json    # known-good and known-bad programs
python3 scripts/experiments.py scaling --out scaling-1.json            # throughput with 1 to 8 workers
python3 scripts/experiments.py load --worker-counts 1 2 4 8 16 --out load-1.json   # false timeouts under load
python3 scripts/experiments.py coordination --out coordination-1.json  # capacity of queue and database
python3 scripts/experiments.py fault --out fault-1.json                # recovery from a killed worker
python3 scripts/experiments.py models --samples samples.jsonl --out models.json    # pass@k of generated samples
```

Build the tables and the paper from the data in `paper/data` ([details](paper/README.md)):

```bash
python3 paper/build_results.py
cd paper && tectonic main.tex
```

## Seed data and research scripts

`make seed` creates the admin account from `ADMIN_EMAIL` and `ADMIN_PASSWORD` if it does not exist, then adds 110 problems with public samples and hidden tests. It is safe to rerun: existing users, problems, and tests are kept, missing ones are added, and the difficulty and topic of the built-in problems are refreshed.

Every hidden answer comes from, or is checked against, a reference solution. Reference solutions for problems with generated tests are in turn checked against independent brute-force versions in `backend/tests/test_problem_catalog.py`.

### Add your own problems

- **On a running server:** send `POST /api/problems` as an admin (see [API examples](#api-examples)). `difficulty` is `easy`, `medium`, or `hard` and defaults to `medium`; `topic` defaults to `General`.
- **In the built-in catalog:** add a `CatalogProblem` with a statement, a reference solution, samples, and hidden inputs to `backend/scripts/problem_catalog.py`. If its inputs are generated, also add a brute-force check to `backend/tests/test_problem_catalog.py`. Then run `make test` and `make up seed`.

### Research scripts

The scripts under `scripts/` authenticate, submit batch workloads, poll them to completion, export result CSV, and calculate per-model metrics. Set credentials in the environment rather than passing them on a shared command line:

```bash
export CODEJUDGE_API_URL=http://localhost:8000/api
export CODEJUDGE_EMAIL=researcher@example.com
export CODEJUDGE_PASSWORD='your-password'

python3 scripts/benchmark.py --input samples.jsonl --model-name model-x --repeats 2 --out results.csv
python3 scripts/metrics.py --input results.csv --out metrics.csv
python3 scripts/load_test.py --count 120 --problem-id 1
```

`benchmark.py` accepts `--api`, `--email`, `--password`, `--input`, `--batch-name`, `--model-name`, `--repeats` (1–10), `--out`, and `--poll-interval`. Credentials may instead be supplied with `CODEJUDGE_EMAIL` and `CODEJUDGE_PASSWORD`; `CODEJUDGE_API_URL` defaults to `http://localhost:8000/api`. The script chunks requests to both item-count and request-body limits, waits until all submitted batches are terminal, and combines their authenticated CSV exports.

`metrics.py` accepts `--input` (default `results.csv`) and `--out` (default `metrics.csv`). It groups rows by `model_name` and reports pass rate, pass@1/5/10 when each problem has enough samples, 95% bootstrap intervals, verdict counts, median/P95 wall time and memory (all submissions and accepted submissions), throughput, and median queue wait. If the input contains fewer than k samples for a problem, that problem is omitted from pass@k for that k.

`load_test.py` accepts `--api`, `--email`, `--password`, `--count`, `--problem-id`, `--language`, `--batch-name`, and `--poll-interval`. It generates a synthetic mix of accepted, wrong-answer, and runtime-error solutions; it does not generate TLE/MLE cases. Run it only against an environment where you are authorized to create submissions. A 120-sample demo is also available in the UI and includes intended AC, WA, RE, TLE, and MLE examples.

Input files for the benchmark may be JSONL, JSON arrays/objects, or CSV with `problem_id`, `language_id`, and `source_code` fields; `sample_id` is optional. Shared-host timing is noisy and parallelism affects wall-clock time. Use repeats, compare medians, and report the worker/container configuration and load conditions.

## Configuration

Copy `.env.example` to `.env` for local Compose runs. Keep `.env` private and never commit real passwords, JWT secrets, or service URLs. Settings are read from environment variables; Compose passes API configuration through `.env` and worker-specific settings into the worker container. The frontend settings below are build-time values, so rebuild the frontend after changing them.

| Variable | Default | Description |
|---|---:|---|
| `APP_ENV` | `dev` | Application environment (`dev`, `prod`, or `test`) |
| `DATABASE_URL` | local PostgreSQL URL | SQLAlchemy database connection; `POSTGRES_URL` is accepted as an alias |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | `codejudge`, `postgres`, `postgres` | Compose PostgreSQL database and user configuration |
| `BROKER_URL` | local RabbitMQ URL | Celery/RabbitMQ broker connection |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis result backend, rate-limit, worker heartbeat, and capacity lease connection |
| `JWT_SECRET` | development placeholder | Signing key for access tokens; with `APP_ENV=prod` the API refuses to start unless this is a non-default value of at least 32 characters |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `60` | Access-token lifetime |
| `RATE_LIMIT_PER_MINUTE` | `60` | Single submissions per user per minute |
| `LOGIN_RATE_LIMIT_PER_MINUTE` | `10` | Sign-in attempts per client address and account per minute |
| `BATCH_MAX_ITEMS` | `500` | Maximum expanded submissions in one batch |
| `BATCH_RATE_PER_HOUR` | `20` | Batch creation limit per user per hour |
| `MAX_ACTIVE_SUBMISSIONS_PER_USER` | `1000` | Maximum pending plus running submissions for each user |
| `BATCH_REQUEST_MAX_BYTES` | `20971520` | Maximum HTTP batch-create request body (20 MiB) |
| `BATCH_STALE_PENDING_SECONDS` | `120` | Minimum pending age before the periodic recovery sweep republishes a task |
| `WORKER_LOST_SECONDS` | `90` | Age after which running work without a live worker is graded again; at least 70 |
| `SUBMISSION_MAX_ATTEMPTS` | `3` | Attempts before work that keeps losing its worker or hitting internal errors becomes `ERROR` |
| `AI_ENABLED` | `false` | Enable the optional local Ollama coach |
| `AI_OLLAMA_URL` | `http://ollama:11434` | Local Ollama base URL; non-local hosts are rejected |
| `AI_OLLAMA_MODEL` | `qwen2.5-coder:3b` | Model tag already pulled into the Ollama service |
| `AI_TIMEOUT_SECONDS` | `45` | Local inference timeout, from 5 to 120 seconds |
| `AI_RATE_LIMIT_PER_MINUTE` | `10` | Maximum local coach requests per user per minute |
| `WORKER_CONCURRENCY` | CPU count, capped at `4` | Celery task concurrency on each worker instance |
| `WORKER_POOL` | `threads` for Compose/Make | Celery pool selected by the worker command; threads are recommended for Windows |
| `MAX_PARALLEL_CONTAINERS` | 2 x CPU count | Concurrent sandbox cap shared by workers with the same host ID |
| `WORKER_HOST_ID` | Hostname | Redis capacity-lease scope: same value for workers on one physical host, distinct value across hosts |
| `POSTGRES_MAX_CONNECTIONS` | `300` | Connection limit of the Compose PostgreSQL service |
| `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` | `10` / `20` | SQLAlchemy connection pool sizing per process |
| `SANDBOX_WORKDIR` | `~/.cache/codejudge` | User-writable host/worker directory shared with sandbox containers |
| `SANDBOX_CPUS` | `1` | CPU limit for each sandbox container |
| `COMPILE_MEMORY_MB` | `512` | Memory limit for the compile container |
| `SANDBOX_RUNTIME` | Empty | Optional Docker runtime name (must be installed on every worker host) |
| `STOP_ON_FIRST_FAIL` | `true` | Stop a submission after its first failed test |
| `CONFIRM_TIMEOUTS` | `true` | Repeat a timed-out test with the host to itself before reporting `TLE` |
| `FRONTEND_ORIGIN`, `CORS_ALLOW_ORIGINS` | `http://localhost:5173` | Browser origin and allowed CORS origins |
| `VITE_API_URL` | `http://localhost:8000/api` | Frontend API base URL |
| `VITE_BATCH_MAX_ITEMS` | `500` | Frontend display limit; keep aligned with `BATCH_MAX_ITEMS` |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | development defaults | Credentials used by `make seed` when creating the initial admin |

Batch item size is additionally limited to 64 KiB of UTF-8 source code, `sample_id` to 255 characters, and repeats to 1–10. Capacity is enforced per worker host, not globally across all hosts. Calculate PostgreSQL connection requirements using the total API and worker process count multiplied by each process's pool size plus overflow. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for deployment-specific capacity and queue upgrade instructions.

## Development and verification

Run backend tests, backend lint, and the frontend production type-check/build:

```bash
make test
make lint
make frontend
```

The backend's default test command excludes Docker-marked tests. To run real container tests, first build the sandbox images and ensure the test process can reach the Docker daemon:

```bash
make images
make test-docker
```

Docker integration tests grade every language at the seeded limits, exercise every verdict, and attack the sandbox (planted links, forged reports, network access). They also cover recovery and orphan-sandbox cleanup after a worker container is killed. Time limits are sensitive to a heavily loaded host, so run them on their own. The frontend unit tests use Vitest:

```bash
cd frontend
npm ci
npm test
npm run build
```

## Security and limitations

- Never execute submitted code on the API host or in the API process. Only sandbox containers execute solutions.
- Sandboxes have networking disabled and are configured with memory, CPU, PID, filesystem, and process limits. Expected outputs are compared outside the sandbox. Report files are created by the worker in a directory the submission cannot modify, and the worker never follows links when reading them.
- The time limit applies to CPU time. Programs that share a physical core also use more CPU time, so a test that times out is run again with no other sandbox on the host, and only that result counts. Set `CONFIRM_TIMEOUTS=false` to skip this. JavaScript and Java get one extra second, because Node.js and the JVM use that time to start before your code runs. Elapsed time is capped separately at three times the CPU allowance plus one second, which stops programs that sleep or block.
- Hidden tests remain in the database/worker and are not returned by API endpoints.
- Docker shares the host kernel. For stronger isolation, consider a supported runtime such as gVisor or a microVM design such as Firecracker.
- Wall-clock measurements vary with machine load; use repeats and report medians. Reported memory has a floor of about 10 MB, inherited from the sandbox runner.
- Each test starts its own container, which usually takes longer than the program itself. Throughput therefore depends mostly on container start-up time.
- Python 3, C++17, JavaScript (Node.js 22), Java 21, Go 1.24, and Rust are supported. Each language has a dedicated sandbox image; build all six images on every worker host with `make images`.

## Deployment and upgrades

For one server, use [the setup script](#install-on-a-public-server). The rest of this section is for deployments with separate hosts.

For production, keep the API/frontend separate from trusted worker hosts. Workers need PostgreSQL, RabbitMQ, Redis, and Docker access; do not pass API JWT or admin credentials to worker containers. Run exactly one Celery Beat service per deployment so the recovery sweeper does not run redundantly.

The default Compose stack binds PostgreSQL, RabbitMQ, RabbitMQ management, and Redis to loopback only; containers continue to communicate over the internal Compose network. Do not expose these infrastructure ports publicly.

### Production app Compose file

`docker-compose.prod.yml` runs only the API and static Nginx frontend. It expects PostgreSQL, RabbitMQ, Redis, and trusted grading workers to be provided separately. Configure `.env` with their reachable URLs and production secrets, and set `VITE_API_URL` to the browser-reachable API URL before building:

```dotenv
VITE_API_URL=https://api.example.com/api
```

Then start the app-facing services:

```bash
docker compose -f docker-compose.prod.yml up -d --build
```

The frontend URL is a build argument baked into the static bundle; setting it only as a runtime container variable has no effect. The frontend container listens on port 80 and is published on host port 5173. Put both services behind a TLS reverse proxy and set `CORS_ALLOW_ORIGINS` to the exact frontend origin. This production file intentionally does not mount the Docker socket or start a worker.

On each separate trusted worker host, build all six sandbox images and install the backend package. Provide the same database, broker, and Redis URLs plus worker-specific settings through its private environment, then run one or more Celery workers and exactly one Beat scheduler for the deployment. Ensure `SANDBOX_WORKDIR` is shared with the local Docker daemon and use a unique `WORKER_HOST_ID` per physical worker host.

### Before exposing a deployment publicly

- Replace every development credential with a unique, randomly generated secret; keep secrets in the host's secret manager or a private environment file.
- Put the frontend and API behind HTTPS, and set `CORS_ALLOW_ORIGINS` to the exact frontend origin.
- Keep Docker access limited to trusted worker hosts. Anyone who can access the Docker socket can control that host.
- Back up PostgreSQL and monitor API health, queue depth, worker availability, and sandbox capacity.
- Start exactly one Beat scheduler and verify worker hosts have the required sandbox images before accepting submissions.

### Upgrade an existing deployment

**From a version without the `postgres_data` volume:** PostgreSQL data used to live in an anonymous volume that `docker compose down` orphaned. Copy it into the named volume *before* starting the new version:

```bash
docker compose stop
OLD=$(docker inspect "$(docker compose ps -aq postgres)" \
  --format '{{range .Mounts}}{{if eq .Destination "/var/lib/postgresql/data"}}{{.Name}}{{end}}{{end}}')
docker volume create codejudge_postgres_data   # <compose project name>_postgres_data
docker run --rm -v "$OLD":/from:ro -v codejudge_postgres_data:/to postgres:16-alpine cp -a /from/. /to/
```

Sandbox images are now tagged `:2`. Run `make images` on every worker host and upgrade workers together with the API. Submissions that fail to compile now get `CE` instead of `RE`.

Back up PostgreSQL and stop producers/consumers before performing the one-time priority-queue change. First inspect the `codejudge` queue and confirm it is drained. Deleting a non-empty queue discards its broker messages (the database retains rows, which the recovery sweeper can later republish):

```bash
docker compose stop api
docker compose --profile worker stop worker beat
docker compose exec rabbitmq rabbitmqctl list_queues name arguments messages_ready messages_unacknowledged
# Continue only after confirming codejudge has no ready or unacknowledged messages.
docker compose exec rabbitmq rabbitmqctl delete_queue codejudge
docker compose build api frontend
docker compose run --rm --no-deps api alembic upgrade head
docker compose up -d api frontend
docker compose --profile worker up -d --build worker beat
```

The queue deletion is only needed when upgrading an existing queue that was declared without priority support. The new queue declaration uses `x-max-priority=10`; interactive submissions have priority 5 and batch submissions priority 1. Do not delete the queue for normal restarts or on a fresh install. The migrations are additive; the latest is `20261224_0004`, which adds benchmark tasks and attempt counts. Run `make seed` afterwards to label existing problems and add the new ones.

The easiest way to check service state is `docker compose ps`; API and frontend health checks should be healthy. Confirm the API responds at `/api/health`, the worker consumes the `codejudge` queue, and Beat is running once. For full deployment guidance and capacity trade-offs, see [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) and [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

GitHub Actions runs backend lint/tests, frontend tests/build/audit, and a full-stack job that builds every sandbox image, runs the sandbox tests, and smoke-tests the Compose stack, and a job that runs the server setup script on ARM. Optional SSH deployment from `main` requires the repository variable `DEPLOY_ENABLED=true` and the `DEPLOY_HOST`, `DEPLOY_USER`, and `DEPLOY_SSH_KEY` secrets; see [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) before enabling it.

## Windows & WSL2 troubleshooting

- **Line endings:** Git must check out repository text files with LF (Linux) line endings. CRLF files can prevent Linux Docker sandbox runner scripts from starting correctly and can surface as Runtime Error verdicts. The repository's `.gitattributes` enforces LF; in WSL, set `git config --global core.autocrlf false` and, if needed, re-normalize tracked files with `git add --renormalize .`.
- **Resource constraints:** On machines with 8 GB RAM or less, set `MAX_PARALLEL_CONTAINERS=1` in `.env` and start the host worker with `WORKER_CONCURRENCY=1`. Limiting both concurrent sandboxes and worker tasks helps prevent out-of-memory kills and swap-induced Time Limit Exceeded (TLE) verdicts.
- **Host worker workspace:** The host worker must be able to create submission directories in `SANDBOX_WORKDIR`. The host worker defaults to the user-owned `$HOME/.cache/codejudge`; avoid using a root-owned `/tmp/codejudge` directory created by Docker.

To rebuild the sandbox images and restart the local services with those resource settings:

```bash
# Set these values in .env before starting the worker:
# MAX_PARALLEL_CONTAINERS=1
# WORKER_CONCURRENCY=1
# SANDBOX_WORKDIR=/home/<your-user>/.cache/codejudge
docker compose down
make images
make up
sleep 5
make migrate
make seed
if [ -f .venv/bin/activate ]; then source .venv/bin/activate; fi
set -a
source .env
set +a
export SANDBOX_WORKDIR="${SANDBOX_WORKDIR:-$HOME/.cache/codejudge}"
mkdir -p "$SANDBOX_WORKDIR"
chmod 700 "$SANDBOX_WORKDIR"
make worker WORKER_POOL=threads WORKER_CONCURRENCY=1
```

`make up` already starts Compose services in detached mode and waits for health checks; do not append `-d` to the Make command. `make worker` loads the repository-root `.env` before starting Celery, so the host worker uses the same workspace and capacity settings as Compose even though it runs from `backend/`. The worker command runs in the foreground; keep that terminal open and stop it with Ctrl+C. `docker compose down` keeps the `postgres_data` volume; do not add `-v` unless you intend to delete persisted data.

## License

CodeJudge is available under the [MIT License](LICENSE).
