# Checking an existing Rust function with Anneal

[中文调研与判断](../../docs/anneal.zh-CN.md) · [Rust source](../fits/ranges.rs) · [Specification](Spec.lean) · [Proof](Proof.lean) · [Recorded receipt](receipt.json.gz)

We passed the existing `ranges.rs` to [cargo-anneal 0.2.0-alpha.19](https://github.com/google/anneal/releases/tag/anneal-v0.2.0-alpha.19), selecting only `fits`. The [request](request.json) names that file directly. No Rustle translator or AnTT model is involved in this proof.

For **all** `start`, `count` and `limit` in `0..=255`, the captured function must terminate normally and return the truth value of `start + count ≤ limit`. The specification uses natural-number addition. It admits an empty range and an exact fit. It places no ordering constraint on the inputs.

| Run | Captured MIR | What happened |
| --- | --- | --- |
| Original source, overflow checks off | v1, 4 blocks | `selected_unit_verified` for `fits` |
| Same source, overflow checks on | v2, 5 blocks | The generated `UnitTheoremV2` requires `SpecsV2`. The v1 specification cannot be used here. This case remains unproved by Anneal. |
| Change only the second `<=` in `fits` to `<`, checks off | v1, 4 blocks | `treeEval` fails. Independently, `(0, 1, 1)` gives `false` where the contract requires `true`. |

Both negative runs are expected to exit 1 with specific diagnostics. For the third row, the script compiles a separate Rust harness with the rustc on your PATH to reproduce the wrong answer. The second row shows why proof rejection alone cannot identify a bug. The [independent Rust harness](../fits/exhaustive.rs) found no discrepancy in the original function under either configuration.

## Reproduce

Use a trusted x86-64 GNU/Linux host with Cargo, rustc, Python 3.10+, a C linker, and working Anneal [elaborator containment](https://github.com/google/anneal/blob/main/docs/trust/elaborator-containment-design.md). Run as an unprivileged user. These commands start at the repository root. The recorded run used a debug build of the CLI and the official prebuilt toolchain. `setup` installs several GB under the user cache.

```sh
cargo install cargo-anneal --version '=0.2.0-alpha.19' --locked --debug
cargo-anneal setup
work=$(mktemp -d)
python3 -B experiments/anneal/run.py --out "$work/runs"
```

[run.py](run.py) stages byte copies under new directories, invokes `cargo-anneal verify` separately for each case, and checks statuses, profile versions and diagnostics. For the positive case it also checks the source and authored Lean hashes, selected scope, theorem, audit and assumptions about the kernel run. Each case retains `verify.log`, `receipt.json`, `artifacts/capture/Captured.lean` and `artifacts/generated/Expected.lean`. For a single run against the checkout, use

```sh
cargo-anneal verify --request experiments/anneal/request.json \
  --receipt-out "$work/receipt.json" --artifacts "$work/artifacts" \
  --lean-memory-mb 4096
```

### Inspect the recorded result

The [compressed receipt](receipt.json.gz) is an unedited Receipt v3 from the original run. Its relative `artifacts` path refers to the recording machine. Replay above to regenerate the artifacts. The three flags below explicitly admit this release's unstable features for **offline inspection**. Omitting them triggers the default inspection policy. Inspection checks the report and policy. Replay checks the proof anew.

```sh
gzip -dc experiments/anneal/receipt.json.gz | cargo-anneal inspect - \
  --allow-anneal-unstable=capture_alpha \
  --allow-anneal-unstable=mir_ast \
  --allow-anneal-unstable=mir_semantics
```

The run used rustc `f8a08b688cbe60acc386ed1fbd1b7cbaaf5576b1`, Lean 4.35.0, edition 2024, `x86_64-unknown-linux-gnu`, opt-level 0, panic unwind, no debug assertions and overflow checks off. `Proof.verify` has the type `Expected.claim` with root `Trusted.MirSemantics.UnitTheorem`. The audit reported `linux_bwrap`, `con-ron`, 3,657 replayed declarations, only `propext` as an axiom, no `sorry` and no taints. This is experimental evidence. The receipt explicitly leaves reference correspondence to a separate audit.

### How the proof is connected to the capture

1. `treeEval` checks by definitional equality that Anneal's symbolic executor, running on `Captured.program`, produces the two specified branches. The fuel 32 bounds construction of that tree. No input is dropped on fuel exhaustion.
2. `branches` interprets the unsigned comparison, proves the subtraction safe on its reachable path, and proves each return value agrees with the independent addition-based contract.
3. `total` uses Anneal's `symProgExecTree_entry_eq_behavior` to establish well-formedness, all terminal results, existence of the expected return and absence of divergence. `decodeByte` and `verify` cover every valid entry argument tuple.

This conclusion depends on faithful compiler capture, the experimental semantics, Lean's kernel and admitted foundation, and an intact environment. It covers 1 of 4 required bodies. It makes no claim for `strict`, `naive` or `postcheck`, other builds, or the generated machine code.

## Reproduce the ecosystem probes

[probe.py](probe.py) takes the installed directory printed by `cargo-anneal setup`. It prepends that toolchain's Rust binaries to `PATH` for these probes only. Use a clean Cargo environment. The manifest tests create four local packages, run `cargo check --offline` and try the same `zero` proof with the Cargo shortcut. The dependency test compiles a local `.rlib` and checks the capture boundary. Supplying `--archives` adds the two published crates. The script verifies their SHA-256 digests and reads only the manifest and two source files from each.

```sh
toolchain="${XDG_CACHE_HOME:-$HOME/.cache}/anneal/toolchain/787ec8965e052478568fb1f7a26229266d0d8e01bc0c895146b946163e3e478d"
curl -fLsS https://static.crates.io/crates/byteorder/byteorder-1.5.0.crate -o "$work/byteorder-1.5.0.crate"
curl -fLsS https://static.crates.io/crates/itoa/itoa-1.0.18.crate -o "$work/itoa-1.0.18.crate"
python3 -B experiments/anneal/probe.py --toolchain "$toolchain" \
  --out "$work/probes" --archives "$work"
```

For an independent executable check with the **same pinned rustc revision** as Anneal, compile the existing Rust harness twice. It widens the addition to `u16`. Each run checked all 16,777,216 inputs of `fits` with zero discrepancies. This evidence applies to the test executables and provides a separate check on the intended contract.

```sh
(
  set -e
  for mode in yes no; do
    set --
    if [ "$mode" = no ]; then set -- --cfg wrapping_run; fi
    "$toolchain/rust/bin/rustc" --edition=2024 -C opt-level=0 -C panic=unwind \
      -C debug-assertions=no -C "overflow-checks=$mode" -Zmir-opt-level=0 \
      -Zmir-preserve-ub=yes "$@" experiments/fits/exhaustive.rs -o "$work/check-$mode"
    "$work/check-$mode"
  done
)
```

### What the probes found

| Input | Expected observation on this release |
| --- | --- |
| Required path dependency, even when unused | Cargo shortcut refuses active dependency |
| Empty `build.rs` | Cargo shortcut refuses build script |
| `[profile.release] overflow-checks = true` | Cargo shortcut refuses profile table |
| Same path dependency as a dev-dependency | `zero` proof passes for the selected unit |
| Pinned external `.rlib`, compare with a constant | v1 capture, dependency digest recorded |
| Same `.rlib`, call a function | External call rejected |
| `byteorder 1.5.0`, default `std` feature | Manifest shortcut rejects `[profile.bench]`. Direct capture succeeds for `pack_size` and `extend_sign` (v1). `<BigEndian as ByteOrder>::read_u16` hits `TryFromSliceError`. |
| `itoa 1.0.18`, no optional features | `divmod100` captured (v2). `Buffer::new` hits `MaybeUninit<u8>`. |

The published-crate shortcut probe checks for rejection at the Cargo stage, before a proof could run. All direct capture probes stop at MIR extraction. They establish neither a theorem about the library nor a coverage percentage.
