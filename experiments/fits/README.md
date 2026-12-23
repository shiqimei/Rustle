# Can the same Rust function pass in just one build?

The four functions in [ranges.rs](ranges.rs) answer one question. Does a range fit within a limit, allowing an empty range and an exact fit? Each must **return normally** and agree with `start + count ≤ limit` in mathematical integers. Inputs are unsigned bytes. A panic violates the claim even on an input that would have returned `false`.

## Run it

Use a trusted x86-64 Linux environment with Git, rustup, a C toolchain and Python 3.10 or later. The probe uses [`rustc_public`](https://rust-lang.github.io/rustc_public/getting-started.html) through a pinned compiler and needs `rustc-dev`. Only the AnTT tools and library are needed from Rattle. The following commands start in the Rustle repository root.

```sh
rustup toolchain install nightly-2026-08-15 --profile minimal --component rustc-dev
work=$(mktemp -d)
git clone --filter=blob:none --no-checkout https://github.com/anthropics/rattle.git "$work/rattle"
git -C "$work/rattle" sparse-checkout set antt
git -C "$work/rattle" checkout --detach 3237c1496bb7566637d2bacf51c67d8c984d4e56
(
  cd "$work/rattle/antt" || exit 1
  CARGO_INCREMENTAL=0 CARGO_PROFILE_DEV_OPT_LEVEL=0 \
    cargo build --locked -j 1 -p antt -p antt-core --target-dir "$PWD/target"
)
export PATH="$work/rattle/antt/target/debug:$PATH"
python3 experiments/fits/run.py "$work/rattle/antt" --out "$work/results"
```

These settings keep overflow checks enabled in the checker itself. The low-optimization build suffices for these small terms. See the [upstream instructions](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/antt/README.md) for larger developments. If the pinned `antt` and `antt-core` are already on `PATH`, pass the matching `antt/` source directory to `run.py` directly. Omit `--out` to use a temporary directory. A supplied output directory must be new.

A successful **experiment** includes expected failures. [run.py](run.py) checks the specific diagnostics, so an unavailable checker, a parse error or a timeout cannot count as detecting a wrong function.

## Inspect one result

```sh
cat "$work/results/yes-postcheck/src/Lib.antt"
cat "$work/results/yes-postcheck/check.log"
cat "$work/results/no-postcheck/src/Lib.antt"
cat "$work/results/no-postcheck/core.log"
```

The prefix `yes` or `no` refers to `-C overflow-checks`. The model comes from [capture.rs](capture.rs) and the theorem comes from [model.antt.in](model.antt.in). With checks enabled, the expression generated for `postcheck` starts with a test for overflow.

```text
cond (ltb 255 (start + count))
     panicked
     (cond (leb start (add8 start count))
           (returned (leb (add8 start count) limit))
           (returned false))
```

With checks disabled, the outer test disappears. Whenever an unsigned sum wraps, the result is smaller than `start`, so the inner test returns false. Because `limit` is at most 255, the mathematical sum also exceeds the limit. This is why the second build can satisfy the contract.

## Observed results

The [recorded run](results.txt) used rustc `1.99.0-nightly (d453bdd8f 2026-08-14)`, edition 2024, `panic=unwind` and the AnTT revision above. All four implementations compile in both modes. Three generated theorems passed `antt check` and `antt-core --kernel both --allow-native-ext nat --show probe.correct`. The latter reported no axioms for each. Five failed with `NoProofFound` and have concrete witnesses.

| Function | Checks on | Checks off | Concrete Rust evidence |
| --- | --- | --- | --- |
| `fits` | Proved | Proved | No discrepancy on 16,777,216 triples per build |
| `strict` | No proof | No proof | `(0, 1, 1)` returns false. 32,896 mismatches per build |
| `naive` | No proof | No proof | `(250, 10, 8)` panics or returns true. 5,592,320 mismatches with checks off |
| `postcheck` | No proof | Proved | `(250, 10, 8)` panics or returns false. No discrepancy with checks off |
| `outside` | Unsupported | Unsupported | The probe rejects `BitXor` before calling AnTT |

[exhaustive.rs](exhaustive.rs) uses a `u16` sum as an independent oracle, compiled with `-O` and the stated overflow mode. For the two addition-first implementations with checks on, it enumerates non-overflowing inputs and catches a panic on one overflowing input per implementation. All other rows except `outside` cover the full domain. A failed tactic alone would leave the result unknown.

[contract.rs](contract.rs) separately exercises a nightly `#[ensures]` on the faulty strict comparison. Both builds compile. With `-Zcontract-checks=no` the bad answer escapes. With checks on, a call on `(0, 1, 1)` aborts with `failed ensures check`.

An optional [Lean 4 reference proof](Reference.lean) checks the hand-written `BitVec 8` formula for `fits` and the guarded subtraction lemma. Its `#print axioms` output lists `propext`, `Classical.choice` and `Quot.sound`. It neither consumes the MIR nor checks the translation.

```sh
lean +leanprover/lean4:v4.37.0 experiments/fits/Reference.lean
```

## Scope of the evidence

- The driver reads the pinned compiler's structured function bodies. It follows a small acyclic graph with `u8` and boolean values, checked arithmetic pairs, comparisons, branches, overflow assertions and returns. The depth limit rejects cycles. Only the selected functions and flags above were studied.
- The proof checks the generated expression for **every** valid input. The arithmetic helpers apply to byte operands. The model distinguishes a returned Boolean from panic. It leaves out panic payloads, cleanup, memory, time and resource use.
- The function selection, capture, translation, contract template and orchestration are trusted. The Rust execution harness is a separate build. There is no proof tying the expression to the captured MIR or the resulting executable.
- Each case has a fresh cache. Both kernels share code, and the `nat` extension remains trusted. Read [what the core checker establishes](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/antt/docs/core-checker.md) before interpreting a pass. Run only trusted fixtures. This experiment does not sandbox the compiler or proof tools.
