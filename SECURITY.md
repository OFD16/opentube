# Local security

OpenTube Community currently trusts the local OS user. Bind to loopback only. Avoid exposure to a LAN, public reverse proxy or untrusted local users. The dashboard has no application login. Run only trusted database backups and process permitted media. Keep the OS, FFmpeg and upstream metadata dependencies updated.

The database may contain private interests, message history and recipients. Protect data, backups and the credential directory. The local encryption key is stored separately from SQLite alongside the encrypted profiles. Anyone reading the whole vault can recover those profiles. Delete compromised profiles and rotate credentials at the provider.

Video thumbnails and channel avatars contact YouTube from the browser. The server caches public avatar URLs and can retrieve missing channel metadata. Channel scans, live searches, public details and selected automations contact external sources. Provider tests, model requests and approved mail operations use configured endpoints. No platform account or telemetry service is required.

Account SMTP defaults to public destinations on supported encrypted mail ports. Set OPENTUBE_SMTP_HOST to a comma-separated list of exact public mail hostnames to limit access. A blank value allows user choice. Addresses are checked at configuration and pinned at connection time. Restrict outbound traffic at the infrastructure layer as well.

For private reporting, contact the repository owner directly. Omit keys, full profiles and database files from reports.

## Local account mode

The accounts Compose file uses HTTP on loopback with Secure cookies disabled for that environment. Keep it on a trusted device. Cookies share a hostname across ports. Avoid running untrusted local services on that hostname. Registration accepts unverified email addresses. Use invite-only mode for shared machines. There is no automated password recovery.

Each user has a separate SQLite directory and vault under a server-generated workspace ID. Passwords use Argon2id. Session tokens expire after 12 hours. Logout invalidates the token. Use DELETE /api/v1/auth/session?all_devices=true to revoke all sessions for the current account. The host operator has access to all volumes.

Public deployment needs additional work including a trusted TLS endpoint, Secure cookies, an explicit host and origin configuration, abuse limits, operational monitoring and tested backups. With OPENTUBE_AI_ENDPOINTS unset or empty, account mode checks public HTTPS destinations on port 443 at save time and before each AI request. Connections use a validated IP and retain the original hostname for TLS. Redirects are disabled. An explicit list replaces automatic discovery and can grant access to internal services. Only list endpoints trusted for all accounts. Local MCP access is intended for the single-user instance. Public account deployments enable MCP on /mcp with OAuth authorization code and S256 PKCE. Access tokens last one hour. Refresh tokens rotate and expire after 30 days of inactivity. Sign-out does not revoke clients. Revoke grants in Settings → MCP connections. Client names are self-reported. Check the callback host before granting access. Protect accounts.db, which includes registered client credentials and hashed bearer tokens. Apply proxy rate limits to public registration, authorization, token and MCP routes. Keep the public hostname stable.

## Assistant data

Chat messages and uploaded files are stored in the workspace SQLite database. Protect backups accordingly. Deleting a conversation does not remove previously exported backups or data already sent to a provider. Only attach content you may share. The selected provider may receive recent conversation excerpts, a resized image, text excerpts, media analysis and tool results. Screen context and assistant tool use can be turned off separately. Model output is untrusted. Review every proposed change, mail destination and schedule before approval. Video previews can contact YouTube. The assistant renders predefined controls and escaped text.

Editor access requires explicit owner consent at OAuth authorization or in the signed-in dashboard. Granting editing in Settings applies immediately to the selected connection’s existing access and refresh tokens, including older connections originally registered for read access. A downgrade invalidates pending proposals permanently. It includes reading chats, files and non-secret configuration, running scans, changing collections and watch groups, and using configured AI services. Review proposals in OpenTube. Revoke compromised connections immediately. Existing read-only tokens cannot acquire edit permission by refreshing.
