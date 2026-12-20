"""Kill the gateway mid-edit, again and again. No acknowledged edit may ever be missing.

Runs on the host, because it controls the gateway container:
    uv run python durability.py --rounds 20
"""

import argparse
import asyncio
import random
import subprocess
import uuid

import asyncpg
from client import Editor
from pycrdt import Array, Doc, merge_updates

GATEWAY = "s1-gateway"
URL = "ws://127.0.0.1:58100/ws/doc/"
DATABASE = "postgresql://app:app@127.0.0.1:15432/spike"


def docker(*arguments: str) -> None:
    subprocess.run(["docker", *arguments], check=True, capture_output=True)


async def stored_records(pool: asyncpg.Pool, doc: str) -> list[tuple[int, int]]:
    rows = await pool.fetch("SELECT data FROM document_updates WHERE doc = $1 ORDER BY id", doc)
    document: Doc = Doc()
    records = document.get("records", type=Array)
    if rows:
        document.apply_update(merge_updates(*(row["data"] for row in rows)))
    return [(int(record[0]), int(record[1])) for record in records]


async def main(rounds: int, editors: int) -> None:
    pool = await asyncpg.create_pool(DATABASE)
    doc = f"durability-{uuid.uuid4().hex[:8]}"
    group = [Editor(URL + doc, name, lambda _: None) for name in range(editors)]
    connections = [asyncio.create_task(editor.run()) for editor in group]

    async def type_forever(editor: Editor) -> None:
        while True:
            await editor.type_once()
            await asyncio.sleep(random.expovariate(20))

    typing = [asyncio.create_task(type_forever(editor)) for editor in group]
    lost = unacknowledged = 0
    for number in range(rounds):
        await asyncio.gather(*(editor.synced.wait() for editor in group))
        await asyncio.sleep(random.uniform(0.5, 1.5))
        await asyncio.to_thread(docker, "kill", "--signal", "KILL", GATEWAY)
        acknowledged = {(e.name, n) for e in group for n in e.acknowledged}
        stored = set(await stored_records(pool, doc))
        missing = acknowledged - stored
        lost += len(missing)
        typed = sum(len([r for r in e.records if int(r[0]) == e.name]) for e in group)
        unacknowledged += typed - len(stored)
        print(f"round {number}: acknowledged={len(acknowledged)} stored={len(stored)} "
              f"typed={typed} acknowledged but missing={len(missing)}", flush=True)
        await asyncio.to_thread(docker, "start", GATEWAY)

    await asyncio.gather(*(editor.synced.wait() for editor in group))
    for task in typing:
        task.cancel()
    await asyncio.sleep(5)
    stored = await stored_records(pool, doc)
    typed = {(int(r[0]), int(r[1])) for e in group for r in e.records}
    print(f"after recovery: typed={len(typed)} stored={len(stored)} "
          f"missing={len(typed - set(stored))} duplicated={len(stored) - len(set(stored))} "
          f"editors agree={len({len(e.records) for e in group}) == 1}")
    print(f"RESULT acknowledged edits lost: {lost}; "
          f"edits not yet stored at a kill, recovered by resync: {unacknowledged}")
    for task in connections:
        task.cancel()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--rounds", type=int, default=20)
    parser.add_argument("--editors", type=int, default=10)
    options = parser.parse_args()
    asyncio.run(main(options.rounds, options.editors))
