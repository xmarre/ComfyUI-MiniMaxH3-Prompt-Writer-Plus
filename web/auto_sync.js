// Automatic provider connection and workflow image sync. No DOM or ComfyUI imports.

export const PROVIDER_RETRY_MS = 5000;

export function providerProbeRequest(config, apiKey = "") {
  return {
    preset: config.preset,
    base_url: config.base_url,
    model_id: config.model_id,
    credential: { source: "session", value: apiKey },
    custom_capabilities: { images: config.custom_images, context_tokens: config.custom_context_tokens },
    provider_options: { reasoning_effort: config.gemini_reasoning_effort },
  };
}

/** Keep one provider connected. config() returns null while it must not connect. Concurrent callers share one attempt. */
export function createProviderAutoConnect({ config, connection, probe, verify: check, connected, expired, failed, discard }) {
  let pending = null;
  let blocked = null;
  const identity = () => JSON.stringify(config());

  async function attempt(verify) {
    const current = connection();
    if (current) {
      if (!verify) return true;
      try {
        await check(current.id);
        return true;
      } catch (error) {
        // An unreachable server keeps its connection. Only the backend can lose it.
        if (error.code !== "API_CONNECTION_EXPIRED") return true;
        if (connection()?.id !== current.id) return Boolean(connection());
        expired(error);
      }
    }
    const started = identity();
    if (!config() || blocked === started) return false;
    try {
      const result = await probe(providerProbeRequest(config()));
      // The user can edit, connect or disconnect while the request runs.
      if (identity() !== started || connection()) {
        discard(result.connection.id);
        return Boolean(connection());
      }
      connected(result);
      return true;
    } catch (error) {
      // Retrying without the key cannot succeed. Wait for changed settings.
      if (/^API_(AUTHENTICATION_FAILED|PERMISSION_DENIED|BASE_URL_)/.test(error.code) && identity() === started) blocked = started;
      if (identity() === started && !connection()) failed(error);
      return false;
    }
  }

  return {
    waiting: () => !connection() && Boolean(config()) && blocked !== identity(),
    ensure({ verify = false } = {}) {
      pending ||= attempt(verify).finally(() => { pending = null; });
      return pending;
    },
  };
}

/** Match Writer images to the active workflow images. Identical images keep their asset. */
export function planWorkflowImageSync(candidates, bindings, assets, dismissed = new Set()) {
  const images = assets.filter((asset) => asset.mode === "Reference" && asset.type === "image");
  const live = new Map(images.map((asset) => [String(asset.id), asset]));
  const bound = Object.entries(bindings || {}).filter(([, binding]) => live.has(String(binding?.asset_id)));
  const free = new Map(bound.map(([key, binding]) => [String(binding.asset_id), { key, identity: binding.source_identity ?? null }]));
  const wanted = candidates.filter((item) => item.importable && item.file);
  const assigned = new Map();
  const assign = (candidate, match) => {
    if (assigned.has(candidate.key)) return;
    const found = [...free].find(([, source]) => match(source, candidate));
    if (!found) return;
    assigned.set(candidate.key, found[0]);
    free.delete(found[0]);
  };
  const same = (source, item) => source.identity !== null && source.identity === (item.source_identity ?? null);
  for (const item of wanted) assign(item, (source) => source.key === item.key && same(source, item));
  for (const item of wanted) assign(item, same);

  const uploads = [];
  const nextBindings = {};
  let skipped = 0;
  // Reference mode accepts 9 images and 12 files in total.
  const media = assets.filter((asset) => asset.mode === "Reference").length;
  let room = Math.min(9 - images.length, 12 - media) + free.size;
  for (const item of wanted) {
    const assetId = assigned.get(item.key);
    if (assetId) {
      nextBindings[item.key] = {
        asset_id: assetId, source_identity: item.source_identity ?? null, label: item.label, input_name: item.input_name,
      };
    } else if (dismissed.has(item.source_identity)) {
      continue;
    } else if (room > 0) {
      room -= 1;
      uploads.push(item);
    } else skipped += 1;
  }
  return {
    bindings: nextBindings,
    removals: [...free.keys()],
    uploads,
    skipped,
  };
}

/** Put bound images in workflow order. Other media keep their positions. */
export function workflowImageOrder(candidates, bindings, assets) {
  const ids = assets.filter((asset) => asset.mode === "Reference").map((asset) => String(asset.id));
  const ordered = candidates.map((item) => String(bindings[item.key]?.asset_id ?? "")).filter((id) => ids.includes(id));
  const moved = new Set(ordered);
  let next = 0;
  const result = ids.map((id) => moved.has(id) ? ordered[next++] : id);
  return result.every((id, index) => id === ids[index]) ? null : result;
}

export function workflowImageSignature(candidates) {
  return JSON.stringify(candidates.map((item) => [item.key, item.importable === true, item.reason ?? null, item.source_identity ?? null]));
}
