# Local operator guide

## Automations and notifications

Follow a channel. Create an outlier alert, weekly report or small-creator rule. Pick a five-field cron schedule, an interval in minutes or a single local date and time. Preview checks the IANA timezone and shows up to three runs. Confirm within ten minutes. Editing requires a fresh confirmation. The default daily threshold includes a video scoring exactly 5×.

To exercise the sample, follow Atlas Films, set the lookback to 2,000 hours, preview, confirm and run now. The sample outlier is older than a day. Read the alert under Notifications. The same alert rule only adds each video once. Weekly reports can repeat. Deleting a rule also removes its run and alert history.

Chat offers a model-free rule parser. Try “Her gün saat 09.00'da takip listemde son 24 saatte yayımlanmış 5× üzerindeki videoları bul.” Adding “mail” requests the configured recipient. This parser understands the displayed daily pattern. When a provider is selected, the separate Draft with model action sends only the entered instruction and schema guidance to that provider. This action may incur charges. The returned schedule must pass a strict schema. The local app supplies the configured email recipient. Always verify the time, threshold, destination and scope before approving. Model text cannot directly run actions.

The process must remain active. After sleep, missed schedules coalesce into one due run using the current lookback. There is no reconstruction of pre-tracking data. Runs display sample size, matches and a PDF link. Collection failures retry after 1, 5 and 15 minutes. Delayed measurements may affect partial runs.

## SMTP

Save a host, port, TLS mode, sender and recipient in Settings. Enable the profile. STARTTLS and implicit TLS check certificates. Plaintext delivery is restricted to a loopback test catcher. Connection testing performs a handshake and optional authentication. Sending a test message requires a separate action. The same single recipient receives approved alerts. Changing the recipient invalidates pending approval and blocks delivery on an old rule. Preview and confirm the rule again.

The password is never returned to the browser. A blank secret preserves the old credential only when its connection identity is unchanged. Delete the profile to remove it. The encrypted local vault is excluded from database backups. The key is in the vault directory by default. Restrict access to that directory. Delivery after a timeout may be uncertain. Manual retries may duplicate messages.

## Comment analysis and AI

Open a video and choose Comments to inspect up to 50 accessible comments. In Media analysis, paste up to 100 comments, one per line, for local processing. Select a word or tone to filter the sample. Turkish and English word lists estimate sentiment, requests, questions and complaints. A comment may match several signals. Sarcasm and ambiguous phrasing can be misclassified.

For optional model analysis open the suggestions panel on the transcript, comment results or channel chat. The send button identifies the model and endpoint. Only the first 100 records, with up to 750 text characters each, are submitted along with record IDs and available timestamps. Expand source references to check each suggestion. The server validates the JSON structure and reference range. Check factual accuracy yourself.

Choose a profile in Settings. Provide an Ollama root URL and model or an OpenAI-compatible base URL including the required API prefix, such as /v1. Remote endpoints require HTTPS. A local HTTP endpoint must use loopback. Enable, save and use the connection test. Model listing requires a compatible tags or models endpoint. Profile zero is the default. Select another enabled profile in Chat to change models.

Chat sends a question and up to 30 stored video records to the selected endpoint. The connection test sends a small request and may incur charges. No automatic cloud fallback is used. Answers can be wrong. Check video IDs and underlying counts. Delete chat history using the chat controls. Use a saved channel for model requests.

## MCP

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

The default stdio server exposes read-only tools. Public transcript, details, thumbnail and comment requests contact external sources. Read tools also provide CSV and PDF data, title terms, watch groups and measured view shares. Set OPENTUBE_MCP_WRITE=1 in the server environment to allow proposals for in-app creation, edits, local runs, tracking changes, scan cancellation, pause and resume. Adding OPENTUBE_MCP_DELETE=1 exposes rule deletion proposals. Adding OPENTUBE_MCP_DELIVERY=1 permits a manual run proposal on an existing email rule. All three settings are off by default. Approve or dismiss each proposal from Settings within ten minutes. A proposal has no effect until approved. Do not share this server with untrusted clients.

For local Streamable HTTP, set OPENTUBE_MCP_TOKEN to a strong random secret of at least 32 characters and run `uv run python -m apps.mcp_server --http`. The endpoint is http://127.0.0.1:3030/mcp. Use the Authorization bearer header. This local endpoint does not provide remote TLS termination or OAuth. External checks on Windows used MCP Inspector 2.19.0 to call generate_report over stdio and list 23 read-only tools over authenticated HTTP. MCPorter called detect_outliers over stdio. Use an absolute project directory as shown above when your client starts outside the repository. These checks used synthetic channel data.

The send_report tool requires both write and delivery scopes. It proposes a PDF for the saved recipient. Review the address and report in Settings before approval. Changed snapshots or recipients invalidate the request. Delivery consumes approval before contacting SMTP. Check delivery status before retrying after a network error. Use MCP with the Community workspace only.
