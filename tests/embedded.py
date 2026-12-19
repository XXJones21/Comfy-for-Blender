"""GUI test with an isolated profile and a real local ComfyUI. No generation."""

import bpy
import ctypes
import json
import os
import subprocess
import sys
import traceback
from pathlib import Path

profile = Path(os.environ["BLENDER_USER_RESOURCES"])
package, url = sys.argv[sys.argv.index("--") + 1 :]
bpy.context.preferences.view.show_splash = False
assert bpy.ops.extensions.package_install_files(
    filepath=str(Path(package).resolve()), repo="user_default", enable_on_install=True
) == {"FINISHED"}
from bl_ext.user_default.comfy_studio import studio, graph, link  # noqa: E402
import httpx  # noqa: E402

assert url.startswith("http://127.0.0.1:")
link.frontend = lambda: url
helper = profile / "probe.dylib"
subprocess.run(
    [
        "xcrun",
        "clang",
        "-dynamiclib",
        "-fobjc-arc",
        "-framework",
        "WebKit",
        "-framework",
        "AppKit",
        str(Path(__file__).with_name("GraphProbe.m")),
        "-o",
        str(helper),
    ],
    check=True,
)
lib = ctypes.CDLL(str(helper))
lib.probeResult.restype = ctypes.c_char_p
lib.probeClick.argtypes = [ctypes.c_int, ctypes.c_double, ctypes.c_double]


def evaluate(js):
    lib.probeJS(graph.active.number, ("JSON.stringify((()=>{" + js + "})())").encode())
    for _ in range(80):
        yield 0.05
        if value := lib.probeResult():
            return json.loads(value.decode())
    raise TimeoutError("WebKit")


def screenshot(name):
    if dest := os.getenv("BRIDGE_SHOTS"):
        subprocess.run(
            [
                "/usr/sbin/screencapture",
                "-x",
                "-o",
                "-l",
                str(graph.active.number),
                str(Path(dest) / name),
            ]
        )


def counts():
    with httpx.Client(base_url=url, trust_env=False) as client:
        files = client.get("/api/userdata?dir=workflows&recurse=true&split=false")
        return (
            client.get("/queue").raise_for_status().json(),
            client.get("/history").raise_for_status().json(),
            [] if files.status_code == 404 else files.raise_for_status().json(),
        )


def test():
    original = counts()
    area = next(a for a in bpy.context.screen.areas if a.type == "VIEW_3D")
    area.spaces.active.show_region_ui = True
    area.tag_redraw()
    yield 0.6
    reg = next(r for r in area.regions if r.type == "UI")
    with bpy.context.temp_override(area=area, region=reg):
        reg.active_panel_category = "Comfy"
    studio.starter("seamless_texture")
    state = studio.state()
    state.fields["seed"].text = "1234"
    print(
        "PIXEL",
        bpy.context.preferences.system.pixel_size,
        bpy.context.window.width,
        graph.bounds(area, 100),
        flush=True,
    )
    for index in range(3):
        state.fields["prompt"].text = "Blender pass " + str(index)
        with bpy.context.temp_override(area=area, region=reg):
            assert bpy.ops.comfy_studio.action(action="embed") == {"FINISHED"}, (
                state.status
            )
        for _ in range(140):
            yield 0.15
            assert not state.error, state.status
            if graph.active and studio.runtime.edit.opened:
                break
        assert graph.active, state.status
        yield 1.5
        report = yield from evaluate("""
          const app=window.comfyAPI.app.app, store=app.extensionManager.workflow;
          const root=app.rootGraph??app.graph;
          const n=root.getNodeById(6);
          return {tabs:store.openWorkflows.map(w=>w.path),title:document.title,
            id:performance.timeOrigin,prompt:n?.widgets?.find(w=>w.name==='text')?.value,
            pos:Array.from(n?.pos??[]), width:innerWidth, text:document.body.innerText.slice(-180)};
        """)
        print("VIEW", index, report, flush=True)
        if index == 0:
            first = report
            assert len([t for t in first["tabs"] if "Blender –" in t]) == 1
            screenshot("inside.png")
            state.graph_width = 68
            yield 0.7
            narrow = yield from evaluate("return innerWidth;")
            assert narrow < first["width"]
            screenshot("split.png")
            for visible in [False, True]:
                bpy.ops.comfy_studio.action(action="control", target="toggle")
                assert graph.active.visible == visible
                yield 0.25
            state.graph_width = 100
            yield 0.8
        else:
            assert report["tabs"] == first["tabs"] and report["id"] == first["id"]
            assert report["pos"] == [470, 60]
        assert report["prompt"] == "Blender pass " + str(index)
        coords = yield from evaluate("""
          const app=window.comfyAPI.app.app, root=app.rootGraph??app.graph;
          const n=root.getNodeById(6);
          n.pos=[470,60]; const w=n.widgets.find(w=>w.name==='text');
          w.value="Received from Graph";w.callback?.(w.value);
          window.lastClick="";
          document.addEventListener("click", e=>window.lastClick=e.target.outerHTML.slice(0,120), {once:true,capture:true});
          const field=document.createElement("input"); field.id="testfocus";field.spellcheck=false;field.setAttribute("autocorrect","off");field.autocapitalize="off";
          document.body.append(field);field.focus();
          const r=document.querySelector("#comfy-blender-bridge button").getBoundingClientRect();
          return [(r.left+r.width/2)/innerWidth,(r.top+r.height/2)/innerHeight];
        """)
        lib.probeKey(graph.active.number)
        yield 0.1
        keyboard = yield from evaluate(
            "const f=document.querySelector('#testfocus');const v=f.value; f.remove();return v;"
        )
        print("KEY", keyboard, "CLICK", coords, flush=True)
        assert keyboard.lower() == "g", keyboard
        if index == 1:
            bpy.ops.comfy_studio.action(action="control", target="zoom_in")
            yield 0.3
            bpy.ops.comfy_studio.action(action="control", target="fit")
            yield 0.3
        if index:
            assert bpy.ops.comfy_studio.action(action="control", target="send") == {
                "FINISHED"
            }
        else:
            lib.probeClick(graph.active.number, *coords)
        yield 0.6
        if not index and graph.active:
            result = yield from evaluate(
                """const b=document.querySelector("#comfy-blender-bridge button"); if(b && !b.hidden && !b.disabled){b.click();return "DOM click";}return "native click" """
            )
            print(result, flush=True)
        for _ in range(70):
            yield 0.15
            if not studio.runtime.busy:
                break
        if studio.runtime.busy:
            print(
                "DIAG",
                (
                    yield from evaluate(
                        """return {last:window.lastClick,bar:document.querySelector("#comfy-blender-bridge")?.innerText, focus:document.activeElement.tagName}"""
                    )
                ),
                flush=True,
            )
            screenshot("miss.png")
        assert not studio.runtime.busy and not state.error, state.status
        assert state.fields["prompt"].text == "Received from Graph"
        assert counts() == original
        print("PASS round", index + 1, flush=True)
    with bpy.context.temp_override(area=area, region=reg):
        assert bpy.ops.comfy_studio.action(action="embed") == {"FINISHED"}
    for _ in range(100):
        yield 0.1
        if graph.active and studio.runtime.edit.opened:
            break
    assert graph.active and studio.runtime.edit.opened
    bpy.ops.comfy_studio.action(action="cancel")
    assert state.fields["prompt"].text == "Received from Graph"
    assert not graph.active and not graph._parked
    assert counts() == original
    print("PASS discard, unchanged workflows and queue", flush=True)
    studio.starter("audio_music")
    assert not graph.active and not graph._parked
    print("PASS embedded session", flush=True)


it = test()


def tick():
    try:
        return next(it)
    except StopIteration:
        pass
    except Exception:
        traceback.print_exc()
    studio.reset()
    bpy.ops.wm.quit_blender()


bpy.app.timers.register(tick, first_interval=1)
