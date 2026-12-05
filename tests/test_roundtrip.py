"""Exercise the public wire format in both directions, including numerical boundaries."""
from decimal import Decimal as D
import random
import unittest

from src.cli import process
from src.inputs import dump, loads
from .test_engine import plain, sample


class RoundTrip(unittest.TestCase):
    def quote(self, request):
        ok, raw = process(dump(request).encode())
        self.assertTrue(ok, raw)
        return loads(raw)

    def invert_and_replay(self, request, key):
        original = self.quote(request)
        market = dict(request["market"])
        del market[key]
        solved = self.quote(dict(request, market=dict(market, solve_clean=original["clean"])))
        replay = self.quote(dict(request, market=dict(market, **{key: solved[key]})))
        self.assertEqual(replay["dirty"], solved["dirty"])
        self.assertLessEqual(abs(D(replay["dirty"])-D(original["dirty"])),
                             D(original["dirty"])*D("1.01e-30"))
        return D(solved[key])

    def test_reported_zero_yield_failure(self):
        request = dict(plain(), market={"solve_clean": "125"})
        solved = self.quote(request)
        self.assertEqual(D(solved["yield"]), 0)
        self.assertEqual(D(solved["solver"]["residual"]), 0)
        request["market"] = {"yield": solved["yield"]}
        self.assertEqual(D(self.quote(request)["clean"]), 125)

    def test_zero_spread_and_off_coupon_zero_yields(self):
        for i, key in [(0, "spread_bps"), (1, "yield"), (2, "yield")]:
            r = sample(i)
            r["market"][key] = "0"
            self.assertEqual(self.invert_and_replay(r, key), 0)

    def test_small_nonzero_rates_keep_sign_and_magnitude(self):
        for i, key in [(0, "spread_bps"), (1, "yield"), (2, "yield")]:
            for exponent in (-9, -21, -31, -36):
                for sign in (-1, 1):
                    rate = D(sign).scaleb(exponent)
                    r = sample(i)
                    r["market"][key] = str(rate)
                    with self.subTest(key=key, rate=rate):
                        solved = self.invert_and_replay(r, key)
                        self.assertLess(abs(solved/rate-1), D("1e-6"))

    def test_inclusive_bracket_and_unreachable_price(self):
        r = plain()
        r["bond"].update(frequency=1, maturity="2025-01-01")
        for y in ("-0.999999", "10"):
            r["market"]["yield"] = y
            self.assertEqual(self.invert_and_replay(r, "yield"), D(y))
        for target in ("1", "1000000000"):
            ok, result = process(dump(dict(r, market={"solve_clean":target})))
            self.assertFalse(ok)
            self.assertIn("outside solver bracket", result)

    def test_random_nonflat_curves_and_inverse_spreads(self):
        rng = random.Random(703)
        for _ in range(60):
            r = sample()
            del r["demand"], r["shocks_bps"]
            for node in r["market"]["nodes"]:
                node["zero"] = str(D(rng.randrange(-400, 1500))/10000)
            spread = rng.randrange(-1200, 4000)
            r["market"]["spread_bps"] = spread
            self.assertAlmostEqual(self.invert_and_replay(r, "spread_bps"), spread, places=22)
