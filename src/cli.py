"""Bounded, ordered JSON Lines processing. Bad rows do not poison adjacent quotes."""
import argparse
from collections import deque
from concurrent.futures import ProcessPoolExecutor
import multiprocessing
import sys
from .engine import price
from .inputs import dump, loads

LIMIT = 262144


def process(raw):
    try:
        if len(raw) > LIMIT:
            raise ValueError("request exceeds 256 KiB")
        return True, dump(price(loads(raw)))
    except (ValueError, ArithmeticError, RecursionError) as e:
        return False, dump({"error": str(e) or type(e).__name__})


def lines(stream):
    while raw := stream.readline(LIMIT+1):
        if len(raw) > LIMIT:
            tail = raw
            while tail and not tail.endswith(b"\n"):
                tail = stream.readline(LIMIT+1)
        yield raw


def chunk(rows):
    return list(map(process, rows))


def parallel(rows, workers):
    from itertools import islice
    with ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("spawn")) as pool:
        pending = deque()
        while batch := list(islice(rows, 32)):
            pending.append(pool.submit(chunk, batch))
            if len(pending) >= workers*2:
                yield from pending.popleft().result()
        for job in pending:
            yield from job.result()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", nargs="?", help="JSONL input, defaults to stdin")
    parser.add_argument("-j", "--workers", type=int, default=1)
    parser.add_argument("--serve", action="store_true")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    if args.serve:
        from .server import serve
        return serve(args.port, process, LIMIT)
    if not 1 <= args.workers <= 32:
        parser.error("workers must be 1..32")
    bad = False
    with open(args.file, "rb") if args.file else sys.stdin.buffer as stream:
        rows = lines(stream)
        results = map(process, rows) if args.workers == 1 else parallel(rows, args.workers)
        for ok, output in results:
            print(output, flush=args.workers == 1)
            bad |= not ok
    return int(bad)


if __name__ == "__main__":
    sys.exit(main())
