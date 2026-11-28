# Atelier · Python Studio

Sürüm 1.0.0-beta.1 (Test Sürümü) — Hızlı, sade, **PySide6** tabanlı, **`ty` LSP + `Ruff`** destekli yerel Python editörü.

## Kurulum ve Çalıştırma

Python 3.10+ (Windows x64 için CPython 3.12+ önerilir):

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade -r requirements.txt
.\.venv\Scripts\pythonw.exe main.pyw
```

Linux / macOS:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade -r requirements.txt
.venv/bin/python main.pyw
```

## Öne Çıkan Özellikler

- **Yeni Proje Sihirbazı (`Ctrl+Shift+N`) & Hoş Geldiniz Ekranı:** Pure Python, FastAPI ve PySide6 proje şablonlarını `.venv`, bağımlılık kurulumu ve `git init` ile tek adımda hazırlar; sabitlenebilir son projeler listesi sunar.
- **Yüksek Hızlı `ty` LSP + `Ruff`:**
  - Astral **`ty server`** ile milisaniye seviyesinde kod tamamlama, tür/hata denetimi (*pull diagnostics*), hover açıklaması, imza ipucu (`Ctrl+Shift+Space`), tanıma gitme (`F12`), yerinde tanım önizleme (`Alt+F12`), referanslar (`Shift+F12`), yeniden adlandırma (`F2`) ve açılıp kapatılabilen satır içi tip ipuçları (*Inlay Hints*).
  - Tür rozetli (`f`, `C`, `m`, `v`, `M`, `S`), sağda imza önizlemeli ve yanda docstring kartlı zengin kod tamamlama penceresi + akıllı otomatik import önerileri.
  - **`Ruff`** ile Python biçimlendirme (`Shift+Alt+F`), import düzenleme ve arka planda canlı lint + hızlı düzeltmeler (`Ctrl+.`).
- **Hızlı Editör & Tembel Açılış:**
  - Python için yerleşik saf `QSyntaxHighlighter` (açılışta `Pygments`, `markdown` ve `pyte` yüklenmez).
  - Eşzamanlı yanıp sönen çoklu imleç (`Ctrl+D`, `Alt+Tık`), anlık `Ctrl+Wheel` yazı boyutu yakınlaştırma (kalıcı), akıllı seçim genişletme (`Alt+Shift+Sağ`), satır işlemleri, parantez eşleştirme, bölünmüş görünüm (`Ctrl+\`), kod katlama, minimap, snippet şablonları.
  - Orta tıkla sekme kapatma, sekme sağ tık menüsü (*Diğerlerini / Sağdakileri / Tümünü kapat*), aktif sekme–dosya ağacı senkronizasyonu ve sürükle-bırak dosya taşıma.
  - HTML, CSS, JavaScript, JSON, YAML, TOML, SQL renklendirme; JSON/YAML/TOML doğrulama; HTML/CSS/JS/JSON biçimlendirme; Markdown canlı önizleme ve HTML dışa aktarma.
- **Çalıştırma, Debugger & Gömülü Terminal:**
  - `F5` ile çalıştırma, `atelier.toml` çalıştırma profilleri & `.env` yükleme, tıklanabilir traceback çıktısı.
  - `debugpy` ile kesme noktaları (`F9`), koşullu kesme noktaları (`Shift+F9`), çağrı yığını, değişken ağacı, izleme ifadeleri ve etkileşimli debug konsolu.
  - Windows ConPTY / Unix PTY gömülü çoklu terminal sekmeleri (ANSI renkler, AltGr desteği, tıklanabilir dosya yolları).
  - Hafif Python ortamı seçici ve `.venv` oluşturucu + proje güveni mekanizması.
- **Hafif Git & Sıfır Bağımlılıklı Temalar:**
  - Git durum listesi, kenar çizgisi farkları, hazırla/kaldır, commit, geçmiş, dallar, pull/push ve `git init`.
  - Sıfırdan yazılmış **Gece** ve **Açık** temalar; `PySide6.QtSvg` tabanlı sıfır bağımlılıklı HiDPI vektörel ikonlar.

## Temel Kısayollar

| İşlem | Kısayol |
|---|---|
| Yeni proje / yeni dosya / aç / kaydet | `Ctrl+Shift+N` / `Ctrl+N` / `Ctrl+O` / `Ctrl+S` |
| Hızlı dosya aç / Komut paleti | `Ctrl+P` / `Ctrl+Shift+P` |
| Bul / Değiştir / Projede ara / Satıra git | `Ctrl+F` / `Ctrl+H` / `Ctrl+Shift+F` / `Ctrl+G` |
| Kod tamamlama / Hızlı düzeltmeler / İmza | `Ctrl+Space` / `Ctrl+.` / `Ctrl+Shift+Space` |
| Tanıma git / Yerinde bak / Referanslar / Yeniden adlandır | `F12` / `Alt+F12` / `Shift+F12` / `F2` |
| Kodu biçimlendir | `Shift+Alt+F` |
| Çoklu imleç / Seçimi genişlet / Yorum | `Ctrl+D` / `Alt+Shift+Sağ` / `Ctrl+/` |
| Yazı boyutu büyüt / küçült / sıfırla | `Ctrl+Wheel` (`Ctrl+=` / `Ctrl+-` / `Ctrl+0`) |
| Çalıştır / Debug / Durdur | `F5` / `Ctrl+F5` / `Shift+F5` |
| Terminal / Kenar panel / Alt panel / Böl | `` Ctrl+` `` / `Ctrl+B` / `Ctrl+J` / `Ctrl+\` |

## Windows x64 Dağıtımı (Nuitka)

```powershell
python -m pip install -r requirements-build.txt
python build_nuitka.py --dry-run
python build_nuitka.py --release --compiler mingw64
```

Çıktılar `dist/Atelier/Atelier.exe` ve `dist/Atelier-9.4.0-windows-x64.zip` altında üretilir; `ty` ve `ruff` ikili dosyaları otomatik olarak `support/bin/` altına paketlenir.

## Test ve Doğrulama

```powershell
python -m pyflakes atelier tests tools main.pyw build_nuitka.py
python -m unittest discover -s tests -t . -v
```
