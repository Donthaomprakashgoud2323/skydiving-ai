import json
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, AsyncIterator, Dict, List, Optional, Tuple
import httpx
from sqlalchemy.orm import Session

from app.config.settings import get_settings
from app.models.entities import AIKey
from app.security.crypto import decrypt_api_key

settings = get_settings()

PROVIDER_PRESETS: List[Dict[str, str]] = [
    {"id": "groq", "label": "Groq", "base_url": "https://api.groq.com/openai/v1", "key_hint": "gsk_..."},
    {"id": "openai", "label": "OpenAI", "base_url": "https://api.openai.com/v1", "key_hint": "sk-..."},
    {"id": "openrouter", "label": "OpenRouter", "base_url": "https://openrouter.ai/api/v1", "key_hint": "sk-or-..."},
    {"id": "together", "label": "Together AI", "base_url": "https://api.together.xyz/v1", "key_hint": "..."},
    {"id": "mistral", "label": "Mistral AI", "base_url": "https://api.mistral.ai/v1", "key_hint": "..."},
    {
        "id": "gemini",
        "label": "Google Gemini (OpenAI-compat)",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "key_hint": "AIza...",
    },
    {"id": "custom", "label": "Custom OpenAI-Compatible", "base_url": "", "key_hint": "Your API key"},
]


class AIProviderError(Exception):
    pass


@dataclass
class KeyCandidate:
    db_id: Optional[str]
    label: str
    provider: str
    base_url: str
    api_key: str
    default_model: Optional[str] = None


def rank_chat_models(models: List[str]) -> Optional[str]:
    if not models:
        return None
    skip_terms = (
        "whisper", "tts", "orpheus", "guard", "safeguard",
        "embed", "audio", "allam", "playai", "distil-whisper",
    )
    chat_candidates = [
        m for m in models if not any(skip in m.lower() for skip in skip_terms)
    ]
    preferred_order = ("qwen", "llama-3", "llama", "gpt-oss-20b", "gpt-oss-120b", "gpt-4o", "mixtral", "gemma")

    def _rank(mid: str) -> tuple[int, str]:
        low = mid.lower()
        for idx, pref in enumerate(preferred_order):
            if pref in low:
                return (idx, low)
        return (len(preferred_order), low)

    chat_candidates.sort(key=_rank)
    return chat_candidates[0] if chat_candidates else models[0]


class AIProviderService:
    """Configurable multi-key, multi-provider OpenAI-compatible AI client.

    Supports automatic failover across encrypted database AIKey records (ordered by
    is_default DESC, priority ASC) and falls back to backend/.env GROQ_API_KEY/AI_API_KEY.
    """

    def __init__(self):
        self._cached_model: Dict[str, Tuple[str, List[str], float]] = {}

    def get_candidate_keys(
        self,
        db: Optional[Session] = None,
        user_id: Optional[str] = None,
        require_provider: Optional[str] = None,
    ) -> List[KeyCandidate]:
        candidates: List[KeyCandidate] = []
        if db is not None and user_id:
            rows = (
                db.query(AIKey)
                .filter(AIKey.user_id == user_id, AIKey.is_active == True)  # noqa: E712
                .all()
            )
            rows.sort(key=lambda r: (0 if r.is_default else 1, r.priority, r.created_at))
            for r in rows:
                if require_provider and r.provider.lower() != require_provider.lower():
                    continue
                try:
                    raw = decrypt_api_key(r.encrypted_key)
                except ValueError:
                    continue
                if raw:
                    candidates.append(
                        KeyCandidate(
                            db_id=r.id,
                            label=r.label,
                            provider=r.provider,
                            base_url=r.base_url.rstrip("/"),
                            api_key=raw,
                            default_model=(r.default_model or "").strip() or None,
                        )
                    )

        env_key = settings.effective_ai_api_key
        if env_key:
            env_provider = (settings.AI_PROVIDER or "groq").strip().lower()
            if not require_provider or env_provider == require_provider.lower():
                candidates.append(
                    KeyCandidate(
                        db_id=None,
                        label=f"{settings.AI_PROVIDER.upper()} (.env)",
                        provider=settings.AI_PROVIDER,
                        base_url=(settings.AI_BASE_URL or "https://api.groq.com/openai/v1").rstrip("/"),
                        api_key=env_key,
                        default_model=(settings.AI_MODEL or "").strip() or None,
                    )
                )
        return candidates

    def get_config(
        self,
        db: Optional[Session] = None,
        user_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        candidates = self.get_candidate_keys(db=db, user_id=user_id)
        if candidates:
            primary = candidates[0]
            return {
                "provider": primary.provider,
                "base_url": primary.base_url,
                "model": primary.default_model or settings.AI_MODEL or "",
                "configured": True,
                "active_keys_count": len(candidates),
                "primary_key_label": primary.label,
            }
        return {
            "provider": settings.AI_PROVIDER,
            "base_url": settings.AI_BASE_URL,
            "model": settings.AI_MODEL,
            "configured": False,
            "active_keys_count": 0,
            "primary_key_label": None,
        }

    def is_configured(self, db: Optional[Session] = None, user_id: Optional[str] = None) -> bool:
        return len(self.get_candidate_keys(db=db, user_id=user_id)) > 0

    async def probe_key(self, api_key: str, base_url: str) -> Dict[str, Any]:
        """Live probe an API key against {base_url}/models without ever leaking the key."""
        url = f"{base_url.rstrip('/')}/models"
        start = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=12.0) as client:
                resp = await client.get(url, headers={"Authorization": f"Bearer {api_key.strip()}"})
            latency_ms = round((time.perf_counter() - start) * 1000, 1)
            if resp.status_code == 429:
                return {
                    "ok": False,
                    "status": "rate_limited",
                    "error": "HTTP 429: Rate limit reached on this key.",
                    "models": [],
                    "latency_ms": latency_ms,
                }
            if resp.status_code in (401, 403):
                return {
                    "ok": False,
                    "status": "error",
                    "error": f"HTTP {resp.status_code}: Invalid or unauthorized API key.",
                    "models": [],
                    "latency_ms": latency_ms,
                }
            if resp.status_code >= 400:
                return {
                    "ok": False,
                    "status": "error",
                    "error": f"HTTP {resp.status_code}: {resp.text[:250]}",
                    "models": [],
                    "latency_ms": latency_ms,
                }
            payload = resp.json()
            models = sorted(
                m["id"] for m in payload.get("data", []) if isinstance(m, dict) and m.get("id")
            )
            return {
                "ok": True,
                "status": "healthy",
                "error": None,
                "models": models,
                "recommended_model": rank_chat_models(models),
                "latency_ms": latency_ms,
            }
        except Exception as exc:
            return {
                "ok": False,
                "status": "error",
                "error": str(exc)[:300],
                "models": [],
                "latency_ms": round((time.perf_counter() - start) * 1000, 1),
            }

    async def list_models(
        self,
        force_refresh: bool = False,
        db: Optional[Session] = None,
        user_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        candidates = self.get_candidate_keys(db=db, user_id=user_id)
        if not candidates:
            return {
                "configured": False,
                "provider": settings.AI_PROVIDER,
                "models": [],
                "active_keys_count": 0,
                "message": "No AI API key configured. Add a key in Settings or set GROQ_API_KEY in backend/.env.",
            }

        primary = candidates[0]
        cache_key = f"{primary.base_url}:{primary.db_id or 'env'}"
        cached = self._cached_model.get(cache_key)
        if not force_refresh and cached and (time.monotonic() - cached[2] < 300):
            return {
                "configured": True,
                "provider": primary.provider,
                "key_label": primary.label,
                "active_keys_count": len(candidates),
                "models": cached[1],
                "active_model": primary.default_model or settings.AI_MODEL or cached[0],
            }

        last_err = ""
        for cand in candidates:
            probe = await self.probe_key(cand.api_key, cand.base_url)
            if probe["ok"]:
                models = probe["models"]
                rec = probe.get("recommended_model") or (models[0] if models else "")
                ck = f"{cand.base_url}:{cand.db_id or 'env'}"
                self._cached_model[ck] = (rec, models, time.monotonic())
                return {
                    "configured": True,
                    "provider": cand.provider,
                    "key_label": cand.label,
                    "active_keys_count": len(candidates),
                    "models": models,
                    "active_model": cand.default_model or settings.AI_MODEL or rec,
                }
            last_err = probe.get("error") or "Unknown error"

        return {
            "configured": True,
            "provider": primary.provider,
            "active_keys_count": len(candidates),
            "models": [],
            "error": last_err,
            "message": f"All configured API keys failed model lookup: {last_err}",
        }

    async def _resolve_model_for_candidate(self, cand: KeyCandidate, requested_model: Optional[str] = None) -> str:
        if requested_model and requested_model.strip():
            return requested_model.strip()
        if cand.default_model:
            return cand.default_model
        if cand.db_id is None and settings.AI_MODEL and settings.AI_MODEL.strip():
            return settings.AI_MODEL.strip()
        ck = f"{cand.base_url}:{cand.db_id or 'env'}"
        cached = self._cached_model.get(ck)
        if cached and cached[0] and (time.monotonic() - cached[2] < 300):
            return cached[0]
        probe = await self.probe_key(cand.api_key, cand.base_url)
        if probe["ok"] and probe.get("recommended_model"):
            rec = str(probe["recommended_model"])
            self._cached_model[ck] = (rec, probe["models"], time.monotonic())
            return rec
        raise AIProviderError(
            f"Unable to discover an available model for key '{cand.label}': {probe.get('error', 'unknown error')}"
        )

    def _record_key_outcome(
        self,
        db: Optional[Session],
        key_id: Optional[str],
        status: str,
        error: Optional[str] = None,
        increment_usage: bool = False,
    ) -> None:
        if db is None or not key_id:
            return
        try:
            row = db.query(AIKey).filter(AIKey.id == key_id).first()
            if not row:
                return
            now = datetime.now(timezone.utc)
            row.last_status = status
            row.last_error = error[:400] if error else None
            if increment_usage:
                row.usage_count = (row.usage_count or 0) + 1
                row.last_used_at = now
            else:
                row.last_tested_at = now
            db.commit()
        except Exception:
            db.rollback()

    async def chat_completion(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        temperature: float = 0.4,
        max_tokens: int = 1200,
        db: Optional[Session] = None,
        user_id: Optional[str] = None,
    ) -> Tuple[str, Dict[str, Any]]:
        candidates = self.get_candidate_keys(db=db, user_id=user_id)
        if not candidates:
            raise AIProviderError("No AI provider API key is configured.")

        errors_seen: List[str] = []
        failover_count = 0

        async with httpx.AsyncClient(timeout=settings.AI_TIMEOUT_SECONDS) as client:
            for idx, cand in enumerate(candidates):
                try:
                    # Only pass requested_model to primary key; allow backup key on different provider to use its own model
                    req_model = model if (idx == 0 or cand.provider == candidates[0].provider) else None
                    resolved_model = await self._resolve_model_for_candidate(cand, req_model)
                    start = time.perf_counter()
                    resp = await client.post(
                        f"{cand.base_url}/chat/completions",
                        headers={
                            "Authorization": f"Bearer {cand.api_key}",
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
                    if resp.status_code == 429:
                        err = f"[{cand.label}] HTTP 429 rate limit exceeded"
                        self._record_key_outcome(db, cand.db_id, "rate_limited", err)
                        errors_seen.append(err)
                        failover_count += 1
                        continue
                    if resp.status_code in (401, 403) or resp.status_code >= 500:
                        err = f"[{cand.label}] HTTP {resp.status_code}: {resp.text[:200]}"
                        self._record_key_outcome(db, cand.db_id, "error", err)
                        errors_seen.append(err)
                        failover_count += 1
                        continue
                    if resp.status_code >= 400:
                        err = f"[{cand.label}] HTTP {resp.status_code}: {resp.text[:300]}"
                        self._record_key_outcome(db, cand.db_id, "error", err)
                        errors_seen.append(err)
                        failover_count += 1
                        continue

                    data = resp.json()
                    choice = (data.get("choices") or [{}])[0]
                    content = (choice.get("message") or {}).get("content") or ""
                    usage = data.get("usage") or {}
                    self._record_key_outcome(db, cand.db_id, "healthy", None, increment_usage=True)
                    meta = {
                        "model": data.get("model", resolved_model),
                        "provider": cand.provider,
                        "key_label": cand.label,
                        "failover_used": failover_count > 0,
                        "failover_count": failover_count,
                        "tokens_prompt": int(usage.get("prompt_tokens", 0)),
                        "tokens_completion": int(usage.get("completion_tokens", 0)),
                        "latency_ms": round((time.perf_counter() - start) * 1000, 2),
                    }
                    return content, meta
                except Exception as exc:
                    err = f"[{cand.label}] {exc}"
                    self._record_key_outcome(db, cand.db_id, "error", str(exc))
                    errors_seen.append(err)
                    failover_count += 1
                    continue

        raise AIProviderError(
            "All configured AI API keys failed: " + " | ".join(errors_seen[:4])
        )

    async def stream_chat_completion(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        temperature: float = 0.4,
        max_tokens: int = 1200,
        db: Optional[Session] = None,
        user_id: Optional[str] = None,
    ) -> AsyncIterator[str]:
        candidates = self.get_candidate_keys(db=db, user_id=user_id)
        if not candidates:
            raise AIProviderError("No AI provider API key is configured.")

        cand = candidates[0]
        resolved_model = await self._resolve_model_for_candidate(cand, model)
        async with httpx.AsyncClient(timeout=settings.AI_TIMEOUT_SECONDS) as client:
            async with client.stream(
                "POST",
                f"{cand.base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {cand.api_key}",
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
