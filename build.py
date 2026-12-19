"""Build and validate the extension from this checkout, optionally testing a fresh install."""

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parent
PACKAGE = ROOT / "comfy_studio"
BLENDER = os.environ.get("BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender")


def check_wheels():
    expected = {}
    for line in (ROOT / "wheels.sha256").read_text().splitlines():
        checksum, name = line.split(maxsplit=1)
        expected[ROOT / name] = checksum
    actual = {
        p: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in (PACKAGE / "wheels").glob("*.whl")
    }
    if not actual or actual != expected:
        raise SystemExit(
            "Wheel contents differ from wheels.sha256. Check the dependency changes."
        )
    manifest = (PACKAGE / "blender_manifest.toml").read_text()
    entries = {
        line.strip().rstrip(",").strip('"')
        for line in manifest.splitlines()
        if ".whl" in line
    }
    if entries != {"./wheels/" + p.name for p in expected}:
        raise SystemExit("Wheel list differs from blender_manifest.toml.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--test",
        action="store_true",
        help="Run offline tests in a disposable Blender profile",
    )
    parser.add_argument(
        "--live", action="store_true", help="Also submit two local ComfyUI jobs"
    )
    args = parser.parse_args()
    check_wheels()
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        staging = tmp / "comfy_studio"
        shutil.copytree(
            PACKAGE,
            staging,
            ignore=shutil.ignore_patterns(".*", "__pycache__", "*.pyc"),
        )
        env = {
            k: v
            for k, v in os.environ.items()
            if not k.startswith("BLENDER_USER_") and k != "COMFY_API_KEY"
        }
        env["BLENDER_USER_RESOURCES"] = str(tmp / "profile")

        def blender(*cli):
            subprocess.run(
                [BLENDER, "--background", "--factory-startup", *cli],
                cwd=staging,
                env=env,
                check=True,
            )

        subprocess.run(
            [
                "xcrun",
                "clang",
                "-dynamiclib",
                "-arch",
                "arm64",
                "-mmacosx-version-min=13.0",
                "-O2",
                "-Wall",
                "-Werror",
                "-fobjc-arc",
                "-framework",
                "AppKit",
                "-framework",
                "WebKit",
                ROOT / "native/GraphView.m",
                "-o",
                staging / "GraphView.dylib",
            ],
            check=True,
        )
        blender("--command", "extension", "build", "--output-dir", tmp)
        (archive,) = tmp.glob("*.zip")
        blender("--command", "extension", "validate", archive)
        if args.test or args.live:
            blender(
                "--python-exit-code",
                "1",
                "--python",
                ROOT / "tests/blender.py",
                "--",
                archive,
                "--schemas",
                ROOT / "tests/schemas",
                *(["--live"] if args.live else []),
            )
        dest = ROOT / "dist" / archive.name
        dest.parent.mkdir(exist_ok=True)
        shutil.copyfile(archive, dest)
        print("Built", dest)
        companion = dest.with_name(
            dest.name.replace("comfy_studio-", "comfy_blender_bridge-")
        )
        with ZipFile(companion, "w", compression=ZIP_DEFLATED) as z:
            for filename in ("__init__.py", "exchange.py", "web/bridge.js"):
                path = ROOT / "comfy_blender_bridge" / filename
                z.write(path, path.relative_to(ROOT))
        print("Built", companion)


if __name__ == "__main__":
    main()
