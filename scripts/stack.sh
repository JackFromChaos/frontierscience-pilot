#!/usr/bin/env bash
# Поднять локальный стек ScreamingFace в своём systemd-scope, чтобы он не умирал вместе с родительским процессом.
ROOT=~/frontierscience-pilot
curl -sf -m 5 http://127.0.0.1:9108/healthz >/dev/null && { echo "стек жив"; exit 0; }
cd $ROOT/src/packages/screamingface
DO_NOT_TRACK=1 systemd-run --user --scope --collect --unit=openmined-sf-$(date +%s) uv run --extra runtime screamingface --data-dir $ROOT/data up 2>&1 | tail -4
for i in $(seq 1 30); do curl -sf -m 5 http://127.0.0.1:9108/healthz >/dev/null && { echo "стек поднят"; exit 0; }; sleep 2; done
echo "стек НЕ поднялся"; exit 1
