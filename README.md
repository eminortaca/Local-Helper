# Jarvis — Yerel Masaüstü Asistanı (Aşama 1)

Ollama (`qwen2.5:3b`) üzerinde tamamen kendi bilgisayarında çalışan, doğal Türkçe komutlarla dosya ve uygulama yönetebilen kişisel yapay zeka asistanı.

## Kurulum ve Çalıştırma

1. Ollama uygulamasının çalıştığından emin ol.
2. **Masaüstü arayüzü (konsolsuz yüzen Jarvis logosu + sistem tepsisi):**
   Masaüstündeki **`Jarvis`** kısayoluna veya proje klasöründeki `baslat.bat` dosyasına çift tıkla.
   - Simgeye **sol tıklayarak** komut penceresini açabilir, **sürükleyerek** ekranın istediğin köşesine taşıyabilirsin.
   - **Sağ tık menüsünden** *Sessiz Mod* (sadece gerektiğinde cevap ver), *Sürekli Üstte Tut* ve *Sohbet Hafızasını Temizle* seçeneklerini yönetebilirsin.
3. **İstersen terminal (CLI) modunda çalıştırmak için:**

```powershell
cd "C:\Users\ASUS\Desktop\yeni proje"
.\.venv\Scripts\python.exe main.py
```

Tek seferlik komut çalıştırmak için:

```powershell
.\.venv\Scripts\python.exe main.py --once "Bilgisayarın disk durumu nedir?"
```

Başka bir Ollama modelini denemek istersen:

```powershell
.\.venv\Scripts\python.exe main.py --model qwen2.5:7b
```

## Proje Mimarisi (Neyi Neden Ayırdık?)

| Dosya | Rolü | Öğrettiği Kavram |
| --- | --- | --- |
| `config.py` | Model ayarları, Türkçe klasör/uygulama kısayolları ve yol çözümleyici | Konfigürasyon yönetimi, küçük model dostu normalizasyon |
| `tools.py` | Bilgisayarda işlem yapan 10 Python fonksiyonu ve JSON şemaları | Tool Calling (Function Calling) şema tasarımı |
| `safety.py` | Sistem klasörü koruması, kullanıcı onay mekanizması ve `jarvis.log` | AI Agent Guardrails & denetlenebilirlik |
| `agent.py` | Ollama sohbet + araç çağırma döngüsü ve yedek JSON ayrıştırıcı | ReAct ajan döngüsü ve arayüzden bağımsız çekirdek tasarım |
| `main.py` | `rich` tabanlı renkli terminal arayüzü | Etkileşimli CLI ve callback tabanlı mimari |

## Örnek Komutlar

- `Masaüstündeki dosyaları listele`
- `İndirilenler klasöründe pdf ara`
- `Hesap makinesini aç`
- `YouTube'u aç`
- `Masaüstündeki rapor.txt dosyasını Belgelere taşı` *(onay ister)*
- `Toplantı diye bir not kaydet: yarın saat 10'da sunum var` *(onay ister)*
- `Saat kaç ve C diskinde ne kadar yer var?`

## Sonraki Aşamalar (Yol Haritası)

- **Aşama 2:** Yeni araçlar (ses seviyesi, ekran görüntüsü, pano okuma/yazma), kişiselleştirilmiş kısayollar
- **Aşama 3:** Sesli komut (`faster-whisper` + bas-konuş kısayolu) ve sesli yanıt (`edge-tts` / `piper`)
- **Aşama 4:** Sistem tepsisinde (system tray) çalışan mini masaüstü arayüzü
