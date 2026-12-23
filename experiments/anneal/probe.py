"""Measure manifest admission and selected MIR capture separately from proof success."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile

from run import COMPILER, check_version, require, sha256

ARCHIVES = {
    "byteorder-1.5.0": ("1fd0f2584146f6f2ef48085050886acf353beff7305ebd1ae69500e27c67f64b", "io.rs"),
    "itoa-1.0.18": ("8f42a60cbdf9a97f5d2305f08a87dc4e09308d1276d28c869c684d7777685682", "u128_ext.rs"),
}


def manifests(out):
    starter = out / "starter"
    subprocess.run(["cargo-anneal", "init", "--standalone", "--proof-dir", starter], check=True)
    for name, blocker in [
        ("helper", None),
        ("dep", "dependency-free"),
        ("build", "build scripts"),
        ("profile", "table [profile]"),
        ("dev", None),
    ]:
        pkg = out / name
        (pkg / "src").mkdir(parents=True)
        shutil.copyfile(starter / "lib.rs", pkg / "src/lib.rs")
        manifest = pkg / "Cargo.toml"
        text = f'[package]\nname="{name}"\nversion="0.1.0"\nedition="2024"\n'
        if name in ("dev", "dep"):
            section = "dev-dependencies" if name == "dev" else "dependencies"
            text += f'[{section}]\nhelper={{ path="../helper" }}\n'
        if name == "build":
            (pkg / "build.rs").write_text("fn main() {}\n")
        if name == "profile":
            text += "[profile.release]\noverflow-checks=true\n"
        manifest.write_text(text)
        if name == "helper":
            continue
        subprocess.run(["cargo", "check", "--quiet", "--offline", "--manifest-path", manifest],
                       cwd=out, check=True)
        manifest_probe(out, name, manifest, "zero", blocker)


def manifest_probe(out, name, manifest, item, blocker):
    receipt = out / f"{name}.json"
    log = out / f"{name}.log"
    with log.open("w") as f:
        code = subprocess.run(
            ["cargo-anneal", "verify", "--manifest-path", manifest, "--proof-dir", out / "starter",
             "--select", item, "--receipt-out", receipt, "--lean-memory-mb", "4096"],
            cwd=out, stdout=f, stderr=subprocess.STDOUT,
        ).returncode
    r = json.loads(receipt.read_text())
    if blocker:
        require(code == 1 and r["status"] == "unsupported" and r["phase"] == "cargo"
                and blocker in r["detail"], f"unexpected rejection, see {log}")
    else:
        require(code == 0 and r["status"] == "selected_unit_verified"
                and not r["taint_reasons"], f"unexpected result, see {log}")
    print(f'{name}: shortcut {r["status"]} {blocker or "zero() only"}')


def capture(tool, out, root, name, item, expect, *extra, edition="2024"):
    dest = out / f"capture-{item.split('::')[-1]}"
    command = [tool, "capture", "--crate-name", name, "--edition", edition,
               "--target", "x86_64-unknown-linux-gnu", "--source-root", root,
               "--crate-root", root / "src/lib.rs", "--select", item, "--out-dir", dest, *extra]
    for src in sorted((root / "src").glob("*.rs")):
        command.extend(["--source-file", src])
    proc = subprocess.run(command, cwd=root, text=True, stdout=subprocess.PIPE)
    result = json.loads(proc.stdout)
    (out / f"{dest.name}.json").write_text(proc.stdout)
    if isinstance(expect, int):
        require(proc.returncode == 0 and result["status"] == "captured", result)
        data = json.loads((dest / "capture.json").read_text())
        require(data["compiler"]["commit"] == COMPILER, "unexpected compiler")
        require(data["program"]["mir_profile_version"] == expect, result)
        print(f"{name}::{item}: captured v{expect}, no proof requested")
        return data
    require(proc.returncode == 1 and result["status"] == "unsupported", result)
    require(any(x["path"] == item and expect in x["reason"] for x in result["unsupported"]), result)
    print(f"{name}::{item}: unsupported ({expect})")


def dependency(tool, out):
    root = out / "caller"
    (root / "src").mkdir(parents=True)
    helper = root / "helper.rs"
    helper.write_text("pub const BOUND: u8 = 32;\npub fn inside(x: u8) -> bool { x < BOUND }\n")
    lib = root / "libhelper.rlib"
    subprocess.run(["rustc", "--edition=2024", "--crate-type=rlib", "--crate-name=helper",
                    helper, "-o", lib], cwd=root, check=True)
    (root / "src/lib.rs").write_text(
        "pub fn compare(x: u8) -> bool { x < helper::BOUND }\n"
        "pub fn delegate(x: u8) -> bool { helper::inside(x) }\n"
    )
    flags = ["--extern", f"helper={lib}"]
    data = capture(tool, out, root, "caller", "compare", 1, *flags)
    require(data["configuration"]["externs"] == {"helper": sha256(lib)}, "rlib digest mismatch")
    capture(tool, out, root, "caller", "delegate", "helper::inside", *flags)


def published(tool, out, archives):
    for package, (digest, second) in ARCHIVES.items():
        archive = archives / f"{package}.crate"
        require(sha256(archive) == digest, f"wrong archive digest for {package}")
        (out / package / "src").mkdir(parents=True)
        with tarfile.open(archive, "r:gz") as tar:
            for relative in ("Cargo.toml", "src/lib.rs", f"src/{second}"):
                member = f"{package}/{relative}"
                (out / member).write_bytes(tar.extractfile(member).read())
    manifest_probe(out, "byteorder", out / "byteorder-1.5.0/Cargo.toml", "pack_size", "table [profile]")
    for item, expected in [("pack_size", 1), ("extend_sign", 1),
                           ("<BigEndian as ByteOrder>::read_u16", "TryFromSliceError")]:
        capture(tool, out, out / "byteorder-1.5.0", "byteorder", item, expected,
                "--cfg", 'feature="std"', edition="2021")
    for item, expected in [("divmod100", 2), ("Buffer::new", "MaybeUninit<u8>")]:
        capture(tool, out, out / "itoa-1.0.18", "itoa", item, expected, edition="2021")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--toolchain", type=Path, required=True, help="directory printed by setup")
    parser.add_argument("--out", type=Path, required=True, help="new directory for all evidence")
    parser.add_argument("--archives", type=Path, help="also test both pinned .crate archives")
    opts = parser.parse_args()
    check_version()
    prefix = opts.toolchain.resolve()
    os.environ["PATH"] = str(prefix / "rust/bin") + os.pathsep + os.environ["PATH"]
    tool = prefix / "bin/anneal-rustc-capture"
    out = opts.out.resolve()
    out.mkdir()
    manifests(out)
    dependency(tool, out)
    if opts.archives:
        published(tool, out, opts.archives)
