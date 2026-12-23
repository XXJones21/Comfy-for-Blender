<div align="center">

<h1><img src="docs/icons/Comfy.png" width="56" height="56" alt=""><br>Comfy for Blender</h1>

<p>
  <strong>Turn a prompt or a photo into an editable PBR material with Comfy Tatami.</strong><br>
  Dock ComfyUI beside the 3D View and run workflows for textures, meshes, music and sound effects inside Blender.
</p>

<p>
  <a href="https://github.com/XXJones21/Comfy-for-blender/releases/tag/v0.6.0"><img src="docs/icons/Release.svg" alt="Blender 5.3 · v0.6.0 preview"></a>
  <a href="https://github.com/XXJones21/Comfy-for-blender/releases/download/v0.6.0/Comfy-for-Blender-0.6.0-Windows-x64.zip"><img src="docs/icons/Windows.svg" alt="Download for Windows x64"></a>
  <a href="https://github.com/XXJones21/Comfy-for-blender/releases/download/v0.6.0/Comfy-for-Blender-0.6.0-macOS-Apple-Silicon.zip"><img src="docs/icons/Mac.svg" alt="Download for Mac with Apple Silicon"></a>
</p>

[Install](#install) · [Backends](#choose-a-backend) · [Comfy Tatami](#create-a-material-with-comfy-tatami) · [ComfyUI editor](#dock-comfyui-in-blender) · [Example scene](docs/guide.md#try-the-example) · [Blender guide](docs/guide.md)

</div>

![Comfy for Blender Home with Text to Material, Image to Material and nine other starter workflows beside Ocean Jasper](docs/sidebar.png)

## Install

1. Download the **Windows x64** or **Apple Silicon Mac** ZIP from the [0.6.0 preview](https://github.com/XXJones21/Comfy-for-blender/releases/tag/v0.6.0). Both target **Blender 5.3**. Extract the download once. Keep the inner ZIP that starts with `comfy_studio-` intact.
2. In Blender, open **Edit → Preferences → Get Extensions**. Choose **Install from Disk** from the menu, select the inner ZIP and enable **Comfy for Blender**.
3. To [edit graphs inside Blender](#dock-comfyui-in-blender), copy the included `comfy_blender_bridge` folder into your local ComfyUI installation’s `custom_nodes` folder. Restart ComfyUI and Blender.
4. Press **N** in the 3D View and select **Comfy**.

Choose a [backend](#choose-a-backend) to generate content. To try the example offline, open [Ocean Jasper.blend](examples/Ocean%20Jasper.blend) and press **F12**. The material and texture are packed into the scene.

**Preview status** — The [Windows build](docs/windows.md) uses WebView2 and still needs testing on Windows. The Mac build was tested on Apple Silicon and is not notarized. See the [build guide](CONTRIBUTING.md#build-and-check) to compile from source.

## Choose a backend

| Service | Connect in Comfy for Blender |
| --- | --- |
| **Comfy Router** | Select **Comfy Router**, enter a Comfy API key under the gear icon, choose an image model and click **Load Model Inputs**. For Tatami, choose one of the workflow services below. |
| **Comfy Cloud** | Enable **Allow Online Access** in Blender’s System preferences. Select **Comfy Cloud** and enter a Comfy API key under the gear icon. |
| **Local ComfyUI** | Start Comfy Desktop or local ComfyUI and select **Desktop**. Local models need no key. Partner nodes require a Comfy key. |
| **Serverless ComfyUI** | Select **Deployment** and enter the HTTPS endpoint and its dedicated API key. |

**Before a paid run**, check the selected service and [how credits work](docs/guide.md#services-and-costs). Blender asks you to confirm with **Spend & Run**. The embedded ComfyUI **Run** button submits directly to ComfyUI and bypasses Blender’s confirmation.

## Create a material with Comfy Tatami

Blender connects Tatami’s five maps to an editable Principled BSDF material. On **Home**, choose a starting point.

- **Text to Material** creates a source texture from a prompt. Try the cobblestones below.
- **Image to Material** starts with a file. You can also select an Image Texture node and click **Texture**, or click **Camera** to use a fresh render.

```text
Seamless tileable texture, flat top-down orthographic view of an old cobblestone street,
irregular rounded granite stones in cool slate gray and warm taupe,
laid in gently curving rows with narrow recessed sand-filled joints,
small patches of moss between stones, worn smooth tops,
chipped edges and fine mineral flecks, even soft lighting,
no vignette, no perspective, photorealistic, highly detailed.
```

For the text example, start with **MiniMax H3 Image** at **2K**. Leave **Seamless** and all five maps on.

<details>
<summary><strong>Running locally? Get the Tatami models</strong></summary>

Download the [Comfy Tatami files from Hugging Face](https://huggingface.co/Comfy-Org/Comfy-Tatami/tree/main). For Text to Material, also install [the files for your source model](comfy_studio/models.json). Comfy Cloud users can skip these downloads.

</details>

### Preview and apply

1. Set **Repeat** to **2**, check the backend and click **Make Material**. Review any credit prompt.
2. Select a UV-mapped mesh in Object Mode. In **Assets**, choose the generated material and click **Assign to Active Mesh**. This replaces the active material slot or creates the first slot.
3. Inspect the seams in Material Preview. Adjust **Repeat** in **Assets** and save the `.blend` to keep the packed maps.

![Comfy for Unreal’s Texture Generator showing the five Tatami maps and source texture below cobblestones tiled twice on a cylinder](docs/screenshots/texture-generator-4k.png)

*Reference from Comfy for Unreal. This 4K Comfy Cloud result shows base color, normal, height, roughness, ambient occlusion and the original texture.*

<details>
<summary><strong>Stones too glossy? Adjust the material in Blender</strong></summary>

In the Shader Editor, find **Roughness scale + bias** and try `0.1` on the Add input for a more matte finish. You can [adjust the maps](docs/guide.md#generate-a-material) without generating them again.

</details>

## Dock ComfyUI in Blender

With local ComfyUI and the bridge running, choose **Home → Open Workflow JSON** and load [Ocean Jasper.blender.json](examples/Ocean%20Jasper.blender.json). Click **Dock Graph** in **Run**. Drag the divider to resize the editor, or choose **ComfyUI** in an existing area’s [Editor Type menu](docs/screenshots/editor-type.png).

![The Ocean Jasper material in Blender’s 3D View beside its docked ComfyUI workflow](docs/screenshots/blender-docked.png)

Change the prompt or move a node, then click **Send to Blender**. Blender updates the form without queuing a job. **Edit Graph** reuses the linked tab. The `.blend` keeps the editor area. Use **Save Editable Workflow** to keep the graph and node positions between sessions.

[Editor setup](docs/frontend.md#dock-beside-the-3d-view) · [How tab reuse works](docs/frontend.md#what-happens-to-tabs-and-files) · [Quick Texture example](examples/Quick%20Texture.blender.json)

## Explore more

- **Workflows** · [Bring your own graph](docs/frontend.md#edit-without-creating-copies) · [Starter workflows](comfy_studio/workflows) · [Workflow formats](docs/guide.md#workflow-exchange-and-scope)
- **Tatami** · [How the maps connect](docs/guide.md#generate-a-material) · [Text to Material JSON](comfy_studio/workflows/image_tatami_t2mat.json) · [Image to Material JSON](comfy_studio/workflows/image_tatami_i2mat.json)
- **Results** · [Restore the Ocean Jasper settings](docs/guide.md#try-the-example) · [Reference render](examples/Ocean%20Jasper.png)
- **Help** · [API keys and costs](docs/guide.md#services-and-costs) · [Troubleshooting](docs/frontend.md#connection-and-troubleshooting) · [Build and test](CONTRIBUTING.md) · [License and acknowledgements](comfy_studio/NOTICE.txt)

[Comfy for Unreal](https://github.com/XXJones21/Comfy-for-Unreal-Engine) supplied the shared starter workflows, Tatami previews, cobblestone example and README artwork.
