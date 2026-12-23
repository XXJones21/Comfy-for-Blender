# ComfyUI Graph in Blender

Version 0.6.0 embeds the local ComfyUI frontend in Blender 5.3 on Apple Silicon and adds a [Windows x64 preview](windows.md). Use Graph to edit the workflow and Run to bring results into the scene.

## Install or upgrade

1. Extract the [download for your platform](../README.md#install) once. In Blender, choose **Edit → Preferences → Get Extensions → Install from Disk**, select the inner `comfy_studio-` ZIP and enable **Comfy for Blender**.
2. Copy the included **comfy_blender_bridge** folder into **custom_nodes** in the active ComfyUI installation. If you built from source, extract `dist/comfy_blender_bridge-0.6.0.zip` there. When upgrading, replace the files inside the existing **comfy_blender_bridge** folder. Check for `custom_nodes/comfy_blender_bridge/__init__.py`, `exchange.py` and `web/bridge.js` in that package. No pip step is needed.
3. Restart Blender and the local ComfyUI server. Use Comfy Desktop or a trusted local installation with custom nodes enabled. The 0.5.0 and 0.6.0 companions have identical contents. If you already have the 0.5.0 companion, only update the Blender extension and restart Blender.

## Dock beside the 3D View

- **Automatic split** — Select a workflow in the 3D View’s Comfy sidebar, then click **Dock Graph** on Run. Blender opens a ComfyUI area on the right or reuses the current screen’s ComfyUI area. Drag the shared divider. Press **N** over the 3D View to reclaim the width of its sidebar.
- **Existing area** — Choose **ComfyUI** under **General** in the area’s [Editor Type selector](screenshots/editor-type.png). Pick a workflow from **Starters** or open JSON via the folder icon and click **Open in Graph**. Selecting the editor alone does not connect to a server or generate a workflow. The header’s **Hide** control reveals Blender menus if the web view overlaps them.
- **Move or close** — Switch the area to another editor and back to keep editing without creating a tab. If you have another ComfyUI area in the same window, use **Move Here** to place the linked graph there. After sending, **Close Graph** releases the page but leaves the accepted workflow in Run. Join Blender areas normally to remove the split.
- **Optional overlay** — Use the window icon next to **Dock Graph** to draw over the existing viewport. **Graph width**, **Show Scene** and **Show Graph** apply to the overlay.

![The docked editor alongside Ocean Jasper](screenshots/blender-docked.png)

## Edit without creating copies

1. In the 3D View press **N**, select **Comfy → Desktop → Home → SD 1.5 • Quick Texture** and enter a prompt. Or choose **Open Workflow JSON** for an API export, portable interface bundle or Blender editable workflow.
2. Choose **Run → Dock Graph**. Close the first-use template chooser with **Esc** if it appears. Drag the divider or use **Fit** in the editor header.
3. Move a node, change the prompt and adjust the sampler steps. Keep the original named input widgets and Save nodes active. New nodes can be part of the graph without creating additional Blender controls.
4. Click **Send to Blender** in the graph, header or sidebar. Verify the values on the Run tab. The docked page becomes read-only. Click **Edit Graph** to continue with the latest Blender values. **Discard** while editing keeps the last values Blender accepted.
5. Choose **Save Editable Workflow** to keep the graph, layout and input/output bindings after leaving this workflow. Restore the JSON with **Home → Open Workflow JSON**. **Save API Graph** exports only the executable prompt. The .blend saves the editor area and packed results. The live ComfyUI connection ends when the file closes. For a working example, open [Ocean Jasper.blender.json](../examples/Ocean%20Jasper.blender.json).
6. To generate, check the selected service and click **Run** in Blender. Quick Texture uses `v1-5-pruned-emaonly-fp16.safetensors`. ComfyUI’s own Run button and queue shortcuts submit directly to ComfyUI and bypass the Blender confirmation flow. Opening and returning a graph do not submit a job.

## What happens to tabs and files

- **Previous version** — 0.3.0 created a new temporary workflow with a random suffix on each open. ComfyUI could restore those drafts. The bridge did not call Save Workflow. Older drafts are left alone so you can inspect and save any useful edits yourself.
- **Graph** — One embedded page holds one linked workflow. ComfyUI may also show its initial Unsaved Workflow. After sending, the dock shows the accepted graph for review. The overlay hides until reopened. Reopening the same selection patches the bound widgets in place, preserving node positions and the tab. Selecting another workflow, opening another file, switching to the browser, discarding changes or disabling the extension releases the embedded view. Save anything you want to keep before switching. Other tabs you create in the embedded view are temporary too.
- **Browser** — The globe icon beside Dock Graph uses the system browser. Leave the linked tab open after sending. The next request for that selection reconnects to it for up to 30 minutes. Switch to the existing tab if it is in the background. If the executable graph changed after the last send, or another tab is selected, the bridge refuses to overwrite the workflow. Save those edits yourself. If the old link is unavailable Blender warns before a fresh attempt can create another tab. A new selection, reloaded file or app restart starts a separate session.
- **Storage** — The bridge transfers graph JSON without auto-saving ComfyUI workflow files. ComfyUI can still store its own settings and drafts. Explicit saves, exports and job outputs are separate. Choose Blender file inputs again on return. The handoff includes filenames and prompt text but does not upload source files or send Blender credentials. Check custom node fields before sharing.

## Current scope

| Capability | Extension 0.6.0 |
| --- | --- |
| Open selected workflow, edit and send back | Live local ComfyUI frontend with native sidebar actions and one linked workflow |
| Keep the scene visible | ComfyUI is a Node Editor subtype in Blender’s Editor Type menu. Blender owns the area and divider. The native browser tracks the content region. One embedded page is supported at a time. |
| Account and service selection | Blender retains its existing execution options. Graph connects locally, including when Cloud is selected for execution. Browser popups, embedded Cloud login and remote navigation are outside this prototype. Router has no editable graph. |
| Workflow assets | Editable Blender JSON bundles keep the original interface and canvas. New named pins and automatic Unreal-style project assets are outside this version. |
| Platform | Tested on Blender 5.3.1 for Apple Silicon, ComfyUI 0.49.3 and frontend 1.61.21. The Windows x64 build passed cross-compilation and ZIP validation. Runtime checks on Windows are pending. There is no Linux build. |

## Connection and troubleshooting

- If the companion is missing, update the correct installation and restart the server. The SDK discovers the local frontend. When testing multiple installations, make sure the intended one is running.
- Use trusted workflows and servers only. The companion checks loopback addresses and browser origins. The transfer uses short-lived, separate owner and page keys. The page key is removed from the URL fragment at startup. A separate one-use token can reconnect a waiting system-browser tab. The exchange keeps up to eight transfers in memory with an 8 MiB request limit. An edit link lasts 30 minutes with a 90-second timeout between Blender polls. Send frequently during longer edits. Server restarts and expired sessions can lose unsent changes.
- On first launch, ComfyUI may show missing models for its default **Unsaved Workflow**. Select the **Blender** tab and check its own Issues list before downloading models. Collapse **Workflow Overview** with the upper-right panel button to give the graph more space.
- Required node types must be available locally. Offline mode disables partner nodes including GeminiNanoBanana3. The first import from API JSON generates a layout. A plain canvas export must first be exported in API format. The Text and Image to Material recipes return as expanded graphs. Select a starter again to rebuild a recipe.
- The macOS host uses WKWebView with nonpersistent website data. The Windows host requests a WebView2 InPrivate controller. See [runtime setup and troubleshooting](windows.md). Resize and workspace changes are tracked on Blender’s main thread. If a web process exits, reopen Graph or use the browser fallback. Restart Blender after a native library upgrade.
