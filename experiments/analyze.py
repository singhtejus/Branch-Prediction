import bz2
from collections import defaultdict
from io import BytesIO

from common import TRACES


def measure(data):
    branches = data.count(b"\n")
    split = branches // 2
    address_votes, local_votes, global_votes = (defaultdict(int) for _ in range(3))
    local_history = defaultdict(int)
    global_history = 0
    address_misses = local_misses = global_misses = 0

    for index, line in enumerate(BytesIO(data)):
        address, outcome = line.split()
        pc, taken = int(address, 16), int(outcome)
        local = pc, local_history[pc]
        global_ = pc, global_history
        if index < split:
            vote = 2 * taken - 1
            address_votes[pc] += vote
            local_votes[local] += vote
            global_votes[global_] += vote
        else:
            vote = address_votes.get(pc, 0)
            address_misses += (vote >= 0) != taken
            local_misses += (local_votes.get(local, vote) >= 0) != taken
            global_misses += (global_votes.get(global_, vote) >= 0) != taken
        local_history[pc] = ((local_history[pc] << 1) | taken) & 63
        global_history = ((global_history << 1) | taken) & 15

    return [100 * misses / (branches - split)
            for misses in (address_misses, local_misses, global_misses)]


def main():
    print("Trace,Address only,Address + 6 local outcomes,Address + 4 global outcomes")
    for trace in TRACES:
        rates = measure(bz2.decompress(trace.read_bytes()))
        print(trace.stem, *(f"{rate:.3f}" for rate in rates), sep=",")


if __name__ == "__main__":
    main()
