# Rustle

**Can an existing Rust function carry a proof of its contract?**

[中文调研与方案](docs/research.zh-CN.md) · [Reproduce the experiment](experiments/fits/README.md) · [Rust inputs](experiments/fits/ranges.rs) · [AnTT contract](experiments/fits/model.antt.in)

Rustle explores a verification pass for ordinary Rust. The first experiment reads typed MIR from a pinned `rustc`, translates a small set of operations to [AnTT](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/antt), and rechecks the resulting proofs with both AnTT kernels.

## A single compiler flag changes the answer

This function should always return whether the mathematical sum of `start` and `count` fits within `limit`.

```rust
pub fn postcheck(start: u8, count: u8, limit: u8) -> bool {
    let end = start + count;
    start <= end && end <= limit
}
```

For `(250, 10, 8)`, the correct answer is `false`. With overflow checks off, the sum wraps to 4 and the first comparison catches it. With checks on, Rust panics before either comparison. The same source needs two different verification results.

| Implementation | `-C overflow-checks=yes` | `-C overflow-checks=no` |
| --- | --- | --- |
| `fits` checks before subtracting | Model proved | Model proved |
| `strict` rejects an exact fit | Wrong answer | Wrong answer |
| `naive` adds before comparing | Panic | Wrong answer |
| `postcheck` detects wrap after adding | Panic | Model proved |

Each positive result covers every triple of `u8` inputs in the generated model. The failures have concrete Rust witnesses. A separate Rust harness checked all **16,777,216** inputs for `fits` in each configuration. [See the evidence and scope](experiments/fits/README.md).

## What remains open

This is a **research experiment**. The MIR translation, the arithmetic model and the binding to the intended function are trusted. The proof says nothing yet about LLVM or the emitted executable. The [research plan](docs/research.zh-CN.md) proposes checking the translation itself before expanding the supported Rust subset.

Rustle 目前处于调研阶段。仓库包含可复现的 Rust MIR 到 AnTT 实验，以及对 Rattle、Rust 现有验证工具和后续编译器方案的分析。
