# Jarvis — Yerel Masaüstü Asistanı (Local-Helper)

Ollama (`qwen2.5:3b`) üzerinde tamamen kendi bilgisayarında çalışan, kalıcı hafızalı (2. Beyin) ve masaüstü yeteneklerine sahip kişisel yapay zeka asistanı.

## Klasör Yapısı (Neyi Nerede Bulursun?)

```text
Local-Helper/
├── baslat.bat                  # Çift tıkla -> konsolsuz masaüstü Jarvis açılır
├── run_gui.py                  # Masaüstü arayüzü giriş noktası
├── run_cli.py                  # İstersen terminalden çalıştırma giriş noktası
├── requirements.txt            # Python paketleri
├── assets/                     # Logo dosyaları (jarvis.png, jarvis.ico)
├── scripts/
│   └── make_icon.py            # Logoyu yeniden üretmek için yardımcı betik
└── jarvis/                     # Ana kaynak kodu (3 temiz katman)
    ├── config.py               # Model adı, Türkçe klasör ve uygulama kısayolları
    ├── core/                   # BEYİN + 2. BEYİN + GÜVENLİK
    │   ├── agent.py            # Ollama ile konuşan ve karar veren ana beyin
    │   ├── memory.py           # 2. Beyin: SQLite kalıcı hafıza (jarvis_memory.db)
    │   ├── graph_builder.py    # 2. Beyin graf verisi + Obsidian (.md) aktarımı
    │   └── safety.py           # Sistem klasörü koruması, kullanıcı onayı ve log
    ├── tools/                  # ELLER (her konu kendi küçük dosyasında)
    │   ├── __init__.py         # Tüm araçları tek listede otomatik birleştirir
    │   ├── files.py            # Dosya listeleme, arama, taşıma, kopyalama, klasör, not
    │   ├── system.py           # Uygulama açma, web sitesi açma, saat/disk bilgisi
    │   └── memory_tools.py     # Hafızaya kaydet, hafızada ara, unut
    └── ui/                     # GÖRÜNÜM
        ├── desktop.py          # Yüzen logo, komut kutusu ve sistem tepsisi
        ├── brain_graph.py      # Obsidian tarzı etkileşimli 2. Beyin grafiği
        ├── memory_dialog.py    # 2. Beyin hafıza yönetim penceresi
        └── cli.py              # Renkli terminal arayüzü
```

## Çalıştırma

1. Ollama uygulamasının açık olduğundan emin ol.
2. Masaüstündeki **`Jarvis`** kısayoluna veya `baslat.bat` dosyasına çift tıkla.
3. Terminalden çalıştırmak istersen:

```powershell
.\.venv\Scripts\python.exe run_cli.py
```

## Yeni Bir Araç (Yetenek) Nasıl Eklenir?

1. `jarvis/tools/` içinde uygun dosyaya (veya yeni bir dosyaya) normal bir Python fonksiyonu yaz.
2. Aynı dosyanın altındaki `SCHEMAS` listesine fonksiyonun ne işe yaradığını anlatan JSON tanımını ve `TOOLS` sözlüğüne adını ekle.
3. Yeni dosya oluşturduysan `jarvis/tools/__init__.py` içindeki `TOOL_MODULES` listesine ekle — Jarvis o yeteneği otomatik tanır.

## Yol Haritası

- **2. Beyin Grafik Görünümü (Obsidian tarzı):** Hafıza düğümlerini ve bağlantıları etkileşimli ağ grafiği olarak görme
- **Motivasyon & Koç Modu:** Asistan Modu ↔ Motivasyon/Koç Modu arasında tek tıkla geçiş
- **Sesli Komut:** Bas-konuş kısayolu + `faster-whisper` (STT) ve sesli yanıt (TTS)
