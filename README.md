# Branch Prediction

The [CSE 240A starter](https://github.com/prannoy/CSE240A) supplies the trace reader and six benchmarks. The predictors are implemented in `src/predictor.c`.

Build and run locally from the repository root.

```sh
make -C src
bzip2 -dc traces/int_1.bz2 | src/predictor --gshare:13
bzip2 -dc traces/int_1.bz2 | src/predictor --tournament:9:10:10
bzip2 -dc traces/int_1.bz2 | src/predictor --custom
```

Each run prints the branch count, number of misses, and misprediction rate. Add `--verbose` to see each prediction.

The scripts in `experiments/` run from the repository root. The plot takes a built predictor and saves the comparison as `results.png`.

```sh
python3 -m pip install matplotlib
python3 experiments/plot.py
```

The other scripts use Python's standard library. They print rates as percentages in CSV format.

```sh
python3 experiments/tune.py threshold
python3 experiments/tune.py history
python3 experiments/tune.py tables
python3 experiments/ablation.py
python3 experiments/analyze.py
```

The tuning script compiles temporary variants with `cc`. The threshold sweep uses only the first third of each trace. The history and table-size sweeps use full traces, with thresholds of 12 and 8 respectively. The ablation script uses threshold 8 and disables one table at a time.

The analysis script learns the majority outcome for each address or address and history pair from the first half of each trace. It scores the second half with those choices held fixed. An unseen pair falls back to the address alone.
