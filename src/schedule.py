"""Compile terms once per settlement. All amounts use 100 original principal."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal as D
from functools import lru_cache
from .dates import BASES, ROLLS, before, end, fraction, icma, roll, shift
from .inputs import array, day, fields, flag, integer, loads, number, require


@dataclass(frozen=True, slots=True)
class Flow:
    start: date
    end: date
    pay: date
    ex: date
    opening: D
    rate: D
    fraction: D
    coupon: D
    entitled: bool
    principal: D
    years: D

    @property
    def amount(self):
        return self.principal + (self.coupon if self.entitled else 0)


def dated(items, key):
    out = {}
    for item in array(items):
        fields(item, "date " + key)
        d = day(item["date"])
        require(d not in out, "duplicate term date")
        out[d] = number(item[key], 0, 100 if key == "principal" else 5)
    return out


@lru_cache(512)
def compile_terms(encoded, settle):
    b = loads(encoded)
    fields(b, "issue maturity coupon frequency basis",
           "eom first_coupon penultimate roll holidays ex_days steps amortization")
    issue, maturity = day(b["issue"]), day(b["maturity"])
    require(issue <= settle < maturity and maturity.year-issue.year <= 100,
            "need issue <= settlement < maturity and tenor <= 100 years")
    f = integer(b["frequency"], 1, 12)
    require(f in (1, 2, 4, 6, 12), "unsupported frequency")
    basis, rule = b["basis"], b.get("roll", "none")
    require(basis in BASES and rule in ROLLS, "unknown basis or payment roll")
    holidays = frozenset(map(day, array(b.get("holidays", []), 4096)))
    ex_days = integer(b.get("ex_days", 0), 0, 60)
    eom = flag(b.get("eom", False))
    anchor = day(b["penultimate"]) if "penultimate" in b else maturity
    require(issue < anchor <= maturity and (not eom or end(anchor)), "invalid regular grid anchor")
    first = day(b["first_coupon"]) if "first_coupon" in b else None
    dates = [maturity] if anchor < maturity else []
    k = 0
    while (d := shift(anchor, -k*(12//f), eom)) > issue:
        dates.append(d)
        if d == first:
            break
        k += 1
    require(first is None or dates[-1] == first, "first_coupon must be on regular grid")
    steps = dated(b.get("steps", []), "coupon")
    amort = dated(b.get("amortization", []), "principal")
    require(steps.keys() <= (set(dates)-{maturity}) and amort.keys() <= (set(dates)-{maturity}),
            "steps and repayments must be interior unadjusted coupon boundaries")
    rate = number(b["coupon"], 0, 5)
    opening, accrued = D(100), D(0)
    flows = []
    a = issue
    previous = issue
    for d in reversed(dates):
        rate = steps.get(a, rate)
        principal = opening if d == maturity else amort.get(d, D(0))
        require(d == maturity or principal < opening, "principal exhausted before maturity")
        pay = roll(d, rule, holidays)
        require(pay > previous and pay > a, "payment dates must increase and follow period start")
        previous = pay
        ex = before(pay, ex_days, holidays)
        require(ex >= a, "ex window starts before accrual period")
        yf = fraction(a, d, basis, anchor, f, eom)
        coupon = opening * rate * yf
        earned = fraction(a, min(max(settle, a), d), basis, anchor, f, eom)
        accrued += opening * rate * earned - (coupon if settle >= ex else 0)
        if pay > settle:
            t = icma(settle, pay, anchor, f, eom)
            flows.append(Flow(a, d, pay, ex, opening, rate, yf, coupon,
                              settle < ex, principal, t))
        opening -= principal
        a = d
    require(flows and not opening, "no remaining principal payment")
    return f, accrued, tuple(flows)
