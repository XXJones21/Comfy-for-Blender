# ComfyUI Graph in Blender

Version 0.4.0 runs the local ComfyUI frontend inside Blender 5.3 on Apple Silicon. Use Graph to edit the workflow and Run to bring results into the scene.

## Install or upgrade

1. In Blender choose **Edit → Preferences → Get Extensions → Install from Disk**, select **comfy_studio-0.4.0.zip** and enable **Comfy for Blender**.
2. In the active ComfyUI installation, extract **comfy_blender_bridge-0.4.0.zip** into **custom_nodes**. When upgrading, replace the files inside the existing **comfy_blender_bridge** folder. Check for `custom_nodes/comfy_blender_bridge/__init__.py`, `exchange.py` and `web/bridge.js` in that package. No pip step is needed.
3. Restart Blender and the local ComfyUI server. Use Comfy Desktop or a trusted local installation with custom nodes enabled. Both packages must be current. If installed by the developer, only the restart is needed.

## Edit without creating copies

1. In the 3D View press **N**, select **Comfy → Desktop → Home → SD 1.5 • Quick Texture** and enter a prompt. Or choose **Open Workflow JSON** for an API export, portable interface bundle or Blender editable workflow.
2. Choose **Run → Open in Graph**. The frontend opens over the active 3D View. Close the first-use template chooser with **Esc** if it appears. Use **Graph width** to reveal the viewport. The overlay covers part of the viewport, so pan the model into view as needed. **Show Scene** hides the entire graph without ending the edit. **Show Graph** brings it back.
3. Move a node, change the prompt and adjust the sampler steps. Use the sidebar's **Fit** and zoom buttons or the usual ComfyUI controls. Keep the original named input widgets and Save nodes active. New nodes can be part of the graph without creating additional Blender controls.
4. Click **Send to Blender** in either the graph or the Blender sidebar. Verify the values on the Run tab. **Open in Graph** now returns to the same page and workflow. **Discard Graph Edits** abandons the active session and keeps the last values Blender accepted.
5. Choose **Save Editable Workflow** to keep the graph, layout and input/output bindings after leaving this workflow. Restore the JSON with **Home → Open Workflow JSON**. **Save API Graph** exports only the executable prompt. A .blend can store packed results, but the live editor is temporary.
6. To generate, check the selected service and click **Run** in Blender. Quick Texture uses `v1-5-pruned-emaonly-fp16.safetensors`. ComfyUI’s own Run button and queue shortcuts submit directly to ComfyUI and bypass the Blender confirmation flow. Opening and returning a graph do not submit a job.

## What happens to tabs and files

- **Previous version** — 0.3.0 created a new temporary workflow with a random suffix on each open. ComfyUI could restore those drafts. The bridge did not call Save Workflow. Older drafts are left alone so you can inspect and save any useful edits yourself.
- **Graph** — One in-memory WebKit view holds one linked workflow. ComfyUI may also show its initial Unsaved Workflow. Each accepted send hides the view. Reopening the same selection patches the bound widgets in place, preserving node positions and the tab. Selecting another workflow, opening another file, switching to the browser, discarding changes or disabling the extension releases the embedded view. Save anything you want to keep before switching. Other tabs you create in the embedded view are temporary too.
- **Browser** — The globe icon next to Open in Graph uses the system browser. Leave the linked tab open after sending. The next request for that selection reconnects to it for up to 30 minutes. Switch to the existing tab if it is in the background. If the executable graph changed after the last send, or another tab is selected, the bridge refuses to overwrite the workflow. Save those edits yourself. If the old link is unavailable Blender warns before a fresh attempt can create another tab. A new selection, reloaded file or app restart starts a separate session.
- **Storage** — The bridge transfers graph JSON without auto-saving ComfyUI workflow files. ComfyUI can still store its own settings and drafts. Explicit saves, exports and job outputs are separate. Choose Blender file inputs again on return. The handoff includes filenames and prompt text but does not upload source files or send Blender credentials. Check custom node fields before sharing.

## Current scope

| Capability | Blender 0.4.0 |
| --- | --- |
| Open selected workflow, edit and send back | Live local ComfyUI frontend with native sidebar actions and one linked workflow |
| Keep the scene visible | Adjustable overlay aligned to the active 3D View. Blender does not register it as a new editor type. Other Blender menus and popovers can be obscured. Use Show Scene while working in those areas. |
| Account and service selection | Blender retains its existing execution options. Graph connects locally, including when Cloud is selected for execution. Browser popups, embedded Cloud login and remote navigation are outside this prototype. Router has no editable graph. |
| Workflow assets | Editable Blender JSON bundles keep the original interface and canvas. New named pins and automatic Unreal-style project assets are outside this version. |
| Platform | Tested on Blender 5.3.1 for Apple Silicon, ComfyUI 0.49.3 and frontend 1.61.21. The ZIP includes a locally compiled macOS library. No Windows or Linux host is included. |

## Connection and troubleshooting

- If the companion is missing, update the correct installation and restart the server. The SDK discovers the local frontend. When testing multiple installations, make sure the intended one is running.
- Use trusted workflows and servers only. The companion checks loopback addresses and browser origins. The transfer uses short-lived, separate owner and page keys. The page key is removed from the URL fragment at startup. A separate one-use token can reconnect a waiting system-browser tab. The exchange keeps up to eight transfers in memory with an 8 MiB request limit. An edit link lasts 30 minutes with a 90-second timeout between Blender polls. Send frequently during longer edits. Server restarts and expired sessions can lose unsent changes.
- Required node types must be available locally. Offline mode disables partner nodes including GeminiNanoBanana3. The first import from API JSON generates a layout. A plain canvas export must first be exported in API format. The Text and Image to Material recipes return as expanded graphs. Select a starter again to rebuild a recipe.
- The macOS host uses an AppKit WKWebView with nonpersistent website data over the viewport. Resize and workspace changes are tracked on Blender’s main thread. If a web process exits, reopen Graph or use the browser fallback. Restart Blender after a native library upgrade.
