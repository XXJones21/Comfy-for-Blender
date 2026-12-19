"""Comfy for Blender in the 3D View sidebar."""

import json
import textwrap

import bpy
from . import graph, studio
from .recipes import TEXT, IMAGE, STARTERS, MAPS, MODELS

previews = None


def button(layout, action, label, icon="NONE", target="", active=False):
    op = layout.operator("comfy_studio.action", text=label, icon=icon, depress=active)
    op.action, op.target = action, target


def lines(layout, context, text):
    width = max(
        20, int(context.region.width / (7.3 * context.preferences.system.ui_scale)) - 6
    )
    col = layout.column(align=True)
    col.scale_y = 0.87
    for line in textwrap.wrap(text, width):
        col.label(text=line)


def home(panel, context):
    panel.label(text="Texture Generator", icon="MATERIAL")
    narrow = context.region.width / context.preferences.system.ui_scale < 340
    row = panel.column(align=True) if narrow else panel.row(align=True)
    for key in [TEXT, IMAGE]:
        card = row.box()
        if previews and key in previews:
            center = card.row()
            center.alignment = "CENTER"
            center.template_icon(
                icon_value=previews[key].icon_id,
                scale=max(
                    2,
                    min(
                        8,
                        context.region.width
                        / (46 * context.preferences.system.ui_scale),
                    ),
                ),
            )
        button(card, "open", STARTERS[key][0], target=key)
    panel.label(text="Starter workflows", icon="NODETREE")
    grid = panel.grid_flow(columns=1 if narrow else 2, even_columns=True, align=True)
    grid.scale_y = 1.25
    for key in list(STARTERS)[2:8]:
        button(grid, "open", *STARTERS[key], key)
    panel.label(text="Blender examples", icon="BLENDER")
    col = panel.column(align=True)
    for key in list(STARTERS)[8:]:
        button(col, "open", *STARTERS[key], key)
    panel.separator()
    panel.operator("comfy_studio.open", icon="FILE_FOLDER")
    button(panel, "graph", "Open Local ComfyUI", "URL")


def draw_field(panel, item, context):
    row = panel.row(align=True)
    if item.optional:
        row.prop(item, "enabled", text="")
    row.label(text=item.label)
    if not item.enabled:
        return
    if item.kind in {"Text", "File"}:
        panel.prop(item, item.prop, text="")
        if item.kind == "Text" and len(item.text) > 36:
            lines(
                panel, context, item.text[:240] + ("…" if len(item.text) > 240 else "")
            )
        if item.kind == "File":
            row = panel.row(align=True)
            button(row, "texture", "Texture", "IMAGE_DATA", item.name)
            button(row, "camera", "Camera", "RENDER_STILL", item.name)
            if not item.path:
                lines(
                    panel,
                    context,
                    "Choose a file, an active image texture or a camera render.",
                )
    else:
        row.prop(item, item.prop, text="")


def run(panel, context, s, rt):
    if rt.template == "router" and s.backend == "router" and rt.title != s.router:
        lines(panel, context, "Load the selected model's inputs to continue.")
        return
    if not rt.bound or (s.backend == "router") != (rt.template == "router"):
        lines(panel, context, "Choose a workflow on Home or load a Router model.")
        return
    panel.label(text=rt.title, icon="NODETREE")
    if rt.canvas:
        panel.label(text="Edited in ComfyUI", icon="FILE_TICK")
    tatami = rt.template in (TEXT, IMAGE)
    if tatami:
        row = panel.row(align=True)
        for k in (TEXT, IMAGE):
            button(
                row,
                "open",
                "Text" if k == TEXT else "Image",
                target=k,
                active=k == rt.template,
            )
    model = MODELS[s.model]
    if rt.template == TEXT:
        panel.prop(s, "model")
        if model["big"]:
            panel.row().prop(s, "size", expand=True)
        else:
            panel.label(text="2K preset")
    if rt.bound.interface.presets:
        row = panel.row(align=True)
        for preset in rt.bound.interface.presets:
            button(row, "preset", preset.name, target=preset.name)
    for item in s.fields:
        if item.kind == "Model" or (
            rt.template == TEXT and item.kind == "Seed" and not model["seed"]
        ):
            continue
        draw_field(panel, item, context)
    if any(i.kind == "Seed" for i in s.fields) and (
        rt.template != TEXT or model["seed"]
    ):
        panel.label(text="Use –1 for a random seed.")
    if tatami:
        if rt.template == IMAGE or model["seamless"]:
            panel.prop(s, "seamless")
        box = panel.box()
        box.label(text="Material maps")
        grid = box.grid_flow(columns=2, align=True, even_columns=True)
        for key in MAPS:
            grid.prop_enum(s, "maps", key)
        box.prop(s, "repeat")
    elif any(i.kind == "Model" for i in s.fields):
        panel.prop(
            s,
            "advanced",
            icon="TRIA_DOWN" if s.advanced else "TRIA_RIGHT",
            emboss=False,
        )
        if s.advanced:
            for item in s.fields:
                if item.kind == "Model":
                    panel.label(text=item.label)
                    panel.prop(item, "text", text="")
    if (
        s.backend != "local"
        or (rt.template == TEXT and model["partner"])
        or rt.template == "restyle_scene_nb3"
    ):
        lines(panel, context, "Uses Comfy Credits. Confirm before submission.")
    row = panel.row()
    row.scale_y = 1.45
    button(row, "run", "Make Material" if tatami and s.maps else "Run", "PLAY")
    if rt.template != "router":
        row = panel.row(align=True)
        row.scale_y = 1.2
        button(row, "dock", "Dock Graph", "NODETREE")
        button(row, "embed", "", "WINDOW")
        button(row, "edit", "", "URL")

        if rt.canvas:
            panel.operator(
                "comfy_studio.export", text="Save Editable Workflow", icon="FILE_TICK"
            ).bundle = True
        panel.operator(
            "comfy_studio.export", text="Save API Graph", icon="EXPORT"
        ).bundle = False


def assets(panel, context, s):
    blocks = studio.results()
    button(panel, "folder", "Open Generated Files", "FILE_FOLDER")
    if not blocks:
        lines(panel, context, "Run a workflow to see generated assets in this file.")
        return
    current = next((b for b in blocks if studio.handle(b) == s.selected), None)
    if current:
        box = panel.box()
        box.label(text=current.name)
        if isinstance(current, bpy.types.Material):
            box.operator("comfy_studio.assign", icon="MATERIAL")
            node = current.node_tree.nodes.get("Repeat") if current.node_tree else None
            if node and "Scale" in node.inputs:
                box.prop(node.inputs["Scale"], "default_value", text="Repeat")
        if isinstance(current, bpy.types.Image):
            button(box, "preview", "View Image", "IMAGE_DATA")
            button(box, "reuse", "Use for Image to Material", "MATERIAL")
        try:
            rec = json.loads(current["comfy_provenance"])
            info = rec.get("studio", {})
            if info.get("template") in STARTERS:
                button(box, "restore", "Restore Settings", "FILE_REFRESH")
            backend = rec.get("backend", {})
            label = (
                backend.get("kind", "") if isinstance(backend, dict) else str(backend)
            )
            lines(
                box,
                context,
                label.title() + " • " + str(rec.get("created_at", ""))[:19],
            )
            if info.get("values", {}).get("prompt"):
                lines(box, context, str(info["values"]["prompt"])[:150])
        except (TypeError, ValueError, AttributeError):
            pass
    panel.label(text="In this file", icon="ASSET_MANAGER")
    col = panel.column(align=True)
    for block in blocks:
        icon = {
            bpy.types.Image: "IMAGE_DATA",
            bpy.types.Material: "MATERIAL",
            bpy.types.Sound: "SOUND",
            bpy.types.Object: "OBJECT_DATA",
            bpy.types.Text: "TEXT",
        }.get(type(block), "FILE")
        button(col, "select", block.name, icon, studio.handle(block), block == current)


class STUDIO_PT_main(bpy.types.Panel):
    bl_label = "Comfy for Blender"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Comfy"

    def draw(self, context):
        s, rt = studio.state(), studio.runtime
        panel = self.layout
        if studio.RESTART:
            lines(
                panel,
                context,
                "Restart Blender to load the new SDK. The pilot's older version is still in memory.",
            )
            return
        if graph.active:
            panel.label(text="ComfyUI Graph", icon="NODETREE")
            lines(panel, context, rt.title)
            if graph.active.docked:
                if not graph.active.visible or not any(
                    graph.owner(a) for a in context.screen.areas
                ):
                    lines(
                        panel,
                        context,
                        "Use Show Graph in the ComfyUI editor, or select ComfyUI in an area and click Move Here.",
                    )
                else:
                    lines(
                        panel,
                        context,
                        "Drag the area border to resize. Send changes here before running.",
                    )
                button(panel, "control", "Send to Blender", "IMPORT", "send")
                button(panel, "cancel", "Discard Graph Edits", "CANCEL")
                return
            button(
                panel,
                "control",
                "Show Scene" if graph.active.visible else "Show Graph",
                "VIEW3D" if graph.active.visible else "NODETREE",
                "toggle",
            )
            if not graph.active.visible:
                lines(
                    panel, context, "Your graph stays open while you inspect the scene."
                )
                return
            panel.prop(s, "graph_width", slider=True)
            tools = panel.row(align=True)
            button(tools, "control", "Fit", "VIEWZOOM", "fit")
            button(tools, "control", "", "REMOVE", "zoom_out")
            button(tools, "control", "", "ADD", "zoom_in")
            row = panel.row()
            row.scale_y = 1.4
            button(row, "control", "Send to Blender", "IMPORT", "send")
            lines(
                panel,
                context,
                "ComfyUI’s Run button submits directly. Send to Blender to review first.",
            )
            button(panel, "cancel", "Discard Graph Edits", "CANCEL")
            if s.error:
                lines(panel, context, s.status)
            return
        if s.status:
            notice = panel.box()
            notice.alert = s.error
            if s.progress >= 0:
                notice.progress(factor=s.progress, type="BAR", text=s.status)
            else:
                lines(notice, context, s.status)
        if rt.busy and s.backend != "router":
            button(
                panel, "cancel", "Disconnect Editor" if rt.edit else "Cancel", "CANCEL"
            )
        if rt.pending:
            req, reason = rt.pending
            box = panel.box()
            box.label(text="Use Comfy Credits?", icon="QUESTION")
            lines(box, context, req["settings"]["title"] + " • " + reason)
            if req["connection"].kind == "local":
                lines(box, context, "Your Comfy key will be sent to this local server.")
            row = box.row(align=True)
            button(row, "discard", "Cancel")
            button(row, "approve", "Spend & Run", "PLAY")
        main = panel.column()
        main.enabled = not rt.busy and not rt.pending
        row = main.row(align=True)
        row.prop(s, "backend", text="")
        row.prop(s, "config", text="", icon="PREFERENCES", toggle=True)
        if s.config or s.backend == "deployment":
            box = main.box()
            if s.backend == "deployment":
                box.prop(s, "url")
                box.prop(s, "deploy_key")
            else:
                box.prop(s, "key")
            if s.backend in {"deployment", "cloud"}:
                box.prop(s, "project")
            lines(box, context, "Keys stay in this session. Local models need no key.")
        if s.backend == "router":
            main.prop(s, "router")
            button(main, "schema", "Load Model Inputs", "FILE_REFRESH")
        main.row().prop(s, "tab", expand=True)
        if s.tab == "home":
            home(main, context)
        elif s.tab == "run":
            run(main, context, s, rt)
        else:
            assets(main, context, s)
