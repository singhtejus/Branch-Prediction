import bz2

import matplotlib
from common import ROOT, TRACES, branch_counts

matplotlib.use("Agg")
import matplotlib.pyplot as plt

MODES = [
    ("G-Share", "--gshare:13"),
    ("Tournament", "--tournament:9:10:10"),
    ("Custom", "--custom"),
]


def main():
    rates = [[] for _ in MODES]
    for trace in TRACES:
        data = bz2.decompress(trace.read_bytes())
        for (_, option), series in zip(MODES, rates):
            branches, misses = branch_counts(ROOT / "src/predictor", option, data)
            series.append(100 * misses / branches)

    fig, ax = plt.subplots(figsize=(8, 4), layout="constrained")
    width = 0.25
    for i, ((label, _), series) in enumerate(zip(MODES, rates)):
        ax.bar([x + (i - 1) * width for x in range(len(TRACES))],
               series, width, label=label)
    ax.set_xticks(range(len(TRACES)), [trace.stem for trace in TRACES])
    ax.set_ylabel("Misprediction rate (%)")
    ax.legend()
    fig.savefig(ROOT / "results.png", dpi=160)


if __name__ == "__main__":
    main()
