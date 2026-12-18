"""Explicit local test against the installed ComfyUI frontend with an isolated Chromium."""

import json
import os
import subprocess
import sys
import tempfile
import time
import webbrowser
from pathlib import Path
from unittest.mock import patch
import bpy

args = sys.argv[sys.argv.index("--") + 1 :]
assert os.environ.get("BLENDER_USER_RESOURCES")
assert bpy.ops.extensions.package_install_files(
    filepath=str(Path(args[0]).resolve()), repo="user_default", enable_on_install=True
) == {"FINISHED"}
from bl_ext.user_default.comfy_studio import studio, link  # noqa: E402
import httpx  # noqa: E402

base = link.frontend()
s = studio.state()


def act(action, target=""):
    assert bpy.ops.comfy_studio.action(action=action, target=target) == {"FINISHED"}, (
        s.status
    )


def wait():
    deadline = time.monotonic() + 120
    while studio.runtime.busy:
        studio.pump()
        assert time.monotonic() < deadline, s.status
        time.sleep(0.1)
    print(s.status, flush=True)
    assert not s.error, s.status


def counts():
    queue = httpx.get(base + "/queue", trust_env=False).json()
    return (
        len(queue["queue_running"]),
        len(queue["queue_pending"]),
        len(httpx.get(base + "/history", trust_env=False).json()),
    )


def browser(url):
    assert url.startswith(base + "/#comfy-blender=")
    subprocess.run(
        ["node", Path(__file__).with_name("editor.cjs")],
        input=json.dumps(dict(url=url, pass_number=iteration, prompt=prompt)),
        text=True,
        check=True,
        timeout=75,
    )
    return True


with tempfile.TemporaryDirectory() as tmp, patch.object(webbrowser, "open", browser):
    initial = counts()
    assert initial[:2] == (0, 0), "Use an idle local server"
    if "--starters" in args:
        prompt = ""
        for iteration in studio.STARTERS:
            if iteration == "seamless_texture":
                continue  # Exercised with edits below.
            act("open", iteration)
            act("edit")
            wait()
            assert studio.runtime.canvas
            assert counts() == initial
            print("PASS", iteration, flush=True)
    act("open", "seamless_texture")
    original = studio.runtime.bound
    with patch.object(webbrowser, "open", return_value=True):
        act("edit")
        deadline = time.monotonic() + 10
        while studio.runtime.edit is None:
            studio.pump()
            assert not s.error and time.monotonic() < deadline, s.status
            time.sleep(0.05)
        edit = studio.runtime.edit
        assert not edit.poll()["opened"]
        act("cancel")
        wait()
        assert studio.runtime.bound is original and studio.runtime.edit is None
        while time.monotonic() < deadline:
            try:
                edit.poll()
            except ValueError as error:
                assert "expired" in str(error), error
                break
            time.sleep(0.1)
        else:
            raise AssertionError("Cancelled link is still accessible")
        print("PASS cancelled link revoked and original form intact", flush=True)
    s.fields["seed"].text = "1846"
    filename = str(Path(tmp) / "edited.json")
    for iteration, prompt in enumerate(
        ("Original Blender prompt", "Blue mosaic stone tiles, seamless texture"), 1
    ):
        s.fields["prompt"].text = prompt
        if iteration == 2:
            assert bpy.ops.comfy_studio.export(filepath=filename, bundle=True) == {
                "FINISHED"
            }, s.status
            act("open", "audio_music")
            assert bpy.ops.comfy_studio.open(filepath=filename) == {"FINISHED"}, (
                s.status
            )
            assert s.fields["prompt"].text == prompt
        act("edit")
        wait()
        assert studio.runtime.canvas
        node = next(n for n in studio.runtime.canvas["nodes"] if str(n["id"]) == "6")
        assert node["pos"] == [470, 60], node["pos"]
        assert s.fields["steps"].integer == 8
        assert s.fields["seed"].text == "1846"
        assert s.fields["prompt"].text == (
            "Teal ceramic tile, crackled glaze, flat light"
            if iteration == 1
            else prompt
        )
        graph = studio.prepare()["bound"].materialize().workflow.json
        assert graph["6"]["inputs"]["text"] == s.fields["prompt"].text
        assert studio.runtime.bound.interface.output("albedo").role == "base_color"
        assert counts() == initial, "Editing unexpectedly queued a job"
    print("PASS two handoffs, persisted canvas, named fields, no jobs", flush=True)
    if shots := os.environ.get("BRIDGE_SHOTS"):
        assert bpy.ops.comfy_studio.export(
            filepath=str(Path(shots) / "Quick Texture.blender.json"), bundle=True
        ) == {"FINISHED"}, s.status
    if "--run" in args:
        assert s.backend == "local"
        act("run")
        wait()
        assert not studio.runtime.pending
        mat = next(b for b in studio.results() if studio.handle(b) == s.selected)
        record = json.loads(mat["comfy_provenance"])
        assert record["inputs"]["prompt"] == prompt
        assert record["inputs"]["steps"] == 8
        assert mat.node_tree.nodes["Base Color"].image.packed_file
        assert counts() == (0, 0, initial[2] + 1)
        print(
            "PASS one explicit run, edited graph and packed material", record["job_id"]
        )
