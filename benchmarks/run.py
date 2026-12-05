"""Repeatable microbenchmarks and end-to-end process scaling. No timing assertions."""
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import random
import statistics as stats
import subprocess
import sys
from time import perf_counter_ns as clock
from src.cli import process
from src.inputs import dump
from src.schedule import compile_terms
from src.market import exponential, fractional

N, REPEATS = 1500, 7


def percentile(xs, p):
    return sorted(xs)[math.ceil(len(xs)*p)-1]


def summary(rates):
    rng = random.Random(2026)
    boot = [stats.median(rng.choices(rates, k=len(rates))) for _ in range(5000)]
    return dict(rows_s=[round(x, 1) for x in rates], median=round(stats.median(rates), 1),
                bootstrap95=[round(percentile(boot, p), 1) for p in (.025, .975)])


def workload():
    for i in range(N):
        yield dump(dict(id=str(i), settlement="2026-03-17",
                        bond=dict(issue="2026-01-01", maturity=f"{2031+i%16}-01-01",
                                  coupon=f"0.0{400+i%16:03d}", frequency=2, basis="ACT/ACT-ICMA"),
                        market={"yield": f"0.0{40000+i:05d}"})).encode()


def measure(rows, cold):
    samples, rates = [], []
    for _ in range(REPEATS):
        start = clock()
        for row in rows:
            if cold:
                compile_terms.cache_clear()
                fractional.cache_clear()
                exponential.cache_clear()
            t = clock()
            ok, out = process(row)
            samples.append(clock()-t)
            if not ok:
                raise RuntimeError(out)
        rates.append(len(rows)*1e9/(clock()-start))
    return dict(**summary(rates), latency_us=[round(percentile(samples, p)/1000, 2)
                                              for p in (.50, .95, .99)])


def main():
    cpu = Path("/proc/cpuinfo")
    model = next((s.split(":")[-1].strip() for s in cpu.read_text().splitlines()
                  if s.startswith("model name")), "") if cpu.exists() else platform.processor()
    rows = list(workload())
    mixed = Path("examples/book.jsonl").read_bytes().splitlines()*(N//4)
    result = dict(cpu=model, logical=os.cpu_count(), os=platform.platform(),
                  python=sys.version, repeats=REPEATS, rows=N)
    for name, data, cold in [("rebuild", rows, True), ("reuse", rows, False), ("mixed", mixed, False)]:
        for row in data:
            process(row)
        result[name] = measure(data, cold)
    payload = b"\n".join(rows*4)+b"\n"
    expected = None
    for workers in (1, 4):
        rates = []
        for _ in range(REPEATS):
            t = clock()
            output = subprocess.check_output([sys.executable, "-m", "src", "-j", str(workers)],
                                             input=payload)
            rates.append(4*N*1e9/(clock()-t))
            digest = hashlib.sha256(output).hexdigest()
            if expected is not None and digest != expected:
                raise RuntimeError("non-deterministic batch")
            expected = digest
        result[f"cli_{workers}"] = summary(rates)
    result["cli_sha256"] = expected
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
