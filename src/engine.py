"""Public, deterministic single-request API. No implicit dates, feeds or binary floats."""
from dataclasses import asdict
from decimal import Decimal as D, localcontext
from hashlib import sha256
from . import demand
from .inputs import BP, CTX, array, day, dump, fields, flag, number, require
from .market import curve_factors, curve_terms, key_rates, moments, solve, yield_factors
from .schedule import compile_terms


def price(request):
    with localcontext(CTX):
        return _price(request)


def _price(r):
    fields(r, "bond settlement market", "id face shocks_bps demand detail")
    identity = r.get("id", "")
    require(isinstance(identity, str) and len(identity) <= 128, "invalid id")
    settle = day(r["settlement"])
    face = number(r.get("face", 100), 0, 10**25)
    require(face > 0, "face must be positive")
    detail = flag(r.get("detail", False))
    freq, accrued, flows = compile_terms(dump(r["bond"]), settle)
    m = r["market"]
    require(isinstance(m, dict), "expected market object")
    curve = "nodes" in m
    if curve:
        terms, exposures = curve_terms(m, settle, flows)
        key = "spread_bps"
        scale = BP
        lower = D(-2)

        def factors(rate):
            return curve_factors(terms, rate)
    else:
        fields(m, "", "yield solve_clean convention")
        convention = m.get("convention", "compound")
        require(convention in ("compound", "simple_first"), "unknown yield convention")
        key = "yield"
        scale = D(1)
        lower = -D(freq)*D("0.999999")

        def factors(rate):
            return yield_factors(flows, freq, rate, convention == "simple_first")

    def evaluate(rate):
        return moments(flows, factors(rate))

    out = dict(id=identity, input_sha256=sha256(dump(r).encode()).hexdigest(),
               settlement=settle, risk_basis="continuous_zero" if curve else "nominal_yield",
               payments=len(flows), accrued=accrued)
    if "solve_clean" in m:
        require(key not in m, "choose either forward pricing or inversion")
        target = number(m["solve_clean"], -10**20, 10**20)+accrued
        rate, residual, iterations = solve(evaluate, target, lower)
        out["solver"] = dict(residual=residual, iterations=iterations)
    else:
        require(curve or key in m, "missing yield or solve_clean")
        rate = number(m.get(key, 0), -20000 if curve else lower,
                      100000 if curve else 10, min_exponent=-60)*scale
    out[key] = rate/scale
    factors0 = tuple(factors(rate))
    dirty, first, second = moments(flows, factors0)
    clean = dirty-accrued
    out.update(clean=clean, dirty=dirty, settlement_amount=dirty*face/100,
               duration=first/dirty, convexity=second/dirty, dv01=first*BP,
               position_dv01=first*BP*face/100)
    if curve:
        out["key_rates"] = key_rates(m["nodes"], exposures, flows, factors0)
    if detail:
        out["flows"] = [dict(**asdict(f), amount=f.amount, discount=df, pv=f.amount*df)
                        for f, (df, _, _) in zip(flows, factors0)]
    if "demand" in r:
        fit, predict = demand.model(r["demand"])
        out["demand"] = dict(**fit, quantity=predict(clean))
    scenarios = []
    for value in array(r.get("shocks_bps", []), 201):
        shock = number(value, -10000, 10000)
        moved = evaluate(rate+shock*BP)[0]
        row = dict(bps=shock, clean=moved-accrued, dirty=moved, pnl=(moved-dirty)*face/100)
        if "demand" in r:
            row["quantity"] = predict(row["clean"])
        scenarios.append(row)
    out["scenarios"] = scenarios
    return out
