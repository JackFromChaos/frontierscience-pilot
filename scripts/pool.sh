#!/usr/bin/env bash
# usage: pool.sh <lane> <route>...   — модели по очереди; перед каждой: стек жив, бюджет OpenRouter не выбран.
set -u
ROOT=~/frontierscience-pilot
BASE=5634.77   # total_usage OpenRouter на 00:43 14.12, до пула
CAP=26
lane=$1; shift
cd $ROOT/src/packages/screamingface
spent() { K=$(grep -m1 '^\$openrouter_api_key:' ~/.runz/config.md | awk '{print $2}'); curl -s -m 20 https://openrouter.ai/api/v1/credits -H "Authorization: Bearer $K" | python3 -I -c "import json,sys; print(round(json.load(sys.stdin)['data']['total_usage']-$BASE,2))"; }
for r in "$@"; do
  n=$(echo "$r" | tr '/:' '__')
  [ -f $ROOT/pool-$n.json ] && { echo "[$lane] есть $r"; continue; }
  for try in 1 2 3; do
    $ROOT/scripts/stack.sh >/dev/null || { echo "[$lane] стек не поднялся, попытка $try"; sleep 20; continue; }
    s=$(spent); echo "[$lane] $(date +%H:%M) $r попытка $try, потрачено $s из $CAP"
    if python3 -I -c "import sys; sys.exit(0 if float('$s')>=$CAP else 1)"; then echo "[$lane] СТОП: бюджет"; exit 0; fi
    DO_NOT_TRACK=1 uv run --extra runtime python $ROOT/scripts/run.py inspect-frontierscience all $ROOT/pool-$n.json openrouter/$r 2>&1 | tail -2
    [ -f $ROOT/pool-$n.json ] && break
    sleep 15
  done
  [ -f $ROOT/pool-$n.json ] || echo "[$lane] НЕ ВЫШЛО $r за 3 попытки"
done
echo "[$lane] конец, потрачено $(spent)"
