"""Replay the selected-unit proof and test that it rejects two different changes."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / "fits" / "ranges.rs"
VERSION = "cargo-anneal 0.2.0-alpha.19"
COMPILER = "f8a08b688cbe60acc386ed1fbd1b7cbaaf5576b1"


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_version():
    version = subprocess.check_output(["cargo-anneal", "--version"], text=True).strip()
    require(version == VERSION, f"expected {VERSION}, got {version}")


def replay_strict_witness(src):
    # Compile the mutated Rust directly so the Lean failure and the bug have separate evidence.
    harness = src.with_name("witness.rs")
    harness.write_text(
        "#[allow(dead_code)] mod ranges;\n"
        "fn main() {\n"
        "    let (start, count, limit) = (0u8, 1u8, 1u8);\n"
        "    let expected = u16::from(start) + u16::from(count) <= u16::from(limit);\n"
        "    assert!(expected);\n"
        "    assert!(!ranges::fits(start, count, limit));\n"
        "}\n"
    )
    binary = src.with_name("witness")
    subprocess.run(["rustc", "--edition=2024", "-C", "overflow-checks=no", harness, "-o", binary],
                   check=True)
    subprocess.run([binary], check=True)
    print("  Rust witness (0, 1, 1) returned false, expected true")


def verify(out, case):
    dest = out / case
    dest.mkdir()
    proof = dest / "anneal"
    proof.mkdir()
    (dest / "fits").mkdir()
    src = dest / "fits" / SOURCE.name
    shutil.copyfile(SOURCE, src)
    for name in ("Spec.lean", "Proof.lean", "request.json"):
        shutil.copyfile(HERE / name, proof / name)
    request = proof / "request.json"
    if case == "checked":
        data = json.loads(request.read_text())
        data["compilation"]["overflow_checks"] = True
        request.write_text(json.dumps(data, indent=2) + "\n")
    if case == "strict":
        original = "count <= limit - start"
        text = src.read_text()
        require(text.count(original) == 1, "could not identify the fits comparison")
        src.write_text(text.replace(original, "count < limit - start"))

    print(f"Verifying {case}", flush=True)
    receipt = dest / "receipt.json"
    artifacts = dest / "artifacts"
    log = dest / "verify.log"
    with log.open("w") as f:
        code = subprocess.run(
            ["cargo-anneal", "verify", "--request", request, "--receipt-out", receipt,
             "--artifacts", artifacts, "--lean-memory-mb", "4096"],
            stdout=f, stderr=subprocess.STDOUT,
        ).returncode
    error = f"unexpected result for {case}, see {log}"
    require(receipt.is_file(), error)
    r = json.loads(receipt.read_text())
    require(r["schema_version"] == 3 and r["taint_reasons"] == [], error)
    require(r.get("elaboration_sandbox") in ("linux_bwrap", "linux_landlock_seccomp"), error)
    capture = json.loads((artifacts / "capture" / "capture.json").read_text())
    require(capture["compiler"]["commit"] == COMPILER, "unexpected rustc revision")
    version = capture["program"]["mir_profile_version"]
    require(version == (2 if case == "checked" else 1), error)
    require(capture["configuration"]["overflow_checks"] == (case == "checked"), error)
    require([s["path"] for s in capture["selected"]] == ["fits"], error)

    if case != "original":
        marker = "SpecsV2" if case == "checked" else "symProgExecTree"
        require(code == 1 and r["status"] == "proof_failed" and r["phase"] == "audit"
                and marker in r["detail"], error)
        print(f"  v{version}, proof rejected as expected ({marker})")
        if case == "strict":
            replay_strict_witness(src)
        return

    require(code == 0 and r["status"] == "selected_unit_verified", error)
    require(r["scope"] == {"kind": "selected_unit", "roots": ["fits"]}, error)
    require(r["sources"] == [{"relative_path": SOURCE.name, "sha256": sha256(SOURCE)}], error)
    a = r["audit"]
    require(a["replay"] and a["exactType"] and "con-ron" in a["kernelsPassed"], error)
    require(a["canonicalRoot"] == "Trusted.MirSemantics.UnitTheorem"
            and a["theorem"] == "Proof.verify" and a["specification"] == "Spec.specs", error)
    require(a["axioms"] == ["propext"] and a["sorryDeclarations"] == []
            and r["spec_warnings"] == [], error)
    hashes = {s["module"]: s["sourceSha256"] for s in a["sources"]}
    for name in ("Spec", "Proof"):
        require(hashes[name] == sha256(HERE / f"{name}.lean"), error)
    subprocess.run(
        ["cargo-anneal", "inspect", receipt, "--quiet",
         "--allow-anneal-unstable=capture_alpha", "--allow-anneal-unstable=mir_ast",
         "--allow-anneal-unstable=mir_semantics"], check=True,
    )
    unselected = [s["path"] for s in r["census"] if s["required"] and not s["selected"]]
    print(f'  v{version}, fits only, {a["replayedDeclarations"]} declarations replayed')
    print(f'  Not verified here: {", ".join(unselected)}')


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="new directory for all evidence")
    out = parser.parse_args().out.resolve()
    check_version()
    out.mkdir()
    for case in ("original", "checked", "strict"):
        verify(out, case)
