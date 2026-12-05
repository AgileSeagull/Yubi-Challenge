"""Adversarial cases crossing calendar, curve, demand and solver boundaries."""
import copy
from datetime import date, timedelta
from decimal import Decimal as D
import random
import unittest

from src.dates import BASES, ROLLS
from src.engine import price
from src.inputs import dump
from .test_engine import sample, plain


class Stress(unittest.TestCase):
    def test_node_risk_partitions_parallel_and_matches_independent_bumps(self):
        r = sample()
        q = price(r)
        self.assertAlmostEqual(sum(k["dv01"] for k in q["key_rates"]), q["dv01"], places=25)
        for i, k in enumerate(q["key_rates"]):
            prices = []
            for sign in (-1, 1):
                moved = copy.deepcopy(r)
                node = moved["market"]["nodes"][i]
                node["zero"] = str(D(node["zero"])+sign*D("1e-7"))
                prices.append(price(moved)["dirty"])
            self.assertAlmostEqual((prices[0]-prices[1])*500, k["dv01"], places=12)

    def test_random_schedules_and_inverse(self):
        rng = random.Random(191)
        for i in range(90):
            r = plain()
            r["bond"].update(issue="2020-02-13", maturity=f"{rng.randrange(2028,2041)}-08-31",
                             basis=rng.choice(BASES), frequency=rng.choice([1,2,4,6,12]),
                             roll=rng.choice(ROLLS), eom=True, ex_days=rng.randrange(4))
            r["settlement"] = str(date(2021,1,1)+timedelta(days=rng.randrange(2000)))
            r["market"]["yield"] = str(D(rng.randrange(-500,2000))/10000)
            q = price(dict(r, detail=True, shocks_bps=[-10,10]))
            self.assertTrue(q["scenarios"][0]["dirty"] > q["dirty"] > q["scenarios"][1]["dirty"])
            self.assertEqual(sum(f["principal"] for f in q["flows"]), 100)
            self.assertTrue(all(str(f["pay"]) > r["settlement"] for f in q["flows"]))
            solved = price(dict(r, market={"solve_clean":q["clean"]}))
            self.assertAlmostEqual(solved["yield"], q["yield"], places=26)

    def test_calendar_and_curve_replay(self):
        r = sample()
        original = dump(price(r))
        r["bond"]["holidays"] = []
        self.assertNotEqual(price(r)["dirty"], price(sample())["dirty"])
        r["market"]["nodes"].reverse()
        with self.assertRaises(ValueError):
            price(r)
        self.assertEqual(dump(price(sample())), original)

    def test_last_day_and_large_book_position(self):
        r = dict(plain(), settlement="2028-12-31", face="10000000000000000")
        q = price(r)
        self.assertEqual(q["payments"], 1)
        self.assertTrue(0 < q["duration"] < D("0.004"))
        self.assertAlmostEqual(q["settlement_amount"]/q["dirty"], D(10)**14, places=10)

    def test_century_monthly_zero(self):
        r = plain()
        r["bond"].update(maturity="2124-01-01", frequency=12, coupon=0)
        q = price(r)
        self.assertEqual(q["payments"], 1200)
        self.assertAlmostEqual(q["clean"], 100/(1+D(".05")/12)**1200, places=23)

    def test_conventions_are_distinct(self):
        r = sample(2)
        r["market"]["convention"] = "compound"
        self.assertEqual(round(price(r)["clean"], 6), D("99.429936"))
        for case in (sample(2), r):
            q = price(dict(case, shocks_bps=["-0.001","0.001"]))
            a, b = (x["dirty"] for x in q["scenarios"])
            self.assertAlmostEqual((a-b)*500, q["dv01"], places=12)
            self.assertAlmostEqual((a+b-2*q["dirty"])*10**14/q["dirty"], q["convexity"], places=9)

    def test_constant_quantity_has_undefined_r_squared(self):
        obs = [dict(price=p, quantity=37) for p in range(94, 102)]
        fit = price(dict(plain(), demand=dict(observations=obs)))["demand"]
        self.assertEqual(fit["elasticity"], 0)
        self.assertIsNone(fit["r_squared"])

    def test_no_silent_extrapolation_or_bad_demand(self):
        for m in [dict(sample()["market"],as_of="2026-12-05"),
                  dict(sample()["market"],nodes=[]), {"yield":0,"solve_clean":101}]:
            with self.assertRaises(ValueError):
                price(dict(sample(),market=m))
        with self.assertRaises(ValueError):
            price(dict(plain(), demand=dict(price=100, quantity=10, elasticity=0,target_quantity=15)))
