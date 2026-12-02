import unittest
import numpy as np
import pandas as pd
import cycle_research as c
import experiment_registry as reg
from pathlib import Path
import tempfile
class Tests(unittest.TestCase):
    def bars(self,n,start=0):
        ix=np.arange(start,start+n)*c.DAY;p=100*np.exp(np.arange(n)*.002)
        return pd.DataFrame({"open":p,"high":p*1.01,"low":p*.99,"close":p,"volume":100},index=ix)
    def test_listing_alignment(self):
        f={"BTC":self.bars(350),"ETH":self.bars(250,100)}
        s=c.signals(f)
        self.assertEqual(len(s["ETH"]),250)
        self.assertTrue(s["ETH"].trend_200.iloc[:200].isna().all())
    def test_causality(self):
        f={"BTC":self.bars(350),"ETH":self.bars(350)}
        a=c.signals(f);f["ETH"].loc[301*c.DAY:,"close"]*=3;b=c.signals(f)
        pd.testing.assert_series_equal(a["ETH"].loc[300*c.DAY],b["ETH"].loc[300*c.DAY])
    def test_cost_and_drawdown(self):
        f={"BTC":self.bars(350)};s=c.signals(f)
        a=c.simulate(f,s,"trend_200",210*c.DAY,340*c.DAY,c.C)
        b=c.simulate(f,s,"trend_200",210*c.DAY,340*c.DAY,2*c.C)
        self.assertEqual(a["trades"],b["trades"]);self.assertGreater(a["return_pct"],b["return_pct"]);self.assertGreater(a["drawdown_est_pct"],0)
    def test_missing_no_fallback(self):
        f={"BTC":self.bars(350),"ETH":self.bars(350)}
        s=c.signals(f);t=210*c.DAY
        s["BTC"].loc[t-c.DAY,"trend_200"]=1;s["ETH"].loc[t-c.DAY,"trend_200"]=2
        f["ETH"].loc[t+2*c.DAY,"low"]=np.nan
        a=c.simulate(f,s,"trend_200",t,t+7*c.DAY,c.C)
        self.assertEqual(a["attempted"],1);self.assertEqual(a["missing_paths"],1);self.assertEqual(a["trades"],0)
    def test_registry_tamper(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp);(d/"snapshot").mkdir();p=d/"snapshot/a";p.write_text("original")
            import json
            (d/"manifest.json").write_text(json.dumps({"files":{"a":{"sha256":reg.hashfile(p)}}}))
            self.assertEqual(reg.verify(d),[]);p.write_text("changed");self.assertEqual(reg.verify(d),["a"])
if __name__=="__main__":unittest.main()
