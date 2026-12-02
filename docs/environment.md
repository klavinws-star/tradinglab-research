# Reproducibility

The initial public edition passed 27 offline unit tests in the research environment. The locally reported interpreter and direct dependencies were:

| Component | Version |
|---|---|
| Python | 3.12.16 |
| NumPy | 2.5.5 |
| pandas | 3.1.2 |
| requests | 2.34.2 |
| scikit-learn | 1.9.1 |
| Node.js | 24.20.0 |

These versions describe the existing environment, not a fully locked or independently rebuilt dependency tree. Availability and compatibility must be confirmed on a fresh machine. CI resolves the dependencies in requirements.txt; it is not an exact reproduction of the historical market-data environment.

```bash
python -m pip install -r requirements.txt
cd research
python -m unittest -v test_cycle test_evidence test_execution test_fusion
cd ..
node docs/dashboard.test.cjs
python scripts/check_public.py
```

The terminal tests simulate DOM events and verify aggregate CSV consistency. They do not replace browser layout testing. The historical benchmark is not rerun by CI.
