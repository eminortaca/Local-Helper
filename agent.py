"""
Jarvis'in "beyni" — Ollama (qwen2.5:3b) tabanlı Tool Calling ajan döngüsü.

Bu modül arayüzden (CLI, Masaüstü GUI veya Ses) tamamen bağımsızdır.
Akıllı Sessiz Mod sayesinde:
- Uygulama açma, site açma, dosya taşıma/kopyalama gibi aksiyonlar başarıyla
  tamamlandığında kullanıcıyı gereksiz metin cevaplarıyla bölmez (sessizce yapar).
- Yalnızca bilgi gerektiren sorularda, dosya listelerinde, sohbet sorularında
  veya hata durumlarında yanıt gösterir.
"""

from __future__ import annotations

import inspect
import json
import re
from dataclasses import dataclass, field
from typing import Any, Callable

import ollama

from config import (
    LLM_TEMPERATURE,
    MAX_AGENT_STEPS,
    MAX_HISTORY_MESSAGES,
    MODEL_NAME,
    OLLAMA_HOST,
)
from safety import (
    format_confirmation_prompt,
    log_action,
    requires_confirmation,
    validate_tool_call,
)
from tools import TOOL_REGISTRY, TOOL_SCHEMAS

SYSTEM_PROMPT = """Sen Jarvis'sin; kullanıcının Windows bilgisayarında yerel olarak çalışan kişisel masaüstü asistanısın.

Kurallar:
1. Her zaman kısa, anlaşılır ve doğal Türkçe ile cevap ver.
2. Kullanıcı bilgisayarda bir işlem yapılmasını isterse (dosya listeleme, arama, taşıma, kopyalama, klasör oluşturma, uygulama veya site açma, not alma, sistem bilgisi) mutlaka uygun aracı çağır.
3. Bir aracı gerçekten çalıştırmadan "yaptım" veya "açtım" deme; sonucu aracın çıktısına göre bildir.
4. Dosya yollarında kullanıcı "masaüstü", "belgeler", "indirilenler" gibi klasörler söylerse bunları doğrudan parametre olarak kullanabilirsin (ör. "masaüstü/rapor.pdf").
5. Normal sohbet veya bilgi sorularında araç çağırmadan kısa ve net yanıt ver.
"""

# Başarıyla tamamlandığında ekstra metin cevabı gerektirmeyen "sessiz aksiyon" araçları
SILENT_ACTION_TOOLS: set[str] = {
    "open_app",
    "open_url",
    "open_path",
    "move_file",
    "copy_file",
    "create_folder",
    "write_note",
}

# Çıktısı zaten temiz ve okunaklı olan araçlar (3B modeli tekrar yazdırmak yerine anında gösterilir)
DIRECT_DISPLAY_TOOLS: set[str] = {
    "list_files",
    "find_file",
    "get_system_info",
}

# Callback tipleri (UI bağımsızlığı için)
ConfirmCallback = Callable[[str, dict[str, Any], str], bool]
ToolEventCallback = Callable[[str, dict[str, Any], str, str], None]


@dataclass
class AgentResponse:
    """Ajanın tek bir kullanıcı komutuna ürettiği yapılandırılmış yanıt."""

    text: str
    should_display: bool
    status: str = "ok"  # "ok" | "silent_ok" | "cancelled" | "error" | "blocked"
    tools_used: list[str] = field(default_factory=list)


class JarvisAgent:
    """Konuşma geçmişini yöneten ve Ollama üzerinden araç çağıran ajan sınıfı."""

    def __init__(self, model: str = MODEL_NAME, host: str = OLLAMA_HOST) -> None:
        self.model = model
        self.host = host
        self.client = ollama.Client(host=host)
        self.history: list[dict[str, Any]] = []

    def reset_history(self) -> None:
        """Sohbet geçmişini temizler."""
        self.history.clear()

    def check_connection(self) -> tuple[bool, str]:
        """Ollama servisinin ayakta olduğunu ve seçili modelin yüklü olduğunu doğrular."""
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

    def _trim_history(self) -> None:
        """Geçmişi son N mesajla sınırlar (küçük modellerde hız ve odak için önemlidir)."""
        if len(self.history) > MAX_HISTORY_MESSAGES:
            trimmed = self.history[-MAX_HISTORY_MESSAGES:]
            while trimmed and trimmed[0].get("role") == "tool":
                trimmed.pop(0)
            self.history = trimmed

    @staticmethod
    def _extract_tool_calls(message: Any) -> list[tuple[str, dict[str, Any]]]:
        """
        Ollama yanıtından araç çağrılarını çıkarır.
        Küçük 3B modeller bazen araç çağrısını düz metin JSON olarak yazabildiği için
        yedek bir ayrıştırıcı (fallback parser) da içerir.
        """
        extracted: list[tuple[str, dict[str, Any]]] = []

        raw_calls = getattr(message, "tool_calls", None)
        if raw_calls is None and isinstance(message, dict):
            raw_calls = message.get("tool_calls")

        if raw_calls:
            for tc in raw_calls:
                fn = getattr(tc, "function", None) if not isinstance(tc, dict) else tc.get("function")
                if not fn:
                    continue
                name = getattr(fn, "name", None) if not isinstance(fn, dict) else fn.get("name")
                args = getattr(fn, "arguments", None) if not isinstance(fn, dict) else fn.get("arguments")
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except json.JSONDecodeError:
                        args = {}
                if name:
                    extracted.append((str(name), args if isinstance(args, dict) else {}))
            return extracted

        content = getattr(message, "content", None)
        if content is None and isinstance(message, dict):
            content = message.get("content", "")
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
            if isinstance(parsed, dict) and parsed.get("name") in TOOL_REGISTRY:
                args = parsed.get("arguments", {})
                if isinstance(args, dict):
                    extracted.append((str(parsed["name"]), args))

        return extracted

    @staticmethod
    def _execute_tool(
        name: str,
        args: dict[str, Any],
        confirm_callback: ConfirmCallback | None,
    ) -> tuple[str, str]:
        """Tek bir aracı güvenlik kontrollerinden geçirip çalıştırır."""
        func = TOOL_REGISTRY.get(name)
        if func is None:
            result = f"Hata: '{name}' adlı bir araç tanımlı değil."
            log_action(name, args, "error", result)
            return "error", result

        is_safe, reason = validate_tool_call(name, args)
        if not is_safe:
            log_action(name, args, "blocked", reason)
            return "blocked", reason

        if requires_confirmation(name) and confirm_callback is not None:
            prompt_text = format_confirmation_prompt(name, args)
            approved = confirm_callback(name, args, prompt_text)
            if not approved:
                result = "Kullanıcı bu işlemi onaylamadı ve iptal etti."
                log_action(name, args, "cancelled", result)
                return "cancelled", result

        sig = inspect.signature(func)
        valid_params = set(sig.parameters.keys())
        filtered_args = {k: v for k, v in args.items() if k in valid_params}

        try:
            result = func(**filtered_args)
            status = "error" if result.startswith("Hata:") else "ok"
        except TypeError as exc:
            result = f"Hata: '{name}' aracı için eksik veya hatalı parametre ({exc})."
            status = "error"
        except Exception as exc:  # noqa: BLE001
            result = f"Hata: '{name}' çalışırken beklenmeyen sorun oluştu ({exc})."
            status = "error"

        log_action(name, filtered_args, status, result)
        return status, result

    def handle_message_structured(
        self,
        user_text: str,
        confirm_callback: ConfirmCallback | None = None,
        on_tool_event: ToolEventCallback | None = None,
        silent_mode: bool = True,
    ) -> AgentResponse:
        """
        Kullanıcı mesajını işler ve arayüzün cevap gösterip göstermeyeceğini belirten
        AgentResponse döner.
        """
        self.history.append({"role": "user", "content": user_text})
        self._trim_history()
        tools_used: list[str] = []

        for _step in range(MAX_AGENT_STEPS):
            messages = [{"role": "system", "content": SYSTEM_PROMPT}, *self.history]
            response = self.client.chat(
                model=self.model,
                messages=messages,
                tools=TOOL_SCHEMAS,
                options={"temperature": LLM_TEMPERATURE},
                keep_alive="10m",
            )
            message = response.message if hasattr(response, "message") else response["message"]
            content = (getattr(message, "content", None) or "").strip()
            tool_calls = self._extract_tool_calls(message)

            # Araç çağrılmadı -> kullanıcıya gösterilmesi gereken normal cevap
            if not tool_calls:
                final_reply = content or "Anlaşıldı."
                self.history.append({"role": "assistant", "content": final_reply})
                self._trim_history()
                return AgentResponse(
                    text=final_reply,
                    should_display=True,
                    status="ok",
                    tools_used=tools_used,
                )

            self.history.append(
                {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {"function": {"name": name, "arguments": args}}
                        for name, args in tool_calls
                    ],
                }
            )

            step_results: list[tuple[str, str, str]] = []
            for name, args in tool_calls:
                tools_used.append(name)
                status, result = self._execute_tool(name, args, confirm_callback)
                step_results.append((name, status, result))
                if on_tool_event is not None:
                    on_tool_event(name, args, status, result)
                self.history.append({"role": "tool", "content": result})

            if silent_mode:
                # 1) Tüm çağrılar kullanıcı tarafından iptal edildiyse sessizce bitir
                if all(st == "cancelled" for _, st, _ in step_results):
                    self.history.append({"role": "assistant", "content": "İşlem iptal edildi."})
                    self._trim_history()
                    return AgentResponse(
                        text="",
                        should_display=False,
                        status="cancelled",
                        tools_used=tools_used,
                    )

                # 2) Güvenlik engeli veya hata varsa doğrudan temiz hata mesajı göster
                failed = [(n, st, res) for n, st, res in step_results if st in {"error", "blocked"}]
                if failed:
                    error_text = "\n".join(res for _, _, res in failed)
                    self.history.append({"role": "assistant", "content": error_text})
                    self._trim_history()
                    return AgentResponse(
                        text=error_text,
                        should_display=True,
                        status=failed[0][1],
                        tools_used=tools_used,
                    )

                # 3) Yalnızca sessiz aksiyon araçları başarıyla çalıştıysa -> CEVAP GÖSTERME!
                if all(n in SILENT_ACTION_TOOLS and st == "ok" for n, st, _ in step_results):
                    summary = " | ".join(res for _, _, res in step_results)
                    self.history.append({"role": "assistant", "content": summary})
                    self._trim_history()
                    return AgentResponse(
                        text="",
                        should_display=False,
                        status="silent_ok",
                        tools_used=tools_used,
                    )

                # 4) Çıktısı doğrudan temiz olan bilgi araçları (list_files, find_file, get_system_info)
                if all(n in DIRECT_DISPLAY_TOOLS and st == "ok" for n, st, _ in step_results):
                    direct_text = "\n\n".join(res for _, _, res in step_results)
                    self.history.append({"role": "assistant", "content": direct_text})
                    self._trim_history()
                    return AgentResponse(
                        text=direct_text,
                        should_display=True,
                        status="ok",
                        tools_used=tools_used,
                    )

        fallback = "İşlem maksimum adım sayısına ulaştı; son durumu kontrol edebilirsin."
        self.history.append({"role": "assistant", "content": fallback})
        return AgentResponse(
            text=fallback,
            should_display=True,
            status="error",
            tools_used=tools_used,
        )

    def handle_message(
        self,
        user_text: str,
        confirm_callback: ConfirmCallback | None = None,
        on_tool_event: ToolEventCallback | None = None,
    ) -> str:
        """Terminal (CLI) uyumluluğu için metin dönen yardımcı metot."""
        resp = self.handle_message_structured(
            user_text=user_text,
            confirm_callback=confirm_callback,
            on_tool_event=on_tool_event,
            silent_mode=False,
        )
        return resp.text
