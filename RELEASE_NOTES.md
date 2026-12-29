# MiniMax H3 Prompt Writer Plus v0.5.0

This release brings H3 Continuum authoring, reusable creative briefs and structured visual analysis to the Plus extension for ComfyUI.

## Writing and reusing prompts

- Save named video briefs per ComfyUI user. Search names and text, jump between pages and preview before loading. Saved text stays outside workflow files.
- Select a saved brief by ID in assembly and generation requests. Pin its revision to detect edits between selection and execution.
- Plan up to 16 Continuum chunks, refine individual chunks and review the shared sequence preamble. Writer can recover from a rejected chunk and reports unresolved failures.
- Import workflow references through Image Conveyor Media Resolution. Writer checks reference bindings and detects changes before handoff.

## Providers and integrations

- Apply Timeline prompts to H3 Continuum Sampler V3.4–V3.7. Managed State Manager text boxes require prompt-document contract v5. Writer saves the text and chunk interpretation together.
- Request structured visual observations through the scene-analysis API. The provider receives the images selected for analysis.
- Custom OpenAI-compatible servers support longer reasoning requests. Generation and refinement opt out of the frontend's default 60-second timeout and cancel abandoned requests.
- Auto VRAM can release idle ComfyUI workflow models before generation with External llama.cpp.

## Installation

Install the Plus extension ZIP under `ComfyUI/custom_nodes`. Keep one active Writer installation because the upstream and Plus extensions share routes. Restart ComfyUI and refresh the browser. The separate upstream Windows standalone application retains its own version.

[Installation](https://github.com/xmarre/ComfyUI-MiniMaxH3-Prompt-Writer-Plus/blob/v0.5.0/docs/INSTALLATION.md) · [Creative brief API](https://github.com/xmarre/ComfyUI-MiniMaxH3-Prompt-Writer-Plus/blob/v0.5.0/docs/CREATIVE_BRIEFS.md) · [Continuum usage](https://github.com/xmarre/ComfyUI-MiniMaxH3-Prompt-Writer-Plus/blob/v0.5.0/docs/USAGE.md)
