"""Run both pipelines; real model configuration is read from .env/environment."""

from atlas.config import Settings
from atlas.evaluation import run_benchmark

if __name__ == "__main__":
    rows = run_benchmark(Settings(), include_baseline=True)
    raise SystemExit(int(any(row["state"] != "DONE" for row in rows)))
