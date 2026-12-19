# Contributing to Comfy for Blender

Use Blender 5.3 and Python 3.9 or newer for the build script. Blender supplies Python 3.13 for the extension. Installing a built ZIP requires no compiler.

## Build and check

- **macOS Apple Silicon** — Install Xcode Command Line Tools. From the repository root run `python3 build.py --test` to compile [GraphView.m](native/GraphView.m) and run offline checks.
- **Windows x64 preview** — Install the Visual Studio C++ desktop workload with a Windows SDK. Run `py -3 build.py --test` in an **x64 Native Tools Command Prompt**. The build compiles [GraphView.cpp](native/GraphView.cpp), links the x64 WebView2 loader and includes its license and notices. Set `BLENDER` to the full path to blender.exe for a nonstandard installation. Follow the [Windows GUI checks](docs/windows.md#verify-the-windows-build).
- **Windows cross-build on macOS** — With Zig 0.13.0 on PATH, run `python3 build.py --platform windows-x64 --zig zig`. Only a matching host can run the installation and GUI tests. A successful cross-build verifies packaging and architecture. Record results from Windows separately before release.

The Windows build downloads [Microsoft.Web.WebView2 1.0.4402.50](https://www.nuget.org/packages/Microsoft.Web.WebView2/1.0.4402.50) from NuGet and checks the package SHA-256 before extraction. For offline builds pass `--webview2-sdk path/to/microsoft.web.webview2.1.0.4402.50.nupkg`. Only the loader is redistributed. The runtime is installed separately.

If Blender is installed elsewhere, set `BLENDER` to its executable path. The script verifies [wheel checksums](wheels.sha256), filters wheels by target, builds the extension and validates the ZIP. With `--test`, Blender installs the ZIP into an isolated profile, loads the native library and runs offline tests. A successful build places both ZIPs in `dist/`. Running without flags skips the installation tests.

To try the UI, use **Install from Disk** on the Blender ZIP. Restart Blender if the pilot or an older build was loaded, then open [Ocean Jasper](examples/Ocean%20Jasper.blend). Press **N** over the 3D View, choose **Comfy**, then **Assets → Comfy • Ocean Jasper → Restore Settings**. Check that the seed is 1652409. Restoring settings submits no job.

For the optional local test, start a trusted local ComfyUI with the SD 1.5 checkpoint listed in the [guide](docs/guide.md#try-the-example). Run `python3 build.py --live`. It adds two local jobs. One sends a synthetic image through the original five output nodes. The other generates an SD 1.5 texture, assigns it to a mesh, saves the file and reopens it. The server retains its outputs. Neither test confirms a paid job.

## Test the workflow bridge

Install the [companion](docs/frontend.md) into an idle local ComfyUI. Have Node.js and Playwright with its Chromium binary available. The test uses `require("playwright")` in [editor.cjs](tests/editor.cjs). For a temporary test setup on macOS, run the following from the repository root.

```sh
testdir="$(mktemp -d)"
npm install --prefix "$testdir" playwright
"$testdir/node_modules/.bin/playwright" install chromium
BLENDER_USER_RESOURCES="$testdir/profile" NODE_PATH="$testdir/node_modules" \
  "${BLENDER:-/Applications/Blender.app/Contents/MacOS/Blender}" \
  -b --factory-startup --python-exit-code 1 -P tests/roundtrip.py \
  -- dist/comfy_studio-0.6.0-macos-arm64.zip
```

[roundtrip.py](tests/roundtrip.py) redirects the browser launcher to an isolated Chromium session. It uses the Blender operators, ComfyUI frontend and local server. It checks disconnect, a muted Save Image node, two transfers, form edits, saved layout, named output and unchanged queue and history. Append `--starters` after the ZIP to check all 11 starters. This requires the partner node definitions enabled in ComfyUI. It sends no jobs. Append `--run` to add one local SD 1.5 generation and check the resulting material and provenance. Do this only with the checkpoint installed. Avoid unrelated submissions during the test.

## Verify Graph in Blender

[host.py](tests/host.py) tests the packaged browser using a temporary local page on either platform. Use the [Windows test launcher](tests/verify_windows.cmd) or run this command on macOS.

```sh
BLENDER_USER_RESOURCES="$(mktemp -d)" \
  "${BLENDER:-/Applications/Blender.app/Contents/MacOS/Blender}" \
  --factory-startup --enable-event-simulate --python-exit-code 1 -P tests/host.py \
  -- dist/comfy_studio-0.6.0-macos-arm64.zip
```

Look for `PASS browser host`. Append `http://127.0.0.1:8188` to test three sends against an idle local ComfyUI with the companion. This mode checks returned prompts, the number of editors, saved workflows, history and queue.

### Additional WebKit checks on macOS

Use an idle, trusted local server with the companion installed. Adjust the port below. The GUI test opens a disposable Blender window and exits it when complete. Keep it in front for the native click test. It compiles a test-only WebKit probe outside the ZIP. No inference, account, or browser download is required for the Blender test.

```sh
BLENDER_USER_RESOURCES="$(mktemp -d)" \
  "${BLENDER:-/Applications/Blender.app/Contents/MacOS/Blender}" \
  --enable-event-simulate --factory-startup --python-exit-code 1 -P tests/embedded.py \
  -- dist/comfy_studio-0.6.0-macos-arm64.zip http://127.0.0.1:8188 --dock
```

Check the console for `PASS embedded session`. The `--dock` run simulates a drag on the native divider, changes the ComfyUI area to a Shader Editor and back, and verifies that the underlying page and workflow survive. Omit `--dock` and `--enable-event-simulate` for the viewport overlay test. The test checks three sends, unchanged WebKit page and workflow list, Blender edits, scene visibility, keyboard input, resizing, discard and queue state. If the test window loses focus, the first send can use a logged DOM click. Later sends exercise the Blender control. Set `BRIDGE_SHOTS` to an existing folder to capture only the test window. For browser reconnect and conflicting edits use the Playwright installation from the preceding section.

```sh
NODE_PATH="$testdir/node_modules" node tests/reconnect.cjs http://127.0.0.1:8188
```

## Where to make changes

| Task | Code and checks |
| --- | --- |
| Sidebar, form state and operators | [panel.py](comfy_studio/panel.py), [studio.py](comfy_studio/studio.py), [Blender integration tests](tests/blender.py) |
| Workflow and model recipes | [recipes.py](comfy_studio/recipes.py), [workflow bundles](comfy_studio/workflows), [offline tests](tests/offline.py) |
| SDK, service selection, costs and downloads | [engine.py](comfy_studio/engine.py), [offline tests](tests/offline.py) |
| Material nodes, packed data, audio and GLB import | [assets.py](comfy_studio/assets.py), [Blender integration tests](tests/blender.py) |
| Embedded Graph | [Node Editor subtype and header](comfy_studio/editor.py), [view and region tracking](comfy_studio/graph.py), [Windows host](native/GraphView.cpp), [AppKit and WebKit host](native/GraphView.m), [GUI test](tests/embedded.py) |
| Browser workflow handoff | [Blender client](comfy_studio/link.py), [local exchange](comfy_blender_bridge/exchange.py), [frontend extension](comfy_blender_bridge/web/bridge.js), [guide](docs/frontend.md) |

Keep Blender API calls on the main thread. Use HostBridge for network calls. Imported graphs must never select local files to upload or decide where credentials go. Preserve the explicit approval step before paid jobs. The internal extension and operator ID `comfy_studio` preserves existing installations and user storage. Display the name **Comfy for Blender**.

## Updating dependencies

Each ZIP contains 23 wheels from [comfy_studio/wheels](comfy_studio/wheels). Fifteen are shared. The eight native dependencies each have matching CPython 3.13 builds for macOS arm64 and Windows x64. The SDK is a development snapshot of commit `76c5c4fbad53fe19ae58173ad2ebe63630c12e31` on top of [PR 256](https://github.com/Comfy-Org/comfy-python-sdk/pull/256). This extra local commit may be unavailable upstream. The included wheel makes the current build independent of access to it. The Router fixtures in [tests/schemas](tests/schemas) come from the same SDK checkout.

When upgrading, review the source, version and platform of each new wheel. Use a distinct SDK version because Blender can reuse a wheel with an unchanged version. Replace superseded files, update the manifest wheel list and regenerate the inventory with `shasum -a 256 comfy_studio/wheels/*.whl > wheels.sha256`. Re-run the offline checks, test installation over the previous extension and record the tested revisions.

## Sharing changes

Include the Blender version, platform, steps to reproduce, checks run and any untested services. Keep generated ZIPs in the ignored dist directory. Review screenshots, prompts, source paths and .blend metadata for private information. Keep credentials out of files, logs and commits. Before public distribution review the inherited resources and their [notices](comfy_studio/NOTICE.txt). The reference Unreal checkout had no repository-wide license.
