#!/bin/sh
# Typing latency by document size, stock against patched binding, alternating between them.
# Needs dist-stock and dist-patched, built without and with the patch in pnpm-workspace.yaml.
node serve.mjs dist-stock 58201 & A=$!
node serve.mjs dist-patched 58202 & B=$!
trap 'kill $A $B' EXIT
sleep 2
for run in 1 2 3; do
  for n in 100 1000 2000 5000 20000; do
    echo "run $run stock   $(PORT=58201 node typing.mjs size-$n $n 1 1 --skip-only | tr -d '\n')"
    echo "run $run patched $(PORT=58202 node typing.mjs size-$n $n 1 1 --skip-only | tr -d '\n')"
  done
done
