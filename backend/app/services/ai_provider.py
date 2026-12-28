import json
import time
from typing import Any, AsyncIterator, Dict, List, Optional, Tuple
import httpx
from app.config.settings import get_settings

settings = get_settings()


class AIProviderError(Exception):
    pass


class AIProviderService:
    """Configurable OpenAI-compatible AI provider client (Groq by default).

    Does NOT hardcode model IDs that may become unavailable: when AI_MODEL is unset,
    it queries the provider's /models endpoint to discover an active chat model.
    """

    def __init__(self):
        self._cached_model: Optional[str] = None
        self._cached_models_list: List[str] = []
        self._cached_at: float = 0.0

    def get_config(
        self,
        override_provider: Optional[str] = None,
        override_base_url: Optional[str] = None,
        override_model: Optional[str] = None,
    ) -> Dict[str, Any]:
        api_key = settings.effective_ai_api_key
        provider = (override_provider or settings.AI_PROVIDER or "groq").strip()
        base_url = (override_base_url or settings.AI_BASE_URL or "https://api.groq.com/openai/v1").rstrip("/")
        model = (override_model or settings.AI_MODEL or "").strip()
        return {
            "provider": provider,
            "base_url": base_url,
            "model": model,
            "configured": bool(api_key),
        }

    def is_configured(self) -> bool:
        return bool(settings.effective_ai_api_key)

    async def list_models(self, force_refresh: bool = False) -> Dict[str, Any]:
        api_key = settings.effective_ai_api_key
        base_url = settings.AI_BASE_URL.rstrip("/")
        if not api_key:
            return {
                "configured": False,
                "provider": settings.AI_PROVIDER,
                "models": [],
                "message": "No AI API key configured. Set GROQ_API_KEY (or AI_API_KEY) in backend/.env.",
            }
        if not force_refresh and self._cached_models_list and (time.monotonic() - self._cached_at < 300):
            return {
                "configured": True,
                "provider": settings.AI_PROVIDER,
                "models": self._cached_models_list,
                "active_model": settings.AI_MODEL or self._cached_model,
            }
        try:
            async with httpx.AsyncClient(timeout=12.0) as client:
                resp = await client.get(
                    f"{base_url}/models",
                    headers={"Authorization": f"Bearer {api_key}"},
                )
                resp.raise_for_status()
                payload = resp.json()
            models = [m["id"] for m in payload.get("data", []) if isinstance(m, dict) and m.get("id")]
            models.sort()
            self._cached_models_list = models
            self._cached_at = time.monotonic()
            # Pick a sensible active general-purpose chat model dynamically without hardcoding a single stale ID
            if not settings.AI_MODEL and models:
                skip_terms = (
                    "whisper", "tts", "orpheus", "guard", "safeguard",
                    "embed", "audio", "allam", "playai", "distil-whisper",
                )
                chat_candidates = [
                    m for m in models
                    if not any(skip in m.lower() for skip in skip_terms)
                ]
                preferred_order = ("qwen", "llama-3", "llama", "gpt-oss-20b", "gpt-oss-120b", "mixtral", "gemma")

                def _rank(mid: str) -> tuple[int, str]:
                    low = mid.lower()
                    for idx, pref in enumerate(preferred_order):
                        if pref in low:
                            return (idx, low)
                    return (len(preferred_order), low)

                chat_candidates.sort(key=_rank)
                self._cached_model = chat_candidates[0] if chat_candidates else models[0]
            return {
                "configured": True,
                "provider": settings.AI_PROVIDER,
                "models": models,
                "active_model": settings.AI_MODEL or self._cached_model,
            }
        except Exception as exc:
            return {
                "configured": True,
                "provider": settings.AI_PROVIDER,
                "models": [],
                "error": str(exc),
                "message": f"Failed to fetch models from {base_url}: {exc}",
            }

    async def resolve_model(self, requested_model: Optional[str] = None) -> str:
        if requested_model and requested_model.strip():
            return requested_model.strip()
        if settings.AI_MODEL and settings.AI_MODEL.strip():
            return settings.AI_MODEL.strip()
        if self._cached_model:
            return self._cached_model
        info = await self.list_models(force_refresh=True)
        if info.get("active_model"):
            return str(info["active_model"])
        raise AIProviderError(
            "Unable to determine an available model. Set AI_MODEL in backend/.env or verify API connectivity."
        )

    async def chat_completion(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        temperature: float = 0.4,
        max_tokens: int = 1200,
    ) -> Tuple[str, Dict[str, Any]]:
        api_key = settings.effective_ai_api_key
        if not api_key:
            raise AIProviderError("AI provider API key is not configured.")

        resolved_model = await self.resolve_model(model)
        base_url = settings.AI_BASE_URL.rstrip("/")
        start = time.perf_counter()

        async with httpx.AsyncClient(timeout=settings.AI_TIMEOUT_SECONDS) as client:
            resp = await client.post(
                f"{base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": resolved_model,
                    "messages": messages,
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                    "stream": False,
                },
            )
            if resp.status_code >= 400:
                raise AIProviderError(f"AI provider error (HTTP {resp.status_code}): {resp.text[:400]}")
            data = resp.json()

        choice = (data.get("choices") or [{}])[0]
        content = (choice.get("message") or {}).get("content") or ""
        usage = data.get("usage") or {}
        meta = {
            "model": data.get("model", resolved_model),
            "tokens_prompt": int(usage.get("prompt_tokens", 0)),
            "tokens_completion": int(usage.get("completion_tokens", 0)),
            "latency_ms": round((time.perf_counter() - start) * 1000, 2),
        }
        return content, meta

    async def stream_chat_completion(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        temperature: float = 0.4,
        max_tokens: int = 1200,
    ) -> AsyncIterator[str]:
        api_key = settings.effective_ai_api_key
        if not api_key:
            raise AIProviderError("AI provider API key is not configured.")

        resolved_model = await self.resolve_model(model)
        base_url = settings.AI_BASE_URL.rstrip("/")

        async with httpx.AsyncClient(timeout=settings.AI_TIMEOUT_SECONDS) as client:
            async with client.stream(
                "POST",
                f"{base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": resolved_model,
                    "messages": messages,
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                    "stream": True,
                },
            ) as resp:
                if resp.status_code >= 400:
                    body = await resp.aread()
                    raise AIProviderError(
                        f"AI provider stream error (HTTP {resp.status_code}): {body.decode('utf-8', 'replace')[:400]}"
                    )
                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data_str = line[5:].strip()
                    if data_str == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data_str)
                        delta = ((chunk.get("choices") or [{}])[0]).get("delta") or {}
                        token = delta.get("content")
                        if token:
                            yield token
                    except Exception:
                        continue


ai_provider = AIProviderService()
