# Code map

- apps/web/src/main.tsx owns navigation, the current report and video table. Compare.tsx shares summary calculations. Studio.tsx implements discovery, collections, automation, multimedia, chat and settings. The locale modules are messages.ts and studioText.ts.
- apps/api/main.py initializes SQLite and serves the dashboard. apps/api/studio.py mounts additional routes and starts scan and schedule threads in the server lifespan. GET /docs exposes the route schemas.
- packages/collectors.py normalizes channel addresses. Adapters return channel ID, name, handle, nullable subscribers and a list of tuples containing stable video ID, title, UTC seconds, duration seconds, format and nullable views. Use csv_data as a local example. Keep IDs isolated between sources.
- Snapshot timestamps use milliseconds. Schedule and publication timestamps use seconds. packages/analytics.py selects the nearest recorded age of each distinct same-format peer within 20 percent tolerance. At least five and at most twenty peers contribute. A zero median yields no score. Public publication dates can be approximate.
- packages/workflow.py performs confirmation, scheduling, leases and deduplication. packages/connect.py stores local credentials outside SQLite and implements SMTP and model requests. packages/reports.py renders PDFs. packages/media.py provides caption, image and scene measurements.
- apps/mcp_server.py uses the same local database and measurement functions. The write-capable mode submits approval requests. apps/api/storage.py copies SQLite through its backup API.
- packages/hosting.py defines ports for a separate managed host. Its local workspace adapter demonstrates membership checks, read-only access and scoped backup paths. It is independent from the single-user API. A real deployment needs authenticated principals, provisioned tenant databases, managed secrets, operational workers and audited billing.

Use a new numbered migration for schema changes. Update the migration ceiling and backup validator. Re-run migration and recovery tests against prior schema data. Do not record credentials or upstream content in logs.

## Account mode

apps/api/accounts.py manages a local account and session registry. In account mode server middleware resolves the workspace ID from the session and packages/tenancy.py scopes database and vault paths. Background workers enter each workspace explicitly. Use one API process per volume. Compose isolates the accounts service from Community.

packages/insights.py classifies comments locally. Optional model responses must reference supplied input rows. Neither generated suggestions nor transcript content can trigger an automation directly.
