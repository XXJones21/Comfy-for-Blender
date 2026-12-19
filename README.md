# Comfy for Blender

> **Trying it without a server?** Open [Ocean Jasper.blend](examples/Ocean%20Jasper.blend) and press **F12**. The material and texture are packed into the scene. [See the reference render](examples/Ocean%20Jasper.png).

Turn a description or a photo into a material you can assign to a mesh in Blender. Dock **ComfyUI** beside the 3D View to edit the graph, or use the **Comfy** sidebar to generate textures, sound effects, music and 3D meshes.

**Blender 5.3 · macOS Apple Silicon · Windows x64 preview · 0.6.0 alpha**

> **Testing on Windows?** The x64 build uses Microsoft Edge WebView2. It was cross-compiled on macOS and still needs a Windows runtime check. Follow the [Windows setup and verification guide](docs/windows.md). The screenshots show Blender on macOS.

![The Ocean Jasper material in Blender’s 3D View beside the docked ComfyUI workflow](docs/screenshots/blender-docked.png)

To edit the workflow shown above, choose **Comfy → Home → Open Workflow JSON**, select [Ocean Jasper.blender.json](examples/Ocean%20Jasper.blender.json) and click **Dock Graph**. The graph uses SD 1.5 at 512 × 512. Local ComfyUI and the companion are required for editing.

<details>
<summary>Coming from Unreal? See the original Home screen and its eight shared starters.</summary>

![Comfy Studio Home in Unreal Engine 5.9](docs/screenshots/studio-home-ue59.png)

Blender’s **Comfy → Home** includes the same eight starters plus Quick Texture, Restyle Scene and Remove Background. [See the Blender sidebar](docs/sidebar.png).

</details>

## Install

Choose a [backend](#choose-a-backend) to generate content. Editing graphs inside Blender requires local ComfyUI. You can run workflows from the Blender sidebar without installing the graph companion.

| Platform | Extension in `dist/` | Embedded graph |
| --- | --- | --- |
| Windows x64 preview | `comfy_studio-0.6.0-windows-x64.zip` | [WebView2 Evergreen Runtime](https://developer.microsoft.com/en-us/microsoft-edge/webview2/#download) |
| macOS Apple Silicon | `comfy_studio-0.6.0-macos-arm64.zip` | System WebKit |

1. Choose the extension ZIP for your platform. If you have a source checkout, follow the [build guide](CONTRIBUTING.md#build-and-check) to create the ZIPs.
2. In Blender, open **Edit → Preferences → Get Extensions**, choose **Install from Disk** from the menu and select your extension ZIP. Enable **Comfy for Blender**.
3. For the graph editor, extract `dist/comfy_blender_bridge-0.6.0.zip` into the active ComfyUI installation’s `custom_nodes` folder. Check for `custom_nodes/comfy_blender_bridge/__init__.py`. Restart ComfyUI and Blender.
4. Press **N** in the 3D View and select **Comfy → Home → SD 1.5 • Quick Texture**. Choose **Dock Graph** in Run. Drag the divider to resize the editors. To use an existing area, select **ComfyUI** in its [Editor Type menu](docs/screenshots/editor-type.png) under **General**.

Change the prompt and click **Send to Blender**. This updates the form without queuing a job. **Edit Graph** reopens the same tab. Use **Save Editable Workflow** to keep the layout for a future session. [See the editor guide](docs/frontend.md).

## Choose a backend

- **Comfy Cloud** uses credits and lets you skip local model downloads. Enable **Allow Online Access** in Blender’s System preferences, select **Comfy Cloud** and enter a Comfy API key under the gear icon.
- **ComfyUI on your computer** — Start Comfy Desktop or local ComfyUI and select **Desktop**. Local models need no key. Partner nodes require a key and credit confirmation.
- **Serverless ComfyUI** — Select **Deployment** and enter the HTTPS endpoint and its dedicated API key.
- **Comfy Router** — Select a single image model and click **Load Model Inputs**. For Tatami, choose a workflow backend above.

## Create a material with Comfy Tatami

**Running locally?** Install the [Comfy Tatami weights](https://huggingface.co/Comfy-Org/Comfy-Tatami/tree/main). For Text to Material, also install [the files for your source model](comfy_studio/models.json).

On **Home** choose **Text to Material**. Select **MiniMax H3 Image** at **2K** and paste this prompt.

```text
Seamless tileable texture, flat top-down orthographic view of an old cobblestone street,
irregular rounded granite stones in cool slate gray and warm taupe,
laid in gently curving rows with narrow recessed sand-filled joints,
small patches of moss between stones, worn smooth tops,
chipped edges and fine mineral flecks, even soft lighting,
no vignette, no perspective, photorealistic, highly detailed.
```

**Already have a texture?** Switch to **Image** in the same form. Choose a file, select an Image Texture node and click **Texture**, or use **Camera** to capture a render.

Leave **Seamless** and all five maps on. Set **Repeat** to `2`, check the selected service and click **Make Material**. Paid submissions from Blender require **Spend & Run**.

Select a UV-mapped mesh in Object Mode. In **Assets**, choose the generated material and click **Assign to Active Mesh**. This replaces the active material slot or creates the first slot. Inspect the seams in Material Preview and save the .blend to keep the packed images.

![The original Unreal Texture Generator showing a 4K cobblestone material tiled twice on a cylinder](docs/screenshots/texture-generator-4k.png)

*Reference from Comfy for Unreal. This 4K result was generated on Comfy Cloud. Blender builds an editable Principled BSDF material from the same map roles.*

**Stones look too glossy?** In Blender’s Shader Editor, find **Roughness scale + bias** and try `0.1` on the Add input. [See how the five maps connect](docs/guide.md#generate-a-material).

## Explore more

- [Blender guide](docs/guide.md) and [editor troubleshooting](docs/frontend.md#connection-and-troubleshooting)
- [Bring your own ComfyUI workflow](docs/frontend.md#edit-without-creating-copies) · [Editable Quick Texture example](examples/Quick%20Texture.blender.json)
- [Tatami material setup](docs/guide.md#generate-a-material) · [Text to Material JSON](comfy_studio/workflows/image_tatami_t2mat.json) · [Image to Material JSON](comfy_studio/workflows/image_tatami_i2mat.json)
- [API keys, deployments and credit controls](docs/guide.md#services-and-costs)
- [Build and test the extension](CONTRIBUTING.md) · [Implementation and verification](docs/guide.md#implementation-and-verification)
- [Comfy for Unreal](https://github.com/XXJones21/Comfy-for-Unreal-Engine) supplied the shared starter workflows, Tatami previews, cobblestone prompt and both Unreal screenshots.

[License and acknowledgements](comfy_studio/NOTICE.txt)
