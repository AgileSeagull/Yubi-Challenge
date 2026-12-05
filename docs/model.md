# Valuation contract

Use one UTF-8 JSON object per line. See [four complete requests](../examples/book.jsonl). Dates are ISO calendar dates from 1800 through 2300. Supply rates as annual decimals, e.g. `"0.072"`. One basis point is 0.0001. Use strings for decimal quantities, especially in JavaScript. Structural integers and booleans use native JSON types. The CLI parses decimal tokens directly. Python callers can use `src.engine.price(src.inputs.loads(line))`.

## Wire behavior

Each result occupies the corresponding input line. A bad record produces `{"error":"…"}` and processing continues with exit status 1 at EOF. Unknown fields, duplicate JSON keys, nonfinite numbers and requests exceeding 256 KiB are rejected. Single-worker mode flushes each result. Parallel mode buffers batches of 32 and keeps at most twice the worker count in flight. Use single-worker mode for an interactive pipe. The local desk accepts one object per JSON POST to `/price` and returns 422 on valuation errors.

The normalized, sorted input JSON has a SHA-256 fingerprint. Decimal tokens are serialized as strings, so this identifies the parsed valuation input rather than original bytes. Keep the input and code revision for replay. Results serialize decimals as strings. Calculations use 50 significant digits and ties-to-even rounding, with no per-payment currency rounding. Precision describes arithmetic. It cannot remove uncertainty in market data. Numeric inputs have at most 60 significant digits and nonzero magnitudes of at least 1e−36, subject to field bounds. Yield and spread inputs accept magnitudes down to 1e−60 so very small solved rates can be replayed. Extreme or ill-conditioned inputs can fail the solver or decimal range checks.

## Request

| Field | Interpretation |
| --- | --- |
| `settlement`, `bond`, `market` | Required date and two objects below |
| `id` | Optional label up to 128 characters |
| `face` | Positive original nominal up to 1e25, default 100 |
| `detail` | Include surviving payment rows, default false |
| `shocks_bps` | Up to 201 parallel changes from −10,000 to +10,000 bp, in input order |
| `demand` | Optional supplied or estimated demand model |

### Contractual terms

- Required `issue` means the interest start or dated date. Settlement must be on or after it and before `maturity`. The difference in calendar years is capped at 100. `frequency` is 1, 2, 4, 6 or 12. `coupon` is the initial annual rate from zero through 5.
- Required `basis` selects ACT/360, ACT/365F, ACT/ACT-ISDA, ACT/ACT-ICMA, 30E/360 or 30U/360. ISDA splits actual days by calendar year. ICMA divides days in each notional interval by that interval's actual days and annual frequency. European 30/360 clips both days at 30. US 30/360 applies conditional 31st and optional February month-end adjustments. See [OpenGamma's day-count definitions](https://strata.opengamma.io/day_counts/).
- Generate backward from maturity or optional `penultimate` for a final stub. Always shift the original anchor to avoid February drift. Optional `eom:true` requires a month-end anchor, preserves month ends and enables US February rules. Default false. The issue date truncates the front interval. Set `first_coupon` on the regular grid to combine front periods into a long stub.
- `roll` defaults to `none`. Alternatives are `following`, `preceding`, `modified_following` and `modified_preceding`. Modified rules reverse direction if the roll crosses the month boundary. Weekends are Saturday and Sunday. Supply up to 4,096 additional dates in `holidays`. Adjust payments only. Payment dates must strictly increase and follow each period start.
- Optional `steps` contains objects such as `{"date":"2028-01-01","coupon":"0.08"}` effective at an interior unadjusted period start. Optional `amortization` contains objects such as `{"date":"2028-01-01","principal":20}` due at an interior period end. Each list allows 1,024 distinct dates. Principal is in units per 100 original, with positive residual redeemed at maturity. Interest uses opening principal.
- `ex_days` defaults to zero and counts up to 60 business days backward from adjusted payment. The ex date must fall on or after period start. Settlement on or after ex loses that coupon. Principal remains payable until payment. Payments on settlement are excluded. A trade with no remaining redemption is rejected.
- Accrued equals earned interest over all periods through settlement minus all coupons already detached, including paid ones. This handles negative ex interest and temporarily carries a fully earned coupon when payment rolls forward. No extra interest accrues on a delayed payment. Accrual intervals include start and exclude end.

### Market and inversion

Use one of two modes. In either, replace the rate being priced with `solve_clean` to recover it from a clean price per 100. The solver adds accrued and requires positive dirty value. Positive redemption guarantees a strictly decreasing price on the supported domain. The solver checks zero first and returns exact zero when its relative pricing error is at most 1e−47, allowing for decimal roundoff. It brackets on the side indicated by that error. Newton steps use analytic slope, with bisection outside the bracket or on slow progress. A second convergence check bounds the inferred rate correction near zero. Success requires relative dirty residual ≤1e−30 within 160 iterations. The result includes the signed price residual and iteration count.

**Yield.** Supply `yield`, nominal annual compounded at coupon frequency f. The default `convention` is `compound`. For ICMA grid time t from settlement to adjusted payment, discount by (1+y/f)^(−ft). This time clock is independent of coupon accrual basis. Optional `simple_first` requires regular remaining unadjusted payments within one period to the next payment. With w years to that payment and zero-based index i, discount by 1 / [(1+yw)(1+y/f)^i]. This reproduces the regular [Treasury auction convention](https://www.law.cornell.edu/cfr/text/31/appendix-B_to_part_356). Yield bracket is [−0.999999f, 10]. Shocks must keep 1+y/f positive.

**Curve.** Supply `as_of` and strictly increasing `nodes` of `date` and continuously compounded `zero` in [−2,5]. Supply 1–1,024 nodes after the origin. The snapshot can precede settlement by at most `max_age_days` (default 7, range 0–3,660). Future snapshots fail. Input is an already constructed zero curve. Use ACT/365F time from origin, log D(0)=0 and log D(tᵢ)=−zᵢtᵢ. Interpolate log discounts linearly. Beyond the last node fail unless `tail` is explicitly `flat_zero` (default `reject`). Discount payment T from settlement S by D(T)/D(S) × exp[−s(T−S)]. Continuous `spread_bps` defaults to zero and has bracket [−20,000,100,000] bp. Inversion solves this spread holding nodes fixed.

### Outputs and economic interpretation

Dirty P is the sum of entitled discounted cash flows. Clean is dirty less accrued. Both quote per 100 **original** face, including after amortization. Settlement amount scales dirty by face/100. Detailed rows distinguish contractual coupon, entitlement, actual receivable, discount and PV. Their `years` field is the ICMA yield clock even in curve mode.

For a decimal rate move r, duration = −P′/P, convexity = P″/P and DV01 = −P′ × 1e−4. The latter is a positive first-order loss magnitude for a rise in the parallel rate. Yield mode bumps nominal yield. Curve mode bumps all continuous zeros. Node DV01 differentiates the interpolation weights at both payment and settlement. Individual contributions can be negative and sum to parallel DV01 within decimal precision. Position DV01 scales by face/100. Scenario P&L uses full repricing with unchanged entitlement and accrued.

**Demand.** Supply positive reference `price`, `quantity` and signed `elasticity` β, or 3–4,096 comparable positive `observations` with price and quantity. At clean price p, Q(p)=Q₀(p/p₀)^β. Thus β=d ln Q/d ln p. Optional positive `target_quantity` returns the corresponding model price when invertible. Elasticity magnitude is capped at 100. Demand requires positive clean prices throughout the scenario grid.

Fitting uses centered ordinary least squares on log price and log quantity. Geometric means anchor the fitted line. The output includes sample count, R² when defined and the conventional homoskedastic slope standard error. Near-constant prices fail identification. Positive fitted slopes remain visible. Predictions are on the exponentiated log scale with no mean bias correction. Supply shifts, selection effects, thin samples and extrapolation can distort interpretation. The fit has no causal or executable-liquidity guarantee.

## Cost model

For n periods, k nodes, h holidays, s shocks and m demand observations, schedule preparation is linear in periods plus calendar scans and holiday ingestion. Curve lookup costs O(n log k) with sparse node weights. Repricing costs O(n) per shock or solver iteration. Demand fitting costs O(m). A request holds O(n+k+h+s+m) data. Each worker retains up to 512 compiled schedules, 65,536 exponentials and 32,768 fractional powers. These are entry limits. Long schedules increase bytes per entry. The CLI bounds queued records, though an early expensive row can hold back later results. The HTTP desk is intended for trusted local demos and has no authentication, durable storage or service-level guarantees.
