"""
Jarvis'in "elleri" — Windows üzerinde gerçek işlemler yapan araçlar.

Her araç:
1. Sade Python fonksiyonu olarak yazılır ve sonuç olarak modelin anlayacağı kısa bir metin döner.
2. TOOL_SCHEMAS listesinde JSON şemasıyla Ollama'ya tanıtılır.
3. TOOL_REGISTRY sözlüğünde ada göre eşlenir.
"""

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

from config import APP_ALIASES, normalize_turkish_key, resolve_path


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

    # Hedef mevcut bir klasörse dosyayı o klasörün içine yerleştir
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


def open_app(app_name: str) -> str:
    """Bilinen bir Windows uygulamasını başlatır."""
    raw = app_name.strip()
    if not raw:
        return "Hata: Uygulama adı belirtilmedi."

    key = normalize_turkish_key(raw)
    candidates = APP_ALIASES.get(key, [raw])

    for candidate in candidates:
        # Windows URI protokolleri (ör. ms-settings:)
        if candidate.endswith(":"):
            try:
                os.startfile(candidate)  # type: ignore[attr-defined]
                return f"Başarılı: '{raw}' açıldı."
            except OSError:
                continue

        # Tam exe yolu verilmişse doğrudan başlat
        if os.path.isabs(candidate) and Path(candidate).exists():
            try:
                subprocess.Popen([candidate], close_fds=True)
                return f"Başarılı: '{raw}' açıldı."
            except OSError:
                continue

        # PATH içinde bulunan çalıştırılabilir dosya
        exe_path = shutil.which(candidate)
        if exe_path:
            try:
                subprocess.Popen([exe_path], close_fds=True)
                return f"Başarılı: '{raw}' açıldı."
            except OSError:
                continue

    # Son çare: Windows'un uygulama kayıt defteri (App Paths) üzerinden açmayı dene
    # Yalnızca basit uygulama adlarına izin ver (komut enjeksiyonunu önlemek için)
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


# Ad -> Python fonksiyonu eşlemesi
TOOL_REGISTRY: dict[str, Callable[..., str]] = {
    "list_files": list_files,
    "find_file": find_file,
    "move_file": move_file,
    "copy_file": copy_file,
    "create_folder": create_folder,
    "open_app": open_app,
    "open_url": open_url,
    "open_path": open_path,
    "write_note": write_note,
    "get_system_info": get_system_info,
}


# Ollama Tool Calling JSON Şemaları (3B modelin doğru seçebilmesi için kısa ve net tutulmuştur)
TOOL_SCHEMAS: list[dict[str, Any]] = [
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
                        "description": "Klasör adı veya yolu. Örnek: 'masaüstü', 'indirilenler', 'belgeler' veya tam yol.",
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
                    "query": {
                        "type": "string",
                        "description": "Aranacak dosya veya klasör adından bir parça.",
                    },
                    "folder": {
                        "type": "string",
                        "description": "Arama yapılacak klasör. Örnek: 'masaüstü', 'belgeler', 'indirilenler'.",
                    },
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
                    "source": {
                        "type": "string",
                        "description": "Taşınacak dosya veya klasör yolu. Örnek: 'masaüstü/rapor.pdf'.",
                    },
                    "destination": {
                        "type": "string",
                        "description": "Hedef klasör veya yeni yol. Örnek: 'belgeler' veya 'belgeler/yeni_ad.pdf'.",
                    },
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
                    "source": {
                        "type": "string",
                        "description": "Kopyalanacak dosya veya klasör yolu.",
                    },
                    "destination": {
                        "type": "string",
                        "description": "Hedef klasör veya yeni yol.",
                    },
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
                    "path": {
                        "type": "string",
                        "description": "Oluşturulacak klasör yolu. Örnek: 'masaüstü/Projeler'.",
                    }
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_app",
            "description": "Bilgisayardaki bir uygulamayı açar (ör. chrome, hesap makinesi, not defteri, spotify, vscode, dosya gezgini).",
            "parameters": {
                "type": "object",
                "properties": {
                    "app_name": {
                        "type": "string",
                        "description": "Açılacak uygulamanın adı.",
                    }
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
                    "url": {
                        "type": "string",
                        "description": "Açılacak web adresi. Örnek: 'https://youtube.com'.",
                    }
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
                    "path": {
                        "type": "string",
                        "description": "Açılacak dosya veya klasör yolu. Örnek: 'indirilenler' veya 'masaüstü/not.txt'.",
                    }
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
                    "title": {
                        "type": "string",
                        "description": "Notun başlığı / dosya adı.",
                    },
                    "content": {
                        "type": "string",
                        "description": "Notun içeriği.",
                    },
                    "folder": {
                        "type": "string",
                        "description": "Kaydedilecek klasör (varsayılan: 'belgeler').",
                    },
                },
                "required": ["title", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_system_info",
            "description": "Güncel tarih, saat, işletim sistemi ve C: diski doluluk bilgisini getirir.",
            "parameters": {
                "type": "object",
                "properties": {},
            },
        },
    },
]
