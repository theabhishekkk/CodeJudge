#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
docker build -t codejudge-py:1 -f "$ROOT/sandbox/Dockerfile.python" "$ROOT"
docker build -t codejudge-cpp:1 -f "$ROOT/sandbox/Dockerfile.cpp" "$ROOT"
docker build -t codejudge-js:1 -f "$ROOT/sandbox/Dockerfile.javascript" "$ROOT"
docker build -t codejudge-java:1 -f "$ROOT/sandbox/Dockerfile.java" "$ROOT"
docker build -t codejudge-go:1 -f "$ROOT/sandbox/Dockerfile.go" "$ROOT"
docker build -t codejudge-rust:1 -f "$ROOT/sandbox/Dockerfile.rust" "$ROOT"
