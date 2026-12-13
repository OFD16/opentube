# Contributing to OpenTube

[Türkçe](docs/CONTRIBUTING.tr.md) · [Architecture](docs/ARCHITECTURE.md) · [Extension and captions](docs/EXTENSION.md) · [Security](SECURITY.md)

## Choose a task

Read [LICENSE](LICENSE) and [NOTICE](NOTICE) first. OpenTube is source-available under PolyForm Noncommercial 1.0.0. Only submit changes you have the right to contribute under the project license. Preserve attribution and list new dependencies and licenses in THIRD_PARTY_NOTICES.md. Do not include third-party media, customer data or credentials.

Search [existing issues](https://github.com/OFD16/opentube/issues) before [opening a report or proposal](https://github.com/OFD16/opentube/issues/new/choose). Small documentation fixes can go straight to a pull request. For a new provider, permission or data model, discuss the proposed behavior, migration and rollback first. Contact the maintainer privately for security reports.

First contribution ideas include adding a fixture for a regional caption code, improving keyboard navigation in the extension or documenting a self-hosted setup. Comment on the issue to coordinate work.

## Run a clean development copy

Fork the repository on GitHub. Replace YOUR_USER below with your account. Use Git, Python 3.12, uv and Node 24.

```sh
git clone https://github.com/YOUR_USER/opentube.git
cd opentube
git remote add upstream https://github.com/OFD16/opentube.git
git switch -c feature/caption-example
uv sync --frozen --python 3.12
npm --prefix apps/web ci
npm --prefix apps/web run build
uv run uvicorn apps.api.main:app --host 127.0.0.1 --port 3000 --reload
```

Open http://localhost:3000/app/ and use Atlas Films to exercise the dashboard without a key. The tour and guide live at /tanitim/ and /rehber/. Rebuild after frontend edits or use `npm --prefix apps/web run dev` in another terminal for Vite. The integrated server handles /app/ links. Use a disposable workspace and keep Community on loopback.

## Where to make changes

| Area | Start here | Verify |
| --- | --- | --- |
| Dashboard | apps/web/src/main.tsx, Studio.tsx, MediaSources.tsx | TR/EN strings in messages.ts or studioText.ts, keyboard and phone layout |
| API and analysis | apps/api/studio.py, packages/media.py, packages/insights.py | Validate inputs, keep account data scoped, test absent fields and upstream failures |
| MCP | apps/mcp_server.py | Retain read defaults and approval gates, test stdio |
| Chrome and Edge | extension/ | Reload the unpacked extension, test local and hosted login, review manifest permissions |
| Docs and tour | apps/web/src/launch.tsx, launchContent.ts, docs/ | Check both languages, URLs and copied commands |

## Test and submit

Run these commands from the repository root. The web build creates static files needed by browser tests. Mock external services and use synthetic comments for fixtures.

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

For container changes, also run `uv run python tests/compose_check.py` and `uv run python tests/accounts_check.py` with Docker available. For format fixes, run `uv run ruff format` and run `npx prettier --write src` inside apps/web.

Stage only intended files, commit, then run `git push -u origin HEAD`. Open a pull request against OFD16/opentube main. Link the issue, describe observable changes, include test output and attach sanitized screenshots for UI changes. Mention data migrations, new permissions and rollback instructions where applicable. Maintainers can start checks manually from GitHub Actions → Checks → Run workflow. Use `git commit -m "[test ci] feat: add channel filters"` to request tests. Only the last commit of a branch push is checked. Ordinary pushes show a skipped job and pull requests do not start tests. For an optional editor template run `git config --local commit.template .gitmessage`. Address review comments and keep unrelated formatting out of the diff.
