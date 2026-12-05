import io
import random
import subprocess
import sys
import unittest
from datetime import date as dt
from decimal import Decimal as D, localcontext
from fractions import Fraction as F
from pathlib import Path

from src.dates import fraction, roll, shift
from src.engine import price
from src.inputs import dump, loads
from src.cli import LIMIT, lines, process

BOOK = Path(__file__).resolve().parents[1] / "examples/book.jsonl"


def sample(i=0):
    return loads(BOOK.read_text().splitlines()[i])


def plain():
    return dict(settlement="2024-01-01", bond=dict(issue="2024-01-01", maturity="2029-01-01",
                coupon="0.05", frequency=2, basis="ACT/ACT-ICMA"), market={"yield": "0.05"})


class Calendar(unittest.TestCase):
    def test_leap_and_split(self):
        a, b = dt(2019, 12, 31), dt(2020, 3, 1)
        self.assertEqual(fraction(a, b, "ACT/ACT-ISDA"), D(1)/365+D(60)/366)
        self.assertEqual(fraction(a, b, "ACT/360"), D(61)/360)
        self.assertEqual(fraction(a, b, "ACT/365F"), D(61)/365)

    def test_thirties(self):
        a, b = dt(2024, 2, 29), dt(2024, 3, 31)
        self.assertEqual(fraction(a, b, "30U/360", eom=True), D(30)/360)
        self.assertEqual(fraction(a, b, "30U/360"), D(32)/360)
        self.assertEqual(fraction(a, b, "30E/360"), D(31)/360)

    def test_roll_and_anchor(self):
        self.assertEqual(shift(dt(2024, 8, 31), -6, True), dt(2024, 2, 29))
        self.assertEqual(roll(dt(2024, 3, 31), "modified_following", {dt(2024, 3, 29)}),
                         dt(2024, 3, 28))
        self.assertEqual(roll(dt(2024, 6, 1), "modified_preceding", set()), dt(2024, 6, 3))

    def test_long_and_short_stubs(self):
        r = dict(sample(1), settlement="2025-02-12", detail=True)
        flows = price(r)["flows"]
        self.assertAlmostEqual(flows[0]["fraction"], D("0.5")+D(138)/362, places=26)
        self.assertAlmostEqual(flows[-1]["fraction"], D(71)/362, places=26)
        self.assertEqual(sum(f["principal"] for f in flows), 100)
        self.assertEqual(flows[-1]["opening"], 50)
        self.assertEqual(flows[-1]["rate"], D(".085"))

    def test_ex_boundary_keeps_principal(self):
        r = dict(sample(1), detail=True)
        flow = price(r)["flows"][0]
        self.assertEqual(flow["ex"], dt(2026, 12, 23))
        self.assertEqual(flow["amount"], 20)
        self.assertLess(price(r)["accrued"], 0)
        self.assertTrue(price(dict(r, settlement="2026-12-22"))["flows"][0]["entitled"])
        self.assertFalse(price(dict(r, settlement="2026-12-23"))["flows"][0]["entitled"])

    def test_delayed_coupon_and_payment_cutoff(self):
        r = plain()
        r["bond"].update(roll="following", holidays=["2024-07-01"])
        a = price(dict(r, settlement="2024-07-01"))
        b = price(dict(r, settlement="2024-07-02"))
        self.assertEqual(a["accrued"], D("2.5"))
        self.assertLess(b["accrued"], D(".02"))
        self.assertEqual(a["payments"], b["payments"]+1)


class Pricing(unittest.TestCase):
    def test_treasury_91282cdf5(self):
        # Official auction release linked in README. Independent rounded observations.
        q = price(sample(2))
        self.assertEqual(round(q["clean"], 6), D("99.429922"))
        self.assertEqual(round(q["accrued"]*10, 5), D("0.03798"))

    def test_par_zero_negative_and_scaling(self):
        r = plain()
        self.assertEqual(round(price(r)["dirty"], 24), 100)
        r["bond"]["coupon"] = 0
        r["market"]["yield"] = "-0.01"
        q = price(dict(r, face=500))
        self.assertGreater(q["dirty"], 100)
        self.assertAlmostEqual(q["settlement_amount"], q["dirty"]*5, places=23)
        r["market"]["yield"] = 0
        self.assertEqual(price(r)["clean"], 100)

    def test_seeded_exact_rational_oracle(self):
        rng = random.Random(741)
        with localcontext() as ctx:
            ctx.prec = 85
            for _ in range(120):
                r = plain()
                n, f = rng.randint(1, 40), rng.choice([1, 2, 4, 12])
                c, y = rng.randrange(1501), rng.randrange(-300, 2201)
                r["bond"].update(frequency=f, maturity=f"{2024+n}-01-01", coupon=str(D(c)/10000))
                r["market"]["yield"] = str(D(y)/10000)
                v = F(10000*f, 10000*f+y)
                annuity = v*(1-v**(n*f))/(1-v) if y else F(n*f)
                exact = F(c, 100*f)*annuity+100*v**(n*f)
                expected = D(exact.numerator)/exact.denominator
                self.assertLess(abs(price(r)["clean"]/expected-1), D("1e-45"))

    def test_curve_interpolation_forward_and_tail(self):
        r = plain()
        r["bond"].update(coupon=0, maturity="2024-04-10")
        r["market"] = dict(as_of="2023-12-31", nodes=[
            dict(date="2024-02-19", zero="0.02"), dict(date="2024-05-30", zero="0.04")])
        # Settlement day 1, payment day 101 between knots 50 and 151.
        z = (D("-1")+(D("-6.04")+1)*51/101+D(".02"))/365
        self.assertAlmostEqual(price(r)["dirty"], 100*z.exp(), places=23)
        r["market"]["nodes"].pop()
        with self.assertRaises(ValueError):
            price(r)
        r["market"]["tail"] = "flat_zero"
        self.assertAlmostEqual(price(r)["dirty"], 100*(D(-2)/365).exp(), places=23)

    def test_inversion_and_reconciliation(self):
        for r in (sample(), sample(1), sample(2), plain()):
            q = price(dict(r, detail=True))
            self.assertAlmostEqual(sum(f["pv"] for f in q["flows"]), q["dirty"], places=23)
            self.assertAlmostEqual(q["clean"]+q["accrued"], q["dirty"], places=23)
            key = "yield" if "yield" in r["market"] else "spread_bps"
            r["market"].pop(key)
            r["market"]["solve_clean"] = str(q["clean"])
            self.assertAlmostEqual(price(r)[key], q[key], places=23)

    def test_analytic_risk_vs_repricing(self):
        for r in (sample(), sample(1), plain()):
            q = price(dict(r, shocks_bps=["-0.01", "0.01"]))
            down, up = [s["dirty"] for s in q["scenarios"]]
            self.assertTrue(down > q["dirty"] > up)
            self.assertLess(abs((down-up)*50/q["dv01"]-1), D("1e-9"))
            self.assertLess(abs((down+up-2*q["dirty"])*10**12/q["dirty"]/q["convexity"]-1),
                            D("1e-9"))

    def test_demand_identification(self):
        obs = [dict(price=p, quantity=q) for p, q in [(50, 400), (100, 100), (200, 25)]]
        q = price(dict(plain(), demand=dict(observations=obs, target_quantity=400)))["demand"]
        self.assertAlmostEqual(q["elasticity"], -2, places=25)
        self.assertAlmostEqual(q["target_price"], 50, places=25)
        self.assertAlmostEqual(q["quantity"], 100, places=25)
        self.assertAlmostEqual(q["r_squared"], 1, places=25)
        with self.assertRaises(ValueError):
            price(dict(plain(), demand=dict(observations=obs[:1]*3)))

    def test_bad_inputs(self):
        for patch in [dict(settlement="2029-01-01"), dict(settlement="2024-02-30"),
                      dict(face=True), dict(face="NaN"), dict(market={"yield": -2}),
                      dict(market={"solve_clean": 0}), dict(typo=True),
                      dict(bond=dict(plain()["bond"], frequency=3)),
                      dict(bond=dict(plain()["bond"], amortization=[
                          dict(date="2025-01-01", principal=100)])),
                      dict(market=dict(sample()["market"], as_of="2023-01-01"))]:
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                price(dict(plain(), **patch))

    def test_precision_isolation(self):
        expected = dump(price(sample()))
        with localcontext() as ctx:
            ctx.prec = 6
            self.assertEqual(dump(price(sample())), expected)

    def test_stream_limits_and_order(self):
        self.assertFalse(process(b'{"a":1,"a":2}')[0])
        self.assertFalse(process(b'{"a":NaN}')[0])
        self.assertEqual(len(list(lines(io.BytesIO(b"x"*(3*LIMIT)+b"\n{}\n")))), 2)
        data = BOOK.read_bytes()*20+b"bad\n"+BOOK.read_bytes()
        def run(j):
            p = subprocess.run([sys.executable, "-m", "src", "-j", str(j)],
                               input=data, capture_output=True)
            self.assertEqual(p.returncode, 1, p.stderr)
            self.assertEqual(len(p.stdout.splitlines()), 85)
            return p.stdout
        self.assertEqual(run(1), run(2))
