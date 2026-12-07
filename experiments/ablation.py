from tune import DEFAULT_BITS, replace, run_sweep


def variants(source):
    yield "current", DEFAULT_BITS, source
    lengths = ("address only", "global 4", "global 9", "global 16",
               "global 28", "global 48", "local 6", "local 12")
    for i, length in enumerate(lengths):
        local = i >= 6
        history = "local" if local else "customHistory"
        target = f"    uint32_t index = hash_history(pc, {history}"
        slot = "GLOBAL_BANKS + i" if local else "i"
        guard = f"    if (i == {i - 6 if local else i}) {{ counters[{slot}] = NULL; continue; }}\n"
        changed = replace(source, target, guard + target)
        update = "        if (outcome && *counters[i] < 7)"
        yield length, DEFAULT_BITS - 4 * (1024 if local else 2048), replace(
            changed, update, "        if (!counters[i]) continue;\n" + update)


if __name__ == "__main__":
    run_sweep(variants)
