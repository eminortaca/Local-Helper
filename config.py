"""Jarvis temel yapılandırma ayarları ve yol/uygulama kısayolları."""

from __future__ import annotations

import os
from pathlib import Path

# Ollama ayarları (ileride başka modele geçmek için sadece MODEL_NAME değiştirilir)
MODEL_NAME = os.getenv("JARVIS_MODEL", "qwen2.5:3b")
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434")

# Ajan davranış sınırları (3B modelin hızlı ve odaklı kalması için)
MAX_HISTORY_MESSAGES = 12
MAX_AGENT_STEPS = 4
LLM_TEMPERATURE = 0.2

# Proje dizini ve işlem günlüğü (log) dosyası
PROJECT_DIR = Path(__file__).resolve().parent
LOG_FILE = PROJECT_DIR / "jarvis.log"

# Windows kullanıcı klasörleri
HOME_DIR = Path.home()
DESKTOP_DIR = HOME_DIR / "Desktop"
DOCUMENTS_DIR = HOME_DIR / "Documents"
DOWNLOADS_DIR = HOME_DIR / "Downloads"
PICTURES_DIR = HOME_DIR / "Pictures"
MUSIC_DIR = HOME_DIR / "Music"
VIDEOS_DIR = HOME_DIR / "Videos"

# Türkçe ve İngilizce klasör takma adları
# Model "masaüstü/rapor.pdf" gibi doğal bir yol gönderdiğinde gerçek Windows yoluna çevrilir.
FOLDER_ALIASES: dict[str, Path] = {
    "masaüstü": DESKTOP_DIR,
    "masaustu": DESKTOP_DIR,
    "desktop": DESKTOP_DIR,
    "belgeler": DOCUMENTS_DIR,
    "belgelerim": DOCUMENTS_DIR,
    "documents": DOCUMENTS_DIR,
    "indirilenler": DOWNLOADS_DIR,
    "downloads": DOWNLOADS_DIR,
    "resimler": PICTURES_DIR,
    "pictures": PICTURES_DIR,
    "müzik": MUSIC_DIR,
    "muzik": MUSIC_DIR,
    "music": MUSIC_DIR,
    "videolar": VIDEOS_DIR,
    "videos": VIDEOS_DIR,
    "ev": HOME_DIR,
    "kullanıcı": HOME_DIR,
    "kullanici": HOME_DIR,
    "home": HOME_DIR,
}

# Bilinen Windows uygulamaları ve çalıştırma karşılıkları
APP_ALIASES: dict[str, list[str]] = {
    "chrome": ["chrome", r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"],
    "google chrome": ["chrome", r"C:\Program Files\Google\Chrome\Application\chrome.exe"],
    "edge": ["msedge", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"],
    "microsoft edge": ["msedge", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"],
    "not defteri": ["notepad"],
    "notepad": ["notepad"],
    "hesap makinesi": ["calc"],
    "calculator": ["calc"],
    "calc": ["calc"],
    "dosya gezgini": ["explorer"],
    "gezgin": ["explorer"],
    "explorer": ["explorer"],
    "paint": ["mspaint"],
    "çizim": ["mspaint"],
    "cmd": ["cmd"],
    "komut istemi": ["cmd"],
    "powershell": ["powershell"],
    "terminal": ["wt", "powershell"],
    "vscode": ["code"],
    "vs code": ["code"],
    "visual studio code": ["code"],
    "görev yöneticisi": ["taskmgr"],
    "gorev yoneticisi": ["taskmgr"],
    "task manager": ["taskmgr"],
    "ayarlar": ["ms-settings:"],
    "settings": ["ms-settings:"],
    "spotify": ["spotify"],
    "word": ["winword"],
    "excel": ["excel"],
    "powerpoint": ["powerpnt"],
}

# Değişiklik/taşıma işlemlerinde korunan kritik sistem dizinleri
PROTECTED_DIRS: tuple[Path, ...] = (
    Path(r"C:\Windows"),
    Path(r"C:\Program Files"),
    Path(r"C:\Program Files (x86)"),
    Path(r"C:\ProgramData"),
)


def normalize_turkish_key(text: str) -> str:
    """Türkçe büyük/küçük harf farklarını tutarlı biçimde küçültür."""
    return (
        text.strip()
        .replace("İ", "i")
        .replace("I", "ı")
        .lower()
    )


def resolve_path(raw_path: str) -> Path:
    """
    Doğal dildeki klasör adlarını (örn. 'masaüstü/not.txt') gerçek Windows yoluna çevirir.
    """
    cleaned = raw_path.strip().strip('"').strip("'")
    if not cleaned:
        return DESKTOP_DIR

    # ~ ile başlayan yolları kullanıcı dizinine genişlet
    if cleaned.startswith("~"):
        return Path(cleaned).expanduser().resolve()

    # Ayırıcıları standartlaştırıp ilk parçanın takma ad olup olmadığına bak
    unified = cleaned.replace("\\", "/")
    parts = [p for p in unified.split("/") if p]
    if parts:
        first_key = normalize_turkish_key(parts[0])
        if first_key in FOLDER_ALIASES:
            base = FOLDER_ALIASES[first_key]
            return (base.joinpath(*parts[1:])).resolve()

    # Doğrudan tam yol veya proje göreceli yolu
    candidate = Path(cleaned)
    if candidate.is_absolute():
        return candidate.resolve()

    # Göreceli bir dosya adı verildiyse önce Masaüstünde var mı diye kontrol et
    desktop_candidate = DESKTOP_DIR / candidate
    if desktop_candidate.exists():
        return desktop_candidate.resolve()

    return (Path.cwd() / candidate).resolve()
