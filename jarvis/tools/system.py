"""Uygulama açma, web sitesi açma ve sistem bilgisi araçları."""

from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
import webbrowser
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from jarvis.config import APP_ALIASES, normalize_turkish_key, resolve_path


def open_app(app_name: str) -> str:
    """Bilinen bir Windows uygulamasını başlatır."""
    raw = app_name.strip()
    if not raw:
        return "Hata: Uygulama adı belirtilmedi."

    key = normalize_turkish_key(raw)
    candidates = APP_ALIASES.get(key, [raw])

    for candidate in candidates:
        if candidate.endswith(":"):
            try:
                os.startfile(candidate)  # type: ignore[attr-defined]
                return f"Başarılı: '{raw}' açıldı."
            except OSError:
                continue

        if os.path.isabs(candidate) and Path(candidate).exists():
            try:
                subprocess.Popen([candidate], close_fds=True)
                return f"Başarılı: '{raw}' açıldı."
            except OSError:
                continue

        exe_path = shutil.which(candidate)
        if exe_path:
            try:
                subprocess.Popen([exe_path], close_fds=True)
                return f"Başarılı: '{raw}' açıldı."
            except OSError:
                continue

    if re.fullmatch(r"[A-Za-z0-9._ -]+", raw):
        try:
            os.startfile(raw)  # type: ignore[attr-defined]
            return f"Başarılı: '{raw}' açıldı."
        except OSError:
            pass

    return f"Hata: '{raw}' uygulaması sistemde bulunamadı. Uygulamanın kurulu olduğundan emin ol."


def open_url(url: str) -> str:
    """Varsayılan tarayıcıda bir web adresi açar."""
    cleaned = url.strip()
    if not cleaned:
        return "Hata: URL boş olamaz."
    if "://" not in cleaned:
        cleaned = "https://" + cleaned
    try:
        webbrowser.open(cleaned)
        return f"Başarılı: '{cleaned}' tarayıcıda açıldı."
    except Exception as exc:  # noqa: BLE001
        return f"Hata: URL açılamadı ({exc})."


def open_path(path: str) -> str:
    """Bir dosya veya klasörü Windows'un varsayılan uygulamasıyla açar."""
    target = resolve_path(path)
    if not target.exists():
        return f"Hata: '{target}' bulunamadı."
    try:
        os.startfile(str(target))  # type: ignore[attr-defined]
        return f"Başarılı: '{target}' açıldı."
    except OSError as exc:
        return f"Hata: '{target}' açılamadı ({exc})."


def get_system_info() -> str:
    """Güncel tarih/saat, işletim sistemi ve C: diski doluluk bilgisini döner."""
    now = datetime.now()
    usage = shutil.disk_usage("C:\\")
    gb = 1024 ** 3
    total_gb = usage.total / gb
    free_gb = usage.free / gb
    used_pct = (usage.used / usage.total) * 100
    return (
        f"Tarih: {now.strftime('%d.%m.%Y')}\n"
        f"Saat: {now.strftime('%H:%M:%S')}\n"
        f"İşletim Sistemi: {platform.system()} {platform.release()} ({platform.machine()})\n"
        f"C: Diski: {free_gb:.1f} GB boş alan / {total_gb:.1f} GB toplam alan (%{used_pct:.0f} dolu)"
    )


TOOLS: dict[str, Callable[..., str]] = {
    "open_app": open_app,
    "open_url": open_url,
    "open_path": open_path,
    "get_system_info": get_system_info,
}

SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "open_app",
            "description": "Bilgisayardaki bir uygulamayı açar (ör. chrome, hesap makinesi, not defteri, spotify, vscode, dosya gezgini).",
            "parameters": {
                "type": "object",
                "properties": {
                    "app_name": {"type": "string", "description": "Açılacak uygulamanın adı."},
                },
                "required": ["app_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_url",
            "description": "Varsayılan web tarayıcısında bir internet sitesi açar.",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "Açılacak web adresi. Örnek: 'https://youtube.com'."},
                },
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_path",
            "description": "Bilgisayardaki bir dosyayı veya klasörü açar.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Açılacak dosya veya klasör yolu. Örnek: 'indirilenler'."},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_system_info",
            "description": "Güncel tarih, saat, işletim sistemi ve C: diski doluluk bilgisini getirir.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]
