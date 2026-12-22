#!/bin/sh
set -eu
docker compose up --build -d --wait agent
docker build -t pier-intake-browsers:1 tests
mkdir -p docs/view
docker run --rm --shm-size=512m --network "container:$(docker compose ps -q agent)" --user "$(id -u):$(id -g)" -e HOME=/tmp -e EVIDENCE=/evidence -v "$PWD/docs/view:/evidence" pier-intake-browsers:1
