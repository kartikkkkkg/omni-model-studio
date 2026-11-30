# Omni Model Studio

One place to use different AI models for **text, image, and video** — local uncensored models via Ollama / LM Studio, and cloud models via API.

No npm build step. Python + FastAPI backend, vanilla JS frontend, dark UI.

![Omni Model Studio](docs/screenshot.png)
<!-- Screenshot placeholder: add a real screenshot at docs/screenshot.png after first run. -->

## Features

- **Text tab** — chat-style history, markdown-lite rendering, copy button. Providers: Ollama (local, no key), OpenRouter, Groq, Together, LM Studio, Hugging Face, any custom OpenAI-compatible endpoint.
- **Image tab** — gallery grid, click to enlarge, download. Providers: Hugging Face Inference, Replicate, local Automatic1111 (`--api`).
- **Video tab** — video player gallery, download. Providers: Replicate, Hugging Face video models (Wan 2.1, CogVideoX, HunyuanVideo).
- **Model Library** — browse every curated model by type / uncensored / local / cloud, one-click **Use this model**.
- **Custom model ID everywhere** — the point is you can use *any* model, not just the list. Type any ID in the "custom model" field on any tab.
- **Settings modal** — endpoints + API keys for OpenRouter, Groq, Together, Hugging Face, Replicate, Ollama, LM Studio, Automatic1111. Stored **only in your browser's localStorage**.

## No-keys policy

- No API keys are hardcoded anywhere in this repo. `.env.example` contains placeholders only.
- Keys entered in Settings are stored only in the browser (localStorage) and sent only to the backend for the provider you chose; the backend forwards them only to that provider.
- Keys are never logged and never stored server-side. `.env` is git-ignored.
- If a provider isn't configured, the app returns an honest error explaining how to connect it — it never fakes a response, image, or video.

## Quickstart — Mac Mini M5 Pro (64 GB)

This machine is ideal for local models: 64 GB of unified memory comfortably runs 7B–14B models, and larger ones with quantization.

### 1. Install Ollama (local uncensored models)

```bash
# Download from https://ollama.com — or with Homebrew:
brew install --cask ollama

# Pull an uncensored model (pick one or more):
ollama pull dolphin-mistral
ollama pull dolphin-llama3
ollama pull llama3.1
ollama pull qwen2.5
ollama pull deepseek-r1:14b   # reasoning model, heavier — fine on 64 GB
```

Ollama serves on `http://localhost:11434` by default. The app's header shows a green dot when it's reachable.

Optional local extras:

- **LM Studio** — download from https://lmstudio.ai, load any GGUF model, start its local server (`http://localhost:1234/v1`), pick "LM Studio" as the text provider.
- **Automatic1111** (local image generation) — start with `./webui.sh --api`, pick "Automatic1111" as the image provider.

### 2. Run the app

```bash
cd omni-model-studio
cp .env.example .env   # optional — only if you want server-side key fallback
./run.sh
# → open http://localhost:8000
```

`run.sh` creates a `.venv`, installs dependencies, and starts the server. Or manually:

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python3 server.py
```

### 3. Add cloud keys (optional)

Open **⚙️ Settings** in the app and paste keys for the providers you want:

| Provider | Where to get a key | Used for |
|---|---|---|
| OpenRouter | https://openrouter.ai/keys | Text (any model on OpenRouter) |
| Groq | https://console.groq.com/keys | Text, very fast |
| Together | https://api.together.ai/settings/api-keys | Text |
| Hugging Face | https://huggingface.co/settings/tokens | Text, image, video |
| Replicate | https://replicate.com/account/api-tokens | Image, video |

Keys in Settings are stored only in your browser. Alternatively set them in `.env` (see `.env.example`) as a server-side fallback.

## Curated models

| Type | Examples |
|---|---|
| Text (local, uncensored) | `dolphin-mistral`, `dolphin-llama3`, `wizardlm-uncensored` via Ollama |
| Text (local) | `llama3.1`, `mistral`, `qwen2.5`, `deepseek-r1` via Ollama |
| Text (cloud) | Llama 3.1 70B (OpenRouter), Llama 3.3 70B (Groq), Mixtral 8x7B (Together) — plus any custom ID |
| Image | `black-forest-labs/FLUX.1-schnell`, `stabilityai/stable-diffusion-xl-base-1.0`, `stabilityai/stable-diffusion-3.5-large` |
| Video | `Wan-AI/Wan2.1-T2V-14B`, `THUDM/CogVideoX-5b`, `tencent/HunyuanVideo` |

Every tab also accepts a free-text custom model ID.

## API

| Endpoint | Description |
|---|---|
| `GET /` | Frontend |
| `GET /api/health` | `{status, ollama_ok, timestamp}` |
| `GET /api/models` | Curated model catalog (text / image / video) |
| `POST /api/text` | `{provider, model, prompt\|messages, temperature, max_tokens, base_url?, api_key?}` → `{text, model, provider}` |
| `POST /api/image` | `{provider, model, prompt, negative_prompt?, width, height, steps, guidance, base_url?, api_key?}` → `{image (data URL), content_type, model, provider}` |
| `POST /api/video` | `{provider, model, prompt, duration, aspect_ratio, api_key?}` → `{video (data URL), content_type, model, provider}` |

## Project structure

```
omni-model-studio/
├── server.py            # FastAPI app: routes, static serving, CORS
├── providers.py         # Provider routing + curated model catalog
├── static/
│   ├── index.html       # Frontend shell (3 tabs, library, settings)
│   ├── styles.css       # Dark theme
│   └── app.js           # All frontend logic, localStorage history/settings
├── requirements.txt
├── run.sh               # One-command start
├── .env.example         # Placeholders only — never real keys
├── .gitignore
├── README.md
└── LICENSE              # MIT
```

## Troubleshooting

| Symptom | Fix |
|---|---|
| Header shows "Ollama ○ offline" | Start Ollama: open the Ollama app, or run `ollama serve` in a terminal. Check the URL in Settings matches (default `http://localhost:11434`). |
| `Ollama model '…' not found` | Pull it first: `ollama pull <model-id>`. Check installed models with `ollama list`. |
| `Authentication failed (401)` | The API key in Settings is wrong or expired. Paste a fresh key from the provider's dashboard. |
| `No … API key configured` (video / image) | Add the key in ⚙️ Settings, or set it in `.env` and restart the server. |
| `Could not reach Automatic1111` | Start Automatic1111 with the `--api` flag and check the URL in Settings. |
| Image/video generation is slow | Normal — FLUX / Wan / CogVideoX can take minutes on shared cloud inference. Replicate is usually faster than free HF Inference. |
| Port 8000 already in use | Run with another port: `PORT=8001 python3 server.py`. |
| `pip install` fails | Use Python 3.12+ (`python3 --version`). On the Mac, `python3 -m pip install -r requirements.txt` inside the venv. |

## License

MIT — see [LICENSE](LICENSE).
