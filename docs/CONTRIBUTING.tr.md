# OpenTube’a katkıda bulunmak

[English](../CONTRIBUTING.md) · [Mimari](ARCHITECTURE.md) · [Eklenti ve altyazılar](EXTENSION.md) · [Güvenlik](../SECURITY.md)

## Görev seçimi

Önce [lisansı](../LICENSE) ve [hak sahibi bildirimini](../NOTICE) oku. OpenTube kaynak kodu erişilebilir, ticari olmayan kullanıma yönelik PolyForm Noncommercial 1.0.0 lisanslı bir projedir. Yalnızca bu koşullarla paylaşma hakkın olan değişiklikler gönder. Atıfları koru, yeni bağımlılıkları ve lisanslarını THIRD_PARTY_NOTICES.md dosyasına ekle. Başkalarına ait medya, gerçek kullanıcı verileri ve gizli anahtarları paylaşma.

[Mevcut görevleri](https://github.com/OFD16/opentube/issues) ara. Benzer bir kayıt yoksa [hata bildir veya özellik öner](https://github.com/OFD16/opentube/issues/new/choose). Küçük belge düzeltmeleri için doğrudan çekme isteği açabilirsin. Yeni sağlayıcı, izin veya veri modeli eklemeden önce davranışı, veri geçişini ve geri alma planını tartış. Güvenlik sorunlarını özel olarak bildir.

İlk katkı için bölgesel bir altyazı kodunu test edebilir, eklentide klavye kullanımını iyileştirebilir veya kendi sunucunda kurulum deneyimini belgeleyebilirsin. Görev üzerinde çalışacağını yorumla belirt.

## Geliştirme ortamı

GitHub’da Fork düğmesiyle kendi kopyanı oluştur. Git, Python 3.12, uv ve Node 24 kurulu olmalı. KULLANICI yerine GitHub adını yaz.

```sh
git clone https://github.com/KULLANICI/opentube.git
cd opentube
git remote add upstream https://github.com/OFD16/opentube.git
git switch -c feature/altyazi-ornegi
uv sync --frozen --python 3.12
npm --prefix apps/web ci
npm --prefix apps/web run build
uv run uvicorn apps.api.main:app --host 127.0.0.1 --port 3000 --reload
```

http://localhost:3000/app/ adresinde Atlas Films örneğini aç. Anahtar gerekmez. Tanıtım /tanitim/ altında, rehber /rehber/ altında çalışır. Arayüzü değiştirdiğinde tekrar derle. Hızlı geliştirme için ikinci terminalde `npm --prefix apps/web run dev` çalıştırabilirsin. /app/ bağlantısını tümleşik sunucuda sına. Ayrı test verisi kullan ve Community sürümünü yerel bilgisayarda tut.

## Hangi dosya ne işe yarar?

| Alan | Başlangıç noktası | Kontrol |
| --- | --- | --- |
| Panel | apps/web/src/main.tsx, Studio.tsx, MediaSources.tsx | messages.ts veya studioText.ts içinde TR/EN metinleri, klavye, telefon |
| API ve analiz | apps/api/studio.py, packages/media.py, packages/insights.py | Girdi doğrulama, hesap ayrımı, eksik veri ve servis kesintisi |
| MCP | apps/mcp_server.py | Varsayılan okuma yetkisi, onay adımları ve stdio testleri |
| Chrome ve Edge | extension/ | Eklentiyi yeniden yükle, yerel ve sunuculu girişi sına, manifest izinlerini incele |
| Rehber ve tanıtım | apps/web/src/launch.tsx, launchContent.ts, docs/ | İki dil, bağlantılar ve kopyalanan komutlar |

## Testler ve çekme isteği

Depo kökünde çalıştır. Tarayıcı testleri için önce web uygulaması derlenmeli. Harici servisler için taklit yanıtlar ve örnek yorumlar kullan.

```sh
uv run ruff format --check
uv run ruff check
npm --prefix apps/web run build
npm --prefix apps/web exec -- prettier --check apps/web/src
node tests/extension.mjs
uv run playwright install chromium
uv run python -m pytest -q
git diff --check
git status --short
```

Docker değişikliklerinde ayrıca `uv run python tests/compose_check.py` ve `uv run python tests/accounts_check.py` çalıştır. Biçim düzeltmeleri için kökte `uv run ruff format`, apps/web içindeyken `npx prettier --write src` kullan.

Yalnızca ilgili dosyaları git add ile seç, commit oluştur ve `git push -u origin HEAD` çalıştır. OFD16/opentube deposunun main dalına bir pull request aç. Görevi bağla, değişen davranışı ve test sonuçlarını yaz. Arayüz değiştiyse özel bilgi içermeyen ekran görüntüleri ekle. Varsa veri geçişini, yeni izinleri ve geri alma yöntemini belirt. Depo yöneticileri testleri GitHub Actions → Checks → Run workflow üzerinden elle başlatabilir. Test istemek için `git commit -m "[test ci] feat: kanal filtreleri ekle"` kullan. Dalı gönderdiğinde yalnızca son commit mesajının başına bakılır. Normal gönderimde iş atlanır, pull request açılışı test başlatmaz. Editörde örnekleri görmek için `git config --local commit.template .gitmessage` çalıştırabilirsin. İnceleme yorumlarını aynı dalda yanıtla.
