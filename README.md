# OpenTube

**[Chrome / Edge · Eklentiyi indir / Download extension ZIP · v0.1.1](https://github.com/OFD16/opentube/releases/download/companion-v0.1.1/OpenTube-Companion-0.1.1.zip)** · [Releases](https://github.com/OFD16/opentube/releases/tag/companion-v0.1.1)

[Contributing](CONTRIBUTING.md) · [Katkı rehberi](docs/CONTRIBUTING.tr.md) · [Chrome / Edge](docs/EXTENSION.md) · [Discussions](https://github.com/OFD16/opentube/discussions) · [Report an issue](https://github.com/OFD16/opentube/issues/new/choose)

**OpenTube Companion** opens the current YouTube video in a separate analysis window. Load the [extension folder](extension/) unpacked and select a local or HTTPS workspace. Captions support available YouTube languages and translations. The interface and built-in comment signal dictionaries cover Turkish and English.

**OpenTube Companion** açık YouTube videosunu ayrı bir analiz penceresine taşır. [Eklentiyi](docs/EXTENSION.md#kurulum) yerel veya HTTPS çalışma alanına bağlayabilirsin. Altyazılar videoda bulunan dilleri ve YouTube çevirilerini destekler. Arayüz ve yerleşik yorum sözlükleri Türkçe ve İngilizcedir.

A self-hosted YouTube research dashboard. The interface supports Turkish and English. Channel analysis, comparison and scheduled alerts work with no AI provider or platform account. Compare channels, find unusual videos and explore comments or transcripts. Optional model profiles generate suggestions with source references.

OpenTube, YouTube kanallarını karşılaştırmak, öne çıkan videoları bulmak ve yorumları incelemek için yerel olarak çalışan bir araştırma aracıdır. Kişisel ve eğitim amaçlı ticari olmayan kullanımlar için lisans koşullarına göz atın.

## Product tour and documentation

Open [the tour](http://localhost:3000/tanitim/), [documentation and agent prompts](http://localhost:3000/rehber/), [agent notes](http://localhost:3000/llms.txt) or [the app](http://localhost:3000/app/) on a running local installation. Turkish and English share the language setting with the dashboard. See [film exports and render instructions](promo/README.md).

For a separate loopback preview with the tour at the root, set OPENTUBE_PORT=3004 in your shell, then run the following command.

```sh
docker compose -p opentube-site-preview -f compose.yaml -f compose.preview.yaml up -d --build --wait
```

For a domain, keep Community private. Use the isolated invite-only accounts profile with a dedicated reverse proxy. Set OPENTUBE_PUBLIC_HOST to the plain domain name in .env, point DNS at the host and reserve ports 80 and 443. Review [security](SECURITY.md), provider allowlists and backup procedures first. Keep the backend port private. It trusts forwarded headers on the isolated Compose network.

```sh
docker compose -f compose.publish.yaml up --build -d --wait
docker compose -f compose.publish.yaml exec accounts .venv/bin/python -m apps.api.accounts invite
```

In invite mode, existing and newly registered members each get three invitations by default. A pending link reserves one slot for 24 hours. A completed signup spends it permanently. Revoking an unused link or letting it expire releases the slot. Members see their own links and masked signup history. Managers have unlimited invites, see all issuers and signups recorded since this update, and can change the global member limit under Settings → Invitations. Previously issued links remain valid. Managers can also select the server-wide sender for password resets and email invitations under Settings → SMTP. Grant this role only to trusted server operators. To grant invitation management to an existing trusted account, run `cd /app && .venv/bin/python -m apps.api.accounts grant-invites owner@example.com` in the container terminal, replacing the sample address. Reload Settings → Invitations to create, copy or revoke single-use links. Use `revoke-invites` to remove permission. Only invite mode enables this panel. Managers can revoke any pending invitation.

Keep the invitation private. Verify HTTPS, sign-in, account isolation and restore procedures before inviting users. Source is available for use under [PolyForm Noncommercial](LICENSE).

## Start locally

Use Python 3.12, uv and Node 24 with npm. Run from the repository root.

```sh
uv sync --frozen --python 3.12
npm --prefix apps/web ci
npm --prefix apps/web run build
uv run uvicorn apps.api.main:app --host 127.0.0.1 --port 3000
```

Open http://localhost:3000 and stop with Ctrl+C. The same process serves the built UI, API and background workers. Use one process per data directory. For development the Vite server runs via `npm --prefix apps/web run dev`. Rebuild after UI updates. Windows PDF output uses Arial and Linux uses DejaVu Sans.

## Docker Compose

```sh
docker compose up -d --build --wait
docker compose ps
docker compose logs opentube
docker compose down
```

Use the same localhost URL. Stop the source server first. For updates, back up before rebuilding. Keep the storage and vault volumes. Removing volumes deletes the database and credentials. Compose and source use independent stores. Use OPENTUBE_PORT=3001 to run Compose alongside the source server. The Compose health check always targets port 3000 inside the container. Set OPENTUBE_WORKER=0 to start without scan and automation workers. A local model on the host will need a reachable endpoint. Inside a container localhost points to that container.

For an isolated container check run `uv run python tests/compose_check.py` after starting Docker. This creates a disposable project using an available loopback port. It checks the UI, API, sample score, PDF, watchlist after container replacement and a separate database restore. Its cleanup targets only its generated project and volumes.

On Windows, `./Start-OpenTube.ps1` builds and starts the Docker app on port 3001 by default. Use `./Start-OpenTube.ps1 -Speech` with a provisioned model, or `./Start-OpenTube.ps1 -Stop` to stop it while retaining volumes. Point the command at a different port with -Port if necessary. The script expects Docker Desktop to be running.

## Local accounts

For separate workspaces on a trusted machine run the following command.

```sh
docker compose -f compose.accounts.yaml up -d --build --wait
```

Visit http://localhost:3002 and create an account with a password of at least 12 characters. This local configuration permits open registration. For invite-only access set OPENTUBE_SIGNUP=invite before starting Compose and issue a single-use code with `docker compose -f compose.accounts.yaml exec accounts .venv/bin/python -m apps.api.accounts invite`. Codes expire after 24 hours. Use `docker compose -f compose.accounts.yaml down` to stop while retaining both volumes. Account workspaces have separate storage from Community. The dashboard backup covers only the signed-in workspace. Back up the account registry, workspace data and vault volumes together while stopped for full recovery.

[Set up password recovery](docs/GUIDE.md#password-recovery) before inviting users. For personalized recommendations, choose topics and example channels at signup or in Overview → Channel plan. [See how competitor samples and thumbnail notes work](docs/GUIDE.md#channel-plan).

In account mode, leave OPENTUBE_AI_ENDPOINTS empty for public HTTPS model providers on port 443, including custom providers. Set it to a comma-separated list of trusted base URLs only if you want to restrict access to those exact addresses. Leave OPENTUBE_SMTP_HOST unset or empty for user-selected public SMTP servers. To restrict providers, set a comma-separated list of exact public hostnames. Use implicit TLS on ports 465 or 2465 and STARTTLS on 587, 2525 or 2587. Both sender and report recipient are required. See [security](SECURITY.md) before deployment. Run `uv run python tests/accounts_check.py` with Docker and Chromium for an isolated two-account check.

Billing remains a TODO. A payment service can be connected later.

## Optional local transcription

The standard container includes Turkish and English Tesseract OCR. Transcription is opt-in. For a local model place a Faster Whisper model directory with model.bin and tokenizer.json in data/whisper-tiny or set WHISPER_MODEL_DIR to its location. For a model already on disk no model provider or account is needed. Start the extended container with

```sh
docker compose -f compose.yaml -f compose.speech.yaml up -d --build --wait
```

The directory is mounted read-only. Use Media analysis and enable transcription before choosing a video. CPU transcription reads the first 120 seconds of audio. Source deployments can set OPENTUBE_WHISPER_DIR and start with `uv run --extra speech uvicorn apps.api.main:app --host 127.0.0.1 --port 3000`. For source OCR put Tesseract and the desired language data on the host PATH. Speech and OCR failures leave basic measurements available.

## Remote MCP

Hosted accounts with HTTPS and OPENTUBE_PUBLIC_HOST expose a Streamable HTTP endpoint with read access by default and optional editor access at `https://your-host/mcp`. Copy the URL in Settings → MCP connections, sign in through the client and approve access. See the [connection guide](docs/GUIDE.md#mcp) for Gemini, Claude, ChatGPT and Codex.

## Using the app

- Search a public channel by handle or URL. Select Videos or Shorts and the maximum number of entries. A cancelled scan discards its results. Requests already in progress can still finish on the network.
- Overview offers a curated directory filtered by country, language and topic. It summarizes all saved channels except the demo, including CSV imports. Each video contributes its latest recorded view count once. Audience counts may overlap. Select a ranked channel for its individual report.
- Atlas Films is synthetic. Follow it to save the example. In Channels, CSV import accepts the [template](apps/web/public/template.csv). One channel per file, at most 1,000 rows or 2 MB. Use UTF-8, stable unique IDs and ISO dates. Naive dates use UTC. Leave unknown counts blank. A repeat import with the same channel name and IDs appends samples. Analysis CSV exports contain the filtered list and use a different layout.
- Compare two saved channels with a shared format and publication window. Views are lifetime counts. Open channel history to see subscriber changes across actual observations and optional RPM scenarios. The sample has no historical subscriber data.
- Discover searches stored titles and labels. YouTube search requests up to 20 public videos. Optionally fetch subscriber metadata for the first five distinct channels. Unknown values are excluded from numeric filters. The leading channel share describes this sample only. Bookmark stored videos with a collection name.
- Use Watchlist to create named groups and assign channels in bulk. Automations can target a single group. Removing a channel from the main watchlist also removes it from all groups.
- Click a video to see score references, details, transcript, public comments or thumbnail colors. Live services can reject requests. Use the Media page for permitted local images, video and caption files. The server processes up to 40 MB and up to 120 seconds of video. Files are temporary.
- See [automation, mail, AI and MCP](docs/GUIDE.md) and [architecture](docs/ARCHITECTURE.md).

## Storage and recovery

Use Settings → Data backup to download a verified SQLite copy. This export clears pending approvals, cancels unfinished tasks and pauses automations in the copy. The live workspace is unchanged. The command-line backup below preserves run state for offline maintenance.

Initial access applies incremental SQL migrations. The current schema version is 4. Source data is in data/opentube.db or the configured DATA_DIR. A database backup contains private data including conversations and automation recipients. Encrypted provider settings and their local key live in a separate directory. Secure both with filesystem permissions.

```sh
uv run python -m apps.api.storage backup backups/saved.db
```

To restore, stop the server and preserve the current database under a different name. The restore command refuses to overwrite an existing file.

```sh
uv run python -m apps.api.storage restore backups/saved.db
```

In Compose use `docker compose exec opentube .venv/bin/python -m apps.api.storage backup /app/data/saved.db` then `docker compose cp opentube:/app/data/saved.db ./saved.db`. For recovery, stop the service and keep the original volume. Place the verified backup into a fresh storage volume as opentube.db owned by UID 10001. Use OPENTUBE_WORKER=0 during a recovery review to prevent automatic runs. Review rules before re-enabling workers. Restoring an old database can restore pending deliveries.

## Checks

Build the UI first. Automated tests use temporary data and local services.

```sh
uv run playwright install chromium
uv run ruff check
uv run ruff format --check
uv run python -m pytest -q
```

Tests prefer Chrome on Windows when installed. Test screenshots are in the ignored data directory. Check /health/ready, /health/live and /docs for HTTP diagnostics. A failed refresh preserves earlier samples. Verify public access, upstream availability and yt-dlp versions if metadata retrieval fails.

Keep both local configurations bound to loopback. See [security](SECURITY.md) and [third-party notices](THIRD_PARTY_NOTICES.md).

## License

Copyright © 2026 Ömer Faruk Demirsoy (OFD16). OpenTube is source-available under the [PolyForm Noncommercial License 1.0.0](LICENSE). The license permits noncommercial personal and educational use and specifies additional permitted organizations. Retain the [required notice](NOTICE) and license when sharing copies. Contact the owner for commercial rights outside those terms.
