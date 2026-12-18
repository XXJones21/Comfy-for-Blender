"""Blender data changes only happen on the main thread."""

import json
from pathlib import Path

import bpy

CHANNELS = ("base_color", "ambient_occlusion", "roughness", "normal", "height")
LABELS = ("Base Color", "Occlusion", "Roughness", "Normal", "Height")


def stamp(block, record):
    block["comfy_provenance"] = json.dumps(record)
    block.use_fake_user = True


def shader(title, maps, provenance, repeat=1):
    mat = bpy.data.materials.new("Comfy • " + title)
    stamp(mat, provenance)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.location = (410, 280)
    next(n for n in nodes if n.type == "OUTPUT_MATERIAL").location = (780, 280)

    def add(kind, label, x, y):
        n = nodes.new("ShaderNode" + kind)
        n.label = n.name = label
        n.location = (x, y)
        return n

    coords = add("TexCoord", "UV coordinates", -1350, 160)
    scale = add("VectorMath", "Repeat", -1130, 160)
    scale.operation = "SCALE"
    scale.inputs["Scale"].default_value = repeat
    links.new(coords.outputs["UV"], scale.inputs[0])
    sockets = {}
    for index, role in enumerate(CHANNELS):
        if role not in maps:
            continue
        tex = add("TexImage", LABELS[index], -860, 500 - index * 335)
        tex.image = maps[role]
        links.new(scale.outputs[0], tex.inputs["Vector"])
        sockets[role] = tex.outputs["Color"]
    color = sockets.get("base_color")
    if "ambient_occlusion" in sockets:
        mix = add("MixRGB", "Occlusion strength", -300, 420)
        mix.blend_type = "MULTIPLY"
        mix.inputs[0].default_value = 0.65
        if color:
            links.new(color, mix.inputs[1])
        else:
            mix.inputs[1].default_value = (0.8, 0.8, 0.8, 1)
        links.new(sockets["ambient_occlusion"], mix.inputs[2])
        color = mix.outputs[0]
    if color:
        links.new(color, bsdf.inputs["Base Color"])
    if "roughness" in sockets:
        rough = add("Math", "Roughness scale + bias", -280, 110)
        rough.operation = "MULTIPLY_ADD"
        rough.use_clamp = True
        rough.inputs[1].default_value = 1
        rough.inputs[2].default_value = 0
        links.new(sockets["roughness"], rough.inputs[0])
        links.new(rough.outputs[0], bsdf.inputs["Roughness"])
    normal = None
    if "normal" in sockets:
        convert = add("NormalMap", "Tangent normal", -390, -300)
        links.new(sockets["normal"], convert.inputs["Color"])
        normal = convert.outputs["Normal"]
    if "height" in sockets:
        bump = add("Bump", "Surface relief", 20, -390)
        bump.inputs["Strength"].default_value = 0.35
        bump.inputs["Distance"].default_value = 0.035
        links.new(sockets["height"], bump.inputs["Height"])
        if normal:
            links.new(normal, bump.inputs["Normal"])
        normal = bump.outputs["Normal"]
    if normal:
        links.new(normal, bsdf.inputs["Normal"])
    mat.asset_mark()
    mat.asset_data.description = title + " • Comfy for Blender"
    if not bpy.app.background:
        mat.asset_generate_preview()
    return mat


def assign(obj, mat):
    if not obj or obj.type != "MESH" or obj.mode != "OBJECT" or not obj.is_editable:
        raise ValueError("Select an editable mesh in Object Mode.")
    if obj.data.users > 1 or not obj.data.is_editable:
        obj.data = obj.data.copy()
    if obj.material_slots:
        obj.active_material = mat
    else:
        obj.data.materials.append(mat)


def validate_maps(files):
    seen = set()
    for f in files:
        if f["role"] in seen:
            raise ValueError("Duplicate Tatami map: " + str(f["role"]))
        seen.add(f["role"])
        if f["role"] == "height":
            with open(f["path"], "rb") as stream:
                header = stream.read(26)
            if header[:8] != b"\x89PNG\r\n\x1a\n" or header[24:26] != bytes([16, 0]):
                raise ValueError("Tatami height must be a 16-bit grayscale PNG.")


def ingest(files, title, tatami=False, repeat=1):
    if tatami:
        validate_maps(files)
    loaded, maps, records = [], {}, {}
    try:
        for f in files:
            if f["kind"] != "Image":
                continue
            img = bpy.data.images.load(f["path"], check_existing=False)
            loaded.append(img)
            role = f["role"]
            img.name = title + " • " + f["name"]
            if (
                tatami
                and role == "texture"
                and len(files) > 1
                and not any(r["role"] == "base_color" for r in files)
            ):
                role = "base_color"
            if role in CHANNELS:
                img.colorspace_settings.name = (
                    "sRGB" if role == "base_color" else "Non-Color"
                )
                maps.setdefault(role, img)
                records[role] = f["provenance"]
            if not img.size[0]:
                raise ValueError("Cannot decode " + f["name"])
            img.pack()
            stamp(img, f["provenance"])
        if tatami and len({tuple(img.size) for img in maps.values()}) > 1:
            raise ValueError("Tatami map dimensions differ.")
    except Exception:
        for img in loaded:
            bpy.data.images.remove(img)
        raise
    if maps:
        provenance = dict(next(iter(records.values())))
        provenance.pop("output", None)
        provenance.pop("output_name", None)
        provenance["maps"] = list(records)
        mat = shader(title, maps, provenance, repeat)
        loaded.insert(0, mat)
    for f in files:
        path = f["path"]
        if f["kind"] == "Audio":
            block = bpy.data.sounds.load(path, check_existing=False)
            block.pack()
        elif f["kind"] == "Mesh":
            with open(path, "rb") as stream:
                if stream.read(4) != b"glTF":
                    raise ValueError("Expected a binary GLB mesh.")
            before = set(bpy.data.objects)
            if "FINISHED" not in bpy.ops.import_scene.gltf(filepath=path):
                raise ValueError("Blender could not import the GLB.")
            for obj in set(bpy.data.objects) - before:
                obj["comfy_provenance"] = json.dumps(f["provenance"])
                loaded.append(obj)
            continue
        elif f["kind"] == "Text":
            block = bpy.data.texts.load(path, internal=True)
        elif f["kind"] == "Video":
            block = bpy.data.movieclips.load(path)
        else:
            continue
        block.name = title + " • " + f["name"]
        stamp(block, f["provenance"])
        loaded.append(block)
    return loaded


def active_image(context):
    obj = context.active_object
    mat = obj.active_material if obj and hasattr(obj, "active_material") else None
    if mat and mat.node_tree:
        nodes = mat.node_tree.nodes
        for node in [nodes.active, nodes.get("Base Color"), *nodes]:
            if node and node.type == "TEX_IMAGE" and node.image:
                return node.image
    return None


def capture(context, camera, path):
    scene = context.scene
    if camera and not scene.camera:
        raise ValueError("Set an active camera before rendering.")
    image = None if camera else active_image(context)
    if not camera and not image:
        raise ValueError("Select an Image Texture node in the active material.")
    if not camera and not image.packed_file and not image.is_dirty:
        source = bpy.path.abspath(image.filepath, library=image.library)
        if Path(source).is_file():
            return source
    if not camera:
        image.save(filepath=str(path), save_copy=True)
    else:
        render = scene.render
        old = (
            render.filepath,
            render.image_settings.file_format,
            render.use_file_extension,
        )
        try:
            render.filepath = str(path)
            render.image_settings.file_format = "PNG"
            render.use_file_extension = True
            bpy.ops.render.render(write_still=True)
        finally:
            (
                render.filepath,
                render.image_settings.file_format,
                render.use_file_extension,
            ) = old
    if not path.is_file():
        raise ValueError("No image was saved. Choose a file instead.")
    return str(path)
