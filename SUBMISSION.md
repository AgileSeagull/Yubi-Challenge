# Problem 1 – High-Precision Bond Pricing Engine

**Candidate Name** Vishal Dev Verma<br>
**Institution & Roll Identifier** Vellore Institute of Technology, Chennai | 23BCE1416<br>
**GitHub Repository Link** https://github.com/AgileSeagull/Yubi-Challenge<br>
**Target Commit Hash** `009797a`

## 1. Problem Definition

A dealer needs a reproducible settlement amount, an explanation of rate exposure and a separate estimate of buyer response. The same coupon can have different values across settlement dates, entitlement rules and quoting conventions. Parline makes those choices explicit for deterministic single-currency cash flows.

## 2. Solution Approach with use case

1. Load the synthetic INR note, its dated zero curve and five comparable demand observations.
2. Check the settlement ledger. Clean 98.360566 plus accrued 3.071739 gives dirty 101.432305 per 100 original face.
3. Raise rates 50 bp. Full repricing loses 19,307.55 on one million face. Estimated quantity rises from 1,123 to 1,200 as price falls.
4. Inspect node exposures, invert a clean quote for spread, or export the complete request and result for replay.

Explicit snapshots make historical valuations reproducible. The caller owns feed quality, curve construction and holiday coverage.

## 3. User Interface Design

The local desk links a scenario slider to price, demand and position P&L. The ledger distinguishes detached coupons from principal. The JSON Lines interface preserves input order and isolates invalid rows for automated evaluation.

## 4. System Architecture & Technical Approach

Python’s standard library and a digest-pinned container minimize setup risk. A 50-digit decimal context isolates arithmetic from caller settings. Immutable schedules separate unadjusted accrual, adjusted payment and buyer entitlement. Anchor-based month arithmetic avoids February drift. Six day counts support irregular periods, stepped rates and amortization.

Dirty price sums discounted receivables. Clean subtracts accrued. Yield mode supports compound and simple first-period discounting. Curve mode interpolates log discounts, divides by the settlement discount and applies continuous spread. Analytic derivatives give duration, convexity and DV01. Sparse interpolation weights allocate risk to individual nodes. Positive redemption makes inversion monotone, enabling bracketed Newton steps with bisection fallback.

Centered log-log regression estimates demand elasticity and its conventional standard error. Supply changes can confound the slope. Demand assumptions never change discounted value.

## 5. Invariants, Concurrency & Edge Conditions

Redemption exhausts original principal. Settlement-day payments drop out. Ex dates detach only interest. Node DV01 sums to parallel DV01. Successful inversion requires relative dirty residual at most 1e−30.

Tests compare 120 seeded bonds against exact rational annuities within 1e−45 relative error, invert 90 randomized schedules and 60 nonflat curves, and independently bump curve nodes. Wire tests replay solved rates across zero and at bracket endpoints. Cases include stale curves, leap days, negative yields, negative accrued and 1,200 monthly periods. Bounded process batches preserve byte-identical output across worker counts in replay tests.

## 6. Empirical Benchmarks & Performance Metrics

Linux x86-64, i5-13420H, 12 logical CPUs, CPython 3.12.16, seven passes. Each synthetic pass parses, prices and serializes 1,500 yields across 16 semiannual terms spanning 5–20 calendar-year offsets. Clearing caches per quote yielded 1,109 quotes/s median. Warm reuse reached 7,154 with p50/p95/p99 of 139/201/210 µs. An equal mix of the four examples reached 2,210 quotes/s warm.

Including startup and pipes, 6,000-row batches reached 4,881 quotes/s on one worker and 10,223 on four. The four-worker median’s 95% interval was 9,981–10,512 across 5,000 seeded bootstrap resamples of pass rates. Raw samples and workload definitions accompany the code.

## 7. Trade-Off Analysis & Scalability Limits

Decimal powers cost CPU. Process isolation duplicates caches. At tenfold instrument diversity, schedule eviction and long ledgers can dominate. Partition by contract fingerprint, budget caches by bytes and separate detailed audit exports from quote traffic. At tenfold shock volume, batch shared discount factors and profile native decimal kernels against the rational oracle. Ordered delivery can stall behind slow inversions.

## 8. AI Assistance Audit Log

OpenAI Codex (GPT-6) assisted with implementation, tests, benchmarking and documentation. Its initial compound discount assumption produced 99.429936 for Treasury 91282CDF5. Checking dated versus issue dates and the first-period denominator isolated the discrepancy. An explicit simple-first convention reproduces the published 99.429922 and accrued 0.03798 per 1,000. Regression tests retain both conventions and verify their derivatives.

A separate audit found that the solver could return an unusable rounding residual for a true zero yield. Checking zero before Newton iteration fixed the failure. Regression tests now feed serialized solutions back into the pricing interface.
