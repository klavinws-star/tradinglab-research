import unittest,tempfile,json
from pathlib import Path
from unittest.mock import patch
import pandas as pd
import execution_lab as e
import movement_study as m
class Tests(unittest.TestCase):
    def test_rounding(self):
        self.assertAlmostEqual(e.floor_qty(1.239,.01),1.23)
    def test_depth(self):
        self.assertIsNone(e.spend([(100,1)],100))
        self.assertIsNone(e.fill([(100,1)],.5))
    def test_quantity_matched(self):
        entry={"asks":[(100,100),(101,100)]}
        exit={"bids":[(110,100),(109,100)]}
        r=e.simulate(entry,exit,1000,.0015,.001,5)
        self.assertEqual(r["status"],"OBSERVED")
        self.assertAlmostEqual(r["paid"],r["qty"]*100*1.0015)
        self.assertAlmostEqual(r["received"],r["qty"]*110*.9985)
        self.assertGreaterEqual(r["unused_cash"],0)
    def test_stress(self):
        a={"asks":[(100,100)]};b={"bids":[(100,100)]}
        x=e.simulate(a,b,1000,.0015,.001,5)
        y=e.simulate(a,b,1000,.003,.001,5)
        self.assertLess(y["net_pct"],x["net_pct"])
    def test_exit_insufficient(self):
        a={"asks":[(100,100)]};b={"bids":[(110,1)]}
        self.assertEqual(e.simulate(a,b,1000,.0015,.001,5)["status"],"EXIT_DEPTH")
    def test_no_old_book(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(e,"P",Path(tmp)):
            c=e.connect()
            try:
                for t,r in [(900,1001),(1001,999),(1002,1003)]:
                    c.execute("INSERT INTO books(symbol,t,received,book,step,min_amount) VALUES('BTCUSDT',?,?,?,.01,5)",(t,r,"{}"))
                self.assertEqual(e.choose(c,"BTCUSDT",1000,100)[1],1002)
            finally:c.close()
    def test_movement_no_label_selection(self):
        q=pd.DataFrame({"id":[1,2],"category":["spot","spot"],"symbol":["BTCUSDT","BTCUSDT"],"issued_ms":[1000,2000],"status":["PENDING","OBSERVED"]})
        r=m.select(q)
        self.assertEqual(r.id.tolist(),[1])
if __name__=="__main__":unittest.main()
