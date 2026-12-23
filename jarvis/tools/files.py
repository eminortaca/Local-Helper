"""Dosya, klasör ve not işlemleri araçları."""

from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Any, Callable

from jarvis.config import normalize_turkish_key, resolve_path


def list_files(folder: str = "masaüstü") -> str:
    """Belirtilen klasördeki dosya ve alt klasörleri listeler."""
    target = resolve_path(folder)
    if not target.exists():
        return f"Hata: '{target}' klasörü bulunamadı."
    if not target.is_dir():
        return f"Hata: '{target}' bir klasör değil."

    try:
        entries = sorted(
            (
                p
                for p in target.iterdir()
                if p.name.lower() != "desktop.ini" and not p.name.startswith("~$")
            ),
            key=lambda p: (not p.is_dir(), p.name.lower()),
        )
    except PermissionError:
        return f"Hata: '{target}' klasörüne erişim izni yok."

    if not entries:
        return f"'{target}' klasörü boş."

    max_items = 40
    lines = [f"Klasör: {target} (Toplam {len(entries)} öğe)"]
    for item in entries[:max_items]:
        kind = "[KLASÖR]" if item.is_dir() else "[DOSYA] "
        lines.append(f"  {kind} {item.name}")
    if len(entries) > max_items:
        lines.append(f"  ... ve {len(entries) - max_items} öğe daha.")
    return "\n".join(lines)


def find_file(query: str, folder: str = "masaüstü") -> str:
    """Belirtilen klasörde (en fazla 3 seviye derine inerek) ada göre dosya veya klasör arar."""
    search_term = query.strip()
    if not search_term:
        return "Hata: Arama kelimesi boş olamaz."

    root = resolve_path(folder)
    if not root.exists() or not root.is_dir():
        return f"Hata: '{root}' geçerli bir klasör değil."

    needle = normalize_turkish_key(search_term)
    matches: list[Path] = []
    max_depth = 3
    max_results = 20

    def _walk(current: Path, depth: int) -> None:
        if depth > max_depth or len(matches) >= max_results:
            return
        try:
            for entry in current.iterdir():
                if len(matches) >= max_results:
                    return
                if needle in normalize_turkish_key(entry.name):
                    matches.append(entry)
                if entry.is_dir() and not entry.name.startswith("."):
                    _walk(entry, depth + 1)
        except PermissionError:
            return

    _walk(root, 0)

    if not matches:
        return f"'{root}' içinde '{search_term}' ile eşleşen dosya veya klasör bulunamadı."

    lines = [f"'{search_term}' için {len(matches)} sonuç bulundu:"]
    for match in matches:
        kind = "[KLASÖR]" if match.is_dir() else "[DOSYA]"
        lines.append(f"  {kind} {match}")
    return "\n".join(lines)


def move_file(source: str, destination: str) -> str:
    """Bir dosya veya klasörü hedef konuma taşır veya yeniden adlandırır."""
    src = resolve_path(source)
    dst = resolve_path(destination)

    if not src.exists():
        return f"Hata: Kaynak bulunamadı -> '{src}'"

    final_dst = dst / src.name if dst.exists() and dst.is_dir() else dst

    if final_dst.exists():
        return f"Hata: Hedef konumda zaten aynı isimde öğe var -> '{final_dst}'. Üzerine yazılmadı."
    if not final_dst.parent.exists():
        return f"Hata: Hedef klasör bulunamadı -> '{final_dst.parent}'"

    try:
        shutil.move(str(src), str(final_dst))
        return f"Başarılı: '{src}' -> '{final_dst}' konumuna taşındı."
    except OSError as exc:
        return f"Hata: Taşıma başarısız oldu ({exc})."


def copy_file(source: str, destination: str) -> str:
    """Bir dosya veya klasörü hedef konuma kopyalar (mevcut dosyanın üzerine yazmaz)."""
    src = resolve_path(source)
    dst = resolve_path(destination)

    if not src.exists():
        return f"Hata: Kaynak bulunamadı -> '{src}'"

    final_dst = dst / src.name if dst.exists() and dst.is_dir() else dst

    if final_dst.exists():
        return f"Hata: Hedef konumda zaten aynı isimde öğe var -> '{final_dst}'. Üzerine yazılmadı."
    if not final_dst.parent.exists():
        return f"Hata: Hedef klasör bulunamadı -> '{final_dst.parent}'"

    try:
        if src.is_dir():
            shutil.copytree(src, final_dst)
        else:
            shutil.copy2(src, final_dst)
        return f"Başarılı: '{src}' -> '{final_dst}' konumuna kopyalandı."
    except OSError as exc:
        return f"Hata: Kopyalama başarısız oldu ({exc})."


def create_folder(path: str) -> str:
    """Belirtilen konumda yeni bir klasör oluşturur."""
    target = resolve_path(path)
    if target.exists():
        return f"Bilgi: '{target}' zaten mevcut."
    try:
        target.mkdir(parents=True, exist_ok=True)
        return f"Başarılı: '{target}' klasörü oluşturuldu."
    except OSError as exc:
        return f"Hata: Klasör oluşturulamadı ({exc})."


def write_note(title: str, content: str, folder: str = "belgeler") -> str:
    """Belirtilen klasöre (varsayılan: Belgeler) hızlı bir .txt notu kaydeder."""
    safe_title = re.sub(r'[<>:"/\\|?*]+', "_", title.strip()) or "jarvis_notu"
    if not safe_title.lower().endswith(".txt"):
        safe_title += ".txt"

    target_dir = resolve_path(folder)
    target_dir.mkdir(parents=True, exist_ok=True)
    note_path = target_dir / safe_title

    try:
        note_path.write_text(content, encoding="utf-8")
        return f"Başarılı: Not kaydedildi -> '{note_path}'"
    except OSError as exc:
        return f"Hata: Not kaydedilemedi ({exc})."


TOOLS: dict[str, Callable[..., str]] = {
    "list_files": list_files,
    "find_file": find_file,
    "move_file": move_file,
    "copy_file": copy_file,
    "create_folder": create_folder,
    "write_note": write_note,
}

SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "Bir klasördeki dosya ve alt klasörleri listeler.",
            "parameters": {
                "type": "object",
                "properties": {
                    "folder": {
                        "type": "string",
                        "description": "Klasör adı veya yolu. Örnek: 'masaüstü', 'indirilenler', 'belgeler'.",
                    }
                },
                "required": ["folder"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "find_file",
            "description": "Bir klasör içinde ada göre dosya veya klasör arar.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Aranacak dosya veya klasör adından bir parça."},
                    "folder": {"type": "string", "description": "Arama yapılacak klasör. Örnek: 'masaüstü', 'belgeler'."},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "move_file",
            "description": "Bir dosya veya klasörü başka bir konuma taşır veya adını değiştirir.",
            "parameters": {
                "type": "object",
                "properties": {
                    "source": {"type": "string", "description": "Taşınacak dosya veya klasör yolu."},
                    "destination": {"type": "string", "description": "Hedef klasör veya yeni yol."},
                },
                "required": ["source", "destination"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "copy_file",
            "description": "Bir dosya veya klasörü hedef konuma kopyalar.",
            "parameters": {
                "type": "object",
                "properties": {
                    "source": {"type": "string", "description": "Kopyalanacak dosya veya klasör yolu."},
                    "destination": {"type": "string", "description": "Hedef klasör veya yeni yol."},
                },
                "required": ["source", "destination"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_folder",
            "description": "Yeni bir klasör oluşturur.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Oluşturulacak klasör yolu. Örnek: 'masaüstü/Projeler'."},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_note",
            "description": "Metin notu oluşturup .txt dosyası olarak kaydeder.",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "Notun başlığı / dosya adı."},
                    "content": {"type": "string", "description": "Notun içeriği."},
                    "folder": {"type": "string", "description": "Kaydedilecek klasör (varsayılan: 'belgeler')."},
                },
                "required": ["title", "content"],
            },
        },
    },
]
