#!/usr/bin/env bash
# Install or update CodeJudge on one public Ubuntu server, including workers and HTTPS.
# Usage: sudo bash scripts/setup_server.sh
# Optional on the first run: sudo DOMAIN=judge.example.com ADMIN_EMAIL=me@example.com bash ...
set -euo pipefail
cd "$(dirname "$0")/.."
if [ "$(id -u)" -ne 0 ]; then echo "Run this script with sudo." >&2; exit 1; fi

if ! docker compose version >/dev/null 2>&1 || ! command -v make >/dev/null; then
  apt-get update -q
  DEBIAN_FRONTEND=noninteractive apt-get install -yq docker.io docker-buildx docker-compose-v2 make curl openssl
  systemctl enable --now docker
fi

# Settings and passwords are created once; later runs keep them.
if [ ! -f .env ]; then
  if [ -z "${DOMAIN:-}" ]; then
    # sslip.io resolves names that contain an IP address, so HTTPS works without buying a domain.
    ip=$(curl -4fsS --max-time 20 https://api.ipify.org)
    [[ "$ip" =~ ^[0-9]+(\.[0-9]+){3}$ ]] || { echo "Could not find the public address; set DOMAIN." >&2; exit 1; }
    DOMAIN="${ip//./-}.sslip.io"
  fi
  cpus=$(nproc)
  umask 077
  grep -vE '^(APP_ENV|JWT_SECRET|ADMIN_EMAIL|ADMIN_PASSWORD|FRONTEND_ORIGIN|CORS_ALLOW_ORIGINS|VITE_API_URL|WORKER_CONCURRENCY|MAX_PARALLEL_CONTAINERS)=' \
    .env.example > .env.new
  cat >> .env.new <<SETTINGS
COMPOSE_FILE=docker-compose.yml:docker-compose.server.yml
DOMAIN=$DOMAIN
APP_ENV=prod
JWT_SECRET=$(openssl rand -hex 32)
POSTGRES_PASSWORD=$(openssl rand -hex 24)
RABBITMQ_DEFAULT_USER=codejudge
RABBITMQ_DEFAULT_PASS=$(openssl rand -hex 24)
ADMIN_EMAIL=${ADMIN_EMAIL:-admin@example.com}
ADMIN_PASSWORD=$(openssl rand -hex 12)
FRONTEND_ORIGIN=https://$DOMAIN
CORS_ALLOW_ORIGINS=https://$DOMAIN
VITE_API_URL=https://$DOMAIN/api
WORKER_CONCURRENCY=$cpus
MAX_PARALLEL_CONTAINERS=$cpus
SETTINGS
  mv .env.new .env
fi

make images up migrate seed
docker compose --profile worker up -d --build --wait

echo
echo "CodeJudge is ready at https://$(sed -n 's/^DOMAIN=//p' .env)"
echo "Admin sign-in: sudo grep ^ADMIN_ $PWD/.env"
