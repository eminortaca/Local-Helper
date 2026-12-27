"""
Jarvis Hibrit Beyin Sağlayıcı Katmanı (Provider Pattern).

Ajan çekirdeğini tek bir LLM API'sine bağımlı olmaktan kurtarır:
- OllamaProvider: %100 yerel, gizli ve çevrimdışı çalışan beyin (qwen2.5:3b vb.)
- GeminiProvider: Ücretsiz Google AI Studio API üzerinden hızlı ve akıllı bulut beyni
- HybridProvider: Varsa Gemini kullanır; kota (429) veya internet hatasında otomatik
  olarak yerel Ollama'ya düşer (graceful fallback).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx
import ollama

from jarvis.config import GEMINI_API_KEY, GEMINI_MODEL, LLM_PROVIDER, MODEL_NAME, OLLAMA_HOST


@dataclass
class ProviderReply:
    """Tüm sağlayıcıların ortak döndürdüğü standart yanıt yapısı."""

    content: str = ""
    tool_calls: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    provider_name: str = ""


class LLMProvider(Protocol):
    """Her LLM sağlayıcısının uygulaması gereken sade arayüz."""

    name: str

    def check_connection(self) -> tuple[bool, str]: ...

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        temperature: float,
    ) -> ProviderReply: ...


class OllamaProvider:
    """Yerel Ollama servisiyle konuşan sağlayıcı."""

    def __init__(self, model: str = MODEL_NAME, host: str = OLLAMA_HOST) -> None:
        self.model = model
        self.host = host
        self.name = f"ollama:{model}"
        self.client = ollama.Client(host=host)

    def check_connection(self) -> tuple[bool, str]:
        try:
            response = self.client.list()
        except Exception as exc:  # noqa: BLE001
            return (
                False,
                f"Ollama servisine bağlanılamadı ({self.host}). "
                f"Ollama uygulamasını başlatın. Detay: {exc}",
            )

        models_raw = getattr(response, "models", None)
        if models_raw is None and isinstance(response, dict):
            models_raw = response.get("models", [])

        available_names: list[str] = []
        for item in models_raw or []:
            name = getattr(item, "model", None) or (item.get("model") if isinstance(item, dict) else None)
            if not name and isinstance(item, dict):
                name = item.get("name")
            if name:
                available_names.append(str(name))

        if self.model not in available_names and f"{self.model}:latest" not in available_names:
            listed = ", ".join(available_names) if available_names else "yok"
            return (
                False,
                f"'{self.model}' modeli Ollama'da bulunamadı. Yüklü modeller: {listed}. "
                f"Yüklemek için: ollama pull {self.model}",
            )

        return True, f"Ollama hazır — aktif model: {self.model}"

    @staticmethod
    def _extract_tool_calls(message: Any, known_tools: set[str]) -> list[tuple[str, dict[str, Any]]]:
        extracted: list[tuple[str, dict[str, Any]]] = []

        raw_calls = (
            message.get("tool_calls")
            if isinstance(message, dict)
            else getattr(message, "tool_calls", None)
        )
        if raw_calls:
            for tc in raw_calls:
                fn = tc.get("function") if isinstance(tc, dict) else getattr(tc, "function", None)
                if not fn:
                    continue
                name = fn.get("name") if isinstance(fn, dict) else getattr(fn, "name", None)
                args = fn.get("arguments") if isinstance(fn, dict) else getattr(fn, "arguments", None)
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except json.JSONDecodeError:
                        args = {}
                if name:
                    extracted.append((str(name), args if isinstance(args, dict) else {}))
            return extracted

        content = (
            message.get("content", "")
            if isinstance(message, dict)
            else getattr(message, "content", None)
        )
        if not content or not isinstance(content, str):
            return []

        candidates = re.findall(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", content, flags=re.DOTALL)
        if not candidates:
            candidates = re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", content, flags=re.DOTALL)
        if not candidates and content.strip().startswith("{") and content.strip().endswith("}"):
            candidates = [content.strip()]

        for block in candidates:
            try:
                parsed = json.loads(block)
            except json.JSONDecodeError:
                continue
            if isinstance(parsed, dict) and parsed.get("name") in known_tools:
                args = parsed.get("arguments", {})
                if isinstance(args, dict):
                    extracted.append((str(parsed["name"]), args))
        return extracted

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        temperature: float,
    ) -> ProviderReply:
        # Ollama mesaj formatı (ekstra dahili alanları temizle)
        clean_messages: list[dict[str, Any]] = []
        for m in messages:
            entry: dict[str, Any] = {"role": m["role"], "content": m.get("content", "")}
            if "tool_calls" in m:
                entry["tool_calls"] = m["tool_calls"]
            clean_messages.append(entry)

        response = self.client.chat(
            model=self.model,
            messages=clean_messages,
            tools=tools,
            options={"temperature": temperature},
            keep_alive="10m",
        )
        message = response.message if hasattr(response, "message") else response["message"]
        raw_content = (
            message.get("content", "")
            if isinstance(message, dict)
            else getattr(message, "content", None)
        )
        known = {t["function"]["name"] for t in tools if "function" in t}
        tool_calls = self._extract_tool_calls(message, known)
        return ProviderReply(
            content=(raw_content or "").strip(),
            tool_calls=tool_calls,
            provider_name=self.name,
        )


class GeminiProvider:
    """Google Gemini REST API (ücretsiz AI Studio katmanı uyumlu) sağlayıcısı."""

    API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"

    def __init__(
        self,
        api_key: str = GEMINI_API_KEY,
        model: str = GEMINI_MODEL,
        timeout: float = 30.0,
    ) -> None:
        self.api_key = api_key.strip()
        self.model = model
        self.timeout = timeout
        self.name = f"gemini:{model}"

    def check_connection(self) -> tuple[bool, str]:
        if not self.api_key:
            return False, "GEMINI_API_KEY tanımlı değil (.env dosyasına eklenebilir)."
        return True, f"Gemini hazır — aktif model: {self.model}"

    @staticmethod
    def _convert_tools(tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
        declarations: list[dict[str, Any]] = []
        for item in tools:
            fn = item.get("function", {})
            decl: dict[str, Any] = {
                "name": fn["name"],
                "description": fn.get("description", ""),
            }
            params = fn.get("parameters", {})
            if params.get("properties"):
                decl["parameters"] = params
            declarations.append(decl)
        return [{"functionDeclarations": declarations}] if declarations else []

    @staticmethod
    def _convert_messages(messages: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]:
        system_parts: list[str] = []
        contents: list[dict[str, Any]] = []

        for msg in messages:
            role = msg.get("role")
            if role == "system":
                if msg.get("content"):
                    system_parts.append(str(msg["content"]))
            elif role == "user":
                contents.append({"role": "user", "parts": [{"text": str(msg.get("content", ""))}]})
            elif role == "assistant":
                parts: list[dict[str, Any]] = []
                if msg.get("content"):
                    parts.append({"text": str(msg["content"])})
                for tc in msg.get("tool_calls", []):
                    fn = tc.get("function", {})
                    parts.append({"functionCall": {"name": fn["name"], "args": fn.get("arguments", {})}})
                if parts:
                    contents.append({"role": "model", "parts": parts})
            elif role == "tool":
                tool_name = str(msg.get("tool_name", "tool"))
                contents.append(
                    {
                        "role": "user",
                        "parts": [
                            {
                                "functionResponse": {
                                    "name": tool_name,
                                    "response": {"result": str(msg.get("content", ""))},
                                }
                            }
                        ],
                    }
                )

        return "\n\n".join(system_parts), contents

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        temperature: float,
    ) -> ProviderReply:
        if not self.api_key:
            raise RuntimeError("GEMINI_API_KEY tanımlı değil.")

        system_text, contents = self._convert_messages(messages)
        payload: dict[str, Any] = {
            "contents": contents,
            "generationConfig": {"temperature": temperature},
        }
        if system_text:
            payload["systemInstruction"] = {"parts": [{"text": system_text}]}
        gemini_tools = self._convert_tools(tools)
        if gemini_tools:
            payload["tools"] = gemini_tools

        url = f"{self.API_BASE}/{self.model}:generateContent"
        with httpx.Client(timeout=self.timeout) as http:
            resp = http.post(
                url,
                headers={"x-goog-api-key": self.api_key, "Content-Type": "application/json"},
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()

        candidates = data.get("candidates") or []
        if not candidates:
            return ProviderReply(content="", tool_calls=[], provider_name=self.name)

        parts = candidates[0].get("content", {}).get("parts", [])
        text_chunks: list[str] = []
        tool_calls: list[tuple[str, dict[str, Any]]] = []
        for part in parts:
            if "text" in part and part["text"]:
                text_chunks.append(str(part["text"]))
            elif "functionCall" in part:
                fc = part["functionCall"]
                tool_calls.append((str(fc["name"]), dict(fc.get("args") or {})))

        return ProviderReply(
            content="\n".join(text_chunks).strip(),
            tool_calls=tool_calls,
            provider_name=self.name,
        )


class HybridProvider:
    """Öncelikli sağlayıcı hata (429 kota / internet kesintisi) verirse otomatik yedeğe geçer."""

    def __init__(self, primary: LLMProvider, fallback: LLMProvider) -> None:
        self.primary = primary
        self.fallback = fallback
        self.name = f"hybrid({primary.name}->{fallback.name})"

    def check_connection(self) -> tuple[bool, str]:
        ok_p, msg_p = self.primary.check_connection()
        if ok_p:
            return True, f"{msg_p} (yedek: {self.fallback.name})"
        return self.fallback.check_connection()

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        temperature: float,
    ) -> ProviderReply:
        try:
            return self.primary.chat(messages, tools, temperature)
        except (httpx.HTTPError, RuntimeError, OSError):
            return self.fallback.chat(messages, tools, temperature)


def create_default_provider(
    provider_mode: str = LLM_PROVIDER,
    ollama_model: str = MODEL_NAME,
    ollama_host: str = OLLAMA_HOST,
    gemini_key: str = GEMINI_API_KEY,
    gemini_model: str = GEMINI_MODEL,
) -> LLMProvider:
    """Yapılandırmaya göre en uygun sağlayıcıyı (Ollama, Gemini veya Hibrit) oluşturur."""
    local = OllamaProvider(model=ollama_model, host=ollama_host)
    mode = (provider_mode or "auto").strip().lower()

    if mode == "ollama" or not gemini_key:
        return local

    cloud = GeminiProvider(api_key=gemini_key, model=gemini_model)
    if mode == "gemini":
        return cloud
    return HybridProvider(primary=cloud, fallback=local)
