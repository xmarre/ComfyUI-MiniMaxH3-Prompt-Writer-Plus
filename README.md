# ComfyUI MiniMax H3 Prompt Writer-Plus

> **Plus fork:** This is the `xmarre` maintained Plus fork of [duckyshell/ComfyUI-MiniMaxH3-Prompt-Writer](https://github.com/duckyshell/ComfyUI-MiniMaxH3-Prompt-Writer). It preserves the upstream project's foundation while carrying additional features, integrations, fixes, and behavior that may intentionally diverge from upstream.

<p align="center">
  <img src="web/assets/h3-prompt-writer-launcher.svg" width="96" alt="H3 Prompt Writer">
</p>

H3 Prompt Writer is a prompt-writing workspace for MiniMax H3 inside ComfyUI. Start with a plain-language Creative Brief, add optional image, video, or audio references, and generate an editable prompt in the format expected by H3.

Prompt Writer runs as a ComfyUI UI extension. It can write directly to your workflow when you use Apply or enable the Image Conveyor queue integration.

**ComfyUI extension v0.5.0** · [Download ZIP](https://github.com/xmarre/ComfyUI-MiniMaxH3-Prompt-Writer-Plus/releases/download/v0.5.0/ComfyUI-MiniMaxH3-Prompt-Writer-Plus-v0.5.0.zip) · [Release notes](RELEASE_NOTES.md) · [Installation](docs/INSTALLATION.md)

Upstream standalone for Windows: **0.1.3** · [Download ZIP](https://github.com/duckyshell/ComfyUI-MiniMaxH3-Prompt-Writer/releases/download/standalone-v0.1.3/H3-Prompt-Writer-Standalone-Windows-v0.1.3.zip) · [Setup guide](standalone/README.md)

## Queue a Writer request

Click **Generate** or **Refine** while ComfyUI is rendering. Writer adds one job at normal priority. Existing jobs run first. The model call starts when the Writer job runs. A Continuum plan and its chunks share one job. Later renders wait for the Writer worker to finish. This also applies to remote providers.

Keep the browser connected until the result arrives. Writer accepts one outstanding request at a time. Use **Cancel** in Writer or remove its pending job in ComfyUI. Queue history contains a one-use identifier. To retry, submit from Writer again. No workflow edits are required.

A Writer job holds its queue position without running as a workflow. ComfyUI keeps the cached node outputs and loaded models of the previous workflow. With Auto VRAM enabled, a Direct GGUF, local Ollama or External llama.cpp request still releases ComfyUI models when its job starts. Basalt retains its own residency policy.

## Image Conveyor batches

Set the video mode, model, creative brief and media. In [Image Conveyor](https://github.com/xmarre/ComfyUI-Image-Conveyor), enable **Queue options and bulk tools → Prompt Writer per run**. Use the normal ComfyUI batch count. The Writer window may stay closed.

- Single prompts use one connected, managed positive State Manager Text Box and save Fixed format.
- For Continuum, match the sampler geometry and use Auto or Timeline. Connect Sequence Prompt to a managed positive Text Box, optionally via ImpactWildcardProcessor and Krea2SemanticPrompt. Queue writes update the raw text. The semantic node still supplies its expanded string to the sampler through normal parsing.
- State Manager v5 must confirm every write. Use a dedicated editable preset without prompt or character randomization. Existing semantic range annotations can prevent replacement. The last applied prompt remains saved.

All prompts are generated before rendering so Auto VRAM can hand memory back to ComfyUI. The current Writer media is reused across requests. Conveyor image reservations still advance per submission. Each request uses a fresh random seed. Duplicate text within a batch gets up to two retries, which can incur additional provider charges. Generation failure or persistent duplicates stop preparation. Distinct text cannot guarantee distinct scenes.

### Sharing a GPU with Basalt

A detected local or private-LAN Basalt Custom API model uses read-only activity checks. Conveyor waits for earlier ComfyUI work and Basalt requests to finish before writing. After the last draft, it waits for both queues to be idle and for device free memory to settle when telemetry is available. Disable the Conveyor switch to cancel a wait. The browser console reports free memory and PyTorch reserved memory at both boundaries.

The model stays resident according to its server settings. Conveyor sends no sleep, unload or cache-clear commands. Idle weights still need VRAM. A stable reading cannot guarantee that a given workflow will fit. Detection requires a `/v1` endpoint whose model listing identifies Basalt. A Custom provider that needs no API key reconnects automatically. Queueing stops if its server is not available.

## Creative brief library

In the ComfyUI video editor, open **Save / load briefs** under the Creative Brief field. Give the current text a unique name and choose **Save current as new**. Search by words in the name or text, sort by recent changes or name, and enter a page number to jump through large collections. Select a result to preview it. **Load** copies the text into the active draft. Editing the draft leaves the saved version unchanged until you choose **Overwrite with current**. Rename and delete act on the selected entry.

The library lives in `h3studio/briefs.sqlite3` under the active ComfyUI user directory. Back it up with ComfyUI stopped. Saved briefs contain text only. Workflows carry no library data. Check reference numbers against the current media before generating. [Agent selection and HTTP API](docs/CREATIVE_BRIEFS.md)

## What's new in v0.5.0

- Author and refine H3 Continuum sequences with managed State Manager handoff and Image Conveyor references.
- Save and search creative briefs, or select a specific revision through the API.
- Use structured scene analysis and longer Custom provider reasoning requests.

## What's new in v0.4.4

- Automatic VRAM management between Prompt Writer and ComfyUI for Direct GGUF and local Ollama.
- Standalone for Windows. Use H3 Prompt Writer without ComfyUI.
- Qwen 3.8 and Qwen3-VL support.
- Expanded Direct GGUF support and runtime controls.
- Smarter model and vision-projector detection.
- Improved Reference media workflow.
- Better local inference reliability.

## What's new in v0.3

- Redesigned Writer and Settings interface.
- Ollama as a simpler local setup.
- Optional API providers.
- External llama.cpp now has its own dedicated provider setup.
- Saved drafts for every mode.
- Better automatic model and context handling.
- More reliable Reference prompts.

![Reference mode in H3 Prompt Writer](docs/assets/v0.3/reference-workspace.png)

## What it does

You do not need to write MiniMax section headings, timestamps, or reference syntax by hand. Describe the video and tell Writer what each reference should contribute:

```text
Use <Picture 1> for character appearance, <Picture 2> for clothes, and only the movement from <Video 1>. The character walks through a rainy Tokyo street at night.
```

Writer sends your brief, selected mode, prepared references, and the official MiniMax prompt-writing guide to the chosen prompt model. The result is an editable H3 prompt. You can change it directly, use **Refine** for a revision, or select **Copy prompt** and paste it into your H3 workflow.

For longer shots, choose **H3 Continuum** as the output target. Writer creates one sequence-wide H3 preamble plus canonical Timeline sections such as `[0-5s]`, `[5-10s]`, and later spans for the [H3 Continuum](https://github.com/ukr8b3g-cmyk/ComfyUI-H3-Continuum) V3.4–V3.7 sampler family. Continuum prepends the shared preamble to every resolved chunk, so persistent identity, reference roles, wardrobe, environment, style, camera, lighting, audio rules, and exclusions can remain truly sequence-wide. This is a separate target, not another H3 mode; T2VA, I2VA, FL2VA, L2VA, and Reference keep their existing media semantics.

## Key features

- T2VA, I2VA, FL2VA, L2VA, and Reference modes.
- Up to 9 images, 3 videos, and 3 audio references in Reference mode.
- Clear `<Picture N>`, `<Video N>`, and `<Audio N>` labels for assigning identity, wardrobe, setting, motion, camera, sound, or other roles.
- In-place Reference media replacement from the card action or by dropping one file directly on a card, without rebuilding the surrounding asset order.
- Ordered video contact sheets with visible frame-sampling controls, so you can inspect what the prompt model sees.
- Official MiniMax base and Reference guides included for all five modes.
- Editable prompts, **Refine**, **Copy prompt**, and a separate saved draft for every mode.
- Native H3 Continuum sequences from 1 to 16 chunks at 4 to 30 seconds per chunk (5–15 seconds recommended), with a shared sequence preamble, canonical Timeline output, chunk-local refinement, and an explicit **Apply to Continuum** handoff.
- Continuum derives public reference identities from the selected supported sampler topology: active **Reference Image** inputs own compact `<Picture 1..N>` numbering in hybrid runs; without Reference Images, **First Frame** and **Last Frame** own compact temporal `<Picture N>` identities; **Video Reference** is `<Video 1>`; **Reference Audio** on V3.5+ is persistent `<Audio 1>`; **Driving Audio** is persistent conditioning with no `<Audio N>` prompt tag. V3.7's optional Still Image Guide remains workflow-owned and untagged.
- Native [Image Conveyor](https://github.com/xmarre/ComfyUI-Image-Conveyor) compatibility resolves its effective runtime outputs instead of trusting saved wires: disabled or empty persistent Reference Shelf slots stay out of the Continuum Picture inventory, Main/Last Frame switches are honored, and Queue execution groups follow **Images per execution**. In **Reference + H3 Continuum**, the Media section also shows the currently active workflow image slots and automatically keeps stable Conveyor Reference Shelf / Load Image pixels attached, in slot order, so the prompt model can inspect them and they stay bound to the same downstream identities. A stable reference passed through the reviewed `ImageScaleToTotalPixelsX` **Scale Image to Total Pixels Adv** node is materialized before import when it uses static megapixel/multiple/crop-pad-stretch settings and **Lanczos**, so Writer sees the resized/cropped image that actually reaches H3 instead of the pre-transform source.
- Automatic context planning and clear controls for releasing local prompt models and ComfyUI VRAM.

See [Writing a useful Creative Brief](docs/USAGE.md#writing-a-useful-creative-brief) for practical examples.

## Choose a provider

| Provider | Choose it when | Setup |
| --- | --- | --- |
| [Ollama](docs/OLLAMA.md) | You want the simplest local setup | Install Ollama and pull a vision model |
| [Direct GGUF](docs/DIRECT_GGUF.md) | You want Writer to load a supported GGUF inside ComfyUI | Install the optional native runtime and add a matching GGUF + `mmproj` pair |
| [External llama.cpp](docs/EXTERNAL_LLAMA_SERVER.md) | You already run llama.cpp or want full control over its runtime | Start `llama-server`; add a matching `mmproj` for images and video |
| [API providers](docs/API_PROVIDERS.md) | You want Gemini, OpenAI, OpenRouter, or a Custom OpenAI-compatible endpoint | Connect a key or an existing endpoint such as LM Studio |

Not sure? Start with [Ollama](docs/OLLAMA.md). The [provider guide](docs/PROVIDERS.md) explains the differences. The Ollama and Direct GGUF guides contain the tested local model choices.

## Quick start

1. Install **MiniMax H3 Prompt Writer Plus** by **xmarre** from ComfyUI Manager and restart ComfyUI.
2. Open the floating **H3 Prompt Writer** button or use **Extensions > H3 Prompt Writer**. No graph node will appear.
3. Open **Settings** and choose a provider. For the recommended local setup and an 8 GB starting tier, install [Ollama](https://ollama.com/download), open the app, and run:

   ```text
   ollama pull gemma4:e4b
   ```

4. Choose a mode, add its media, and write a Creative Brief.
5. Select **Generate prompt**, review the editable result, then copy it into your H3 workflow.

To write a longer sequence, select **H3 Continuum**, choose the chunk count and seconds per chunk, then select **Generate sequence**. See [H3 Continuum sequences](docs/USAGE.md#h3-continuum-sequences).

For Git, ZIP, Windows Portable, update, and provider-specific steps, see [Installation](docs/INSTALLATION.md).

## Privacy and limitations

- With Direct GGUF, External llama.cpp, a local Custom endpoint, or Ollama on this computer, the prompt request and prepared media stay on the local machine. A remote Ollama host receives the brief, instructions, and prepared visual inputs.
- With a remote API provider, the required brief, instructions, prepared images, and video contact sheets are sent to the selected provider. Original video and audio bytes are not uploaded by Writer. Read [What leaves this computer](docs/API_PROVIDERS.md#what-leaves-this-computer) before using private media.
- Video understanding uses the ordered contact sheet shown in the preview, not every frame of the encoded video.
- Prompt models do not listen to uploaded audio. Describe the soundtrack, voice, rhythm, or other audio role in the Creative Brief.
- Continuum can declare downstream workflow references without copying their pixels into the prompt-model request. A workflow-only Reference Image can therefore keep its `<Picture N>` identity while remaining unseen by the prompt model; describe its intended role in the Creative Brief instead of expecting visual inference.
- The interface and documentation are in English. Briefs can use other languages, and Writer preserves supplied dialogue and visible text.
- Gemma 4 remains the simplest tested local choice. Direct GGUF also supports Qwen 3.8, compatible Qwen 3.8 fine-tunes, and Qwen3-VL. Untested compatible models may behave differently from the verified pairs.
- Ollama, External llama.cpp, and compatible API endpoints let you try other multimodal models that accept images. Compatibility does not guarantee a good H3 prompt.
- External llama.cpp also accepts text-only models for Music 3, T2VA, ordinary text-only Refine, and H3 Continuum modes whose visual conditioning stays workflow-only. Prompt Writer image/video analysis still needs a vision model.
- Direct GGUF supports Gemma 4, Qwen 3.8, compatible Qwen 3.8 fine-tunes, and Qwen3-VL. The tested Qwen 3.8 and Qwen3-VL model and projector pairs are marked as verified. Other compatible combinations are marked as unverified. A missing projector leaves text-only T2VA plus workflow-only H3 Continuum available.
- Gemini and a Custom OpenAI-compatible endpoint were tested live. OpenAI and OpenRouter have automated contract coverage but were not tested live with commercial credentials. Comfy Cloud has not been validated for v0.3.

## Documentation

- [Installation](docs/INSTALLATION.md)
- [Using Prompt Writer](docs/USAGE.md)
- [Choose a provider](docs/PROVIDERS.md)
- [Ollama](docs/OLLAMA.md)
- [Direct GGUF](docs/DIRECT_GGUF.md)
- [External llama.cpp](docs/EXTERNAL_LLAMA_SERVER.md)
- [API providers](docs/API_PROVIDERS.md)
- [Troubleshooting](docs/TROUBLESHOOTING.md)
- [Changelog](CHANGELOG.md)

The project is released under the [MIT License](LICENSE). MiniMax H3 guides and model files keep their upstream terms. Model weights are not bundled with this extension.
