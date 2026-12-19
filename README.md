# Comfy for Blender

Blender 5.3 on Apple Silicon · Local development example · 0.4.0

Make a material from a prompt or an image, run a ComfyUI workflow, and bring the results into the current Blender file. The extension uses the same eight starter workflow bundles and the same Texture Generator catalog as Comfy for Unreal. It adds three Blender examples from the SDK pilot.

![The Comfy sidebar in Blender with the Ocean Jasper example](docs/sidebar.png)

## Start here

- **Explore offline** with the [sample scene](examples/Ocean%20Jasper.blend) and [reference render](examples/Ocean%20Jasper.png). No server, models or account needed.
- **Build from a clone** with Blender 5.3, Python 3 and Xcode Command Line Tools on Apple Silicon. Run `python3 build.py --test` from the repository root. The two ZIPs in `dist/` install separately in Blender and ComfyUI. The checkout includes the dependencies. See the [contributor guide](CONTRIBUTING.md).
- **Edit inside Blender** with the [ComfyUI Graph view](docs/frontend.md). The macOS extension loads the local ComfyUI frontend in the active 3D View.

## Edit a workflow inside Blender

1. Install the Blender ZIP as described below. Extract **comfy_blender_bridge-0.4.0.zip** into the active ComfyUI installation's **custom_nodes** directory. Restart ComfyUI and Blender. The companion is optional for ordinary Blender runs.
2. In the 3D View press **N**, then choose **Comfy → Desktop → Home → SD 1.5 • Quick Texture**. Click **Open in Graph** on the Run tab. Use **Graph width** to reveal the scene or **Show Scene** to hide the graph temporarily.
3. Change the positive prompt, set the sampler to 8 steps and move the prompt node. Click **Send to Blender** in the sidebar or graph. Check the returned values in Blender. Click **Open in Graph** again to return to the same tab. The globe icon beside it opens the system browser instead.
4. To keep a copy, choose **Save Editable Workflow** after sending. To generate the material, use **Run** in Blender with the SD 1.5 checkpoint installed. Editing and sending queue no jobs.

To start from the tested graph, download [Quick Texture.blender.json](examples/Quick%20Texture.blender.json) and use **Home → Open Workflow JSON**. The example has a blue mosaic prompt, 8 sampler steps and seed 1846.

![Local ComfyUI graph in the Blender window](docs/graph.png)

## Try the example

1. Open **Ocean Jasper.blend**. The texture, material, lighting and camera travel with the file. Press **F12** to render. The supplied PNG shows the expected result.
2. In **Edit → Preferences → Get Extensions**, open the menu at the top right and choose **Install from Disk**. Select **comfy_studio-0.4.0.zip** and enable **Comfy for Blender**. It bundles 23 wheels for Blender's Python 3.13 on macOS arm64. No pip step is needed.
3. **Restart Blender if the pilot was enabled.** Blender can keep the pilot's previous SDK in memory until restart. Both extensions can remain installed. Look for **Comfy for Blender** in the **Comfy** tab of the 3D View sidebar. Press **N** to toggle the sidebar.
4. Under **Assets**, select **Comfy • Ocean Jasper** and choose **Restore Settings**. This loads the starter, prompt, negative prompt, 20 steps and seed 1652409. It sends no request.
5. For a new run, start Comfy Desktop or a local ComfyUI with `v1-5-pruned-emaonly-fp16.safetensors` in its checkpoints folder. Select **Desktop** and click **Run**. For a fresh file, choose **Home → SD 1.5 • Quick Texture** first.
6. Select a UV-mapped mesh in Object Mode. In **Assets**, select the new material and choose **Assign to Active Mesh**. This replaces the active slot, or creates the first slot. Use **Material Preview** or render to inspect it. Change **Repeat** to check the tiling.

The example uses one real 512 × 512 local SD 1.5 base color. Its sphere has a polished coat and one UV repeat for presentation. Restoring the source job restores the generation settings, including its original repeat of two. The sample is independent of Tatami weights.

## Generate a material

**Text to Material** uses MiniMax H3 Image by default. Choose a source model, a resolution where offered, a surface description and a seed. Use -1 for a fresh seed. The generator formats the description once and keeps the source image. Turn individual maps off to remove their unused graph branches. Turn all five off for just the source image.

**Image to Material** takes a file, the selected Image Texture node on the active material, or a fresh camera render. With no node selected, Texture uses the material's Base Color image or first image texture. You can also select a generated image in **Assets** and click **Use for Image to Material**. Select one or more maps.

For local inference, install the [Comfy Tatami weights](https://huggingface.co/Comfy-Org/Comfy-Tatami/tree/main) and any source-model files first. The extension does not install weights. The two workflow JSON files contain Tatami filenames and download metadata, and [models.json](comfy_studio/models.json) lists the source files. Desktop preflight checks the loader choices the server advertises. Catalog support alone cannot guarantee enough memory or successful inference.

| Named output | Blender import |
| --- | --- |
| Base color | sRGB image into Principled Base Color |
| Ambient occlusion | Non-Color image multiplied with base color, adjustable strength |
| Roughness | Non-Color through clamped scale and bias |
| Normal | Non-Color through a tangent Normal Map node, no Unreal green-channel conversion |
| Height | 16-bit grayscale PNG through Bump, combined with the tangent normal |
| Source texture | Separate packed image, also used as base color on partial text runs without a base-color map |

The material is marked as an asset. The generated files and a results.json record remain accessible under **Assets → Open Generated Files**. The Assets tab lists data in this .blend. Save the file to keep the packed images, sounds and materials. GLB results are imported as scene objects. Video clips remain file-backed. Prompts, resolved seeds, job IDs and source paths can appear in the `comfy_provenance` custom property and on disk. Review these before sharing a project.

## Services and costs

| Service | Setup and behavior |
| --- | --- |
| Desktop | The SDK discovers ComfyUI or a local proxy. It starts a loopback proxy on 8189 when needed and stops the one it started. Ordinary local nodes need no key. Local Partner Nodes need an explicit Comfy key and permission to forward it to a trusted local server. |
| Comfy Cloud | Enable **Allow Online Access** in Blender's System preferences. Open the gear next to the service and supply a Comfy key, or launch Blender with COMFY_API_KEY. Project ID is optional. |
| Deployment | Supply a trusted HTTPS endpoint and its dedicated key. This profile does not inherit the Comfy key. |
| Comfy Router | Choose an image model and click **Load Model Inputs**. The SDK reads the published schema. Enable optional fields individually. Router runs a single model. |

The extension keeps keys entered in the panel in session state. Workflow preflight runs on a worker. Missing catalogs block submission. Paid jobs require a separate **Spend & Run** click. No price estimate is shown. Free runs also use the SDK's spend guard. Workflow cancellation requests a backend cancellation and cannot reverse charges already incurred. Router calls have no cancel control. Only import workflows and use servers you trust.

## Workflow exchange and scope

Choose **Home → Open Workflow JSON** for an API export, a portable `comfy_interface` bundle or a saved Blender workflow. **Save API Graph** writes an executable prompt with file basenames. **Save Editable Workflow** also keeps the canvas and named fields for the next Blender session. Reselect file inputs yourself. **Open Local ComfyUI** opens an unlinked browser tab. See [workflow bridge details and limits](docs/frontend.md).

| Unreal feature | Blender example |
| --- | --- |
| Home, Run and generated assets | Native 3D View sidebar, workflow forms, current-file assets and starter settings recall |
| Texture Generator | 33 source models, 49 model/resolution presets, seamless bypass and map pruning |
| Starter library | Text and image to material, seamless, restyle, upscale, mesh, sound and music. Blender adds SD 1.5, camera restyle and background removal. |
| Material instance | Editable Principled graph, repeat, roughness scale and bias, bump height and asset marking |
| Embedded Graph editor and sign-in | macOS WebKit overlay in a 3D View with graph controls, session reuse and browser fallback. Uses the local frontend. No integrated Cloud login. |
| Blueprint, Canvas, MCP and history | No equivalent automation bridge or persistent job queue in this example. One active run at a time. |

## Implementation and verification

The reference checkout was Comfy for Unreal `07e8007`. The pilot was `a40d9bc`. [Python SDK PR #256](https://github.com/Comfy-Org/comfy-python-sdk/pull/256) was open at `11a131b` when reviewed. The bundled wheel uses local commit `76c5c4f`, one commit later, which restricts file uploads to explicitly set paths and tightens custom Router credential handling. This is an experimental SDK snapshot. The SDK wheel and two sample Router schemas are included in this repository.

- [recipes.py](comfy_studio/recipes.py) builds selected subgraphs. [engine.py](comfy_studio/engine.py) handles service checks, consent, polling and downloads. [studio.py](comfy_studio/studio.py) uses HostBridge to return to the main thread. [assets.py](comfy_studio/assets.py) builds Blender data. [panel.py](comfy_studio/panel.py) draws the sidebar.
- Checked all 98 model, resolution and seamless combinations and all 63 valid text/image map subsets offline. Mock checks cover the paid-run gate, missing catalog, local Partner Nodes, deployment key separation and Router confirmation.
- Blender 5.3.1 on macOS arm64 loaded all 11 forms. Checked the sidebar in the GUI, installation with the pilot across a restart, camera capture, active texture selection, API graph exchange, invalid map rejection, WAV packing, GLB import and two Router schemas offline.
- Local ComfyUI 0.49.2 ran SD 1.5 through the extension. The material, packed image and provenance survived a save and reopen. A separate local upload test fed a blank fixture through the five original Tatami save nodes and verified five named downloads, including the 16-bit height image.
- Blender 5.3.1 and ComfyUI 0.49.2 with frontend 1.61.21 exchanged all 11 starters via Chromium. Restyle Scene requires the GeminiNanoBanana3 node, which offline mode disables. Quick Texture made two transfers including an editable JSON export and reopen. Verified disconnect, a muted output, prompt and step edits, saved layout, unchanged queue and history, and one explicit local run with a packed base color.
- The 0.4.0 GUI test ran three transfers on one embedded page with Blender 5.3.1, ComfyUI 0.49.3 and frontend 1.61.21. Verified native keyboard and mouse input, sidebar sends, layout, resize, visibility, discard and stable tab, file and job counts. A separate Chromium check verified browser reuse and protection of unsent browser edits.
- Full Tatami model inference, other model-specific starters and paid Cloud, Deployment and Router calls were not run. No credits were spent. Before release, validate a full text and image Tatami pair, paid cancellation behavior and representative audio and mesh generation on the intended service.

See the [resource notices](comfy_studio/NOTICE.txt) for upstream credits.
