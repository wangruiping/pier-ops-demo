#!/bin/sh
set -eu
docker compose up --build -d --wait agent
docker compose exec -T agent python -m tests.check
