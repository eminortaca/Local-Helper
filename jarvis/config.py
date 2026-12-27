"""Jarvis temel yapılandırma ayarları ve yol/uygulama kısayolları."""

from __future__ import annotations

import os
from pathlib import Path

# Proje kök dizini ve çalışma dosyaları
PROJECT_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = PROJECT_DIR / "assets"
LOG_FILE = PROJECT_DIR / "jarvis.log"
MEMORY_DB_FILE = PROJECT_DIR / "jarvis_memory.db"
UI_STATE_FILE = PROJECT_DIR / ".jarvis_ui_state.json"
ENV_FILE = PROJECT_DIR / ".env"


def _load_dotenv(env_path: Path) -> None:
    """Harici paket gerektirmeden proje kökündeki .env dosyasını ortam değişkenlerine yükler."""
    if not env_path.exists():
        return
    try:
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = val
    except OSError:
        pass


_load_dotenv(ENV_FILE)

# Hibrit Beyin ayarları (auto | gemini | ollama)
LLM_PROVIDER = os.getenv("JARVIS_PROVIDER", "auto").strip().lower()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()

# Ollama ayarları (ileride başka modele geçmek için sadece MODEL_NAME değiştirilir)
MODEL_NAME = os.getenv("JARVIS_MODEL", "qwen2.5:3b")
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434")

# Ajan davranış sınırları (3B modelin hızlı ve odaklı kalması için)
MAX_HISTORY_MESSAGES = 12
MAX_AGENT_STEPS = 4
LLM_TEMPERATURE = 0.2

# Windows kullanıcı klasörleri
HOME_DIR = Path.home()
DESKTOP_DIR = HOME_DIR / "Desktop"
DOCUMENTS_DIR = HOME_DIR / "Documents"
DOWNLOADS_DIR = HOME_DIR / "Downloads"
PICTURES_DIR = HOME_DIR / "Pictures"
MUSIC_DIR = HOME_DIR / "Music"
VIDEOS_DIR = HOME_DIR / "Videos"

# Türkçe ve İngilizce klasör takma adları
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
    "chrome": [
        "chrome",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ],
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
    return text.strip().replace("İ", "i").replace("I", "ı").lower()


def resolve_path(raw_path: str) -> Path:
    """Doğal dildeki klasör adlarını (örn. 'masaüstü/not.txt') gerçek Windows yoluna çevirir."""
    cleaned = raw_path.strip().strip('"').strip("'")
    if not cleaned:
        return DESKTOP_DIR

    if cleaned.startswith("~"):
        return Path(cleaned).expanduser().resolve()

    unified = cleaned.replace("\\", "/")
    parts = [p for p in unified.split("/") if p]
    if parts:
        first_key = normalize_turkish_key(parts[0])
        if first_key in FOLDER_ALIASES:
            base = FOLDER_ALIASES[first_key]
            return (base.joinpath(*parts[1:])).resolve()

    candidate = Path(cleaned)
    if candidate.is_absolute():
        return candidate.resolve()

    desktop_candidate = DESKTOP_DIR / candidate
    if desktop_candidate.exists():
        return desktop_candidate.resolve()

    return (Path.cwd() / candidate).resolve()
