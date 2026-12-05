"""Discount factors and their first two derivatives under a parallel rate move."""
from bisect import bisect_left
from decimal import Decimal as D
from functools import lru_cache
from .inputs import array, day, fields, integer, number, require


@lru_cache(65536)
def exponential(x):
    return x.exp()


@lru_cache(32768)
def fractional(base, part):
    return base ** part


def yield_factors(flows, frequency, rate, simple_first=False):
    base = 1 + rate/frequency
    require(base > 0, "yield must exceed minus frequency")
    if simple_first:
        w = flows[0].years
        require(w*frequency <= 1 and all(
            f.pay == f.end and abs((f.years-w)*frequency-i) < D("1e-42")
            for i, f in enumerate(flows)), "simple_first needs regular remaining payment dates")
        front = 1 + w*rate
        a = w/front
        for i in range(len(flows)):
            b = D(i)/(frequency*base)
            yield 1/(front*base**i), a+b, (a+b)**2+a*a+b/(frequency*base)
        return
    for flow in flows:
        periods = flow.years * frequency
        # ICMA splits can leave a last-place residual at an integer boundary.
        nearest = periods.to_integral_value()
        if abs(periods-nearest) < D("1e-42"):
            periods = nearest
        whole = int(periods)
        df = 1 / (base**whole * fractional(base, periods-whole))
        duration = periods / (frequency*base)
        yield df, duration, duration * (periods+1)/(frequency*base)


def curve_terms(m, settle, flows):
    fields(m, "as_of nodes", "spread_bps max_age_days tail solve_clean")
    origin = day(m["as_of"])
    age = (settle-origin).days
    require(0 <= age <= integer(m.get("max_age_days", 7), 0, 3660),
            "future or stale curve relative to settlement")
    tail = m.get("tail", "reject")
    require(tail in ("reject", "flat_zero"), "unknown tail policy")
    days, zeros = [0], [D(0)]
    for node in array(m["nodes"]):
        fields(node, "date zero")
        t = (day(node["date"])-origin).days
        require(t > days[-1], "curve dates must increase after as_of")
        days.append(t)
        zeros.append(number(node["zero"], -2, 5))
    require(len(days) > 1, "empty curve")

    def weights(t):
        # Coefficients of each zero rate in -log DF(t). Node zero is the origin.
        i = bisect_left(days, t)
        if i == len(days):
            require(tail == "flat_zero", "curve ends before payment")
            return {i-1: D(t)/365}
        if days[i] == t:
            return {i: D(t)/365} if i else {}
        w = D(t-days[i-1])/(days[i]-days[i-1])
        result = {i: w*days[i]/365}
        if i > 1:
            result[i-1] = (1-w)*days[i-1]/365
        return result

    offset = weights(age)
    terms, exposures = [], []
    for flow in flows:
        exposure = weights((flow.pay-origin).days)
        for i, weight in offset.items():
            exposure[i] = exposure.get(i, D(0))-weight
        log_df = -sum(zeros[i]*weight for i, weight in exposure.items())
        terms.append((log_df, D((flow.pay-settle).days)/365))
        exposures.append(exposure)
    return terms, exposures


def key_rates(nodes, exposures, flows, factors):
    from .inputs import BP
    risk = [D(0)]*len(nodes)
    for exposure, flow, (df, _, _) in zip(exposures, flows, factors, strict=True):
        pv = flow.amount*df
        for i, weight in exposure.items():
            risk[i-1] += pv*weight*BP
    return [dict(date=node["date"], dv01=value)
            for node, value in zip(nodes, risk, strict=True)]


def curve_factors(terms, spread):
    for log_df, t in terms:
        yield exponential(log_df-spread*t), t, t*t


def moments(flows, factors):
    price = first = second = D(0)
    for flow, (df, duration, convexity) in zip(flows, factors, strict=True):
        pv = flow.amount*df
        price += pv
        first += pv*duration
        second += pv*convexity
    return price, first, second


def solve(evaluate, target, lower):
    """Safeguarded Newton. Positive future redemption makes price strictly decreasing."""
    require(target > 0, "target dirty price must be positive")
    # Start at zero so exact zero yields and flat spreads survive a wire round trip.
    # Allow a few guard digits for clean-to-dirty reconstruction at 50-digit precision.
    noise = target * D("1e-47")
    price_tol = target * D("1e-30")
    x = D(0)
    price, slope, _ = evaluate(x)
    error = price-target
    if abs(error) <= noise:
        return x, error, 0

    # Monotonicity tells us which side of zero can contain the solution.
    lo, hi = (x, D(10)) if error > 0 else (lower, x)
    edge = hi if error > 0 else lo
    edge_error = evaluate(edge)[0]-target
    if abs(edge_error) <= noise:
        return edge, edge_error, 0
    require((edge_error > 0) != (error > 0), "target outside solver bracket")

    bisect = False
    for iteration in range(1, 161):
        candidate = x + error/slope
        previous_error = abs(error)
        x = candidate if not bisect and lo < candidate < hi else (lo+hi)/2
        price, slope, _ = evaluate(x)
        error = price-target
        # A price-only stopping test loses the sign or magnitude of tiny rates.
        # Also bound the implied Newton correction, down to arithmetic noise.
        if abs(error) <= min(price_tol, noise + slope*abs(x)*D("1e-12")):
            return x, error, iteration
        if error > 0:
            lo = x
        else:
            hi = x
        # A steep tail can give tiny Newton steps. Force a bisection on slow progress.
        bisect = iteration % 5 == 0 and abs(error) > previous_error/4
    raise ValueError("solver failed residual tolerance")
