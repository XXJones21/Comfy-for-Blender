# ComfyUI inside Blender

**Design proposal for Blender 5.3.1 on Apple Silicon.** Version 0.2.1 opens the local ComfyUI website in the default browser. Blender handles API JSON import and export, SDK execution, spend confirmation and asset creation. The suggestions below are unimplemented.

## What makes embedding different

Unreal's SComfyGraph.cpp constructs an SWebBrowser backed by IWebBrowserWindow. Blender's [Area API](https://docs.blender.org/api/current/bpy.types.Area.html) selects among existing editor types. On the tested 5.3.1 installation there is no browser in the Area type list and no HTML or web-view widget on UILayout. The file browser is a file picker. The SDK handles job execution and has no HTML renderer.

Check a target Blender build in its Python console with these expressions.

```python
import bpy
print(bpy.types.Area.bl_rna.properties["type"].enum_items.keys())
print([name for name in dir(bpy.types.UILayout) if "web" in name or "html" in name])
```

## First milestone — edit a workflow and send it back

1. Have **Open in ComfyUI** discover the actual local frontend URL. The SDK's proxy port is for API traffic. The current shortcut hardcodes 8188 and some Desktop instances use another port.
2. Use a [ComfyUI JavaScript extension](https://docs.comfy.org/custom-nodes/js/javascript_overview) to add **Send to Blender**. Open a fresh workflow tab and preserve unsaved work. Keep the original editor JSON for node positions, groups, notes and subgraphs. The bundled API prompts alone cannot reproduce the original layout.
3. Use the frontend's [loadGraphData and graphToPrompt](https://docs.comfy.org/custom-nodes/js/javascript_objects_and_hijacking) to load editor JSON and return both the editable workflow and the executable prompt. Keep the portable interface separately. Revalidate node IDs and inputs after edits. Let the user resolve missing bindings.
4. For the first prototype exchange an explicit local file. For a direct handoff, scope communication to the user-selected local origin and session. Accept structured graph data only. Do not accept arbitrary paths, Python, credentials or job-submission commands from the page. Forward data to Blender's main thread and require the user to click Run. Actions taken directly in ComfyUI's own queue bypass Blender's cost checks.

**Acceptance test.** Open a starter, move a node, change a prompt, return to Blender, verify the changed form and reopen the graph with its layout intact. No job is queued during the exchange. Run locally and check named outputs and provenance. Test missing nodes, a disconnected server and closing Blender mid-edit.

## Window options

| Option | User experience | Work and risks |
| --- | --- | --- |
| Default browser and handoff | Portable and easy to debug, with separate windows | Frontend extension, graph exchange and matching the right Blender session |
| Mac companion | Launch a separate native [WKWebView](https://developer.apple.com/documentation/webkit/wkwebview) window alongside Blender | Helper lifetime, signing and packaging, file dialogs, navigation and frontend compatibility |
| Interactive view inside a Blender area | A graph next to the model inside a split viewport | Host a browser in a separate process. Use [CEF off-screen rendering](https://github.com/chromiumembedded/cef/blob/master/include/cef_render_handler.h) to transfer frames to a GPU texture and a [Blender draw handler](https://docs.blender.org/api/current/bpy.types.Space.html) to display them. Route keyboard, pointer and focus events back to the browser. |

A draw handler overlays an existing space. A new native editor type would require deeper integration with Blender. For a docked prototype, measure pan and zoom latency with a real Tatami graph on Retina at two scales. Test resize, shortcuts, clipboard, text composition, drag and drop, popups, multi-window focus, file reload and helper crashes. Budget separately for browser updates, per-platform binaries and signing.

**Recommendation.** Prove the graph exchange in the existing browser first. If an in-area experience is essential, prototype the off-screen renderer next. A floating WebKit helper makes sense when a dedicated Mac window meets the product goal.
