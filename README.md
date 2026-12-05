# Parline · High-Precision Bond Pricing Engine

Yubi Engineering Campus Challenge, Problem 1

Price a bond, explain every rupee of settlement value, and estimate how buyer quantity changes as the quote moves. The same Python engine powers an ordered batch CLI and a local pricing desk. All market data comes from the request, so a reviewer can replay a valuation offline.

## Run in one command

```sh
make run
```

Requires Make and standard CPython 3.11+ with its decimal module. This compiles the source and prints four JSON Lines valuations, including a historical auction and an inverse solve. No package installation, API keys, network access or database are needed. Without Make, run `python3 -m src examples/book.jsonl`.

For the pinned environment, run `docker build -t parline . && docker run --rm --network none parline`. The image pins CPython 3.12.12 and Debian by manifest digest, runs the tests during build and executes as a non-root user. The first build needs registry access.

| Command | Purpose |
| --- | --- |
| `make test` | Run the deterministic unit, regression, randomized and process tests |
| `make bench` | Repeat the measurements and print JSON |
| `make desk` | Open [the local desk](http://127.0.0.1:8080) in your browser after starting the server |
| `python3 -m src -j 4 book.jsonl > quotes.jsonl` | Process a finite batch with four workers |
| `docker run --rm -i parline -j 4 < book.jsonl` | Process stdin with the pinned runtime |

## Try a valuation

```sh
echo '{"settlement":"2026-01-01","bond":{"issue":"2026-01-01","maturity":"2031-01-01","coupon":"0.07","frequency":2,"basis":"ACT/ACT-ICMA"},"market":{"yield":"0.07"},"detail":true,"shocks_bps":[-50,50]}' | python3 -m src
```

The regular bond prices at par. Change the yield to 8% and the price falls. Replace the market object with `{"solve_clean":"100"}` to recover 7%. The [input contract and equations](docs/model.md) describe every supported field.

## Three-minute defense demo

1. Start the desk. The synthetic INR bond has a clean price of **98.360566** and accrued interest of **3.071739** per 100. The buyer pays **1,014,323.05** on one million original face. Trace the sum of discounted payments to dirty price.
2. Move the slider to +50 bp. Exact position P&L is **−19,307.55**. A linear DV01 estimate gives about −19,517. The difference shows convexity. Scroll to the three curve contributions and reconcile their sum to parallel DV01 per 100.
3. Switch to **Demand**. The five illustrative observations imply elasticity **−3.341**. A lower clean price increases estimated quantity from 1,123 to 1,200 units. Explain why this association alone cannot identify causal demand.
4. Select the step-up amortizer. The detached coupon produces negative accrued interest while the buyer still receives principal. Move settlement to 22 December 2026 and reprice across the ex date.
5. Select the Treasury example. Change `simple_first` to `compound` in the full request. The small price difference is measurable against an independent auction result. Export the request and full-precision result together.

![Local pricing desk with scenario curve, payment ledger and node risk](docs/desk.png)

## Execution and evidence

```text
JSONL / local POST /price
  → strict input checks and normalized input fingerprint
  → contractual dates → payment adjustments → entitlement and accrued interest
  → yield or forward discount factors ↔ safeguarded inverse solve
  → present value, derivatives, curve attribution and full shock repricing
  → optional demand fit → ordered JSON results
```

- [Schedule](src/schedule.py) caches immutable flows by complete terms and settlement. Changing a holiday invalidates reuse. [Dates](src/dates.py) separates contractual accrual from payment dates.
- [Market](src/market.py) computes discount factors and analytic derivatives together. [Engine](src/engine.py) fixes the decimal context per request. [Demand](src/demand.py) fits an independent log-log model.
- [CLI](src/cli.py) limits outstanding work and preserves order. [Server](src/server.py) is a loopback demonstration interface. The browser rounds display values only. Use JSONL for exact bulk input and duplicate-key rejection.
- [Tests](tests/) reproduce the [US Treasury auction for CUSIP 91282CDF5](https://www.treasurydirect.gov/instit/annceresult/press/preanre/2021/R_20211028_3.pdf) at **99.429922** with **0.03798** accrued per 1,000. Another oracle computes 120 seeded regular bonds using exact rational annuities and requires relative error below 1e−45. Ninety randomized irregular cases exercise inversion and monotonicity. Sixty randomized curves exercise spread inversion. Regression tests replay serialized zero and near-zero rates in both directions. Other checks include node bumps, a 1,200-period schedule, invalid records and parallel replay.

## Measured performance

Seven passes on a 12-logical-CPU i5-13420H, Linux x86-64, CPython 3.12.16. See [raw samples and environment](benchmarks/results.json) and [benchmark code](benchmarks/run.py). These are local results, with no latency guarantee.

| Workload | Median quotes/s | 95% bootstrap interval | p50 / p95 / p99 µs |
| --- | ---: | ---: | ---: |
| Rebuild schedules and factors | 1,109 | 1,102–1,122 | 916 / 1,257 / 1,306 |
| Reuse schedules and factors | 7,154 | 7,128–7,188 | 139 / 201 / 210 |
| Mixed example book, warm | 2,210 | 2,207–2,213 | 394 / 1,055 / 1,086 |
| CLI, one worker | 4,881 | 4,862–4,923 | batch only |
| CLI, four workers | 10,223 | 9,981–10,512 | batch only |

The first three rows include JSON parsing, valuation and serialization. Each pass processes 1,500 records. The first two use the same 16 semiannual terms, 5–20 calendar-year maturity offsets and 1,500 yields. The rebuild baseline clears caches before each quote. Clearing contributes to throughput time and is outside the per-quote timer. The mixed workload repeats the four supplied examples equally. CLI passes use 6,000 records, include startup and pipes, and verify identical output hashes. Intervals use 5,000 seeded bootstrap resamples of the seven pass rates and take the median of each resample. They describe run variation on this host. Fresh curves, larger books and detailed ledgers change the cost.

## Scope and submission

The engine supports deterministic fixed, zero, stepped and amortizing obligations. Supply holiday dates, zero rates and any credit spread. Callable exercise, floating resets, default recovery, tax, FX and live feed acquisition are outside scope. The INR and demand data are synthetic. Validate the contract conventions before using real quotes.

See [the technical report](SUBMISSION.md) and [candidate and freeze instructions](docs/submitting.md). The report follows the eight requested sections. Run `make verify` in a Git checkout to check that the report identifies the current commit. Nothing is published automatically.
