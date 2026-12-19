"""Native Blender area and header for the local ComfyUI graph."""

import textwrap

import blf
import bpy

from . import graph, studio
from .panel import button
from .recipes import STARTERS


class ComfyUIEditor(bpy.types.NodeTree):
    """Edit a local ComfyUI workflow alongside the 3D View"""

    bl_idname = graph.EDITOR
    bl_label = "ComfyUI"
    bl_icon = "NODETREE"


class COMFY_MT_workflows(bpy.types.Menu):
    bl_label = "Starter Workflows"

    def draw(self, context):
        for key, (label, icon) in STARTERS.items():
            button(self.layout, "dock_starter", label, icon, target=key)


def header(self, context):
    if not graph.is_editor(context.area):
        return _original(self, context)
    layout = self.layout
    layout.template_header()
    rt = studio.runtime
    here = graph.owner(context.area)
    layout.label(text="ComfyUI")
    if graph.active:
        if graph.active is not here:
            layout.label(text="Editing elsewhere")
            if (
                graph.active.docked
                and graph.active.window == context.window.as_pointer()
            ):
                button(layout, "control", "Move Here", "FORWARD", "move")
            return
        if graph.active.visible:
            button(layout, "control", "Send to Blender", "IMPORT", "send")
            button(layout, "control", "", "VIEWZOOM", "fit")
        button(
            layout,
            "control",
            "Hide" if here.visible else "Show Graph",
            "HIDE_OFF" if here.visible else "HIDE_ON",
            "toggle",
        )
        button(layout, "cancel", "Discard", "X")
    elif rt.busy or rt.pending:
        layout.label(text="Waiting for Blender…")
    elif here and here.visible:
        button(layout, "dock", "Edit Graph", "GREASEPENCIL")
        layout.label(text="Read only", icon="LOCKED")
        button(layout, "release", "Close Graph", "X")
    else:
        if rt.bound and rt.template != "router":
            button(layout, "dock", "Open in Graph", "NODETREE")
        layout.menu("COMFY_MT_workflows", text="Starters", icon="PRESET")
        layout.operator("comfy_studio.open", text="", icon="FILE_FOLDER")
    if rt.title:
        layout.label(text=rt.title)


def empty_view():
    ctx = bpy.context
    if not graph.is_editor(ctx.area):
        return
    view = graph.owner(ctx.area)
    if view and view.visible:
        return
    rt = studio.runtime
    state = studio.state()
    if view:
        title, detail = "Graph hidden", "Choose Show Graph in the header to return."
    elif graph.active:
        title, detail = (
            "Graph open elsewhere",
            "Only one graph can be linked at a time.",
        )
    elif state.error:
        title, detail = "ComfyUI", state.status
    elif rt.busy or rt.pending:
        title, detail = "ComfyUI", state.status or "Waiting for Blender…"
    elif rt.bound and rt.template != "router":
        title, detail = rt.title, "Choose Open in Graph to edit the selected workflow."
    else:
        title, detail = (
            "ComfyUI",
            "Choose a starter or open a workflow JSON in the header.",
        )

    scale = ctx.preferences.system.ui_scale
    width = max(10, min(64, int(ctx.region.width / (7.8 * scale))))
    lines = [(title, 18, 0.92)] + [
        (line, 12, 0.66) for line in textwrap.wrap(detail, width)[:4]
    ]
    y = ctx.region.height / 2 + 8 * scale
    for text, size, gray in lines:
        blf.size(0, int(size * scale))
        blf.color(0, gray, gray, gray, 1)
        blf.position(
            0, max(4, (ctx.region.width - blf.dimensions(0, text)[0]) / 2), y, 0
        )
        blf.draw(0, text)
        y -= 23 * scale


CLASSES = (ComfyUIEditor, COMFY_MT_workflows)
_original = _handler = None


def register():
    global _original, _handler
    # Keep the built-in selector but skip node-group New/Pin controls for our subtype.
    ht = bpy.types.NODE_HT_header
    _original = ht.draw
    ht.draw = header
    _handler = bpy.types.SpaceNodeEditor.draw_handler_add(
        empty_view, (), "WINDOW", "POST_PIXEL"
    )


def unregister():
    bpy.types.SpaceNodeEditor.draw_handler_remove(_handler, "WINDOW")
    ht = bpy.types.NODE_HT_header
    if ht.draw is header:
        ht.draw = _original
    else:
        # Another extension may have appended to the header while we were enabled.
        callbacks = getattr(ht.draw, "_draw_funcs", [])
        if header in callbacks:
            callbacks[callbacks.index(header)] = _original
    for screen in bpy.data.screens:
        if screen.library:
            continue
        for area in screen.areas:
            if graph.is_editor(area):
                area.ui_type = "ShaderNodeTree"
