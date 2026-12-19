"""Build a portable Tatami workflow. No bpy or network access."""

import copy
import json
import re
import secrets
from pathlib import Path

HERE = Path(__file__).parent
WORKFLOWS = HERE / "workflows"
MODELS = {m["id"]: m for m in json.loads((HERE / "models.json").read_bytes())["models"]}
TEXT, IMAGE = "image_tatami_t2mat", "image_tatami_i2mat"
MAPS = {
    "basecolor": "Base Color",
    "normal": "Normal",
    "roughness": "Roughness",
    "ao": "Occlusion",
    "height": "Height",
}
STARTERS = {
    TEXT: ("Text to Material", "MATERIAL"),
    IMAGE: ("Image to Material", "IMAGE_DATA"),
    "texture_seamless": ("Seamless Texture", "TEXTURE"),
    "texture_restyle": ("Texture Restyle", "BRUSH_DATA"),
    "texture_upscale": ("Texture Upscale", "FULLSCREEN_ENTER"),
    "mesh_image_to_mesh": ("Image to Mesh", "MESH_MONKEY"),
    "audio_sound_effect": ("Sound Effect", "SPEAKER"),
    "audio_music": ("Music Track", "SOUND"),
    "seamless_texture": ("SD 1.5 • Quick Texture", "MATERIAL"),
    "restyle_scene_nb3": ("Restyle Scene • Nano Banana 3", "RENDER_STILL"),
    "remove_background_birefnet": ("Remove Background", "IMAGE_ALPHA"),
}


def surface(text):
    text = text.strip().rstrip(". ").strip()
    if not text:
        raise ValueError("Describe the surface first.")
    if re.match(r"seamless tileable texture\b", text, flags=re.I):
        return text + "."
    return (
        "Seamless tileable texture, flat top-down orthographic view of "
        + text
        + ", even soft lighting, no vignette, no perspective, photorealistic, highly detailed."
    )


def recipe(template, maps, seamless=True, model="h3", size="2k", prompt="", seed=-1):
    if template not in (TEXT, IMAGE) or not set(maps) <= MAPS.keys():
        raise ValueError("Invalid Tatami template or map.")
    bundle = json.loads((WORKFLOWS / (template + ".json")).read_bytes())
    ui, graph = bundle["comfy_interface"], bundle["prompt"]
    chosen = set(maps)
    if template == TEXT:
        chosen.add("texture")
        preset = MODELS[model]
        seamless = seamless and preset["seamless"]
        source = copy.deepcopy(preset[size if preset["big"] else "2k"])
        value = surface(prompt)
        if seed == -1:
            seed = secrets.randbits(53)
        if not 0 <= seed < 2**64:
            raise ValueError("Use -1 for a random seed or an unsigned 64-bit integer.")
        if preset["partner"]:
            seed %= 2**31
        for node in source.values():
            for k, v in node["inputs"].items():
                if isinstance(v, str):
                    node["inputs"][k] = v.replace("__COMFY_SURFACE_PROMPT__", value)
                elif v == 123456789:
                    node["inputs"][k] = seed
        graph = {k: v for k, v in graph.items() if int(k) < 113}
        graph.update(source)
        ui["inputs"] = [i for i in ui["inputs"] if int(i["node_id"]) < 113]
        for f in preset["files"]:
            for key, node in source.items():
                if (
                    node["class_type"] == f["node"]
                    and node["inputs"].get(f["field"]) == f["name"]
                ):
                    ui["inputs"].append(
                        dict(
                            name="source_" + key + "_" + f["field"],
                            node_id=key,
                            input=f["field"],
                            type="Model",
                            label=f["label"],
                            default=f["name"],
                        )
                    )
                    break
    elif not maps:
        raise ValueError("Select at least one map for Image to Material.")
    keep = {}

    def visit(key):
        if key in keep:
            return
        keep[key] = graph[key]
        fields = graph[key]["inputs"]
        for name, link in fields.items():
            if (
                isinstance(link, list)
                and len(link) == 2
                and isinstance(link[0], str)
                and isinstance(link[1], int)
            ):
                while not seamless and graph[link[0]]["class_type"].startswith(
                    "SeamlessTiling"
                ):
                    upstream = graph[link[0]]["inputs"]
                    link = fields[name] = upstream.get("model") or upstream["vae"]
                visit(link[0])

    ui["outputs"] = [o for o in ui["outputs"] if o["name"] in chosen]
    for output in ui["outputs"]:
        visit(output["node_id"])
    ui["inputs"] = [i for i in ui["inputs"] if i["node_id"] in keep]
    return {"comfy_interface": ui, "prompt": keep}, seed
