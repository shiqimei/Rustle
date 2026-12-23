#!/usr/bin/env python3
"""Replay the range experiment on Linux. All inputs must be trusted."""

import argparse
import json
import os
import resource
import signal
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUSTC = ["rustc", "+nightly-2026-08-15"]
FLAGS = ["--edition=2024", "-Cpanic=unwind"]
TEMPLATE = (HERE / "model.antt.in").read_text()


def run(cmd, *, cwd=HERE, env=None, expect=0, diagnostic=None):
    proc = subprocess.run(
        cmd, check=False, cwd=cwd, env=env, capture_output=True, text=True
    )
    output = proc.stdout + proc.stderr
    if proc.returncode != expect or (diagnostic and diagnostic not in output):
        raise SystemExit(f"{cmd} exited {proc.returncode}\n{output}")
    return proc


def runtime_checks(work):
    # A correct contract on a faulty function can compile in both configurations.
    for flag in ("no", "yes"):
        binary = work / "contract"
        run([*RUSTC, *FLAGS, f"-Zcontract-checks={flag}", "contract.rs", "-o", binary])
        if flag == "yes":
            run([binary], expect=-signal.SIGABRT, diagnostic="failed ensures check")
            print("nightly contract checks on: compiled, failed at runtime")
        else:
            run([binary], diagnostic="false")
            print("nightly contract checks off: compiled, returned false")


def check_model(antt, case, model, expect_proof):
    src = case / "src"
    src.mkdir(parents=True)
    config = {
        "name": "probe",
        "mounts": {"std": str(antt / "lib"), "native": str(antt / "lib/native")},
        "native-extensions": ["nat"],
    }
    (case / "antt-project.json").write_text(json.dumps(config))
    (src / "Lib.antt").write_text(TEMPLATE.replace("@BODY@", model))
    cache = case / "cache"
    cache.mkdir()
    check = run(
        ["antt", "check", "src"],
        cwd=case,
        env={**os.environ, "ANTT_CACHE_DIR": str(cache)},
        expect=0 if expect_proof else 1,
        diagnostic=None if expect_proof else "NoProofFound: in `correct`",
    )
    (case / "check.log").write_text(check.stdout + check.stderr)
    if not expect_proof:
        print("    NoProofFound (expected)")
        return
    core = run(
        [
            "antt-core",
            "--kernel",
            "both",
            "--allow-native-ext",
            "nat",
            "--show",
            "probe.correct",
            cache,
        ],
        cwd=case,
        diagnostic="axioms: none",
    )
    (case / "core.log").write_text(core.stdout + core.stderr)
    print("    probe.correct passed both kernels (nat enabled, no axioms listed)")


def experiment(antt, work):
    print(run([*RUSTC, "-V"]).stdout.strip())
    print(run(["antt", "--version"]).stdout.strip())
    sysroot = Path(run([*RUSTC, "--print", "sysroot"]).stdout.strip())
    lib = sysroot / "lib"
    driver = work / "capture"
    run([*RUSTC, *FLAGS, "-L", lib, "capture.rs", "-o", driver])
    runtime_checks(work)
    for flag in ("yes", "no"):
        print(f"overflow-checks={flag}")
        overflow = f"-Coverflow-checks={flag}"
        cfg = ["--cfg", "wrapping_run"] if flag == "no" else []
        binary = work / "exhaustive"
        run([*RUSTC, *FLAGS, overflow, *cfg, "-O", "exhaustive.rs", "-o", binary])
        print(run([binary]).stdout.strip())

        for name in ("fits", "strict", "naive", "postcheck", "outside"):
            args = [
                driver,
                f"ranges::{name}",
                "--sysroot",
                sysroot,
                *FLAGS,
                overflow,
                "--crate-type=lib",
                "--emit=metadata",
                "--out-dir",
                work,
                "ranges.rs",
            ]
            env = {**os.environ, "LD_LIBRARY_PATH": str(lib)}
            if name == "outside":
                run(
                    [*args, "--cfg", "probe_control"],
                    env=env,
                    expect=2,
                    diagnostic="unsupported operator BitXor",
                )
                print("  outside: unsupported XOR rejected at capture")
                continue
            model = run(args, env=env).stdout.strip()
            print(f"  {name}: {model}")
            expect_proof = name == "fits" or (name == "postcheck" and flag == "no")
            check_model(antt, work / f"{flag}-{name}", model, expect_proof)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "antt", type=Path, help="path to the upstream antt/ source directory"
    )
    parser.add_argument("--out", type=Path, help="retain artifacts in a new directory")
    args = parser.parse_args()
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    if args.out:
        args.out.mkdir(parents=True)
        experiment(args.antt.resolve(), args.out.resolve())
    else:
        with tempfile.TemporaryDirectory(prefix="rustle-") as tmp:
            experiment(args.antt.resolve(), Path(tmp))
