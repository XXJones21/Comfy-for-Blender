"""Place a macOS WebKit subview over the visible portion of a Blender 3D View."""

import ctypes
import sys
from pathlib import Path

import bpy

_library = None
active = None
_parked = None


def native():
    global _library
    if _library is None:
        path = Path(__file__).with_name("GraphView.dylib")
        if bpy.app.background or sys.platform != "darwin" or not path.is_file():
            raise ValueError(
                "Graph requires the macOS Blender UI. Use Open in Browser."
            )
        lib = ctypes.CDLL(str(path))
        lib.cb_window.argtypes = []
        lib.cb_control.argtypes = [ctypes.c_int]
        lib.cb_control.restype = None
        lib.cb_frame.argtypes = [ctypes.c_int] * 6
        for fn in (lib.cb_open, lib.cb_resume):
            fn.argtypes = [ctypes.c_int, ctypes.c_char_p]
        for fn in (lib.cb_park, lib.cb_close):
            fn.argtypes = []
            fn.restype = None
        _library = lib
    return _library


def close():
    global active, _parked
    if _library:
        _library.cb_close()
    active = _parked = None


def park():
    global active, _parked
    if active:
        native().cb_park()
        _parked, active = active, None


def bounds(area, fraction):
    regions = {r.type: r for r in area.regions if r.width > 1 and r.height > 1}
    view = regions.get("WINDOW")
    if not view:
        return 0, 0, 0, 0
    x, y = view.x, view.y
    right, top = x + view.width, y + view.height
    for name in ("UI", "TOOLS"):
        if r := regions.get(name):
            if r.x < view.x + view.width / 2:
                x = max(x, r.x + r.width)
            else:
                right = min(right, r.x)
    for name in ("HEADER", "TOOL_HEADER", "ASSET_SHELF", "ASSET_SHELF_HEADER"):
        if r := regions.get(name):
            if r.y < view.y + view.height / 2:
                y = max(y, r.y + r.height)
            else:
                top = min(top, r.y)
    width = max(0, round((right - x) * fraction / 100))
    return right - width, y, width, max(0, top - y)


class View:
    def __init__(self, context):
        if not context.area or context.area.type != "VIEW_3D":
            raise ValueError("Open Graph from the Comfy sidebar in a 3D View.")
        self.window = context.window.as_pointer()
        self.area = context.area.as_pointer()
        self.visible = True
        self.number = (
            _parked.number
            if _parked and _parked.window == self.window
            else native().cb_window()
        )
        if self.number <= 0:
            raise ValueError("Activate the Blender window and try again.")

    def show(self, edit):
        global active
        self.base = edit.base
        lib = native()
        if (
            _parked
            and _parked.base == edit.base
            and _parked.window == self.window
            and lib.cb_resume(self.number, edit.keys["key"].encode()) == 0
        ):
            active = self
        else:
            close()
            if lib.cb_open(self.number, edit.url.encode()):
                raise ValueError("WebKit could not open. Try Open in Browser.")
            active = self
        self.update()

    def control(self, target):
        if target == "toggle":
            self.visible = not self.visible
            self.update()
            return
        native().cb_control(("send", "fit", "zoom_in", "zoom_out").index(target))

    def update(self):
        wm = bpy.context.window_manager
        win = next((w for w in wm.windows if w.as_pointer() == self.window), None)
        if not win:
            raise ValueError("The original Blender window was closed.")
        area = next(
            (
                a
                for a in win.screen.areas
                if a.as_pointer() == self.area and a.type == "VIEW_3D"
            ),
            None,
        )
        rect = (
            bounds(area, wm.comfy_studio.graph_width)
            if area and self.visible
            else (0, 0, 0, 0)
        )
        # Blender's area coordinates include backing pixels on Retina displays.
        size = (win.width, win.height)
        if native().cb_frame(*rect, *size):
            raise ValueError("Graph disconnected. Reopen it or use Open in Browser.")
