#!/usr/bin/env bash
# Ember: два свежих одинаковых прогона на максимуме (честная база, без кэша) и кривая усилия low/medium/high/xhigh на всех 160; Argon на 18 олимпиадных, не взятых Ember.
set -u
ROOT=~/frontierscience-pilot
cd $ROOT/src/packages/screamingface
run() { # <out> <route> <limit> [args...]
  local out=$ROOT/$1; shift
  [ -f $out ] && { echo "есть $(basename $out)"; return; }
  for try in 1 2 3; do
    $ROOT/scripts/stack.sh >/dev/null || { sleep 20; continue; }
    DO_NOT_TRACK=1 uv run --extra runtime python $ROOT/scripts/run2.py $out "$@" 2>&1 | grep -v "^connect" | tail -1 | cut -c1-600
    [ -f $out ] && return
    sleep 15
  done
  echo "НЕ ВЫШЛО $(basename $out)"
}
E=openrouter/meta/muse-ember
( run sweep-ember-max-r3.json $E all --fresh --capture; run sweep-ember-max-r4.json $E all --fresh ) &
( run sweep-ember-low.json $E all reasoning.effort=low --fresh --capture; run sweep-ember-medium.json $E all reasoning.effort=medium --fresh ) &
( run sweep-ember-high.json $E all reasoning.effort=high --fresh; run sweep-ember-xhigh.json $E all reasoning.effort=xhigh --fresh ) &
( run sweep-argon-never18.json openrouter/google/gemini-4-argon 21,23,25,29,31,38,46,53,62,64,68,71,75,77,80,84,100,138 ) &
wait
echo "sweep кончился"
