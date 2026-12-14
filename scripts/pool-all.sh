#!/usr/bin/env bash
S=~/frontierscience-pilot/scripts
$S/stack.sh || exit 1
$S/pool.sh A deepseek/deepseek-v4.1-flash z-ai/glm-5.3-flash xiaomi/mimo-v2.6-pro mistralai/mistral-large-4-0 &
$S/pool.sh B qwen/qwen4-35b-a3b meta/muse-spark-1.3-contributor openai/gpt-6-luna meta/muse-ember &
wait
echo "обе очереди кончились"
