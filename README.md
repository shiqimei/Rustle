# Rustle

**Can an existing Rust function carry a proof of its contract?**

[Anneal 接入与 Rust 生态缺口](docs/anneal.zh-CN.md) · [Rattle 与 AnTT 调研](docs/research.zh-CN.md) · [Run the Anneal proof](experiments/anneal/README.md) · [Run the AnTT experiment](experiments/fits/README.md)

Rustle explores a verification pass for ordinary Rust. We tested two ways to prove the same contract using the same [unmodified Rust source](experiments/fits/ranges.rs).

## A proof tied to captured Rust MIR

```rust
pub fn fits(start: u8, count: u8, limit: u8) -> bool {
    start <= limit && count <= limit - start
}
```

The [contract](experiments/anneal/Spec.lean) requires a normal return equal to `start + count ≤ limit` in mathematical integers. With overflow checks **off**, [Anneal](https://github.com/google/anneal) verified our [Lean proof](experiments/anneal/Proof.lean) for every triple of bytes. The [receipt](experiments/anneal/receipt.json.gz) covers **one selected function** on x86-64 Linux.

With overflow checks **on**, the capture adds an overflow assertion and switches from Profile v1 to v2. The original specification no longer type-checks against the generated claim. This configuration remains open in Anneal. The [reproduction script](experiments/anneal/run.py) also checks that a deliberately incorrect comparison invalidates the proof.

## A single compiler flag changes the answer

The earlier [AnTT experiment](experiments/fits/README.md) uses a small Rustle translator from typed MIR to arithmetic expressions. Both [AnTT kernels](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/antt) recheck the positive proofs.

This function should always return whether the mathematical sum of `start` and `count` fits within `limit`.

```rust
pub fn postcheck(start: u8, count: u8, limit: u8) -> bool {
    let end = start + count;
    start <= end && end <= limit
}
```

For `(250, 10, 8)`, the correct answer is `false`. With overflow checks off, the sum wraps to 4 and the first comparison catches it. With checks on, Rust panics before either comparison. The same source needs two different verification results.

The table reports results for **the translated AnTT models**.

| Implementation | `-C overflow-checks=yes` | `-C overflow-checks=no` |
| --- | --- | --- |
| `fits` checks before subtracting | Model proved | Model proved |
| `strict` rejects an exact fit | Wrong answer | Wrong answer |
| `naive` adds before comparing | Panic | Wrong answer |
| `postcheck` detects wrap after adding | Panic | Model proved |

Each positive result covers every triple of `u8` inputs in the generated model. The failures have concrete Rust witnesses. A separate Rust harness checked all **16,777,216** inputs for `fits` in each configuration. [See the evidence and scope](experiments/fits/README.md).

## What remains open

We recommend Anneal as the first backend. Its checked symbolic execution removes the need to trust our experimental MIR-to-expression translator. We still rely on compiler capture, the selected semantics, the proof foundation and the verification environment. Neither experiment establishes the correctness of the emitted executable.

[Cargo and crate probes](experiments/anneal/README.md#reproduce-the-ecosystem-probes) show where ordinary dependencies, build scripts and library types get in the way. The next research question is which proofs still apply after a Cargo configuration or dependency changes. Rustle currently provides reproducible experiments. The proposed Cargo integration is design work.
