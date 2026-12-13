# Local operator guide

## Automations and notifications

Follow a channel. Create an outlier alert, weekly report or small-creator rule. Pick a five-field cron schedule, an interval in minutes or a single local date and time. Preview checks the IANA timezone and shows up to three runs. Confirm within ten minutes. Editing requires a fresh confirmation. The default daily threshold includes a video scoring exactly 5×.

To exercise the sample, follow Atlas Films, set the lookback to 2,000 hours, preview, confirm and run now. The sample outlier is older than a day. Read the alert under Notifications. The same alert rule only adds each video once. Weekly reports can repeat. Deleting a rule also removes its run and alert history.

Chat offers a model-free rule parser. Try “Her gün saat 09.00'da takip listemde son 24 saatte yayımlanmış 5× üzerindeki videoları bul.” Adding “mail” requests the configured recipient. This parser understands the displayed daily pattern. When a provider is selected, the separate Draft with model action sends only the entered instruction and schema guidance to that provider. This action may incur charges. The returned schedule must pass a strict schema. The local app supplies the configured email recipient. Always verify the time, threshold, destination and scope before approving. Model text cannot directly run actions.

The process must remain active. After sleep, missed schedules coalesce into one due run using the current lookback. There is no reconstruction of pre-tracking data. Runs display sample size, matches and a PDF link. Collection failures retry after 1, 5 and 15 minutes. Delayed measurements may affect partial runs.

## SMTP

Save a host, port, TLS mode, sender and recipient in Settings. Enable the profile. STARTTLS and implicit TLS check certificates. Plaintext delivery is restricted to a loopback test catcher. Connection testing performs a handshake and optional authentication. Sending a test message requires a separate action. The same single recipient receives approved alerts. Changing the recipient invalidates pending approval and blocks delivery on an old rule. Preview and confirm the rule again.

The password is never returned to the browser. A blank secret preserves the old credential only when its connection identity is unchanged. Delete the profile to remove it. The encrypted local vault is excluded from database backups. The key is in the vault directory by default. Restrict access to that directory. Delivery after a timeout may be uncertain. Manual retries may duplicate messages.

## Password recovery

In account mode select **Forgot password** at /app/. The link works once within 30 minutes. Use at least 12 characters and sign in again. Success revokes previous browser sessions and hosted MCP grants. The request response is identical for unknown addresses and mail delivery failures. Community mode has no account password.

In **Settings → SMTP**, an administrator with the existing invitation management role can save, enable and test a trusted profile, then check **Use this SMTP account for system emails**. This takes effect immediately and persists in accounts.db. Keep both data and vault volumes. Only the selected administrator can uncheck the option. Uncheck it before changing the SMTP profile. Revoking that administrator’s role removes the selection. Give the role only to trusted operators who may handle account recovery links.

Password resets go to the registered address. Reports and tests keep their configured recipient. In Settings → Invitations, create or reopen your own active invitation to send its existing link by email. Each link allows one successful send. Delivery uses the shared sender and consumes no additional invite slot. The recipient can forward the link, so share it privately. Without a shared sender, copy and share the invitation manually.

Existing servers may still pin a workspace with OPENTUBE_RESET_SMTP_OWNER or set OPENTUBE_RESEND_API_KEY. These server overrides lock the dashboard selection. To obtain a workspace ID for an optional server override, run `cd /app && .venv/bin/python -m apps.api.accounts smtp-owner owner@example.org` with the trusted account address.

On opentube.com.tr the shared profile must use smtp.resend.com. Personal SMTP is never used there. Alternatively supply OPENTUBE_RESEND_API_KEY as a server secret. This takes precedence over the saved profile. OPENTUBE_RESET_FROM defaults to info@opentube.com.tr on that domain. Set a verified sender explicitly for other domains. If OPENTUBE_SMTP_HOST restricts outbound delivery, include the sender host.

On other hosts without a selected or pinned sender, recovery uses the target account’s own enabled SMTP connection. Users without one cannot receive a reset email. Configure a central sender before opening registration. Public links use HTTPS and OPENTUBE_PUBLIC_HOST. Loopback links default to http://localhost:3002 and respect OPENTUBE_ACCOUNTS_PORT. Verify delivery on a test account you control. Check server logs for Password reset delivery failed if nothing arrives.

## Channel plan

At signup or in Overview choose up to five topics and three example channel handles or URLs, separated by commas. Saving starts a YouTube lookup. It samples up to 12 recent uploads per example plus a search of up to 20 videos. When only examples are given, repeated title terms guide discovery. The dashboard shows up to six channels and their peak sampled views. Refresh to repeat the lookup or delete the plan to clear the saved results. Add a channel explicitly to include it in tracked statistics.

Media analysis and video dialogs show the most viewed measured sample in the same format when available, its current cover, title patterns and words from up to five leading titles. The median here uses the displayed sample, unlike age-adjusted outlier scores. The cover colors, tonal spread and optional OCR describe the current image. They do not measure historical impressions or CTR. A standalone URL has no channel comparison. Title and cover experiments are rule-based suggestions. Expand Metrics and raw data to inspect source values.

## Comment analysis and AI

Open a video and choose Comments to inspect up to 50 accessible comments. In Media analysis, paste up to 100 comments, one per line, for local processing. Select a word or tone to filter the sample. Turkish and English word lists estimate sentiment, requests, questions and complaints. A comment may match several signals. Sarcasm and ambiguous phrasing can be misclassified.

For optional model analysis open the suggestions panel on the transcript, comment results or channel chat. The send button identifies the model and endpoint. Only the first 100 records, with up to 750 text characters each, are submitted along with record IDs and available timestamps. Expand source references to check each suggestion. The server validates the JSON structure and reference range. Check factual accuracy yourself.

### Model profiles

Use Settings or Chat → Connect AI. Choose one of 50 profile slots and select a provider. For Azure OpenAI enter the resource base URL ending in /openai/v1 and the deployment name. Local presets use loopback in source mode and host.docker.internal in Docker. The service must be reachable from the container. In account mode, presets and custom public HTTPS endpoints on port 443 work by default. Enter your API key in your own profile. Leave OPENTUBE_AI_ENDPOINTS empty for automatic access. If set, only the listed comma-separated base URLs work, including for saved profiles. Administrators can explicitly include trusted internal endpoints.

For a custom provider, select the API protocol, enter an optional label, a base URL and the required authentication method. Use HTTPS for remote endpoints. The app appends the request path displayed under the profile name. Keep credentials out of URLs. The key field remains blank after saving. Changing the base URL, protocol or authentication method clears key reuse. Choose no authentication and save to remove a stored key.

| Protocol | Appended request path | Automatic key format |
| --- | --- | --- |
| OpenAI Chat Completions | /chat/completions | Bearer |
| OpenAI Responses | /responses | Bearer |
| Anthropic Messages | /messages | x-api-key |
| Google Gemini | /models/{model}:generateContent | x-goog-api-key |
| Cohere Chat v2 | /chat | Bearer |
| Ollama | /api/chat | Bearer when a key is present |

List models before saving, or enter the exact model ID manually. Listing contacts only the chosen service. Some services omit discovery, require an API key or list models unsuitable for chat. Save and enable the profile before testing. The test makes a model request and can incur charges. The assistant and source-based analyses can use any enabled profile. Image input, context limits and structured replies depend on the selected model and service. Presets are configuration shortcuts. Regional variants and alternative protocols are listed separately.

Endpoint references include the [Models.dev catalog](https://models.dev/), [Gemini API](https://ai.google.dev/api/generate-content), [Anthropic Messages](https://platform.claude.com/docs/en/api/messages/create), [Cohere Chat](https://docs.cohere.com/v2/reference/chat), [Ollama Cloud](https://docs.ollama.com/cloud), [OpenAI Responses](https://platform.openai.com/docs/api-reference/responses/create) and [Azure OpenAI](https://learn.microsoft.com/en-us/azure/ai-foundry/openai/api-version-lifecycle).

### Media sources

Select a saved channel and video in Media analysis or enter a YouTube watch, Shorts, live or youtu.be link. The app extracts the video ID and requests up to 50 accessible comments automatically. Switch to details, transcript or thumbnail for additional analysis. A CSV-only entry needs a real YouTube link. Private videos, disabled comments or upstream restrictions can leave data unavailable. Use Upload file for local thumbnails, subtitles or video measurements. No file is needed for YouTube.

### Contextual assistant

Answers support Markdown headings, emphasis, lists, tables, links and fenced code. Copy each code block separately. OpenTube setup questions can include relevant sections of the bundled README and guide in the model context. Use the guide link below the answer to verify the instructions.

Open the speech bubble at the bottom right of a page or video dialog. A green indicator means a saved model is enabled. It does not test connectivity. Use Connect AI to configure a profile on the Chat page. The connection test sends a small request and may incur charges. No automatic cloud fallback is used.

The panel and Chat page share a conversation. Use + to start a new one, the history menu to resume, and the trash icon to delete a conversation, its files and any pending tool proposals. Older channel chats migrate into separate conversations. The current message, selected profile, up to 16 recent conversation turns with excerpts and action status, and optional screen and tool data determine the next answer. Older turns remain readable. Changing models can share previous turns with another endpoint.

Open the sliders beside the composer to disable current screen context or MCP access. The app shares selected fields including titles, metrics, filters, visible comments and public IDs. It does not take a screenshot or read credential fields. Asking about comments with an open video can fetch them automatically if they have not been loaded. A request can use multiple model calls. The assistant has its own in-process MCP catalog within the current workspace. External MCP server flags apply separately. Changes, deletion and mail delivery require a proposal reviewed in Settings. Download buttons regenerate exports from current channel data. Verify recommendations and references before acting.

Attach one file per message. Images are resized to JPEG and require a vision-capable endpoint. Text, Markdown, CSV, JSON and subtitles use UTF-8 up to 1 MB and the first 24,000 characters. MP4 and WebM videos, MP3, M4A and WAV audio use local measurements or transcription for up to 120 seconds. Speech needs the optional local model. The model receives the analysis of audio and video. Attachments up to 40 MB are saved in the workspace database and included in backups. Messages can include question forms, metrics, suggestions, inline media and click-to-play YouTube embeds. Rendering depends on the model returning the requested structure. Only approved card types are supported.

## MCP

[Open the MCP connection guide](https://opentube.com.tr/rehber/#mcp). For a hosted account open **Settings → MCP connections** and copy the Streamable HTTP URL, for example `https://opentube.com.tr/mcp`. Paste it into Gemini Connected Apps, Claude Custom Connectors, ChatGPT Apps (developer mode) or a compatible OAuth client. For Codex CLI use `codex mcp add opentube --url https://opentube.com.tr/mcp` and `codex mcp login opentube`. Replace the host for your deployment. Sign in to OpenTube in the browser, check the callback host and account, then choose permissions. Read-only connections have 23 tools within a single account. Request both `opentube.read` and `opentube.write` for the edit option. In **Settings → MCP connections**, choose **Allow editing** even for an existing read-only connection. Verify the account, app and callback host, then confirm. This applies to the current tokens immediately. Choose **Make read only** to remove editing or revoke the entire connection. Restoring edit access never reactivates old proposals. Refresh the client's tool list after changes.

Hosted editors have 66 tools in total. Editor tools can scan or refresh a channel, import CSV, search YouTube, edit bookmarks and groups, and mark notifications read. They can read saved conversations and attachments, inspect media, generate reports, see non-secret profile settings, and call saved models. AI requests may incur costs. Use only trusted clients. The server accepts editor requests up to 56 MiB including base64 overhead. Client limits may be lower.

When a tool returns `pending`, review the proposal in Settings within ten minutes. Tracking, automation changes and runs, deletions, delivery, invitations, profile changes, backup downloads and restricting connections require owner confirmation. API keys are entered only in the dashboard. Invitation links and backup files are returned only to the browser. Access grants cannot approve themselves. A downgrade or revocation also invalidates outstanding editor proposals. Availability and menus depend on the client and plan.

Hosting requires OPENTUBE_ACCOUNTS=1, OPENTUBE_SECURE_COOKIE=1 and OPENTUBE_PUBLIC_HOST set to the bare HTTPS hostname. Proxy /mcp, /.well-known/*, /authorize, /register, /token and /revoke to the web service on its usual port. Preserve Authorization and Host. An unauthenticated MCP request should return HTTP 401 with a Bearer challenge. Do not put an HTML challenge or a second sign-in gateway in front of discovery and token routes.

**Local connection**

 Community clients using stdio need no URL. For Streamable HTTP on the same computer, set OPENTUBE_MCP_TOKEN to a random secret of at least 32 characters, then start the server from the source checkout.

```sh
uv run python -m apps.mcp_server --http
```

Use `http://127.0.0.1:3030/mcp` with `Authorization: Bearer <OPENTUBE_MCP_TOKEN>`. Replace the placeholder privately in the client. Keep the process running. Do not expose this port publicly.

Start the dashboard first. Configure a local MCP client with executable uv and arguments `--directory /absolute/path/to/opentube run python -m apps.mcp_server`. Use the same DATA_DIR as the dashboard. For clients accepting a JSON server map, replace the directory in this example.

```json
{
  "mcpServers": {
    "opentube": {
      "command": "uv",
      "args": ["--directory", "C:/path/to/opentube", "run", "python", "-m", "apps.mcp_server"]
    }
  }
}
```

The default stdio server exposes read-only tools. Public transcript, details, thumbnail and comment requests contact external sources. Read tools also provide CSV and PDF data, title terms, watch groups and measured view shares. Set OPENTUBE_MCP_WRITE=1 in the local server environment to enable editor tools including direct scans, CSV imports, bookmarks, groups and access to chat history and configured AI services. Automation changes, tracking and scan cancellation require dashboard approval. Adding OPENTUBE_MCP_DELETE=1 exposes rule deletion proposals. Adding OPENTUBE_MCP_DELIVERY=1 permits a manual run proposal on an existing email rule. All three settings are off by default. Approve or dismiss each proposal from Settings within ten minutes. A proposal has no effect until approved. Do not share this server with untrusted clients.

This local endpoint does not provide remote TLS termination or OAuth. External checks on Windows used MCP Inspector 2.19.0 to call generate_report over stdio and list 23 read-only tools over authenticated HTTP. MCPorter called detect_outliers over stdio. Use an absolute project directory as shown above when your client starts outside the repository. These checks used synthetic channel data.

The send_report tool requires both write and delivery scopes. It proposes a PDF for the saved recipient. Review the address and report in Settings before approval. Changed snapshots or recipients invalidate the request. Delivery consumes approval before contacting SMTP. Check delivery status before retrying after a network error. These environment flags govern local clients. Hosted editors use OAuth permissions and the same dashboard review step.

### MCP client setup and compatibility

Use the Community source installation for these examples. Run the dashboard and MCP process under the same trusted user, with matching absolute DATA_DIR and OPENTUBE_VAULT paths when overriding the defaults. A separate container volume will not be visible to a host-side process. Keep write permissions disabled unless needed.

| Client | Version checked | Result on Windows |
| --- | --- | --- |
| MCP Inspector | 2.19.0 | stdio report and authenticated HTTP discovery passed |
| MCPorter | 0.18.0 | stdio outlier request passed |
| Codex CLI | 0.177.1 | Isolated app-server profile discovered all 23 read tools including generate_report |
| VS Code | 1.150.0 | Setup example only |
| Claude Desktop | 19.9903.1.0 | Setup example only |
| Claude Code, Cursor, Open WebUI | Unverified | Setup examples only |

For Codex CLI, replace the directory and run the following commands in the intended profile.

```sh
codex mcp add opentube -- uv --directory /absolute/path/to/opentube run python -m apps.mcp_server
codex mcp list
```

For [Claude Code](https://code.claude.com/docs/en/mcp) the local stdio example is `claude mcp add --transport stdio opentube -- uv --directory /absolute/path/to/opentube run python -m apps.mcp_server`. For [Claude Desktop](https://modelcontextprotocol.io/docs/develop/connect-local-servers), merge the mcpServers entry above into the desktop configuration. For Cursor versions accepting mcpServers, merge it into the workspace's .cursor/mcp.json. Prefer an absolute uv executable path when a GUI cannot find the command.

For [VS Code](https://code.visualstudio.com/docs/agents/reference/mcp-configuration), use the following workspace .vscode/mcp.json entry. Review the command before trusting it.

```json
{
  "servers": {
    "opentube": {
      "type": "stdio",
      "command": "uv",
      "args": ["--directory", "/absolute/path/to/opentube", "run", "python", "-m", "apps.mcp_server"]
    }
  }
}
```

For a same-host [Open WebUI](https://docs.openwebui.com/faq/) installation supporting Streamable HTTP and bearer authentication, use the local HTTP endpoint above and configure the token privately. A container has its own loopback network. Avoid exposing this endpoint publicly. Browser-hosted chat services have not been tested.

To verify a connection, follow Atlas Films in the dashboard. Request search_channels, then generate_report with channel_id set to demo. The synthetic dataset contains 18 videos. A successful tool listing alone does not establish end-to-end model behavior.

### Connected MCP clients

Open Settings → MCP connections on the Community dashboard to see active external sessions, the last tool requested, call count and configured permission scopes. The panel refreshes every five seconds. Registered clients appear only after completing the MCP handshake in the same workspace. The built-in assistant calls tools directly and does not create an external connection. For the default Docker container on port 3001, launch stdio with `docker exec -i opentube-opentube-1 /app/.venv/bin/python -m apps.mcp_server`.

Streamable HTTP uses sessions. Initialize first, return the Mcp-Session-Id header on subsequent requests and send DELETE to end the session. Idle HTTP sessions expire after five minutes. An abruptly stopped MCP process can remain listed for up to 45 seconds plus the refresh interval.

Names and versions are reported by clients and do not verify identity. The local mcp-activity.db stores session metadata, without bearer tokens, raw session headers, tool arguments or results. It is separate from workspace exports. On activity or refresh, the server retains the latest 100 closed sessions within seven days. Clear history removes closed records only.


## Browser companion and multilingual captions

See the [installation, privacy and API guide](EXTENSION.md). In Media analysis or a video dialog choose Transcript to load available caption tracks. Select an uploaded or automatic source, then a translation if supplied by YouTube. Changing the selection recalculates metrics for the first 2,000 segments. Use AI suggestions separately to interpret the selected text. The two-minute refresh option is limited to visible comments and details views.
