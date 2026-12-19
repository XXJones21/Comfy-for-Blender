"""Track the embedded browser in a ComfyUI editor or a 3D View overlay."""

import ctypes
import sys
from pathlib import Path

import bpy

EDITOR = "ComfyUIEditor"
_library = None
active = None
_parked = None


def is_editor(area):
    return bool(area and area.type == "NODE_EDITOR" and area.ui_type == EDITOR)


def owner(area):
    view = active or _parked
    if view and view.docked and view.area == area.as_pointer():
        return view


def dock_area(context):
    if is_editor(context.area):
        return context.area
    areas = context.window.screen.areas
    candidates = [a for a in areas if is_editor(a)]
    if candidates:
        return next((a for a in candidates if owner(a)), candidates[0])
    if (
        not context.area
        or context.area.type != "VIEW_3D"
        or context.screen.show_fullscreen
    ):
        raise ValueError("Split a 3D View or select ComfyUI in an existing editor.")
    before = {a.as_pointer() for a in areas}
    result = bpy.ops.screen.area_split(direction="VERTICAL", factor=0.51)
    new = next((a for a in areas if a.as_pointer() not in before), None)
    if "FINISHED" not in result or new is None:
        raise ValueError(
            "Make the 3D View wider or select ComfyUI in an existing area."
        )
    new.ui_type = EDITOR
    new.spaces.active.show_region_ui = False
    new.spaces.active.show_region_toolbar = False
    return new


def tracked():
    return active or (_parked if _parked and _parked.docked else None)


def update():
    view = tracked()
    if view:
        view.update()


def load_native():
    windows = sys.platform == "win32"
    path = Path(__file__).with_name("GraphView.dll" if windows else "GraphView.dylib")
    try:
        lib = ctypes.CDLL(str(path))
    except OSError as exc:
        raise ValueError(
            "Could not load the embedded browser. Reinstall the extension for "
            "your platform or use Open in Browser."
        ) from exc
    # An HWND is pointer-sized. AppKit uses a signed window number instead.
    handle = ctypes.c_void_p if windows else ctypes.c_int
    lib.cb_window.argtypes = []
    lib.cb_window.restype = handle
    lib.cb_control.argtypes = [ctypes.c_int]
    lib.cb_control.restype = None
    lib.cb_frame.argtypes = [ctypes.c_int] * 6
    for fn in (lib.cb_open, lib.cb_resume):
        fn.argtypes = [handle, ctypes.c_char_p]
    for fn in (lib.cb_park, lib.cb_close):
        fn.argtypes = []
        fn.restype = None
    return lib


def native():
    global _library
    if _library is None:
        if bpy.app.background:
            raise ValueError("Graph requires the Blender UI. Use Open in Browser.")
        _library = load_native()
    return _library


def check_result(code):
    if code == 5 and sys.platform == "win32":
        raise ValueError(
            "WebView2 could not start. Install or update Microsoft Edge WebView2 "
            "Runtime, restart Blender or use Open in Browser."
        )
    if code:
        raise ValueError("Graph disconnected. Reopen it or use Open in Browser.")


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
    def __init__(self, context, docked=False):
        self.docked = docked
        if not docked and (not context.area or context.area.type != "VIEW_3D"):
            raise ValueError("Open Graph from the Comfy sidebar in a 3D View.")
        self.window = context.window.as_pointer()
        self.area = 0 if docked else context.area.as_pointer()
        self.visible = True
        self.number = (
            _parked.number
            if _parked and _parked.window == self.window
            else native().cb_window()
        )
        if not self.number or self.number < 0:
            raise ValueError("Activate the Blender window and try again.")

    def show(self, edit):
        global active, _parked
        if self.docked:
            win = next(
                (
                    w
                    for w in bpy.context.window_manager.windows
                    if w.as_pointer() == self.window
                ),
                None,
            )
            if not win or not any(
                is_editor(a) and a.as_pointer() == self.area for a in win.screen.areas
            ):
                raise ValueError("The ComfyUI editor is no longer visible.")
        self.base = edit.base
        lib = native()
        if _parked:
            # The accepted graph is already read-only. Hide it for the transfer
            # without parking it or changing document state a second time.
            lib.cb_frame(0, 0, 0, 0, 0, 0)
        if (
            _parked
            and _parked.base == edit.base
            and _parked.window == self.window
            and lib.cb_resume(self.number, edit.keys["key"].encode()) == 0
        ):
            active, _parked = self, None
        else:
            close()
            check_result(lib.cb_open(self.number, edit.url.encode()))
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
                if a.as_pointer() == self.area
                and (is_editor(a) if self.docked else a.type == "VIEW_3D")
            ),
            None,
        )
        if self.docked and self.visible and area:
            region = next((r for r in area.regions if r.type == "WINDOW"), None)
            # Leave Blender's borders and corner handles available for dragging.
            pad = int(3 * bpy.context.preferences.system.pixel_size)
            rect = (
                (
                    region.x + pad,
                    region.y + pad,
                    region.width - 2 * pad,
                    region.height - 2 * pad,
                )
                if region
                else (0, 0, 0, 0)
            )
        elif not self.docked and area and self.visible:
            rect = bounds(area, wm.comfy_studio.graph_width)
        else:
            rect = (0, 0, 0, 0)
        # Blender's area coordinates include backing pixels on Retina displays.
        size = (win.width, win.height)
        check_result(native().cb_frame(*rect, *size))
