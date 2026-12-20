"""
Jarvis güvenlik katmanı (Guardrails).

Bir yapay zeka ajanına bilgisayarda yetki verirken üç temel kural uygulanır:
1. Kritik sistem klasörlerinde değişiklik engellenir.
2. Dosya sistemini değiştiren işlemlerde kullanıcıdan açık onay istenir.
3. Çalıştırılan her araç log dosyasına kaydedilir (denetlenebilirlik).
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from config import LOG_FILE, PROTECTED_DIRS, resolve_path

# Çalıştırılmadan önce kullanıcıdan [E/h] onayı gerektiren araçlar
CONFIRMATION_REQUIRED_TOOLS: set[str] = {
    "move_file",
    "copy_file",
    "create_folder",
    "write_note",
}

# Yol doğrulaması yapılacak argüman adları
PATH_ARG_NAMES: tuple[str, ...] = ("source", "destination", "path", "folder")


def is_protected_path(path: Path) -> bool:
    """Verilen yolun korunan Windows sistem dizinlerinden biri içinde olup olmadığını kontrol eder."""
    try:
        resolved = path.resolve()
    except OSError:
        resolved = path

    for protected in PROTECTED_DIRS:
        try:
            resolved.relative_to(protected.resolve())
            return True
        except ValueError:
            continue
    return False


def requires_confirmation(tool_name: str) -> bool:
    """Araç çalıştırılmadan önce kullanıcı onayı gerekip gerekmediğini döner."""
    return tool_name in CONFIRMATION_REQUIRED_TOOLS


def validate_tool_call(tool_name: str, args: dict[str, Any]) -> tuple[bool, str]:
    """
    Araç çağrısı çalışmadan önce temel güvenlik kontrollerini yapar.
    Dönüş: (güvenli_mi, açıklama_mesajı)
    """
    if tool_name in CONFIRMATION_REQUIRED_TOOLS:
        for key in PATH_ARG_NAMES:
            raw_val = args.get(key)
            if isinstance(raw_val, str) and raw_val.strip():
                target_path = resolve_path(raw_val)
                if is_protected_path(target_path):
                    return (
                        False,
                        f"Güvenlik engeli: '{target_path}' sistem dizini içinde olduğu için işlem reddedildi.",
                    )

    if tool_name == "open_url":
        url = str(args.get("url", "")).strip()
        if not url:
            return False, "Geçersiz URL: boş adres açılamaz."
        lowered = url.lower()
        if "://" in lowered and not (lowered.startswith("http://") or lowered.startswith("https://")):
            return False, "Güvenlik engeli: yalnızca http:// veya https:// adresleri açılabilir."

    return True, "OK"


def format_confirmation_prompt(tool_name: str, args: dict[str, Any]) -> str:
    """Kullanıcıya gösterilecek okunaklı onay metnini üretir."""
    if tool_name == "move_file":
        src = resolve_path(str(args.get("source", "")))
        dst = resolve_path(str(args.get("destination", "")))
        return f"Taşıma işlemi: '{src}' -> '{dst}'"
    if tool_name == "copy_file":
        src = resolve_path(str(args.get("source", "")))
        dst = resolve_path(str(args.get("destination", "")))
        return f"Kopyalama işlemi: '{src}' -> '{dst}'"
    if tool_name == "create_folder":
        target = resolve_path(str(args.get("path", "")))
        return f"Yeni klasör oluşturma: '{target}'"
    if tool_name == "write_note":
        title = str(args.get("title", "not"))
        folder = resolve_path(str(args.get("folder", "belgeler")))
        return f"Not kaydetme: '{folder / (title + '.txt')}'"
    return f"Araç çağrısı: {tool_name}({args})"


def log_action(tool_name: str, args: dict[str, Any], status: str, summary: str) -> None:
    """Yapılan her araç çağrısını tarih-saat ile jarvis.log dosyasına ekler."""
    record = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "tool": tool_name,
        "args": args,
        "status": status,
        "summary": summary[:300],
    }
    try:
        with LOG_FILE.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError:
        pass
