"""Session state, native operators and the main-thread bridge."""

import copy
import json
import threading
import time
from functools import lru_cache
from pathlib import Path
from uuid import uuid4

import bpy
from bpy.props import (
    BoolProperty,
    CollectionProperty,
    EnumProperty,
    FloatProperty,
    IntProperty,
    StringProperty,
)
from comfy_sdk.integrations import BoundWorkflow, Session

from . import assets, engine, graph, link
from .recipes import IMAGE, MAPS, MODELS, STARTERS, TEXT, WORKFLOWS, recipe


RESTART = not hasattr(Session, "bind_model")


@lru_cache(maxsize=None)
def choices(encoded):
    return [(s, s, "") for s in json.loads(encoded)] or [("-", "–", "")]


def items(self, context):
    return choices(self.options or "[]")


class STUDIO_PG_field(bpy.types.PropertyGroup):
    label: StringProperty()
    kind: StringProperty()
    options: StringProperty()
    text: StringProperty(name="")
    path: StringProperty(name="", subtype="FILE_PATH")
    number: FloatProperty(name="")
    integer: IntProperty(name="")
    flag: BoolProperty(name="")
    choice: EnumProperty(name="", items=items)
    optional: BoolProperty()
    enabled: BoolProperty(default=True)
    prop: StringProperty()


class STUDIO_PG_state(bpy.types.PropertyGroup):
    tab: EnumProperty(
        items=[("home", "Home", ""), ("run", "Run", ""), ("assets", "Assets", "")]
    )
    backend: EnumProperty(
        name="Service",
        items=[
            ("local", "Desktop", "Local ComfyUI"),
            ("cloud", "Comfy Cloud", ""),
            ("deployment", "Deployment", "Trusted serverless endpoint"),
            ("router", "Comfy Router", "Single image models"),
        ],
    )
    key: StringProperty(name="Comfy key", subtype="PASSWORD", options={"SKIP_SAVE"})
    deploy_key: StringProperty(
        name="Deployment key", subtype="PASSWORD", options={"SKIP_SAVE"}
    )
    url: StringProperty(name="HTTPS URL", options={"SKIP_SAVE"})
    project: StringProperty(name="Project ID", options={"SKIP_SAVE"})
    router: EnumProperty(
        name="Model",
        items=[
            (m, m.split("/")[-1], "")
            for m in (
                "vertexai/gemini-nano-banana-pro-3",
                "bfl/flux-2-pro",
                "bfl/flux-2-max",
                "vertexai/gemini-nano-banana-2.1",
            )
        ],
    )
    model: EnumProperty(
        name="Model",
        items=[
            (k, v["name"] + (" • Credits" if v["partner"] else ""), v["maker"])
            for k, v in MODELS.items()
        ],
    )
    size: EnumProperty(name="Resolution", items=[("2k", "2K", ""), ("4k", "4K", "")])
    seamless: BoolProperty(name="Seamless", default=True)
    maps: EnumProperty(
        name="Maps",
        items=[(k, v, "", 1 << i) for i, (k, v) in enumerate(MAPS.items())],
        options={"ENUM_FLAG"},
        default=set(MAPS),
    )
    repeat: IntProperty(name="Repeat", default=1, min=1, max=16)
    fields: CollectionProperty(type=STUDIO_PG_field)
    graph_width: IntProperty(
        name="Graph width", subtype="PERCENTAGE", default=100, min=40, max=100
    )
    advanced: BoolProperty(name="Model files")
    config: BoolProperty(name="Connection")
    status: StringProperty()
    progress: FloatProperty(default=-1)
    error: BoolProperty()
    selected: StringProperty()


class Runtime:
    bridge = None
    edit = None
    browser_link = None
    canvas = None
    bound = None
    template = ""
    title = ""
    pending = None
    busy = False
    stop = None
    generation = 0


runtime = Runtime()


def state():
    return bpy.context.window_manager.comfy_studio


def location():
    return Path(
        bpy.utils.extension_path_user(__package__, path="Generated", create=True)
    )


def status(text, progress=-1, error=False):
    s = state()
    s.status, s.progress, s.error = text, progress, error
    for win in bpy.context.window_manager.windows:
        for area in win.screen.areas:
            if area.type in {"VIEW_3D", "IMAGE_EDITOR", "NODE_EDITOR", "PROPERTIES"}:
                area.tag_redraw()


def fail(exc):
    runtime.busy = False
    runtime.pending = None
    message = str(
        getattr(getattr(exc, "error", None), "message", None)
        or exc
        or type(exc).__name__
    )
    for key in (state().key, state().deploy_key):
        if key:
            message = message.replace(key, "•••")
    status(message[:600], error=True)


def set_field(item, value):
    if value is None or item.kind == "File":
        return
    setattr(item, item.prop, str(value) if item.prop in ("choice", "text") else value)


def load(bound, template, title, *, returning=False):
    if not returning:
        runtime.browser_link = None
        graph.close()
    s = state()
    s.fields.clear()
    runtime.bound = None
    runtime.canvas = None
    if not bound.interface.outputs:
        raise ValueError("No named outputs. Export ComfyUI API JSON with a Save node.")
    for spec in bound.interface.inputs:
        if template in (TEXT, IMAGE) and spec.type == "Model":
            continue
        item = s.fields.add()
        item.name, item.label, item.kind = spec.name, spec.display_label, spec.type
        item.options = json.dumps(spec.options or [])
        value = bound.get(spec.name)
        item.prop = {
            "Enum": "choice",
            "File": "path",
            "Bool": "flag",
            "Float": "number",
            "Int": "integer",
        }.get(spec.type, "text")
        if (
            item.prop == "integer"
            and value is not None
            and not -(2**31) <= value < 2**31
        ):
            item.prop = "text"
        if template == "router" and value is None and not spec.hints.get("required"):
            item.optional, item.enabled = True, False
        if template == TEXT:
            value = (
                "Weathered slate cobblestones, fine moss in the joints"
                if item.name == "prompt"
                else -1
            )
        set_field(item, value)
    runtime.template, runtime.title, runtime.bound = template, title, bound
    s.tab = "run"
    s.advanced = False
    status("")


def starter(template):
    if template not in STARTERS:
        raise ValueError("Unknown workflow.")
    if state().backend == "router":
        state().backend = "local"
    load(
        BoundWorkflow.from_file(WORKFLOWS / (template + ".json")),
        template,
        STARTERS[template][0],
    )


def connection():
    s = state()
    return engine.Connection(
        s.backend,
        bpy.app.online_access,
        s.deploy_key.strip() if s.backend == "deployment" else s.key.strip(),
        s.project.strip(),
        s.url.strip(),
    )


def field_values(editing=False):
    result = {}
    for item in state().fields:
        if not item.enabled:
            continue
        value = getattr(item, item.prop)
        if item.kind == "File":
            if editing and not value:
                result[item.name] = Path(
                    str(runtime.bound.get(item.name) or "image.png").replace("\\", "/")
                ).name
                continue
            if not value or not Path(bpy.path.abspath(value)).is_file():
                raise ValueError(
                    item.label
                    + " needs a file. Choose an image, use the active texture or render the camera."
                )
            value = bpy.path.abspath(value)
        if item.kind in {"Int", "Seed"}:
            value = int(value) if value != "" else -1
        result[item.name] = value
    return result


def prepare(editing=False):
    s = state()
    template = runtime.template
    if runtime.bound is None or (template == "router") != (s.backend == "router"):
        raise ValueError("Select a workflow or load the Router model first.")
    if RESTART:
        raise ValueError("Restart Blender to load the new Comfy SDK.")
    if template == "router" and s.router != runtime.title:
        raise ValueError("Click Load Model Inputs for the selected Router model.")
    vals = field_values(editing)
    tatami = template in (TEXT, IMAGE)
    settings = dict(
        template=template, title=runtime.title, values=vals, repeat=s.repeat
    )
    if tatami:
        data, seed = recipe(
            template,
            s.maps,
            s.seamless,
            s.model,
            s.size,
            vals.get("prompt", ""),
            vals.get("seed", -1),
        )
        if editing and template == TEXT:
            # Recipe node IDs vary by model. Return the actual expanded prompt and seeds.
            model = MODELS[s.model]
            source = model[s.size if model["big"] else "2k"]
            data = link.expose_source(data, source)
        bound = BoundWorkflow.from_json(data)
        if template == IMAGE:
            bound.set("image", vals["image"])
        else:
            vals["seed"] = seed
            if editing:
                for spec in bound.interface.inputs:
                    if spec.type == "Seed":
                        bound.set(spec.name, seed)
        settings.update(
            model=s.model, size=s.size, maps=sorted(s.maps), seamless=s.seamless
        )
    else:
        bound = copy.deepcopy(runtime.bound)
        bound.update(vals)
    if problems := bound.problems():
        raise ValueError(" • ".join(problems))
    return dict(
        bound=bound,
        settings=settings,
        connection=connection(),
        root=str(location()),
        tatami=tatami or (template == "edited" and "tatami_model" in vals),
        partner=template == TEXT and MODELS[s.model]["partner"],
    )


def restore(record):
    settings = record["studio"]
    starter(settings["template"])
    s = state()
    if "maps" in settings:
        s.maps = set(settings["maps"])
        s.size, s.model, s.seamless = (
            settings["size"],
            settings["model"],
            settings["seamless"],
        )
    s.repeat = settings["repeat"]
    for item in s.fields:
        if item.kind != "File" and item.name in settings["values"]:
            val = settings["values"][item.name]
            if item.kind == "Seed":
                val = record.get("inputs", {}).get(item.name, val)
            set_field(item, val)
    if any(i.kind == "File" for i in s.fields):
        status("Choose the source file again before running.")


def handle(block):
    return str(block.session_uid)


def results():
    found = []
    for group in (
        bpy.data.materials,
        bpy.data.images,
        bpy.data.sounds,
        bpy.data.objects,
        bpy.data.texts,
        bpy.data.movieclips,
    ):
        for block in group:
            if "comfy_provenance" in block:
                found.append(block)
    return sorted(
        found, key=lambda b: (not isinstance(b, bpy.types.Material), -b.session_uid)
    )


def finish(request, result):
    runtime.busy = False
    if "approval" in result:
        runtime.pending = (request, result["approval"])
        status("Review this run before spending credits.")
        return
    info = request["settings"]
    blocks = assets.ingest(
        result["files"], info["title"], request["tatami"], info["repeat"]
    )
    if blocks:
        state().selected = handle(blocks[0])
        state().tab = "assets"
    status(f"Imported {len(blocks)} assets • {info['title']}")


def background(fn, done):
    if runtime.busy:
        raise ValueError("A job is already running.")
    runtime.busy = True
    generation = runtime.generation
    runtime.stop = threading.Event()
    stop = runtime.stop
    bridge = runtime.bridge

    def valid(callback, *args):
        if runtime.generation == generation:
            callback(*args)

    def report(text, value):
        bridge.call_on_main(valid, status, text, value)

    def complete(result):
        runtime.busy = False
        done(result)

    status("Checking service…", 0.01)
    bridge.submit(
        fn,
        report,
        stop,
        on_done=lambda r: valid(complete, r),
        on_error=lambda e: valid(fail, e),
    )


def start(request, approved=None):
    background(
        lambda report, stop: engine.execute(request, report, stop, approved),
        lambda result: finish(request, result),
    )


def open_browser(url):
    if "FINISHED" not in bpy.ops.wm.url_open(url=url):
        raise ValueError("Could not open the default browser.")


def disconnect():
    graph.close()
    edit = runtime.edit
    runtime.edit = None
    if edit:
        runtime.bridge.submit(edit.close)


def edit_workflow(view=None, context=None):
    if not view:
        graph.close()
    bound = prepare(editing=True)["bound"]
    if view and view.docked:
        view.area = graph.dock_area(context).as_pointer()
    title, canvas = runtime.title, runtime.canvas
    previous = None if view else runtime.browser_link
    runtime.browser_link = None

    def connect(report, stop):
        edit = link.begin(bound, title, canvas, embedded=bool(view), previous=previous)
        if stop.is_set():
            edit.close()
            return None
        return edit

    def connected(edit):
        if edit is None or runtime.stop.is_set():
            if edit:
                runtime.bridge.submit(edit.close)
            status("Edit cancelled.")
            return
        runtime.edit = edit
        runtime.busy = True
        try:
            if view:
                view.show(edit)
            elif edit.reused:
                status("Reconnected. Switch to the existing ComfyUI browser tab.")
                return
            else:
                open_browser(edit.url)
        except Exception:
            disconnect()
            raise
        status("Opening workflow in local ComfyUI…")

    background(connect, connected)


def poll_edit():
    edit = runtime.edit
    if not edit or time.monotonic() < edit.next_poll:
        return
    edit.next_poll = float("inf")

    def failed(exc):
        if runtime.edit is edit:
            disconnect()
            fail(exc)

    def received(result):
        if runtime.edit is not edit:
            return
        if result.get("data") is None:
            if result.get("opened") and not edit.opened:
                edit.opened = True
                status(
                    "Continue in the existing browser tab and click Send to Blender."
                    if edit.reused
                    else "Edit in ComfyUI, then click Send to Blender."
                )
            if not edit.opened and time.monotonic() - edit.started > 60:
                failed(
                    ValueError(
                        "ComfyUI did not connect. Enable the Blender bridge frontend extension and reload ComfyUI."
                    )
                )
                return
            edit.next_poll = time.monotonic() + 1
            return
        runtime.edit = None
        runtime.busy = False
        wf, canvas = link.receive(edit.bound, result["data"])
        load(wf, "edited", edit.title, returning=True)
        graph.park()
        if token := result.get("token"):
            runtime.browser_link = (edit.base, token)
        runtime.canvas = canvas
        suffix = (
            " Choose local input files again."
            if any(i.type == "File" for i in wf.interface.inputs)
            else ""
        )
        status("Received edits. Review before running." + suffix)

    runtime.bridge.submit(edit.poll, on_done=received, on_error=failed)


def pump():
    try:
        runtime.bridge.pump()
        graph.update()
        poll_edit()
    except Exception as exc:
        disconnect()
        fail(exc)
    return 0.04 if graph.tracked() else 0.15


@bpy.app.handlers.persistent
def reset(*args):
    if runtime.stop:
        runtime.stop.set()
    disconnect()
    runtime.canvas = None
    runtime.browser_link = None
    runtime.generation += 1
    runtime.bound = runtime.pending = None
    runtime.busy = False
    runtime.template = runtime.title = ""


class STUDIO_OT_import(bpy.types.Operator):
    bl_idname = "comfy_studio.open"
    bl_label = "Open Workflow JSON"
    filepath: StringProperty(subtype="FILE_PATH")
    filter_glob: StringProperty(default="*.json", options={"HIDDEN"})

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        if runtime.busy or runtime.pending:
            return {"CANCELLED"}
        try:
            data = json.loads(Path(self.filepath).read_text(encoding="utf-8-sig"))
            wf = BoundWorkflow.from_json(data)
            canvas = data.get("blender_canvas") if "prompt" in data else None
            if canvas is not None:
                link.validate_canvas(canvas)
            if state().backend == "router":
                state().backend = "local"
            load(
                wf,
                "edited" if canvas else "custom",
                wf.interface.display_name or Path(self.filepath).stem,
            )
            runtime.canvas = canvas
        except Exception as exc:
            fail(exc)
            return {"CANCELLED"}
        return {"FINISHED"}


class STUDIO_OT_export(bpy.types.Operator):
    bl_idname = "comfy_studio.export"
    bl_label = "Save Workflow"
    bundle: BoolProperty(default=False, options={"HIDDEN", "SKIP_SAVE"})
    filepath: StringProperty(subtype="FILE_PATH")
    check_existing: BoolProperty(default=True, options={"HIDDEN"})

    def invoke(self, context, event):
        self.filepath = runtime.template + (".blender.json" if self.bundle else ".json")
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        try:
            req = prepare(editing=True)
            wf = req["bound"]
            for inp in wf.interface.inputs:
                if inp.type == "File":
                    wf.set(inp.name, Path(wf.get(inp.name)).name)
            graph = wf.materialize().workflow.json
            if self.bundle:
                if not runtime.canvas:
                    raise ValueError("Send the workflow back from ComfyUI first.")
                manifest = wf.interface.to_manifest()
                manifest["display_name"] = runtime.title
                for item in manifest.get("inputs", []):
                    item.pop("default", None)
                graph = dict(
                    prompt=graph,
                    comfy_interface=manifest,
                    blender_canvas=runtime.canvas,
                )
            Path(bpy.path.ensure_ext(self.filepath, ".json")).write_text(
                json.dumps(graph, indent=2)
            )
            status(
                "Saved editable workflow."
                if self.bundle
                else "Saved API graph. Reselect source files in ComfyUI."
            )
        except Exception as exc:
            fail(exc)
            return {"CANCELLED"}
        return {"FINISHED"}


class STUDIO_OT_action(bpy.types.Operator):
    bl_idname = "comfy_studio.action"
    bl_label = "Comfy for Blender"
    action: StringProperty()
    target: StringProperty()

    @classmethod
    def description(cls, context, properties):
        return {
            "control": {
                "fit": "Fit the workflow in this editor",
                "send": "Return this graph to Blender without submitting a job",
                "move": "Move the linked page without duplicating the workflow",
                "toggle": "Toggle the graph without losing edits",
            }.get(properties.target, "Adjust the graph view"),
            "dock": "Open or reuse a resizable ComfyUI editor alongside the 3D View",
            "release": "Release the embedded view and keep the accepted workflow",
            "embed": "Open the local ComfyUI graph inside this 3D View",
            "edit": "Open in Browser with the local ComfyUI bridge",
            "camera": "Render the active camera as PNG",
            "texture": "Use the active material's selected Image Texture",
            "run": "Check service and inputs. Paid runs require a separate confirmation.",
            "restore": "Restore starter settings without sending a job",
            "apply": "Assign to the active material slot",
            "open": "Open the workflow in Run",
            "approve": "Submit this checked job and spend credits",
        }.get(properties.action, properties.action.replace("_", " ").title())

    def execute(self, context):
        s, action, target = state(), self.action, self.target
        if (
            runtime.busy
            and action not in {"cancel", "control"}
            or runtime.pending
            and action not in {"approve", "discard"}
        ):
            return {"CANCELLED"}
        try:
            if action == "open":
                starter(target)
            elif action == "schema":
                conn, name = connection(), s.router
                background(
                    lambda report, stop: engine.schema(conn, name),
                    lambda model: load(model, "router", name),
                )
            elif action in ("camera", "texture"):
                s.fields[target].path = assets.capture(
                    context, action == "camera", location() / (uuid4().hex + ".png")
                )
                status("Source ready.")
            elif action == "preset":
                for preset in runtime.bound.interface.presets:
                    if preset.name == target:
                        for key, val in preset.values.items():
                            set_field(s.fields[key], val)
            elif action in {"dock", "dock_starter"}:
                if action == "dock_starter":
                    starter(target)
                edit_workflow(graph.View(context, docked=True), context)
            elif action == "release":
                graph.close()
                status("Graph closed. Accepted edits are still in Run.")
            elif action == "control":
                if graph.active and target == "move" and graph.is_editor(context.area):
                    graph.active.area = context.area.as_pointer()
                    graph.active.visible = True
                    status("Moved the linked graph to this editor.")
                elif graph.active:
                    graph.active.control(target)
            elif action == "embed":
                edit_workflow(graph.View(context))
            elif action == "edit":
                edit_workflow()
            elif action == "run":
                start(prepare())
            elif action == "cancel":
                runtime.stop.set()
                if runtime.edit:
                    disconnect()
                    runtime.busy = False
                    status("Disconnected. Blender kept the original form.")
                else:
                    status("Requesting cancellation…")
            elif action == "approve":
                req, reason = runtime.pending
                runtime.pending = None
                if req["connection"] != connection():
                    raise ValueError("Service changed. Check the job again.")
                start(req, reason)
            elif action == "discard":
                runtime.pending = None
                status("Nothing submitted.")
            elif action == "select":
                s.selected = target
            elif action == "folder":
                bpy.ops.wm.path_open(filepath=str(location()))
            elif action == "graph":

                def opened(base):
                    open_browser(base + "/")
                    status("")

                background(lambda report, stop: link.frontend(), opened)
            else:
                block = next(b for b in results() if handle(b) == s.selected)
                if action == "apply":
                    assets.assign(context.active_object, block)
                    status("Assigned to " + context.active_object.name)
                elif action == "restore":
                    restore(json.loads(block["comfy_provenance"]))
                elif action == "preview":
                    editors = [
                        a for a in context.screen.areas if a.type == "IMAGE_EDITOR"
                    ]
                    if not editors:
                        previous = set(context.window_manager.windows)
                        bpy.ops.wm.window_new()
                        win = next(
                            (
                                w
                                for w in context.window_manager.windows
                                if w not in previous
                            ),
                            None,
                        )
                        if not win:
                            raise ValueError(
                                "Open an Image Editor to preview this image."
                            )
                        area = max(win.screen.areas, key=lambda a: a.width * a.height)
                        area.type = "IMAGE_EDITOR"
                        editors.append(area)
                    editors[0].spaces.active.image = block
                elif action == "reuse":
                    starter(IMAGE)
                    path = location() / (uuid4().hex + ".png")
                    block.save(filepath=str(path), save_copy=True)
                    s.fields["image"].path = str(path)
        except Exception as exc:
            fail(exc)
            return {"CANCELLED"}
        return {"FINISHED"}


class STUDIO_OT_apply(bpy.types.Operator):
    bl_idname = "comfy_studio.assign"
    bl_label = "Assign to Active Mesh"
    bl_options = {"UNDO"}

    def execute(self, context):
        return bpy.ops.comfy_studio.action(action="apply")


CLASSES = (
    STUDIO_PG_field,
    STUDIO_PG_state,
    STUDIO_OT_import,
    STUDIO_OT_export,
    STUDIO_OT_action,
    STUDIO_OT_apply,
)
