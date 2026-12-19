"""Portable GUI check. Launch in a disposable Blender profile (see CONTRIBUTING)."""

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from queue import SimpleQueue
import sys
from threading import Thread
import time
import traceback
from types import SimpleNamespace

import bpy

package, *urls = sys.argv[sys.argv.index("--") + 1 :]
assert os.environ["BLENDER_USER_RESOURCES"]
bpy.context.preferences.view.show_splash = False
assert bpy.ops.extensions.package_install_files(
    filepath=str(Path(package).resolve()), repo="user_default", enable_on_install=True
) == {"FINISHED"}
from bl_ext.user_default.comfy_studio import graph, link, studio  # noqa: E402
import httpx  # noqa: E402

# Run the shipping host unchanged. A tiny local page exercises the same fixed
# commands as ComfyUI without requiring models, account access or the companion.
PAGE = b"""<!doctype html><body style="background:#202124;color:white">
<h2>Comfy for Blender browser test</h2><p>Testing the divider and workflow link...</p>
<script>
const id = Math.random();
function report(event) {
  fetch('/status', {method:'POST',body:JSON.stringify([event,id,innerWidth,document.body.inert])});
}
window.comfyBlenderControl = n => report('control'+n);
window.comfyBlenderResume = key => {
  report('resume');
  return key === 'B'.repeat(43);
};
new MutationObserver(()=>{if(document.body.inert)report('park')})
 .observe(document.body,{attributes:true,attributeFilter:['inert']});
report('ready');
</script>"""
events = SimpleQueue()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path != "/":
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(PAGE)

    def do_POST(self):
        size = int(self.headers.get("Content-Length", "0"))
        if self.path != "/status" or not 0 < size <= 256:
            self.send_error(400)
            return
        events.put(json.loads(self.rfile.read(size)))
        self.send_response(204)
        self.end_headers()


def receive(name):
    deadline = time.monotonic() + 30
    while events.empty():
        assert not studio.state().error, studio.state().status
        assert time.monotonic() < deadline, "Timed out waiting for " + name
        yield 0.1
    event, page, width, inert = events.get()
    assert event == name and inert == (name == "park"), (event, name, inert)
    return page, width


def fixture(area, base):
    with bpy.context.temp_override(area=area):
        dock = graph.dock_area(bpy.context)
    yield 0.4

    def show(key):
        with bpy.context.temp_override(area=dock):
            view = graph.View(bpy.context, docked=True)
            view.area = dock.as_pointer()
        view.show(SimpleNamespace(base=base, url=base + "/", keys={"key": key * 43}))
        return view

    view = show("A")
    page, _ = yield from receive("ready")
    yield 0.5
    view.control("fit")
    same, width = yield from receive("control1")
    assert same == page
    x = (area.x + area.width + dock.x) // 2
    y = dock.y + dock.height // 2
    for kind, value, dx in [
        ("MOUSEMOVE", "NOTHING", 0),
        ("LEFTMOUSE", "PRESS", 0),
        ("MOUSEMOVE", "NOTHING", -40),
        ("MOUSEMOVE", "NOTHING", -112),
        ("LEFTMOUSE", "RELEASE", -112),
    ]:
        bpy.context.window.event_simulate(type=kind, value=value, x=x + dx, y=y)
        yield 0.15
    yield 0.6
    view.control("send")
    same, wider = yield from receive("control0")
    print("Browser widths", width, wider, flush=True)
    assert same == page and wider > width
    dock.ui_type = "ShaderNodeTree"
    yield 0.3
    dock.ui_type = graph.EDITOR
    yield 0.4
    graph.park()
    same, _ = yield from receive("park")
    assert same == page
    show("B")
    resumed, _ = yield from receive("resume")
    assert resumed == page
    graph.close()


def live(area, base):
    assert base.startswith("http://127.0.0.1:") and base.split(":")[-1].isdigit()
    link.frontend = lambda: base

    def snapshot():
        with httpx.Client(base_url=base, trust_env=False) as client:
            files = client.get("/api/userdata?dir=workflows&recurse=true&split=false")
            return (
                client.get("/queue").raise_for_status().json(),
                client.get("/history").raise_for_status().json(),
                [] if files.status_code == 404 else files.raise_for_status().json(),
            )

    before = snapshot()
    studio.starter("seamless_texture")
    state = studio.state()
    for index in range(3):
        prompt = f"Comfy for Blender test {index}"
        state.fields["prompt"].text = prompt
        with bpy.context.temp_override(area=area):
            assert bpy.ops.comfy_studio.action(action="dock") == {"FINISHED"}, (
                state.status
            )
        deadline = time.monotonic() + 70
        while studio.runtime.busy:
            yield 0.5
            assert time.monotonic() < deadline, state.status
            assert not state.error, state.status
            if graph.active and studio.runtime.edit.opened:
                graph.active.control("send")
        assert not state.error and graph.tracked() and studio.runtime.canvas, (
            state.status
        )
        assert state.fields["prompt"].text == prompt
        assert len([a for a in bpy.context.screen.areas if graph.is_editor(a)]) == 1
        print("Returned workflow", index + 1, flush=True)
    assert before == snapshot(), "Queue, history or saved workflows changed"


def run():
    area = next(a for a in bpy.context.screen.areas if a.type == "VIEW_3D")
    if urls:
        yield from live(area, *urls)
    else:
        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            worker = Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                yield from fixture(area, "http://127.0.0.1:%d" % server.server_port)
            finally:
                server.shutdown()
                worker.join()


steps = run()


def tick():
    try:
        return next(steps)
    except StopIteration:
        print("PASS browser host", sys.platform, flush=True)
    except Exception:
        traceback.print_exc()
    studio.reset()
    bpy.ops.wm.quit_blender()


bpy.app.timers.register(tick, first_interval=1)
