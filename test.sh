#!/bin/sh
set -eu
docker compose up --build --wait -d
docker compose exec -T portal python -m tests.check
