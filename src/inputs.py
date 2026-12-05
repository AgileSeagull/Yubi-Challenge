"""Strict wire format. Reject ambiguous inputs before doing financial arithmetic."""
import json
import re
from datetime import date
from decimal import Decimal as D, Context, ROUND_HALF_EVEN

CTX = Context(prec=50, rounding=ROUND_HALF_EVEN, Emin=-9999, Emax=9999)
BP = D("0.0001")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate JSON key")
    return obj


def loads(raw):
    return json.loads(raw, parse_float=D, object_pairs_hook=unique,
                      parse_constant=lambda _: require(False, "nonfinite number"))


def dump(x):
    return json.dumps(x, default=str, sort_keys=True, separators=(",", ":"), allow_nan=False)


def fields(obj, required, optional=""):
    require(isinstance(obj, dict), "expected an object")
    need = set(required.split())
    missing = need - obj.keys()
    extra = obj.keys() - need - set(optional.split())
    require(not missing, f"missing fields {sorted(missing)}")
    require(not extra, f"unknown fields {sorted(extra)}")


def array(x, limit=1024):
    require(isinstance(x, list) and len(x) <= limit, f"expected array of at most {limit}")
    return x


def number(x, lo=-100, hi=100, *, min_exponent=-36):
    require(type(x) in (str, int, D) and re.fullmatch(
        r"-?[0-9]{1,30}(?:\.[0-9]{1,80})?(?:[Ee][+-]?[0-9]{1,3})?", str(x)),
        "expected decimal, use strings for exact input")
    n = D(x)
    require(lo <= n <= hi and (not n or n.adjusted() >= min_exponent)
            and len(n.as_tuple().digits) <= 60, f"number outside supported range [{lo}, {hi}] or precision")
    return n


def integer(x, lo, hi):
    require(type(x) is int and lo <= x <= hi, f"expected integer in [{lo}, {hi}]")
    return x


def flag(x):
    require(type(x) is bool, "expected boolean")
    return x


def day(x):
    require(isinstance(x, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", x),
            "expected YYYY-MM-DD")
    d = date.fromisoformat(x)
    require(1800 <= d.year <= 2300, "date outside 1800–2300")
    return d
