"""
Jarvis'in "beyni" — Sağlayıcıdan bağımsız (Gemini / Ollama / Hibrit) Tool Calling ajan döngüsü.

Arayüzden (Masaüstü GUI, CLI veya ileride Ses) tamamen bağımsızdır.
"""

from __future__ import annotations

import inspect
from dataclasses import dataclass, field
from typing import Any, Callable

from jarvis.config import (
    LLM_TEMPERATURE,
    MAX_AGENT_STEPS,
    MAX_HISTORY_MESSAGES,
    MODEL_NAME,
    OLLAMA_HOST,
)
from jarvis.core import memory as memory_module
from jarvis.core.providers import LLMProvider, create_default_provider
from jarvis.core.safety import (
    format_confirmation_prompt,
    log_action,
    requires_confirmation,
    validate_tool_call,
)
from jarvis.tools import TOOL_REGISTRY, TOOL_SCHEMAS

SYSTEM_PROMPT = """Sen Jarvis'sin; kullanıcının Windows bilgisayarında yerel olarak çalışan kişisel masaüstü asistanısın.

Kurallar:
1. Her zaman kısa, anlaşılır ve doğal Türkçe ile cevap ver.
2. Kullanıcı bilgisayarda bir işlem yapılmasını isterse (dosya listeleme, arama, taşıma, kopyalama, klasör oluşturma, uygulama veya site açma, not alma, sistem bilgisi) mutlaka uygun aracı çağır.
3. Bir aracı gerçekten çalıştırmadan "yaptım" veya "açtım" deme; sonucu aracın çıktısına göre bildir.
4. Dosya yollarında kullanıcı "masaüstü", "belgeler", "indirilenler" gibi klasörler söylerse bunları doğrudan parametre olarak kullanabilirsin (ör. "masaüstü/rapor.pdf").
5. Normal sohbet veya bilgi sorularında araç çağırmadan kısa ve net yanıt ver.
6. Kullanıcı "bunu aklında tut", "unutma", "hatırla" derse veya kendisi, hedefleri, tercihleri hakkında kalıcı bir bilgi verirse remember_fact aracını çağır. Kayıtlı bilgilerini sorarsa recall_memories, silmeni isterse forget_memory aracını kullan.
"""

# Başarılı olunca ekstra cevap metni göstermeyen "sessiz aksiyon" araçları
SILENT_ACTION_TOOLS: set[str] = {
    "open_app",
    "open_url",
    "open_path",
    "move_file",
    "copy_file",
    "create_folder",
    "write_note",
}

# Çıktısı doğrudan temiz ve okunaklı olan araçlar (anında gösterilir)
DIRECT_DISPLAY_TOOLS: set[str] = {
    "list_files",
    "find_file",
    "get_system_info",
    "remember_fact",
    "recall_memories",
    "forget_memory",
}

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
    """Konuşma geçmişini yöneten ve seçili LLM sağlayıcısı üzerinden araç çağıran ajan."""

    def __init__(
        self,
        model: str = MODEL_NAME,
        host: str = OLLAMA_HOST,
        provider: LLMProvider | None = None,
    ) -> None:
        self.model = model
        self.host = host
        self.provider: LLMProvider = provider or create_default_provider(
            ollama_model=model,
            ollama_host=host,
        )
        self.history: list[dict[str, Any]] = []

    def reset_history(self) -> None:
        """Sohbet geçmişini temizler (kalıcı hafızaya dokunmaz)."""
        self.history.clear()

    def check_connection(self) -> tuple[bool, str]:
        """Aktif LLM sağlayıcısının hazır olduğunu doğrular."""
        return self.provider.check_connection()

    def _trim_history(self) -> None:
        if len(self.history) > MAX_HISTORY_MESSAGES:
            trimmed = self.history[-MAX_HISTORY_MESSAGES:]
            while trimmed and trimmed[0].get("role") == "tool":
                trimmed.pop(0)
            self.history = trimmed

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
        """Kullanıcı mesajını işler ve yapılandırılmış AgentResponse döner."""
        self.history.append({"role": "user", "content": user_text})
        self._trim_history()
        tools_used: list[str] = []

        for _step in range(MAX_AGENT_STEPS):
            memory_block = memory_module.memory_store.format_for_prompt(limit=15)
            system_content = f"{SYSTEM_PROMPT}\n\n{memory_block}" if memory_block else SYSTEM_PROMPT
            messages = [{"role": "system", "content": system_content}, *self.history]

            reply = self.provider.chat(
                messages=messages,
                tools=TOOL_SCHEMAS,
                temperature=LLM_TEMPERATURE,
            )

            if not reply.tool_calls:
                final_reply = reply.content or "Anlaşıldı."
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
                        for name, args in reply.tool_calls
                    ],
                }
            )

            step_results: list[tuple[str, str, str]] = []
            for name, args in reply.tool_calls:
                tools_used.append(name)
                status, result = self._execute_tool(name, args, confirm_callback)
                step_results.append((name, status, result))
                if on_tool_event is not None:
                    on_tool_event(name, args, status, result)
                self.history.append({"role": "tool", "tool_name": name, "content": result})

            if silent_mode:
                if all(st == "cancelled" for _, st, _ in step_results):
                    self.history.append({"role": "assistant", "content": "İşlem iptal edildi."})
                    self._trim_history()
                    return AgentResponse(text="", should_display=False, status="cancelled", tools_used=tools_used)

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

                if all(n in SILENT_ACTION_TOOLS and st == "ok" for n, st, _ in step_results):
                    summary = " | ".join(res for _, _, res in step_results)
                    self.history.append({"role": "assistant", "content": summary})
                    self._trim_history()
                    return AgentResponse(text="", should_display=False, status="silent_ok", tools_used=tools_used)

                if all(n in DIRECT_DISPLAY_TOOLS and st == "ok" for n, st, _ in step_results):
                    direct_text = "\n\n".join(res for _, _, res in step_results)
                    self.history.append({"role": "assistant", "content": direct_text})
                    self._trim_history()
                    return AgentResponse(text=direct_text, should_display=True, status="ok", tools_used=tools_used)

        fallback = "İşlem maksimum adım sayısına ulaştı; son durumu kontrol edebilirsin."
        self.history.append({"role": "assistant", "content": fallback})
        return AgentResponse(text=fallback, should_display=True, status="error", tools_used=tools_used)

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
