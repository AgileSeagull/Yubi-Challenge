"""Constant-elasticity demand, either supplied or fitted to comparable observations."""
from decimal import Decimal as D
from .inputs import array, fields, number, require


def positive(x):
    n = number(x, 0, 10**25)
    require(n > 0, "demand prices and quantities must be positive")
    return n


def model(spec):
    fields(spec, "", "observations price quantity elasticity target_quantity")
    if "observations" in spec:
        fields(spec, "observations", "target_quantity")
        pairs = []
        for row in array(spec["observations"], 4096):
            fields(row, "price quantity")
            pairs.append((positive(row["price"]).ln(), positive(row["quantity"]).ln()))
        n = len(pairs)
        require(n >= 3, "need at least three observations")
        x, y = (sum(v)/n for v in zip(*pairs))
        if all(q == pairs[0][1] for _, q in pairs):
            y = pairs[0][1]  # Avoid spurious variance from rounding the mean.
        xx = sum((p-x)**2 for p, q in pairs)
        require(xx > D("1e-24"), "insufficient price variation")
        beta = sum((p-x)*(q-y) for p, q in pairs)/xx
        rss = sum((q-y-beta*(p-x))**2 for p, q in pairs)
        tss = sum((q-y)**2 for p, q in pairs)
        fit = dict(source="log_ols", observations=n, slope_se=(rss/(n-2)/xx).sqrt(),
                   r_squared=1-rss/tss if tss else None)
        p0, q0 = x.exp(), y.exp()
    else:
        fields(spec, "price quantity elasticity", "target_quantity")
        p0, q0 = positive(spec["price"]), positive(spec["quantity"])
        beta = number(spec["elasticity"])
        fit = dict(source="supplied")
    require(-100 <= beta <= 100, "unstable elasticity")
    fit.update(elasticity=beta, reference_price=p0, reference_quantity=q0)
    if "target_quantity" in spec:
        require(abs(beta) > D("1e-20"), "flat demand has no unique clearing price")
        fit["target_price"] = p0 * (positive(spec["target_quantity"])/q0)**(1/beta)

    def predict(clean):
        require(clean > 0, "demand requires positive clean price")
        return q0 * (clean/p0)**beta

    return fit, predict
