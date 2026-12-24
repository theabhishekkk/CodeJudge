# Deployment guide

## Recommended hosting model

- Run the FastAPI API and frontend behind a public-facing app node.
- Run Celery workers on trusted compute hosts with Docker access and direct PostgreSQL, RabbitMQ, and Redis connectivity.
- Run exactly one Celery Beat service for the deployment. Beat schedules the submission recovery sweeper; workers alone do not schedule it.
- Keep secrets out of the repository and inject them through deployment secrets or a private `.env` file. Workers do not need API JWT or admin credentials.

The optional Compose worker profile mounts `/var/run/docker.sock`, which grants root-equivalent control over the Docker host. Isolate that host and restrict access to the profile.

## First deployment

1. Create a private environment file and replace the example credentials:

   ```bash
   cp .env.example .env
   ```

2. Build sandbox images and start the services:

   ```bash
   make images
   make up
   ```

3. Apply all migrations and seed initial data if needed:

   ```bash
   make migrate
   make seed
   ```

4. Start workers and a single Beat service:

   ```bash
   docker compose --profile worker up -d --build worker beat
   ```

Scale workers as required, but do not scale Beat. On a host-based development setup, `make worker` embeds Beat for convenience; use a separate Beat process in production.

## Demo from a Windows laptop

For a live demo, `scripts/demo.ps1` runs the full stack on a laptop and shares it through a free [Cloudflare quick tunnel](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/). It needs no account, card, or domain, only Docker. Either install [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/), or keep everything in one folder of any drive with a WSL distribution named `codejudge`:

```powershell
wsl --install Ubuntu-24.04 --name codejudge --location D:\path\to\folder --no-launch
wsl -d codejudge -u root -- sh -c "apt-get update && apt-get install -y docker.io docker-buildx docker-compose-v2"
# To remove it with all demo data: wsl --unregister codejudge
```

Then start or stop the demo:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\demo.ps1         # start, prints the address and admin sign-in
powershell -ExecutionPolicy Bypass -File scripts\demo.ps1 -Stop   # stop, keeps the data
```

The first start downloads several gigabytes, so run the script with `-Prepare` well before the demo. This builds and starts everything without a public address. Every start creates a new address, which works while the laptop is awake. Anyone who has the address can register and run code in the sandboxes, so stop the demo afterwards. The demo keeps its own database and passwords (`.env.demo`), separate from development.

## One public server (for example Oracle Cloud Always Free)

`scripts/setup_server.sh` installs everything on one Ubuntu machine: Docker, all services, workers, and HTTPS through Caddy. CI runs it on an ARM machine, the processor type of Oracle's free `VM.Standard.A1.Flex` shape. Use a machine that has no other purpose, because the worker controls Docker on it.

1. Create an account at [cloud.oracle.com/free](https://cloud.oracle.com/free). The home region cannot be changed later, and Always Free machines exist only there.
2. Open **Compute > Instances > Create instance** and choose:
   - Image: **Canonical Ubuntu 24.04**. Shape: **Ampere > VM.Standard.A1.Flex** with 2 OCPUs and 12 GB of memory.
   - Networking: a new virtual cloud network with a public subnet and a public IPv4 address.
   - SSH keys: download the private key. Boot volume: 100 GB (200 GB in total are free).
3. On the instance page, open its subnet, then the default security list, and add an ingress rule: source `0.0.0.0/0`, protocol TCP, destination ports `80,443`. Do not open any other port.
4. Connect, then install:

   ```bash
   ssh -i path/to/private.key ubuntu@PUBLIC_IP
   sudo git clone https://github.com/theabhishekkk/CodeJudge.git /opt/codejudge
   sudo ADMIN_EMAIL=you@example.com bash /opt/codejudge/scripts/setup_server.sh
   ```

The script prints the address, such as `https://203-0-113-7.sslip.io`. This free name contains the IP address and needs no registration. For your own domain, point its DNS record to the server first and add `DOMAIN=judge.example.com` before `bash`. Passwords are random and stored only in `/opt/codejudge/.env`, which only root can read.

To update, run `sudo git -C /opt/codejudge pull` and the script again. It keeps `.env` and the data.

Known limits of the free machine:

- "Out of host capacity" means that the region has no free machine at the moment. Try another availability domain or try again later.
- Oracle may reclaim an Always Free machine that stays below 20% CPU, network, and memory use for seven days. Keep backups.
- Anyone who opens the site can register and run code in the sandboxes. Limits per user apply, see [Capacity and environment](#capacity-and-environment).

## Production app Compose file

`docker-compose.prod.yml` starts only the API and static Nginx frontend. It assumes PostgreSQL, RabbitMQ, Redis, and workers are managed separately. Set their connection URLs and production credentials in a private `.env`; set `VITE_API_URL` to the browser-reachable API URL before building because Vite embeds it in the frontend bundle:

```dotenv
VITE_API_URL=https://api.example.com/api
```

```bash
docker compose -f docker-compose.prod.yml up -d --build
```

The frontend container listens on port 80 (published as host port 5173). Place both services behind a TLS reverse proxy, set `CORS_ALLOW_ORIGINS` to the frontend origin, and do not expose internal database, broker, or Redis ports publicly. The production file does not run workers or mount the Docker socket. Build all six sandbox images on each trusted worker host and provide its database/broker/Redis URLs, a host-local `SANDBOX_WORKDIR`, and worker settings through its private environment. Run exactly one Beat scheduler across the deployment.

## Upgrade existing deployments

Run `make images` on every worker host: the runner contract changed and images are now tagged `:2`. If PostgreSQL still uses the old anonymous Compose volume, copy it to `postgres_data` first, as described in the README.

The migrations are additive; the latest is `20261224_0004`, which adds benchmark tasks and attempt counts. Run the seed script afterwards to label existing problems and add new ones. Back up PostgreSQL first. Pause API publishing and workers during the broker queue change:

```bash
docker compose stop api
docker compose --profile worker stop worker beat
docker compose exec rabbitmq rabbitmqctl delete_queue codejudge
docker compose build api frontend
docker compose run --rm --no-deps api alembic upgrade head
docker compose up -d api frontend
docker compose --profile worker up -d --build worker beat
```

Deleting the old `codejudge` queue is a one-time upgrade step for deployments whose queue was declared before maximum-priority support. Stop all producers and consumers first: queued broker messages are discarded by the deletion. Their database rows remain; after startup, the sweeper republishes stale pending rows once `BATCH_STALE_PENDING_SECONDS` has elapsed. Do not delete the queue on ordinary restarts or on a fresh install without an existing queue.

The upgraded application declares `codejudge` with `x-max-priority=10`; interactive submissions use priority 5 and batch submissions priority 1. Without recreating an old queue, RabbitMQ can reject the updated declaration because queue arguments are immutable.

## Capacity and environment

All settings are environment-backed. The API loads the private `.env`; Compose passes only worker-specific settings to worker containers so API-only secrets are not exposed.

| Variable | Default | Purpose |
|---|---:|---|
| `BATCH_MAX_ITEMS` | `500` | Maximum expanded submissions in one batch |
| `BATCH_RATE_PER_HOUR` | `20` | Batch creation limit per user per hour |
| `MAX_ACTIVE_SUBMISSIONS_PER_USER` | `1000` | Cap on a user's pending/running submissions |
| `BATCH_REQUEST_MAX_BYTES` | `20971520` | Maximum batch request body (20 MiB) |
| `BATCH_STALE_PENDING_SECONDS` | `120` | Age before the sweeper republishes pending work |
| `WORKER_LOST_SECONDS` | `90` | Age after which running work without a live worker lease is requeued |
| `SUBMISSION_MAX_ATTEMPTS` | `3` | Attempts before lost or failed work becomes `ERROR` |
| `WORKER_CONCURRENCY` | CPU count, capped at `4` | Celery concurrency per worker instance |
| `MAX_PARALLEL_CONTAINERS` | 2 x CPU count | Concurrent sandbox cap shared by workers on one host |
| `WORKER_HOST_ID` | Hostname | Redis capacity-lease scope; use the same value for all worker instances on one physical host and a distinct value on each host |
| `SANDBOX_CPUS` | `1` | CPU limit per sandbox container |
| `COMPILE_MEMORY_MB` | `512` | Memory limit of the compile container; size worker hosts for concurrency × this value |
| `CONFIRM_TIMEOUTS` | `true` | Repeat a timed-out test on an otherwise idle host before reporting `TLE` |
| `WORKER_POOL` | `threads` in Compose/Make | Celery pool; threads are recommended on Windows |
| `POSTGRES_MAX_CONNECTIONS` | `300` | Connection limit of the Compose PostgreSQL service |
| `DB_POOL_SIZE` | `10` | SQLAlchemy pool size per process |
| `DB_MAX_OVERFLOW` | `20` | Additional SQLAlchemy connections per process |
| `VITE_BATCH_MAX_ITEMS` | `500` | Frontend build-time display limit; keep it aligned with `BATCH_MAX_ITEMS` |

Compose uses the `.env` values for batch limits, worker concurrency, and database pool sizing. For replicas on the same host, keep one shared `WORKER_HOST_ID`; assign different IDs to separate physical hosts. Capacity is enforced per host, not globally across a fleet. Size PostgreSQL connections for the sum of pool sizes and overflow across API and worker processes.

Set `SANDBOX_RUNTIME` only when the configured Docker runtime is installed and available on every worker host. Timing measurements include container overhead and are affected by concurrency; repeat workloads and report medians and the concurrency settings.

## Operating checks

- Confirm all workers consume the `codejudge` queue and Beat is running exactly once.
- Confirm each worker host can access Docker and has all six sandbox images (`codejudge-py:2`, `codejudge-cpp:2`, `codejudge-js:2`, `codejudge-java:2`, `codejudge-go:2`, and `codejudge-rust:2`).
- Monitor queue depth, pending/running submissions, Redis lease availability, database connection usage, and Docker capacity.
- Run `make smoke` after a deployment to grade six languages and every verdict end to end.
- Use `make test` for the default unit/API suite, `make test-docker` for real sandbox and worker-recovery tests, and `make lint` before deployment.

## Example cloud setup

- DigitalOcean droplets for API and worker compute.
- Neon or Supabase for PostgreSQL.
- CloudAMQP or another managed RabbitMQ service.
- A managed Redis service reachable by API, workers, and Beat.
- GitHub Actions for CI/CD.

## GitHub Actions

Pull requests and pushes to `main` run backend checks, frontend checks, and a full-stack sandbox job in parallel. Deployment requires all of them and the server setup job to pass. The optional SSH deployment runs only for `main` when the repository variable `DEPLOY_ENABLED` is set to `true`; configure the `DEPLOY_HOST`, `DEPLOY_USER`, and `DEPLOY_SSH_KEY` repository secrets as well. The remote host must have been set up with `scripts/setup_server.sh` in `/opt/codejudge`, and the user needs `sudo` without a password. The job pulls `main` and runs the script again, which updates all services and workers, applies migrations, and runs the idempotent seed script. For a deployment using `docker-compose.prod.yml` and externally managed services, adapt the workflow commands to select that Compose file and preserve the separate worker/Beat deployment.
