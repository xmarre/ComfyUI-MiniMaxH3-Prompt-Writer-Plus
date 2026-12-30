import { applySequenceToContinuum, chooseContinuumSampler, connectedSequenceTextSource, managedPositiveSources } from "./continuum.js";

const value = (node, name) => node.widgets?.find(w => w.name === name)?.value;
const active = node => node && node.mode !== 2 && node.mode !== 4;

function destination(app, timeline) {
  const graph = app.graph;
  const sampler = timeline ? chooseContinuumSampler(app).sampler : null;
  if (timeline && !active(sampler)) throw new Error("Select one active H3 Continuum sampler.");
  const sources = timeline ? [connectedSequenceTextSource(graph, sampler, { queueWriter: true })] : managedPositiveSources(graph);
  const [{ node, manager } = {}] = sources;
  if (sources.length !== 1 || !active(node) || !active(manager) || value(node, "role") !== "positive") {
    throw new Error(timeline
      ? "Connect the sampler Sequence Prompt to a managed positive State Manager Text Box directly or through Impact or Krea2SemanticPrompt."
      : "Use one active positive State Manager Text Box connected to State Manager.");
  }
  const ui = JSON.parse(value(manager, "ui_state_json") || "{}");
  if (ui.queue_character_wildcard || ui.queue_prompt_wildcard || ui.character_wildcard_enabled || ui.prompt_wildcard_enabled) {
    throw new Error("Disable State Manager character and prompt randomization before using Prompt Writer.");
  }
  const identity = JSON.stringify([value(manager, "selected_character_id"), value(manager, "selected_prompt_id"), value(node, "state_slot")]);
  return { graph, sampler, node, manager, identity };
}

export async function prepareWriterBatch({ app, count, check, progress, mode, timeline, generate }) {
  if (!Number.isSafeInteger(count) || count < 1) throw new Error("Invalid queue count.");
  const api = globalThis.__doraStateManagerPromptApi;
  if (api?.contract_version !== 5 || !api.setPromptDocument) throw new Error("State Manager prompt contract v5 is required.");
  const target = destination(app, timeline);
  const { node, manager, sampler } = target;
  let expected = value(node, "text");
  function validate() {
    check();
    const current = destination(app, timeline);
    if (Object.keys(target).some(key => target[key] !== current[key]) || expected !== value(node, "text")) {
      throw new Error("State Manager destination or text changed during prompt generation.");
    }
  }

  // Finish all inference before ComfyUI takes the GPU. Only the current
  // document is persisted, immediately before its own queue snapshot.
  const drafts = [];
  const seen = new Set();
  for (let i = 0; i < count; i++) {
    progress(i + 1);
    for (let attempt = 0; ; attempt++) {
      validate();
      const draft = await generate();
      validate();
      const key = draft?.text?.trim().replace(/\s+/gu, " ");
      if (!key) throw new Error("Prompt Writer stopped without a prompt. Check the model, brief and Writer status.");
      if (!seen.has(key)) {
        seen.add(key);
        drafts.push(draft);
        break;
      }
      if (attempt >= 2) throw new Error("Prompt Writer repeated a prompt after two retries. Check provider sampling and the brief.");
    }
  }

  let index = 0;
  return async function applyNext() {
    validate();
    const draft = drafts[index++];
    if (!draft) throw new Error("No prepared prompt remains for this run.");
    const { text, sequence } = draft;
    if (timeline) {
      const result = await applySequenceToContinuum(app, sampler, sequence, { mode, queueWriter: true });
      if (result.status !== "applied" || !result.managed_source || result.prompt !== text) {
        throw new Error(result.message || "Cannot apply Continuum sequence: " + result.status);
      }
    } else {
      const receipt = await api.setPromptDocument(manager, node, {
        text, prompt_document: { schema_version: 1, format: "fixed" },
      });
      if (!receipt?.persistent_verified || receipt.contract_version !== 5 ||
          receipt.write_revision !== "backend-document-write-v1" || receipt.prompt_document?.format !== "fixed") {
        throw new Error("State Manager did not confirm the generated prompt.");
      }
    }
    expected = text;
    validate();
    return output => {
      validate();
      const inputs = output?.[node.id]?.inputs;
      if (inputs?.text !== text || String(inputs.state_control?.[0]) !== String(manager.id) || inputs.state_control?.[1] !== 7) {
        throw new Error("The queued State Manager Text Box does not match the generated prompt.");
      }
    };
  };
}
