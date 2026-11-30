"""Provider routing for Omni Model Studio.

No API keys are hardcoded here. Keys come only from the request body
(sent by the browser from localStorage settings) or from environment
variables. Keys are never logged and never stored server-side.
"""
from __future__ import annotations

import asyncio
import base64
import os
import time

import httpx

OLLAMA_DEFAULT = "http://localhost:11434"
LMSTUDIO_DEFAULT = "http://localhost:1234/v1"
OPENROUTER_DEFAULT = "https://openrouter.ai/api/v1"
GROQ_DEFAULT = "https://api.groq.com/openai/v1"
TOGETHER_DEFAULT = "https://api.together.xyz/v1"
A1111_DEFAULT = "http://localhost:7860"

# ---------------------------------------------------------------------------
# Curated model catalog — real public model IDs. The frontend also allows
# any custom model ID, so this list is a starting point, not a limit.
# ---------------------------------------------------------------------------
MODEL_CATALOG = {
    "text": [
        {"id": "dolphin-mistral", "label": "Dolphin Mistral — Uncensored", "provider": "ollama",
         "tags": ["local", "uncensored"], "description": "Mistral 7B fine-tune by Eric Hartford, uncensored. Ollama: ollama pull dolphin-mistral"},
        {"id": "dolphin-llama3", "label": "Dolphin Llama 3 — Uncensored", "provider": "ollama",
         "tags": ["local", "uncensored"], "description": "Llama 3 8B uncensored fine-tune. Ollama: ollama pull dolphin-llama3"},
        {"id": "llama3.1", "label": "Llama 3.1 8B", "provider": "ollama",
         "tags": ["local"], "description": "Meta Llama 3.1 8B, general purpose. Ollama: ollama pull llama3.1"},
        {"id": "wizardlm-uncensored", "label": "WizardLM Uncensored", "provider": "ollama",
         "tags": ["local", "uncensored"], "description": "WizardLM uncensored variant. Ollama: ollama pull wizardlm-uncensored"},
        {"id": "mistral", "label": "Mistral 7B", "provider": "ollama",
         "tags": ["local"], "description": "Mistral 7B instruct. Ollama: ollama pull mistral"},
        {"id": "qwen2.5", "label": "Qwen 2.5 7B", "provider": "ollama",
         "tags": ["local"], "description": "Alibaba Qwen 2.5, strong at code and reasoning. Ollama: ollama pull qwen2.5"},
        {"id": "deepseek-r1", "label": "DeepSeek R1 (reasoning)", "provider": "ollama",
         "tags": ["local", "reasoning"], "description": "DeepSeek R1 reasoning model. Large — best on 64 GB. Ollama: ollama pull deepseek-r1:14b"},
        {"id": "meta-llama/llama-3.1-70b-instruct", "label": "Llama 3.1 70B Instruct", "provider": "openrouter",
         "tags": ["cloud"], "description": "Via OpenRouter. Set your OpenRouter key in Settings."},
        {"id": "llama-3.3-70b-versatile", "label": "Llama 3.3 70B Versatile", "provider": "groq",
         "tags": ["cloud", "fast"], "description": "Via Groq — very fast inference. Set your Groq key in Settings."},
        {"id": "mistralai/Mixtral-8x7B-Instruct-v0.1", "label": "Mixtral 8x7B Instruct", "provider": "together",
         "tags": ["cloud"], "description": "Via Together AI. Set your Together key in Settings."},
        {"id": "deepseek/deepseek-r1", "label": "DeepSeek R1 (cloud)", "provider": "openrouter",
         "tags": ["cloud", "reasoning"], "description": "Via OpenRouter. Set your OpenRouter key in Settings."},
    ],
    "image": [
        {"id": "black-forest-labs/FLUX.1-schnell", "label": "FLUX.1 Schnell", "provider": "huggingface",
         "tags": ["cloud", "fast"], "description": "Fast, high-quality text-to-image. Needs a free Hugging Face token in Settings."},
        {"id": "stabilityai/stable-diffusion-xl-base-1.0", "label": "Stable Diffusion XL 1.0", "provider": "huggingface",
         "tags": ["cloud"], "description": "SDXL base model via Hugging Face Inference."},
        {"id": "stabilityai/stable-diffusion-3.5-large", "label": "Stable Diffusion 3.5 Large", "provider": "huggingface",
         "tags": ["cloud"], "description": "SD 3.5 Large via Hugging Face Inference."},
        {"id": "black-forest-labs/FLUX.1-dev", "label": "FLUX.1 Dev", "provider": "replicate",
         "tags": ["cloud"], "description": "FLUX.1 Dev via Replicate. Needs a Replicate token in Settings."},
        {"id": "stability-ai/sdxl", "label": "SDXL (Replicate)", "provider": "replicate",
         "tags": ["cloud"], "description": "SDXL via Replicate. Needs a Replicate token in Settings."},
        {"id": "stabilityai/stable-diffusion-xl-base-1.0", "label": "SDXL (Local A1111)", "provider": "a1111",
         "tags": ["local"], "description": "Your local Automatic1111 server at http://localhost:7860 — no key, no cloud."},
    ],
    "video": [
        {"id": "Wan-AI/Wan2.1-T2V-14B", "label": "Wan 2.1 T2V 14B", "provider": "huggingface",
         "tags": ["cloud"], "description": "Alibaba Wan 2.1 text-to-video via Hugging Face Inference. Slow — allow several minutes."},
        {"id": "THUDM/CogVideoX-5b", "label": "CogVideoX-5B", "provider": "huggingface",
         "tags": ["cloud"], "description": "Tsinghua CogVideoX 5B text-to-video via Hugging Face Inference."},
        {"id": "tencent/HunyuanVideo", "label": "HunyuanVideo", "provider": "huggingface",
         "tags": ["cloud"], "description": "Tencent HunyuanVideo via Hugging Face Inference."},
        {"id": "wan-video/wan2.1-t2v-14b", "label": "Wan 2.1 T2V 14B (Replicate)", "provider": "replicate",
         "tags": ["cloud"], "description": "Wan 2.1 via Replicate. Needs a Replicate token in Settings."},
        {"id": "tencent/hunyuan-video", "label": "HunyuanVideo (Replicate)", "provider": "replicate",
         "tags": ["cloud"], "description": "HunyuanVideo via Replicate. Needs a Replicate token in Settings."},
    ],
}


def env_or_none(*names: str) -> str | None:
    for name in names:
        value = os.environ.get(name)
        if value:
            return value
    return None


async def check_ollama(base_url: str = OLLAMA_DEFAULT) -> bool:
    """Return True if Ollama answers on base_url (default localhost:11434)."""
    try:
        async with httpx.AsyncClient(timeout=3.0, trust_env=False) as client:
            resp = await client.get(base_url.rstrip("/") + "/api/tags")
            return resp.status_code == 200
    except Exception:
        return False


def _messages_to_prompt(messages: list[dict]) -> str:
    parts = []
    for msg in messages or []:
        role = msg.get("role", "user")
        content = msg.get("content", "")
        parts.append(f"{role}: {content}")
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# TEXT
# ---------------------------------------------------------------------------
async def text_ollama(client: httpx.AsyncClient, base_url: str, model: str,
                      messages: list[dict], temperature: float,
                      max_tokens: int) -> str:
    url = base_url.rstrip("/") + "/api/chat"
    payload = {"model": model, "messages": messages, "stream": False,
               "options": {"temperature": temperature}}
    if max_tokens:
        payload["options"]["num_predict"] = max_tokens
    resp = await client.post(url, json=payload, timeout=300.0)
    if resp.status_code == 404:
        raise RuntimeError(f"Ollama model '{model}' not found on this machine. "
                           f"Run: ollama pull {model}")
    if resp.status_code >= 400:
        raise RuntimeError(f"Ollama error {resp.status_code}: {resp.text[:500]}")
    data = resp.json()
    return (data.get("message") or {}).get("content", "") or ""


async def text_openai_compat(client: httpx.AsyncClient, base_url: str,
                             api_key: str | None, model: str,
                             messages: list[dict], temperature: float,
                             max_tokens: int) -> str:
    if not api_key:
        raise RuntimeError("No API key provided for this provider. "
                           "Add it in Settings (stored only in your browser) "
                           "or set the matching environment variable.")
    url = base_url.rstrip("/") + "/chat/completions"
    payload: dict = {"model": model, "messages": messages,
                     "temperature": temperature}
    if max_tokens:
        payload["max_tokens"] = max_tokens
    headers = {"Authorization": f"Bearer {api_key}"}
    if "openrouter.ai" in base_url:
        headers["HTTP-Referer"] = "http://localhost:8000"
        headers["X-Title"] = "Omni Model Studio"
    resp = await client.post(url, json=payload, headers=headers, timeout=300.0)
    if resp.status_code in (401, 403):
        raise RuntimeError(f"Authentication failed ({resp.status_code}) — "
                           "check the API key in Settings.")
    if resp.status_code >= 400:
        raise RuntimeError(f"Provider error {resp.status_code}: {resp.text[:500]}")
    data = resp.json()
    try:
        return data["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError):
        raise RuntimeError(f"Unexpected response from provider: {str(data)[:500]}")


async def text_huggingface(client: httpx.AsyncClient, api_key: str | None,
                           model: str, messages: list[dict],
                           temperature: float, max_tokens: int) -> str:
    if not api_key:
        raise RuntimeError("No Hugging Face token provided. Add it in Settings "
                           "or set HF_TOKEN / HUGGINGFACE_API_KEY.")
    prompt = _messages_to_prompt(messages)
    url = f"https://api-inference.huggingface.co/models/{model}"
    headers = {"Authorization": f"Bearer {api_key}"}
    payload = {"inputs": prompt,
               "parameters": {"temperature": temperature,
                              "max_new_tokens": max_tokens or 512,
                              "return_full_text": False}}
    resp = await client.post(url, json=payload, headers=headers, timeout=300.0)
    if resp.status_code in (401, 403):
        raise RuntimeError("Hugging Face authentication failed — check your token in Settings.")
    if resp.status_code >= 400:
        raise RuntimeError(f"Hugging Face error {resp.status_code}: {resp.text[:500]}")
    data = resp.json()
    if isinstance(data, list) and data:
        return data[0].get("generated_text", "") or ""
    if isinstance(data, dict):
        return data.get("generated_text", "") or str(data)[:2000]
    raise RuntimeError(f"Unexpected Hugging Face response: {str(data)[:500]}")


# ---------------------------------------------------------------------------
# IMAGE
# ---------------------------------------------------------------------------
async def image_huggingface(client: httpx.AsyncClient, api_key: str | None,
                            model: str, prompt: str, negative_prompt: str,
                            width: int, height: int) -> tuple[str, str]:
    if not api_key:
        raise RuntimeError("No Hugging Face token provided. Add it in Settings "
                           "or set HF_TOKEN / HUGGINGFACE_API_KEY.")
    url = f"https://api-inference.huggingface.co/models/{model}"
    headers = {"Authorization": f"Bearer {api_key}"}
    payload = {"inputs": prompt}
    if negative_prompt:
        payload["parameters"] = {"negative_prompt": negative_prompt}
    resp = await client.post(url, json=payload, headers=headers, timeout=300.0)
    if resp.status_code in (401, 403):
        raise RuntimeError("Hugging Face authentication failed — check your token in Settings.")
    if resp.status_code >= 400:
        raise RuntimeError(f"Hugging Face error {resp.status_code}: {resp.text[:500]}")
    content_type = resp.headers.get("content-type", "image/png")
    if "application/json" in content_type:
        raise RuntimeError(f"Hugging Face returned an error: {resp.text[:500]}")
    b64 = base64.b64encode(resp.content).decode("ascii")
    return f"data:{content_type};base64,{b64}", content_type


async def _replicate_poll(client: httpx.AsyncClient, headers: dict,
                          prediction_url: str, timeout_s: int = 600) -> dict:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        resp = await client.get(prediction_url, headers=headers, timeout=30.0)
        if resp.status_code >= 400:
            raise RuntimeError(f"Replicate error {resp.status_code}: {resp.text[:500]}")
        data = resp.json()
        status = data.get("status")
        if status == "succeeded":
            return data
        if status in ("failed", "canceled"):
            raise RuntimeError(f"Replicate prediction {status}: {str(data.get('error'))[:500]}")
        await asyncio.sleep(3)
    raise RuntimeError("Replicate prediction timed out — try again or use a faster model.")


async def _replicate_run(client: httpx.AsyncClient, api_key: str, model: str,
                         input_payload: dict, timeout_s: int = 600) -> dict:
    if not api_key:
        raise RuntimeError("No Replicate token provided. Add it in Settings "
                           "or set REPLICATE_API_TOKEN.")
    headers = {"Authorization": f"Token {api_key}",
               "Content-Type": "application/json"}
    if ":" in model:
        name, version = model.rsplit(":", 1)
        create_url = "https://api.replicate.com/v1/predictions"
        payload = {"version": version, "input": input_payload}
    else:
        create_url = f"https://api.replicate.com/v1/models/{model}/predictions"
        payload = {"input": input_payload}
    resp = await client.post(create_url, json=payload, headers=headers, timeout=60.0)
    if resp.status_code in (401, 403):
        raise RuntimeError("Replicate authentication failed — check your token in Settings.")
    if resp.status_code >= 400:
        raise RuntimeError(f"Replicate error {resp.status_code}: {resp.text[:500]}")
    data = resp.json()
    urls = data.get("urls") or {}
    poll_url = urls.get("get") or data.get("url")
    if not poll_url:
        raise RuntimeError("Replicate did not return a prediction URL.")
    return await _replicate_poll(client, headers, poll_url, timeout_s=timeout_s)


async def _fetch_url_as_data_url(client: httpx.AsyncClient, url: str) -> tuple[str, str]:
    resp = await client.get(url, timeout=300.0)
    if resp.status_code >= 400:
        raise RuntimeError(f"Could not download result file ({resp.status_code}).")
    content_type = resp.headers.get("content-type", "application/octet-stream")
    b64 = base64.b64encode(resp.content).decode("ascii")
    return f"data:{content_type};base64,{b64}", content_type


async def image_replicate(client: httpx.AsyncClient, api_key: str | None,
                          model: str, prompt: str, negative_prompt: str,
                          width: int, height: int, steps: int,
                          guidance: float) -> tuple[str, str]:
    inp: dict = {"prompt": prompt}
    if negative_prompt:
        inp["negative_prompt"] = negative_prompt
    if width:
        inp["width"] = width
    if height:
        inp["height"] = height
    if steps:
        inp["num_inference_steps"] = steps
    if guidance:
        inp["guidance_scale"] = guidance
    data = await _replicate_run(client, api_key or "", model, inp, timeout_s=600)
    output = data.get("output")
    if isinstance(output, list):
        output = output[0] if output else None
    if not output or not isinstance(output, str):
        raise RuntimeError(f"Replicate returned no image URL: {str(data)[:500]}")
    if output.startswith("data:"):
        return output, output.split(";")[0].split(":")[1]
    return await _fetch_url_as_data_url(client, output)


async def image_a1111(client: httpx.AsyncClient, base_url: str, model: str,
                      prompt: str, negative_prompt: str, width: int,
                      height: int, steps: int, guidance: float) -> tuple[str, str]:
    url = base_url.rstrip("/") + "/sdapi/v1/txt2img"
    payload = {"prompt": prompt, "negative_prompt": negative_prompt or "",
               "width": width or 1024, "height": height or 1024,
               "steps": steps or 20, "cfg_scale": guidance or 7.0,
               "sampler_name": "Euler a"}
    try:
        resp = await client.post(url, json=payload, timeout=300.0)
    except httpx.ConnectError:
        raise RuntimeError("Could not reach Automatic1111 at "
                           f"{base_url}. Start it with --api (e.g. ./webui.sh --api) "
                           "and check the URL in Settings.")
    if resp.status_code >= 400:
        raise RuntimeError(f"Automatic1111 error {resp.status_code}: {resp.text[:500]}")
    data = resp.json()
    images = data.get("images") or []
    if not images:
        raise RuntimeError("Automatic1111 returned no image.")
    return f"data:image/png;base64,{images[0]}", "image/png"


# ---------------------------------------------------------------------------
# VIDEO
# ---------------------------------------------------------------------------
async def video_huggingface(client: httpx.AsyncClient, api_key: str | None,
                            model: str, prompt: str, duration: int,
                            aspect_ratio: str) -> tuple[str, str]:
    if not api_key:
        raise RuntimeError("No Hugging Face token provided. Add it in Settings "
                           "or set HF_TOKEN / HUGGINGFACE_API_KEY.")
    url = f"https://api-inference.huggingface.co/models/{model}"
    headers = {"Authorization": f"Bearer {api_key}"}
    payload = {"inputs": prompt}
    resp = await client.post(url, json=payload, headers=headers, timeout=600.0)
    if resp.status_code in (401, 403):
        raise RuntimeError("Hugging Face authentication failed — check your token in Settings.")
    if resp.status_code >= 400:
        raise RuntimeError(f"Hugging Face error {resp.status_code}: {resp.text[:500]}")
    content_type = resp.headers.get("content-type", "video/mp4")
    if "application/json" in content_type:
        raise RuntimeError(f"Hugging Face returned an error: {resp.text[:500]}")
    b64 = base64.b64encode(resp.content).decode("ascii")
    return f"data:{content_type};base64,{b64}", content_type


async def video_replicate(client: httpx.AsyncClient, api_key: str | None,
                          model: str, prompt: str, duration: int,
                          aspect_ratio: str) -> tuple[str, str]:
    inp: dict = {"prompt": prompt}
    if duration:
        inp["duration"] = duration
    if aspect_ratio:
        inp["aspect_ratio"] = aspect_ratio
    data = await _replicate_run(client, api_key or "", model, inp, timeout_s=900)
    output = data.get("output")
    if isinstance(output, list):
        output = output[0] if output else None
    if not output or not isinstance(output, str):
        raise RuntimeError(f"Replicate returned no video URL: {str(data)[:500]}")
    if output.startswith("data:"):
        return output, output.split(";")[0].split(":")[1]
    return await _fetch_url_as_data_url(client, output)
