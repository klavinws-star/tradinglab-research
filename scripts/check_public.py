"""Check tracked public files; heuristic guard, not a complete secret audit."""
from pathlib import Path
import json
import re
import subprocess

root = Path(__file__).resolve().parents[1]
allowed = {
    ".gitignore", "README.md", "requirements.txt",
    ".github/workflows/quality.yml", "scripts/check_public.py",
    "assets/banner.svg", "assets/architecture.svg", "assets/benchmark.svg",
    "config/risk8.example.json",
    "docs/benchmark.md", "docs/results.csv", "docs/validation.md",
    "docs/environment.md", "docs/index.html", "docs/dashboard.css",
    "docs/dashboard.js", "docs/dashboard.test.cjs", "docs/catalog.md",
}
allowed.update("research/" + name + ".py" for name in (
    "lab", "long_history", "cycle_research", "experiment_registry",
    "microstructure", "regimes", "forecast_evidence", "execution_lab",
    "movement_study", "fusion_lab", "test_cycle", "test_evidence",
    "test_execution", "test_fusion",
))
tracked = set(subprocess.check_output(
    ["git", "ls-files", "-z"], cwd=root
).decode().strip("\0").split("\0"))
assert not tracked - allowed, f"Unexpected tracked files: {sorted(tracked - allowed)}"
assert not allowed - tracked, f"Missing expected files: {sorted(allowed - tracked)}"
patterns = [
    r"(?i)(?:ghp_|github_pat_|sk-proj-)[a-z0-9_-]{12,}",
    r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----",
    r"(?i)[a-z]:[\\/](?:Users|Documents|TradingLabAI-Next)[\\/]",
    r"https?://[^/\s:]+:[^/\s]+@",
    r'(?im)^\s*(?:api_key|secret|password|token)\s*=\s*["\'][^"\'\n]{8,}',
]
for name in tracked:
    if name == "scripts/check_public.py":
        continue
    content = (root / name).read_text(encoding="utf-8-sig")
    for pattern in patterns:
        assert not re.search(pattern, content), f"Potential secret in {name}"
cfg = json.loads((root / "config/risk8.example.json").read_text(encoding="utf-8-sig"))
assert cfg["dry_run"] is True and cfg["initial_state"] == "stopped"
assert cfg["force_entry_enable"] is False
assert cfg["exchange"]["key"] == cfg["exchange"]["secret"] == ""
assert len(cfg["exchange"]["pair_whitelist"]) == 40
print(f"PASS: {len(tracked)} allowlisted public files; config is dry-run/stopped; heuristic secret check.")
