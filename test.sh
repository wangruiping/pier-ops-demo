#!/bin/sh
set -eu
export COMPOSE_PROJECT_NAME="${COMPOSE_PROJECT_NAME:-seaglass-demo}"
docker compose up --build -d --wait mobile
docker compose exec -T mobile python -m tests.check
docker compose build verify
if [ -n "${SAMPLE_PROOF_DIR:-}" ]; then
    mkdir -p "$SAMPLE_PROOF_DIR"
    dir=$(cd "$SAMPLE_PROOF_DIR" && pwd)
    docker compose run --rm --no-deps -v "$dir:/evidence" -e EVIDENCE=/evidence verify
else
    docker compose run --rm --no-deps verify
fi
