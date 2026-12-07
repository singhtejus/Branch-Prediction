import argparse
import bz2
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from itertools import accumulate, islice
from pathlib import Path
from statistics import mean
from subprocess import run
from tempfile import TemporaryDirectory

from common import ROOT, TRACES, branch_counts

GLOBAL = (2048,) * 6
LOCAL = (1024,) * 2
COUNTER_BITS = 4 * (sum(GLOBAL) + sum(LOCAL))
DEFAULT_BITS = COUNTER_BITS + 512 * 12 + 48
TABLE_SIZES = {
    "local-short": (GLOBAL, (2048, 512), 512),
    "local-short-1536": (GLOBAL, (1536, 1024), 512),
    "local-short-1792": (GLOBAL, (1792, 768), 512),
    "local-long-1536": (GLOBAL, (1024, 1536), 512),
    "local-both-1280": (GLOBAL, (1280, 1280), 512),
    "local-long": (GLOBAL, (512, 2048), 512),
    "larger-global": ((4096, 2048, 2048, 2048, 1024, 1024), LOCAL, 512),
    "larger-global-mid": ((2048, 1024, 4096, 2048, 2048, 1024), LOCAL, 512),
    "larger-global-long": ((1024, 1024, 2048, 2048, 2048, 4096), LOCAL, 512),
    "longer-global-pair": ((1024,) * 4 + (4096,) * 2, LOCAL, 512),
    "shorter-global-pair": ((4096,) * 2 + (1024,) * 4, LOCAL, 512),
    "much-larger-local": ((1024,) * 6, (4096,) * 2, 512),
    "balanced-local": ((2048,) * 4 + (1024,) * 2, (2048,) * 2, 512),
    "balanced-local-2": ((1024,) * 2 + (2048,) * 4, (2048,) * 2, 512),
    "more-local-addresses": ((2048,) * 5 + (1024,), (1024, 512), 1024),
    "more-local-addresses-short": ((1024,) + (2048,) * 5, (512, 1024), 1024),
    "more-local-addresses-both": ((2048,) * 4 + (1024,) * 2, LOCAL, 1024),
    "fewer-local-addresses": (GLOBAL, (1536,) * 2, 256),
}


def replace(source, old, new):
    if source.count(old) != 1:
        raise ValueError(f"Expected one occurrence in predictor.c: {old}")
    return source.replace(old, new)


def resize(source, bank, sizes, original_size, index):
    table = "custom" + bank
    widths = ", ".join(map(str, sizes))
    offsets = ", ".join(map(str, accumulate(sizes[:-1], initial=0)))
    source = replace(source, f"static int8_t {table}[{bank.upper()}_BANKS][{original_size}];",
                     f"static int8_t {table}[{sum(sizes)}];\n"
                     f"static const unsigned {table}Widths[] = {{{widths}}};\n"
                     f"static const unsigned {table}Offsets[] = {{{offsets}}};")
    source = replace(source, f"{index}) % {original_size}", f"{index}) % {table}Widths[i]")
    return replace(source, f"{table}[i][index]", f"{table}[{table}Offsets[i] + index]")


def variants(source, sweep):
    if sweep == "threshold":
        for value in (4, 8, 10, 12, 14, 16, 20, 24, 32, 48):
            yield str(value), DEFAULT_BITS, replace(source, "abs(score) <= 8", f"abs(score) <= {value}")
        return

    if sweep == "history":
        source = replace(source, "abs(score) <= 8", "abs(score) <= 12")
        yield "original", DEFAULT_BITS, source
        for lengths in ("0, 3, 6, 11, 20, 36", "0, 3, 8, 17, 33, 63",
                        "0, 6, 11, 19, 32, 56", "0, 3, 7, 13, 23, 48"):
            width = int(lengths.rsplit(", ", 1)[-1])
            changed = replace(source, "0, 4, 9, 16, 28, 48", lengths)
            yield "global " + lengths.replace(", ", "/"), COUNTER_BITS + 512 * 12 + width, replace(
                changed, "<< 48", f"<< {width}")
        for lengths in ("4, 10", "8, 12", "6, 16", "8, 16", "10, 16"):
            width = int(lengths.rsplit(", ", 1)[-1])
            changed = replace(source, "{6, 12}", "{" + lengths + "}")
            yield "local " + lengths.replace(", ", "/"), COUNTER_BITS + 512 * width + 48, replace(
                changed, "0xfff;", f"{(1 << width) - 1:#x};")
        yield "hash local address", DEFAULT_BITS, source.replace(
            "pc % LOCAL_SLOTS", "hash_history(pc, 0, 0) % LOCAL_SLOTS")
        return

    yield "current", DEFAULT_BITS, source
    for name, (global_sizes, local_sizes, slots) in TABLE_SIZES.items():
        bits = 4 * (sum(global_sizes) + sum(local_sizes)) + 12 * slots + 48
        if bits > 65792:
            raise ValueError(f"{name} exceeds the memory budget")
        changed = replace(source, "LOCAL_SLOTS = 512", f"LOCAL_SLOTS = {slots}")
        changed = resize(changed, "Global", global_sizes, 2048, "globalLengths[i]")
        yield name, bits, resize(changed, "Local", local_sizes, 1024, "localLengths[i]")


def measure(trace, binaries, first_third):
    data = bz2.decompress(trace.read_bytes())
    if first_third:
        prefix_count = data.count(b"\n") // 3
        split_at = sum(len(line) for line in islice(BytesIO(data), prefix_count))
        data = data[:split_at]
    rates = []
    for binary in binaries:
        branches, misses = branch_counts(binary, "--custom", data)
        rates.append(100 * misses / branches)
    return rates


def run_sweep(make_variants, first_third=False):
    src = ROOT / "src"
    source = (src / "predictor.c").read_text()
    with TemporaryDirectory() as directory:
        labels, binaries = [], []
        for i, (label, bits, variant) in enumerate(make_variants(source)):
            path = Path(directory) / f"variant{i}.c"
            path.write_text(variant)
            binary = path.with_suffix("")
            run(["cc", "-O3", "-std=c99", "-I", src, src / "main.c", path, "-o", binary],
                check=True)
            labels.append((label, bits))
            binaries.append(binary)
        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(lambda trace: measure(trace, binaries, first_third), TRACES))

    segment = "first third" if first_third else "full"
    print("Variant", "Bits", "Segment", *(trace.stem for trace in TRACES), "Mean (%)", sep=",")
    for (label, bits), rates in zip(labels, zip(*results)):
        print(label, bits, segment, *(f"{rate:.5f}" for rate in (*rates, mean(rates))), sep=",")


def main():
    parser = argparse.ArgumentParser(description="Compare variants of the custom predictor.")
    parser.add_argument("sweep", choices=("threshold", "history", "tables"),
                        nargs="?", default="threshold")
    args = parser.parse_args()
    run_sweep(lambda source: variants(source, args.sweep), first_third=args.sweep == "threshold")


if __name__ == "__main__":
    main()
