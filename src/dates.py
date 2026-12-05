"""Unadjusted contractual grid, independent payment calendar and accrual clocks."""
from calendar import isleap, monthrange
from datetime import date, timedelta
from decimal import Decimal as D
from .inputs import require

BASES = ("ACT/360", "ACT/365F", "ACT/ACT-ISDA", "ACT/ACT-ICMA", "30E/360", "30U/360")
ROLLS = ("none", "following", "modified_following", "preceding", "modified_preceding")
DAY = timedelta(days=1)


def end(d):
    return d.day == monthrange(d.year, d.month)[1]


def shift(anchor, months, eom):
    year, m = divmod(anchor.year * 12 + anchor.month - 1 + months, 12)
    last = monthrange(year, m + 1)[1]
    return date(year, m + 1, last if eom else min(anchor.day, last))


def business(d, holidays):
    return d.weekday() < 5 and d not in holidays


def roll(d, rule, holidays):
    if rule == "none":
        return d
    step = DAY if rule.endswith("following") else -DAY
    p = d
    while not business(p, holidays):
        p += step
    if rule.startswith("modified") and p.month != d.month:
        p = d
        while not business(p, holidays):
            p -= step
    return p


def before(d, count, holidays):
    while count:
        d -= DAY
        count -= business(d, holidays)
    return d


def coordinate(d, anchor, freq, eom):
    """Whole periods and fraction into the enclosing notional period."""
    months = 12 // freq
    k = ((d.year-anchor.year)*12 + d.month-anchor.month) // months
    left = shift(anchor, k*months, eom)
    if left > d:
        k -= 1
        left = shift(anchor, k*months, eom)
    right = shift(anchor, (k+1)*months, eom)
    return k, D((d-left).days)/(right-left).days


def icma(a, b, anchor, freq, eom):
    # Subtract integer indices separately to retain precision over long tenors.
    i, x = coordinate(a, anchor, freq, eom)
    j, y = coordinate(b, anchor, freq, eom)
    return (D(j-i) + y-x)/freq


def fraction(a, b, basis, anchor=None, freq=2, eom=False):
    require(a <= b, "reversed accrual interval")
    if basis in ("ACT/360", "ACT/365F"):
        return D((b-a).days) / (360 if basis == "ACT/360" else 365)
    if basis == "ACT/ACT-ICMA":
        return icma(a, b, anchor, freq, eom)
    if basis == "ACT/ACT-ISDA":
        total = D(0)
        while a < b:
            stop = min(b, date(a.year+1, 1, 1))
            total += D((stop-a).days) / (366 if isleap(a.year) else 365)
            a = stop
        return total
    x, y = a.day, b.day
    if basis == "30E/360":
        x, y = min(x, 30), min(y, 30)
    else:
        require(basis == "30U/360", "unknown day count")
        feb = eom and a.month == 2 and end(a)
        if feb and b.month == 2 and end(b):
            y = 30
        if feb or x == 31:
            x = 30
        if x == 30 and y == 31:
            y = 30
    return D(360*(b.year-a.year) + 30*(b.month-a.month) + y-x) / 360
