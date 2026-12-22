#!/bin/sh
set -eu
docker compose up --build -d --wait agent
docker compose exec -T agent python -m unittest discover -s tests -p "test_*.py"
docker compose exec -T agent python -m tests.check
