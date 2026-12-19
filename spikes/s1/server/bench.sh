#!/bin/sh
# One load test against a fresh one-CPU gateway: ./bench.sh [load.py options]
sh run.sh s1-gateway 58100 >/dev/null; sleep 4
(sleep 45; docker stats --no-stream --format '  gateway mid-run: cpu {{.CPUPerc}} mem {{.MemUsage}}' s1-gateway) &
docker run --rm --network app-dev_default s1 python load.py ws://s1-gateway:8000 "$@" | python -I -c "
import json,sys
d=json.load(sys.stdin)
for k,v in d.items():
    if k!='busy_records': print(' ',k,v)"
wait
echo "  gateway errors: $(docker logs s1-gateway 2>&1 | grep -ciE 'error|dropping|exception')"
