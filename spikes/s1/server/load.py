"""Load test: one busy document and many quiet rooms.

Usage: python load.py ws://gateway:8000[,ws://gateway2:8000] --editors 50 --rooms 500
Latency is from the moment an editor types to the moment another editor's document contains it.
All processes share one machine, so their clocks agree.
"""

import argparse
import asyncio
import json
import multiprocessing
import random
import time
import uuid

from client import Editor


def percentile(values: list[float], share: float) -> float:
    return round(sorted(values)[min(int(len(values) * share), len(values) - 1)], 1)


def summary(values: list[float]) -> dict[str, float]:
    return {"n": len(values), **{f"p{p}": percentile(values, p / 100) for p in (50, 95, 99)},
            "max": round(max(values), 1)}


async def worker(jobs: list[tuple[str, int, float, str]], start_at: float, duration: float):
    latencies: dict[str, list[float]] = {"busy": [], "quiet": []}
    measuring = False

    def recorder(own: int, kind: str):
        def record(values: list[int]) -> None:
            if measuring and values[0] != own:
                latencies[kind].append((time.time_ns() - values[2]) / 1e6)
        return record

    editors = [(Editor(url, name, recorder(name, kind)), rate, kind) for url, name, rate, kind in jobs]
    connections = []
    for editor, _, _ in editors:
        connections.append(asyncio.create_task(editor.run()))
        await asyncio.sleep(0.005)
    for editor, _, _ in editors:
        await asyncio.wait_for(editor.synced.wait(), 60)

    stop_at = start_at + duration

    async def type_forever(editor: Editor, rate: float) -> None:
        await asyncio.sleep(start_at - time.time() + random.uniform(0, 1 / rate))
        while time.time() < stop_at:
            await editor.type_once()
            await asyncio.sleep(random.expovariate(rate))

    late = []

    async def watch_own_loop() -> None:
        """A lagging load generator would be blamed on the server."""
        while time.time() < stop_at:
            before = time.perf_counter()
            await asyncio.sleep(0.05)
            late.append((time.perf_counter() - before - 0.05) * 1000)

    assert time.time() < start_at, "connecting took too long; raise --warmup"
    measuring = True
    await asyncio.gather(watch_own_loop(), *(type_forever(e, r) for e, r, _ in editors))
    await asyncio.sleep(3)
    for task in connections:
        task.cancel()
    return {
        "latencies": latencies,
        "acks": [ms for e, _, _ in editors for ms in e.ack_latencies],
        "typed": sum(next(e.numbers) for e, _, _ in editors),
        "acknowledged": sum(len(e.acknowledged) for e, _, _ in editors),
        "late": late,
        "busy_states": [hash(e.doc.get_state()) for e, _, k in editors if k == "busy"],
        "busy_records": [len(e.records) for e, _, k in editors if k == "busy"],
    }


def run_worker(arguments):
    return asyncio.run(worker(*arguments))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("urls")
    parser.add_argument("--editors", type=int, default=50)
    parser.add_argument("--editor-rate", type=float, default=5, help="edits per second, each")
    parser.add_argument("--rooms", type=int, default=500)
    parser.add_argument("--room-rate", type=float, default=0.5)
    parser.add_argument("--duration", type=float, default=60)
    parser.add_argument("--warmup", type=float, default=25)
    parser.add_argument("--processes", type=int, default=6)
    options = parser.parse_args()

    urls = options.urls.split(",")
    run = uuid.uuid4().hex[:8]
    jobs = [
        (f"{urls[n % len(urls)]}/ws/doc/{run}-busy", n, options.editor_rate, "busy")
        for n in range(options.editors)
    ]
    for room in range(options.rooms):
        for seat in range(2):
            url = f"{urls[seat % len(urls)]}/ws/doc/{run}-room-{room}"
            jobs.append((url, 1000 + room * 2 + seat, options.room_rate, "quiet"))

    start_at = time.time() + options.warmup
    with multiprocessing.Pool(options.processes) as pool:
        results = pool.map(
            run_worker,
            [(jobs[i :: options.processes], start_at, options.duration)
             for i in range(options.processes)],
        )

    records = [count for r in results for count in r["busy_records"]]
    report = {
        "connections": len(jobs),
        **{
            f"{kind}_fanout_ms": summary(values)
            for kind in ("busy", "quiet")
            if (values := [ms for r in results for ms in r["latencies"][kind]])
        },
        "ack_ms": summary([ms for r in results for ms in r["acks"]]),
        "typed": sum(r["typed"] for r in results),
        "acknowledged": sum(r["acknowledged"] for r in results),
        "busy_document_converged": len(set(records)) <= 1,
        "busy_records": sorted(set(records)),
        "generator_lag_ms": summary([ms for r in results for ms in r["late"]]),
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
