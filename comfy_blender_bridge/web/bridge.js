import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

// A regular ComfyUI tab gets no controls and never fetches a Blender workflow.
let key = new URLSearchParams(location.hash.slice(1)).get("comfy-blender");
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function exchange(op, data, options = {}) {
  const res = await api.fetchApi("/comfy-blender/v1", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ op, key, data, ...options }),
  });
  if (!res.ok)
    throw new Error(
      res.status === 410
        ? "Link closed. Reopen the workflow from Blender."
        : "Blender transfer failed (HTTP " + res.status + ").",
    );
  return res.json();
}

async function ready() {
  const until = Date.now() + 45000;
  while (Date.now() < until) {
    const store = app.extensionManager?.workflow ?? app.workflowManager;
    if (
      app.canvas?.graph &&
      store &&
      !store.isBusy &&
      (store.tabsRestored === true ||
        (store.tabsRestored == null && store.activeWorkflow))
    )
      return store;
    await sleep(250);
  }
  throw new Error(
    "ComfyUI has not finished restoring tabs. Reopen from Blender.",
  );
}

function patchWidgets(data) {
  // The saved canvas holds layout and widget order. Only patch Blender edits.
  const root = app.rootGraph ?? app.graph;
  for (const { id, input, value } of data.changes) {
    const node = root.getNodeById(id);
    const widget = node?.widgets?.find((w) => w.name === input);
    if (!widget)
      throw new Error("Cannot update " + id + "." + input + " on this canvas.");
    if (widget.value === value) continue;
    widget.value = value;
    widget.callback?.(value);
  }
  root.setDirtyCanvas(true, true);
}

async function openGraph(store, data, resume) {
  if (resume) {
    if (!data.workflow || store.activeWorkflow !== resume)
      throw new Error(
        "The linked tab changed. Blender kept its copy. Save any pending edits before reopening.",
      );
    patchWidgets(data);
    return resume;
  }
  const previous = store.activeWorkflow;
  const name =
    "Blender – " +
    data.title
      .replace(/[^a-z0-9 _.-]+/gi, " ")
      .replace(/ +/g, " ")
      .trim()
      .slice(0, 60) +
    (data.embedded ? "" : " " + crypto.randomUUID().slice(0, 6)) +
    ".json";
  if (data.workflow) {
    const target = store.createNewTemporary?.(name, data.workflow) ?? name;
    const loaded = await app.loadGraphData(data.workflow, true, true, target, {
      openSource: "template",
    });
    if (loaded === false)
      throw new Error("ComfyUI could not open the saved canvas.");
    patchWidgets(data);
  } else {
    if (!app.loadApiJson)
      throw new Error("Update ComfyUI to import API workflows.");
    await app.loadApiJson(data.prompt, name);
    await app.extensionManager?.command?.execute?.("Comfy.Canvas.FitView");
  }
  if (!store.activeWorkflow || store.activeWorkflow === previous)
    throw new Error("ComfyUI could not create a new workflow tab.");
  return store.activeWorkflow;
}

function toolbar() {
  const host = document.createElement("div");
  host.id = "comfy-blender-bridge";
  host.style.cssText =
    "position:fixed;bottom:22px;left:50%;transform:translateX(-50%);z-index:900;display:flex;align-items:center;gap:12px;max-width:min(500px,90vw);padding:9px 12px;background:#1b2029;color:#ecf1fa;border:1px solid #505867;border-radius:12px;box-shadow:0 6px 22px #0006;font:13px/1.4 system-ui";
  const message = document.createElement("span");
  message.textContent = "Opening Blender workflow…";
  const send = document.createElement("button");
  send.textContent = "Send to Blender";
  send.style.cssText =
    "cursor:pointer;white-space:nowrap;background:#ffb56f;color:#24190f;font-weight:650;border-radius:7px;padding:8px 13px;border:none";
  send.hidden = true;
  const close = document.createElement("button");
  close.textContent = "×";
  close.title = "Disconnect from Blender";
  close.style.cssText =
    "cursor:pointer;color:#d0d8e4;background:none;border:none;font:20px system-ui";
  host.append(message, send, close);
  document.body.append(host);
  return { host, message, send, close };
}

// Keep one browser page available without polling Blender or saving any graphs.
async function follow(token, target, sent, host, message) {
  const until = Date.now() + 30 * 60 * 1000;
  const controller = new AbortController();
  host.querySelector("button:last-child").onclick = () => {
    controller.abort();
    host.remove();
  };
  try {
    while (host.isConnected && Date.now() < until) {
      const response = await api.fetchApi("/comfy-blender/v1", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ op: "wait", token }),
        signal: controller.signal,
      });
      if (!response.ok) break;
      const next = (await response.json()).key;
      if (!next) continue;
      key = next;
      const store = await ready();
      if (
        store.activeWorkflow !== target ||
        !target.isTemporary ||
        JSON.stringify((await app.graphToPrompt()).output) !== sent
      ) {
        const error =
          "Browser workflow changed since the last send. Save your changes before reopening.";
        message.textContent = error;
        await exchange("read");
        await exchange("send", { error });
        return;
      }
      host.remove();
      await start(target);
      return;
    }
  } catch {
    // The server or the browser tab closed.
  }
  message.textContent = "Link closed. Open again from Blender.";
}

async function start(resume = null) {
  const { host, message, send, close } = toolbar();
  let linked = true;
  close.onclick = () => {
    if (linked)
      exchange("send", { error: "Disconnected in ComfyUI." }).catch(() => {});
    linked = false;
    host.remove();
  };
  try {
    const { data } = await exchange("read");
    const store = await ready();
    if (!linked) return;
    if (data.embedded && !resume) {
      // Prompts, seeds and model IDs must stay exactly as typed.
      document.body.setAttribute("autocorrect", "off");
      document.body.setAttribute("autocapitalize", "off");
      const style = document.createElement("style");
      style.textContent =
        ".whats-new-popup-container { display: none !important; }";
      document.head.append(style);
      // Keep text on the nodes legible in Blender's narrower graph area.
      app.canvas.min_font_size_for_lod = 0;
    }
    const target = await openGraph(store, data, resume);
    if (data.embedded) {
      // The Blender sidebar labels the discard action explicitly.
      close.hidden = true;
      window.comfyBlenderControl = (command) => {
        if (!linked) return;
        if (command === 0) return send.click();
        const action = [null, "FitView", "ZoomIn", "ZoomOut"][command];
        if (action)
          void app.extensionManager.command.execute("Comfy.Canvas." + action);
      };
    }
    message.textContent = data.title;
    send.hidden = false;
    send.onclick = async () => {
      send.disabled = true;
      try {
        if (store.activeWorkflow !== target || store.isBusy)
          throw new Error("Return to the Blender workflow tab to send it.");
        // ComfyUI can export placeholders with their scalar widget values missing.
        const root = app.rootGraph ?? app.graph;
        const missing = Array.from(root.nodes ?? root._nodes ?? []).find(
          (node) => node.has_errors && node.last_serialization,
        );
        if (missing)
          throw new Error(
            "Missing node " +
              missing.type +
              ". Install or enable it before sending.",
          );
        const { workflow, output } = await app.graphToPrompt();
        if (store.activeWorkflow !== target)
          throw new Error("Tab changed. Try again.");
        if (!workflow?.nodes?.length || !Object.keys(output ?? {}).length)
          throw new Error("The workflow is empty.");
        for (const binding of data.bindings) {
          const node = output[binding.id];
          if (
            !node ||
            node.class_type !== binding.type ||
            (binding.field &&
              (!(binding.field in node.inputs) ||
                Array.isArray(node.inputs[binding.field])))
          )
            throw new Error(
              "Restore the binding for " +
                binding.name +
                " on node " +
                binding.id +
                " before sending.",
            );
        }
        const { token } = await exchange(
          "send",
          { workflow, prompt: output },
          { follow: data.follow },
        );
        linked = false;
        send.hidden = true;
        message.textContent = "Sent to Blender. Review the workflow in Run.";
        close.title = "Dismiss";
        if (token) {
          close.title = "Disconnect browser";
          void follow(token, target, JSON.stringify(output), host, message);
        }
        if (data.embedded) {
          window.comfyBlenderResume = (ticket) => {
            if (!/^[a-zA-Z0-9_-]{43}$/.test(ticket)) return false;
            delete window.comfyBlenderResume;
            host.remove();
            key = ticket;
            void start(target);
            return true;
          };
        }
      } catch (err) {
        message.textContent = err.message;
        send.disabled = false;
      }
    };
  } catch (err) {
    message.textContent = err.message;
    if (linked) await exchange("send", { error: err.message }).catch(() => {});
    linked = false;
  }
}

if (key && /^[a-zA-Z0-9_-]{43}$/.test(key)) {
  history.replaceState(history.state, "", location.pathname + location.search);
  app.registerExtension({
    name: "Comfy.BlenderBridge",
    setup() {
      void start();
    },
  });
}
