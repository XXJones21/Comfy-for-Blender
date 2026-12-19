"""Comfy for Blender extension."""

import bpy
from comfy_sdk.integrations import HostBridge
import bpy.utils.previews
from . import studio, panel, editor
from .recipes import TEXT, IMAGE, HERE

CLASSES = (*studio.CLASSES, panel.STUDIO_PT_main, *editor.CLASSES)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.WindowManager.comfy_studio = bpy.props.PointerProperty(
        type=studio.STUDIO_PG_state, options={"SKIP_SAVE"}
    )
    editor.register()
    studio.runtime.bridge = HostBridge()
    bpy.app.handlers.load_pre.append(studio.reset)
    bpy.app.timers.register(studio.pump, persistent=True)
    panel.previews = bpy.utils.previews.new()
    for name in (TEXT, IMAGE):
        panel.previews.load(name, str(HERE / "previews" / (name + ".png")), "IMAGE")


def unregister():
    studio.reset()
    editor.unregister()
    if bpy.app.timers.is_registered(studio.pump):
        bpy.app.timers.unregister(studio.pump)
    bpy.app.handlers.load_pre.remove(studio.reset)
    studio.runtime.bridge.shutdown()
    bpy.utils.previews.remove(panel.previews)
    panel.previews = None
    del bpy.types.WindowManager.comfy_studio
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
