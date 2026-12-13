# OpenTube Companion

[Türkçe](#kurulum) · [English](#installation) · [Source](../extension/)

**[Chrome / Edge · Eklentiyi indir / Download extension ZIP · v0.1.1](https://github.com/OFD16/opentube/releases/download/companion-v0.1.1/OpenTube-Companion-0.1.1.zip)** · [Releases](https://github.com/OFD16/opentube/releases/tag/companion-v0.1.1)

## Kurulum

1. [Eklenti ZIP dosyasını indir](https://github.com/OFD16/opentube/releases/download/companion-v0.1.1/OpenTube-Companion-0.1.1.zip) ve arşivi aç. Kod katkısı yapacaksan klonladığın depoyu kullan.
2. Chrome’da `chrome://extensions`, Edge’de `edge://extensions` aç. Geliştirici modunu etkinleştir. Paketlenmemiş öğe yükle ile manifest.json dosyasını içeren **extension** klasörünü seç. Eklentiyi araç çubuğuna sabitle.
3. Bir YouTube videosunda, Shorts veya canlı yayın sayfasında eklentiyi aç. Üç profilin adresi ayrı saklanır.

| Profil | Adres |
| --- | --- |
| Bu bilgisayar | Community için http://localhost:3000 veya tanıtım önizlemesi için http://localhost:3004 |
| Kendi sunucum | Kendi OpenTube kurulumunun HTTPS kök adresi |
| OpenTube hesabım | Varsayılan adres https://opentube.com.tr. https://opentube.com.tr/app/ adresi de kabul edilir. |

4. Kök adresi veya /app/ bağlantısını kullan. Parola, sorgu veya davet kodu ekleme. Adresi kaydet ve hesabı aç ile hedefi doğrula. Hesaplı kurulumda yalnızca açılan güvenilir sitede giriş yap. Community oturum istemez.
5. Videoyu analiz et ile ayrı pencerede yorumlar açılır. Oturum kapalıysa giriş sonrası aynı video açılır. Yorum veya ayrıntı görünümünde elle yenileme ve görünürken iki dakikada bir yenileme bulunur. Bu periyodik kontrol canlı sohbet akışını toplamaz. Başka video için tekrar eklentiyi aç.
6. Altyazı sekmesini aç, kaynak altyazıyı ve varsa YouTube çevirisini seç. İlk 2.000 bölümün zamanları, kelimeleri ve soruları seçilen metin üzerinden hesaplanır. AI önerileri için ayrıca sağlayıcı yapılandır. Otomatik altyazı ve çeviriler hata içerebilir. Dublaj sesi alınmaz.

Eklenti, tıklayınca etkin sekmenin adresine ve başlığına erişir. Adres ve dil tercihlerini tarayıcıda saklar. Hedefe yalnızca video kimliğini taşır. Parola, oturum çerezi, YouTube geçmişi ve API anahtarı istemez. Sunucu video kimliğiyle herkese açık içerik ister. Erişim kısıtları, kapalı yorumlar veya eksik altyazılar sonucu etkileyebilir. Güncellemede eklentiler ekranında Yeniden yükle seç. Hesap ekranı açılıp video seçilmiyorsa sunucunun da güncel olduğundan emin ol.

## Installation

1. [Download the extension ZIP](https://github.com/OFD16/opentube/releases/download/companion-v0.1.1/OpenTube-Companion-0.1.1.zip) and extract it, or use a local checkout.
2. In Chrome open `chrome://extensions`. In Edge open `edge://extensions`. Enable Developer mode and choose Load unpacked. Select the **extension** directory containing manifest.json. Pin the action.
3. On a YouTube watch, Shorts or live video, select the action. The three profiles store distinct addresses. Use http://localhost:3000 for local Community or http://localhost:3004 for the site preview. Self-hosted and hosted account profiles accept a trusted HTTPS origin from your administrator. The hosted profile defaults to https://opentube.com.tr. The optional /app/ path is accepted. Omit credentials, query strings and fragments.
4. Save the address and open the account to verify the destination. Sign in only on the trusted site. Community requires no login. Analyze video opens a separate window with comments. A hosted sign-in preserves the selected video.
5. Refresh comments or details manually or enable the two-minute timer while visible. This polls the selected view. It does not stream live chat. Open the action again to analyze a different video.
6. In Transcript choose an uploaded or generated track and an available YouTube translation. The first 2,000 segments retain timestamps. Metrics use the selected text. AI suggestions require a configured provider. Automated captions and translations can contain errors. Dubbed audio is outside this feature.

The action reads the active tab URL and title after a click. Only the video ID is passed to the destination. Local storage holds origins, profile and language. The extension never needs passwords, cookies, API keys or history access. The server requests public data. Comments, tracks and translations depend on availability. After updates reload the unpacked extension and check that the destination server is current.

## API and MCP

- GET `/api/v1/videos/{video_id}/transcript` returns items, tracks, selected source, available targets, language and truncation. Default ranking prefers Turkish, then English, then other languages, with uploaded tracks preferred within each tier.
- Pass the exact source key from tracks. For example, `?source=manual%3Afr` selects an available uploaded French track. Inspect its targets before adding `&target=tr`. Unavailable choices return 422. Provider failures can return 502. A blocked request returns 503 with captionBlocked. Try again later or use an authorized local caption file.
- MCP clients can call `get_video_transcript(video_id, metadata=true)` to discover options, repeat with a selected source to inspect targets, then request segments with source, target and offset. Each page contains up to 100 segments.
- Test URL handling with `node tests/extension.mjs`. Test the API and browser flow with `uv run python -m pytest -k "multilingual_captions or video_link_and_subtitles"`. Keep extension permissions limited to activeTab and storage.
