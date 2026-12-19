"""Build and validate the extension from this checkout, optionally testing a fresh install."""

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parent
PACKAGE = ROOT / "comfy_studio"
HOST = {"darwin": "macos-arm64", "win32": "windows-x64"}.get(sys.platform)
BLENDER = (
    os.environ.get("BLENDER")
    or shutil.which("blender")
    or (
        str(
            Path(os.environ.get("ProgramFiles", "C:/Program Files"))
            / "Blender Foundation/Blender 5.3/blender.exe"
        )
        if sys.platform == "win32"
        else "/Applications/Blender.app/Contents/MacOS/Blender"
    )
)
WEBVIEW_VERSION = "1.0.4402.50"
WEBVIEW_HASH = "ce932a5fc2e49a050839434eec3d31f8ff0b7cb8e2ffcc79cb541b256f4b1f2b"
TAGS = {"macos-arm64": "macosx_11_0_arm64", "windows-x64": "win_amd64"}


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
    for wheel in actual:
        if wheel.name.endswith("-any.whl"):
            continue
        prefix, tag = wheel.stem.rsplit("-", 1)
        if tag not in TAGS.values() or any(
            wheel.with_name(f"{prefix}-{target}.whl") not in actual
            for target in TAGS.values()
        ):
            raise SystemExit("Missing companion wheel for " + wheel.name)
    manifest = (PACKAGE / "blender_manifest.toml").read_text()
    entries = {
        line.strip().rstrip(",").strip('"')
        for line in manifest.splitlines()
        if ".whl" in line
    }
    if entries != {"./wheels/" + p.name for p in expected}:
        raise SystemExit("Wheel list differs from blender_manifest.toml.")


def select_platform(staging, platform):
    manifest = staging / "blender_manifest.toml"
    lines = []
    for line in manifest.read_text(encoding="utf-8").splitlines():
        if line.startswith("platforms ="):
            line = f'platforms = ["{platform}"]'
        if ".whl" in line:
            wheel = staging / line.strip().rstrip(",").strip('"')
            if not wheel.name.endswith(("-any.whl", TAGS[platform] + ".whl")):
                wheel.unlink()
                continue
        lines.append(line)
    manifest.write_text("\n".join(lines) + "\n", encoding="utf-8")


def windows_host(staging, args):
    tmp = staging.parent
    sdk = args.webview2_sdk
    if not sdk:
        sdk = tmp / "webview2.nupkg"
        url = (
            "https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/"
            f"{WEBVIEW_VERSION}/microsoft.web.webview2.{WEBVIEW_VERSION}.nupkg"
        )
        print("Downloading", url, flush=True)
        with urllib.request.urlopen(url, timeout=60) as response:
            sdk.write_bytes(response.read())
    if hashlib.sha256(sdk.read_bytes()).hexdigest() != WEBVIEW_HASH:
        raise SystemExit("Microsoft.Web.WebView2 package checksum mismatch.")
    with ZipFile(sdk) as z:
        for name in ("LICENSE.txt", "NOTICE.txt"):
            (staging / ("WebView2-" + name)).write_bytes(z.read(name))
        (staging / "WebView2Loader.dll").write_bytes(
            z.read("build/native/x64/WebView2Loader.dll")
        )
        header = z.extract("build/native/include/WebView2.h", tmp)
        loader = z.extract("build/native/x64/WebView2Loader.dll.lib", tmp)
    include = Path(header).parent
    source = ROOT / "native/GraphView.cpp"
    dll = tmp / "GraphView.dll"
    if args.zig:
        cmd = [
            shutil.which(args.zig) or str(Path(args.zig).resolve()),
            "c++",
            "-target",
            "x86_64-windows-gnu",
            "-fno-exceptions",
            "-fno-rtti",
            "-nostdlib++",
            "-isystem",
            include,
            "-std=c++17",
            "-O2",
            "-Wall",
            "-Werror",
            "-shared",
            "-s",
            source,
            loader,
            "-o",
            dll,
            "-lole32",
            "-luser32",
            "-luuid",
        ]
    else:
        if not shutil.which("cl"):
            raise SystemExit("Use an x64 Native Tools command prompt or supply --zig.")
        cmd = [
            "cl",
            "/nologo",
            "/std:c++17",
            "/LD",
            "/O2",
            "/MT",
            "/GR-",
            "/D_CRT_SECURE_NO_WARNINGS",
            "/I",
            include,
            source,
            loader,
            "ole32.lib",
            "user32.lib",
            "uuid.lib",
            "/link",
            f"/OUT:{dll}",
        ]
    subprocess.run(cmd, cwd=tmp, check=True)
    for path in (dll, staging / "WebView2Loader.dll"):
        data = path.read_bytes()
        offset = int.from_bytes(data[60:64], "little")
        if data[offset : offset + 6] != b"PE\0\0\x64\x86":
            raise SystemExit(f"{path.name} must be a Windows x64 binary.")

    shutil.copyfile(dll, staging / dll.name)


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
    parser.add_argument("--platform", choices=TAGS, default=HOST)
    parser.add_argument("--zig", help="Zig compiler path for Windows cross builds")
    parser.add_argument("--webview2-sdk", type=Path, help="Offline WebView2 NuGet file")
    args = parser.parse_args()
    if not args.platform or (
        args.platform != HOST
        and (args.test or args.live or args.platform != "windows-x64")
    ):
        parser.error("Tests and macOS builds require a matching host platform.")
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

        select_platform(staging, args.platform)
        if args.platform == "windows-x64":
            windows_host(staging, args)
        else:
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
        dest = ROOT / "dist" / f"{archive.stem}-{args.platform}.zip"
        dest.parent.mkdir(exist_ok=True)
        shutil.copyfile(archive, dest)
        print("Built", dest)
        companion = dest.with_name(
            archive.name.replace("comfy_studio-", "comfy_blender_bridge-")
        )
        with ZipFile(companion, "w", compression=ZIP_DEFLATED) as z:
            for filename in ("__init__.py", "exchange.py", "web/bridge.js"):
                path = ROOT / "comfy_blender_bridge" / filename
                z.write(path, path.relative_to(ROOT))
        print("Built", companion)


if __name__ == "__main__":
    main()
