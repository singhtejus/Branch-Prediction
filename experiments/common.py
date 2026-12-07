from pathlib import Path
from subprocess import check_output

ROOT = Path(__file__).resolve().parents[1]
TRACES = sorted((ROOT / "traces").glob("*.bz2"))


def branch_counts(predictor, option, trace):
    branches, incorrect, _ = check_output([predictor, option], input=trace).splitlines()
    return int(branches.split()[-1]), int(incorrect.split()[-1])
