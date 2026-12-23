"""2. Beyin (Kalıcı Hafıza) araçları — kaydet, ara, unut."""

from __future__ import annotations

from typing import Any, Callable

from jarvis.core import memory as memory_module


def remember_fact(fact: str, category: str = "genel") -> str:
    """Kullanıcı hakkında kalıcı olarak hatırlanması gereken bir bilgiyi SQLite hafızasına kaydeder."""
    try:
        item, created = memory_module.memory_store.add(fact, category=category)
    except ValueError as exc:
        return f"Hata: {exc}"

    if not created:
        return f"Bu bilgi zaten hafızada kayıtlı (#{item.id}): {item.content}"
    return f"Hafızaya kaydedildi (#{item.id} | {item.category}): {item.content}"


def recall_memories(query: str = "") -> str:
    """Kalıcı hafızadaki kayıtları arar veya sorgu boşsa hepsini listeler."""
    items = memory_module.memory_store.search(query, limit=20)
    if not items:
        if query.strip():
            return f"Hafızada '{query}' ile eşleşen bir kayıt bulunamadı."
        return "Kalıcı hafızada henüz kayıtlı bir bilgi yok."

    header = f"'{query}' için hafıza kayıtları:" if query.strip() else f"Kalıcı hafıza ({len(items)} kayıt):"
    lines = [header]
    for item in items:
        lines.append(f"  [#{item.id} | {item.category}] {item.content}")
    return "\n".join(lines)


def forget_memory(query: str) -> str:
    """Belirtilen ID (#3 gibi) veya anahtar kelimeyle eşleşen kalıcı hafıza kaydını siler."""
    if not query.strip():
        return "Hata: Silinecek hafıza ID'si veya anahtar kelime belirtilmedi."
    deleted = memory_module.memory_store.delete_matching(query)
    if not deleted:
        return f"Hafızada '{query}' ile eşleşen silinecek kayıt bulunamadı."
    lines = [f"Hafızadan {len(deleted)} kayıt silindi:"]
    for item in deleted:
        lines.append(f"  [#{item.id}] {item.content}")
    return "\n".join(lines)


TOOLS: dict[str, Callable[..., str]] = {
    "remember_fact": remember_fact,
    "recall_memories": recall_memories,
    "forget_memory": forget_memory,
}

SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "remember_fact",
            "description": "Kullanıcı hakkında kalıcı olarak hatırlanması gereken bir bilgiyi (isim, hedef, tercih, motivasyon, önemli tarih) uzun süreli hafızaya kaydeder.",
            "parameters": {
                "type": "object",
                "properties": {
                    "fact": {
                        "type": "string",
                        "description": "Hatırlanacak net ve kısa bilgi. Örnek: 'Kullanıcının adı Emin'.",
                    },
                    "category": {
                        "type": "string",
                        "description": "Kategori: profil, hedef, tercih, motivasyon, not veya genel.",
                    },
                },
                "required": ["fact"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "recall_memories",
            "description": "Kalıcı hafızada kayıtlı kullanıcı bilgilerini arar veya tümünü listeler.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Aranacak kelime (tümü için boş bırakılabilir)."},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "forget_memory",
            "description": "Kalıcı hafızadan bir kaydı ID numarası (#2 gibi) veya anahtar kelimeyle siler.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Silinecek kaydın ID numarası veya içinden bir kelime."},
                },
                "required": ["query"],
            },
        },
    },
]
