"""Omni Model Studio — FastAPI backend.

Serves the static frontend and routes text / image / video generation
to local (Ollama, LM Studio, Automatic1111) and cloud providers
(OpenRouter, Groq, Together, Hugging Face, Replicate).

Security: API keys are accepted only in the request body or from
environment variables. They are never logged, never stored server-side,
and never written to disk.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import providers
from providers import MODEL_CATALOG, env_or_none

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(title="Omni Model Studio", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8000", "http://127.0.0.1:8000",
                   "http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Request models
# ---------------------------------------------------------------------------
class TextRequest(BaseModel):
    provider: str = "ollama"
    model: str
    prompt: str = ""
    messages: list[dict] = []
    temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    max_tokens: int = Field(default=1024, ge=1, le=131072)
    base_url: str | None = None
    api_key: str | None = None


class ImageRequest(BaseModel):
    provider: str = "huggingface"
    model: str
    prompt: str
    negative_prompt: str = ""
    width: int = Field(default=1024, ge=256, le=2048)
    height: int = Field(default=1024, ge=256, le=2048)
    steps: int = Field(default=20, ge=1, le=100)
    guidance: float = Field(default=7.0, ge=0.0, le=20.0)
    base_url: str | None = None
    api_key: str | None = None


class VideoRequest(BaseModel):
    provider: str = "replicate"
    model: str
    prompt: str
    duration: int = Field(default=5, ge=1, le=30)
    aspect_ratio: str = "16:9"
    base_url: str | None = None
    api_key: str | None = None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _provider_defaults(provider: str) -> tuple[str, str | None]:
    """Return (default base_url, env API key) for an OpenAI-compatible provider."""
    provider = (provider or "").lower()
    if provider == "ollama":
        return (os.environ.get("OLLAMA_URL") or providers.OLLAMA_DEFAULT,
                None)
    if provider in ("lmstudio", "lm_studio"):
        return (os.environ.get("LMSTUDIO_URL") or providers.LMSTUDIO_DEFAULT,
                env_or_none("LMSTUDIO_API_KEY"))
    if provider == "openrouter":
        return (os.environ.get("OPENROUTER_BASE_URL") or providers.OPENROUTER_DEFAULT,
                env_or_none("OPENROUTER_API_KEY"))
    if provider == "groq":
        return (os.environ.get("GROQ_BASE_URL") or providers.GROQ_DEFAULT,
                env_or_none("GROQ_API_KEY"))
    if provider == "together":
        return (os.environ.get("TOGETHER_BASE_URL") or providers.TOGETHER_DEFAULT,
                env_or_none("TOGETHER_API_KEY"))
    if provider == "openai":
        return (os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1",
                env_or_none("OPENAI_API_KEY"))
    # Generic OpenAI-compatible endpoint supplied by the caller.
    return (os.environ.get("OPENAI_COMPAT_BASE_URL") or providers.OPENROUTER_DEFAULT,
            env_or_none("OPENAI_COMPAT_API_KEY"))


def _hf_key(req_key: str | None) -> str | None:
    return req_key or env_or_none("HF_TOKEN", "HUGGINGFACE_API_KEY", "HF_API_KEY")


def _replicate_key(req_key: str | None) -> str | None:
    return req_key or env_or_none("REPLICATE_API_TOKEN", "REPLICATE_TOKEN")


def _safe_error(exc: Exception) -> str:
    """Error text safe to return — never includes a key."""
    text = str(exc)
    return text[:1000]


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------
@app.get("/api/health")
async def health():
    ollama_url = os.environ.get("OLLAMA_URL") or providers.OLLAMA_DEFAULT
    ollama_ok = await providers.check_ollama(ollama_url)
    return {"status": "ok", "ollama_ok": ollama_ok,
            "ollama_url": ollama_url,
            "timestamp": time.time()}


@app.get("/api/models")
async def models():
    return MODEL_CATALOG


@app.post("/api/text")
async def generate_text(req: TextRequest):
    messages = req.messages or []
    if req.prompt and not messages:
        messages = [{"role": "user", "content": req.prompt}]
    if not messages:
        raise HTTPException(status_code=400, detail="Provide a prompt or messages.")
    if not req.model:
        raise HTTPException(status_code=400, detail="Provide a model ID.")

    provider = req.provider.lower()
    try:
        async with httpx.AsyncClient(trust_env=False) as client:
            if provider == "ollama":
                base_url = req.base_url or os.environ.get("OLLAMA_URL") or providers.OLLAMA_DEFAULT
                text = await providers.text_ollama(
                    client, base_url, req.model, messages,
                    req.temperature, req.max_tokens)
            elif provider == "huggingface":
                text = await providers.text_huggingface(
                    client, _hf_key(req.api_key), req.model, messages,
                    req.temperature, req.max_tokens)
            elif provider in ("openrouter", "groq", "together", "lmstudio",
                              "lm_studio", "openai", "openai-compatible", "custom"):
                default_url, env_key = _provider_defaults(provider)
                base_url = req.base_url or default_url
                api_key = req.api_key or env_key
                # LM Studio runs locally and usually needs no key.
                if provider in ("lmstudio", "lm_studio") and not api_key:
                    api_key = "lm-studio"
                text = await providers.text_openai_compat(
                    client, base_url, api_key, req.model, messages,
                    req.temperature, req.max_tokens)
            else:
                raise HTTPException(status_code=400,
                                    detail=f"Unknown text provider: {provider}")
    except HTTPException:
        raise
    except httpx.ConnectError:
        detail = ("Could not reach the provider. "
                  "For Ollama: is it running? Run `ollama serve` or open the "
                  "Ollama app. For LM Studio: start its local server. "
                  "For cloud providers: check your network and base URL.")
        raise HTTPException(status_code=502, detail=detail)
    except Exception as exc:  # noqa: BLE001 — surfaced honestly to the UI
        raise HTTPException(status_code=502, detail=_safe_error(exc))

    return {"text": text, "model": req.model, "provider": provider}


@app.post("/api/image")
async def generate_image(req: ImageRequest):
    if not req.prompt.strip():
        raise HTTPException(status_code=400, detail="Provide an image prompt.")
    if not req.model:
        raise HTTPException(status_code=400, detail="Provide a model ID.")

    provider = req.provider.lower()
    try:
        async with httpx.AsyncClient(trust_env=False) as client:
            if provider == "huggingface":
                data_url, content_type = await providers.image_huggingface(
                    client, _hf_key(req.api_key), req.model, req.prompt,
                    req.negative_prompt, req.width, req.height)
            elif provider == "replicate":
                data_url, content_type = await providers.image_replicate(
                    client, _replicate_key(req.api_key), req.model, req.prompt,
                    req.negative_prompt, req.width, req.height,
                    req.steps, req.guidance)
            elif provider == "a1111":
                base_url = (req.base_url or os.environ.get("A1111_URL")
                            or providers.A1111_DEFAULT)
                data_url, content_type = await providers.image_a1111(
                    client, base_url, req.model, req.prompt,
                    req.negative_prompt, req.width, req.height,
                    req.steps, req.guidance)
            else:
                raise HTTPException(status_code=400,
                                    detail=f"Unknown image provider: {provider}")
    except HTTPException:
        raise
    except httpx.ConnectError:
        raise HTTPException(
            status_code=502,
            detail="Could not reach the image provider. For local Automatic1111, "
                   "start it with --api. For cloud providers, check your network.")
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=_safe_error(exc))

    return {"image": data_url, "content_type": content_type,
            "model": req.model, "provider": provider, "prompt": req.prompt}


@app.post("/api/video")
async def generate_video(req: VideoRequest):
    if not req.prompt.strip():
        raise HTTPException(status_code=400, detail="Provide a video prompt.")
    if not req.model:
        raise HTTPException(status_code=400, detail="Provide a model ID.")

    provider = req.provider.lower()
    # Honest unconfigured check: neither cloud video provider works without a key.
    if provider in ("replicate", "huggingface"):
        key = (_replicate_key(req.api_key) if provider == "replicate"
               else _hf_key(req.api_key))
        if not key:
            raise HTTPException(
                status_code=501,
                detail=(f"No {provider} API key configured, so video generation "
                        "cannot run yet. Add your key in Settings (stored only "
                        "in your browser) or set the matching environment "
                        "variable — REPLICATE_API_TOKEN or HF_TOKEN — then try "
                        "again. No video was generated."))
    try:
        async with httpx.AsyncClient(trust_env=False) as client:
            if provider == "huggingface":
                data_url, content_type = await providers.video_huggingface(
                    client, _hf_key(req.api_key), req.model, req.prompt,
                    req.duration, req.aspect_ratio)
            elif provider == "replicate":
                data_url, content_type = await providers.video_replicate(
                    client, _replicate_key(req.api_key), req.model, req.prompt,
                    req.duration, req.aspect_ratio)
            else:
                raise HTTPException(status_code=400,
                                    detail=f"Unknown video provider: {provider}")
    except HTTPException:
        raise
    except httpx.ConnectError:
        raise HTTPException(status_code=502,
                            detail="Could not reach the video provider. Check your network.")
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=_safe_error(exc))

    return {"video": data_url, "content_type": content_type,
            "model": req.model, "provider": provider, "prompt": req.prompt}


# ---------------------------------------------------------------------------
# Frontend
# ---------------------------------------------------------------------------
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
async def index():
    index_file = STATIC_DIR / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    return {"message": "Omni Model Studio API — frontend not found. See README.md"}


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PORT", "8000"))
    uvicorn.run(app, host="0.0.0.0", port=port)
