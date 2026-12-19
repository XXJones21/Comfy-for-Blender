"""Workflow handoff to a local ComfyUI. Neither endpoint can submit a job here."""

import copy
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from comfy_sdk.integrations import BoundWorkflow, discover_local

MAX_BYTES = 8 * 1024 * 1024
MISSING = (
    "Install comfy_blender_bridge in this ComfyUI's custom_nodes and restart ComfyUI."
)


def frontend():
    install = discover_local()
    if not install:
        raise ValueError("Start Comfy Desktop or local ComfyUI and try again.")
    base = install.comfyui_url.rstrip("/")
    url = urlsplit(base)
    if (
        url.scheme not in ("http", "https")
        or url.hostname not in ("127.0.0.1", "localhost", "::1")
        or url.username is not None
        or url.query
        or url.fragment
    ):
        raise ValueError("The workflow bridge only supports local ComfyUI.")
    return base


def post(base, op, **payload):
    body = json.dumps(
        dict(op=op, **payload), ensure_ascii=False, allow_nan=False
    ).encode()
    if len(body) > MAX_BYTES:
        raise ValueError("This workflow exceeds the 8 MiB bridge limit.")
    try:
        with httpx.stream(
            "POST",
            base + "/api/comfy-blender/v1",
            content=body,
            headers={"Content-Type": "application/json"},
            trust_env=False,
            timeout=5,
        ) as response:
            if response.status_code == 409 and op == "open":
                raise ValueError(
                    "The previous browser tab is unavailable. Click Open in Browser again to create a new tab."
                )
            if response.status_code == 410:
                raise ValueError(
                    "The edit link expired. Open the workflow in ComfyUI again."
                )
            if response.status_code == 404:
                raise ValueError(MISSING)
            if response.status_code != 200:
                raise ValueError(
                    f"ComfyUI bridge returned HTTP {response.status_code}."
                )
            raw = bytearray()
            for chunk in response.iter_bytes():
                raw.extend(chunk)
                if len(raw) > MAX_BYTES:
                    raise ValueError("ComfyUI returned an oversized graph.")
            try:
                data = json.loads(raw)
            except ValueError:
                raise ValueError(MISSING) from None
            if not isinstance(data, dict):
                raise ValueError(MISSING)
            return data
    except httpx.HTTPError:
        raise ValueError(
            "Lost connection to the local ComfyUI bridge. Open the workflow again."
        ) from None


def validate_canvas(canvas):
    if (
        not isinstance(canvas, dict)
        or not isinstance(canvas.get("nodes"), list)
        or not canvas["nodes"]
        or not isinstance(canvas.get("links"), list)
    ):
        raise ValueError("Expected an editable ComfyUI workflow with nodes and links.")


def expose_source(bundle, source):
    fields = []
    for key, node in source.items():
        for name, value in node["inputs"].items():
            if value == "__COMFY_SURFACE_PROMPT__":
                fields.append(
                    dict(
                        name="prompt",
                        node_id=key,
                        input=name,
                        type="Text",
                        label="Surface prompt",
                    )
                )
            elif value == 123456789:
                fields.append(
                    dict(
                        name="seed" if name != "noise_seed" else name,
                        node_id=key,
                        input=name,
                        type="Seed",
                        label="Noise seed" if name == "noise_seed" else "Seed",
                    )
                )
    bundle["comfy_interface"]["inputs"][:0] = fields
    return bundle


def bindings(bound):
    for spec in (*bound.interface.inputs, *bound.interface.outputs):
        yield dict(
            id=spec.node_id,
            name=spec.name,
            field=getattr(spec, "input", None),
            type=bound.workflow.json[spec.node_id]["class_type"],
        )


def snapshot(bound, title, canvas=None):
    # File selection stays in Blender. The frontend gets only a basename.
    for spec in bound.interface.inputs:
        if spec.type == "File":
            bound.set(
                spec.name,
                Path(str(bound.get(spec.name) or "image.png").replace("\\", "/")).name
                or "image.png",
            )
    graph = bound.materialize().workflow.json
    changes = []
    for spec in bound.interface.inputs:
        value = graph[spec.node_id]["inputs"][spec.input]
        if (
            spec.type in ("Seed", "Int")
            and isinstance(value, int)
            and abs(value) > 2**53 - 1
        ):
            raise ValueError(
                f"{spec.name} is too large for the ComfyUI browser. Choose a seed below 2^53."
            )
        if canvas and (spec.type != "File" or value != "image.png"):
            changes.append(dict(id=spec.node_id, input=spec.input, value=value))
    return dict(
        title=title,
        prompt=graph,
        workflow=canvas,
        changes=changes,
        bindings=list(bindings(bound)),
    )


def receive(original, result):
    if result.get("error"):
        raise ValueError("ComfyUI: " + str(result["error"])[:240])
    validate_canvas(result.get("workflow"))
    graph = result.get("prompt")
    if (
        not isinstance(graph, dict)
        or not graph
        or any(
            not isinstance(node, dict)
            or not isinstance(node.get("inputs"), dict)
            or not isinstance(node.get("class_type"), str)
            for node in graph.values()
        )
    ):
        raise ValueError("ComfyUI did not return a runnable API graph.")
    for item in bindings(original):
        node = graph.get(item["id"])
        if (
            not node
            or node["class_type"] != item["type"]
            or (item["field"] and item["field"] not in node["inputs"])
        ):
            raise ValueError(
                f"Binding changed for {item['name']} on node {item['id']}. Original form kept."
            )
    manifest = copy.deepcopy(original.interface.to_manifest())
    # Saved defaults (especially sampler steps and seed) must not overwrite edits.
    for spec in manifest.get("inputs", []):
        spec.pop("default", None)
    wf = BoundWorkflow.from_json({"prompt": graph, "comfy_interface": manifest})
    for spec in wf.interface.inputs:
        value = wf.get(spec.name)
        if isinstance(value, list):
            raise ValueError(
                f"{spec.name} is now wired to a node. Restore its widget before sending."
            )
        wf.interface.coerce(spec.name, value)
    wf.validate()
    return wf, result["workflow"]


@dataclass
class Edit:
    base: str
    keys: dict = field(repr=False)
    bound: BoundWorkflow = field(repr=False)
    title: str
    reused: bool = False
    next_poll: float = 0
    opened: bool = False
    started: float = field(default_factory=time.monotonic)

    @property
    def url(self):
        return self.base + "/#comfy-blender=" + self.keys["key"]

    def poll(self):
        return post(self.base, "poll", **self.keys)

    def close(self):
        try:
            post(self.base, "close", **self.keys)
        except ValueError:
            pass


def begin(bound, title, canvas, *, embedded=False, previous=None):
    data = snapshot(bound, title, canvas)
    if embedded:
        data["embedded"] = True
    base = frontend()
    hello = post(base, "hello")
    if hello.get("protocol") != 1:
        raise ValueError(MISSING)
    if embedded and not hello.get("reuse"):
        raise ValueError(
            "Restart ComfyUI with the 0.4 bridge installed before opening Graph."
        )
    token = previous[1] if previous and previous[0] == base else None
    data["follow"] = bool(hello.get("reuse") and not embedded)
    result = post(base, "open", data=data, token=token)
    keys = {k: result[k] for k in ("key", "owner")}
    return Edit(base, keys, bound, title, reused=result.get("reused", False))
