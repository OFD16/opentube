import { useEffect, useState, useRef } from "react";
import { Cable, RefreshCw, History, Plug } from "lucide-react";
import { call } from "./Studio";
import { translate, type Lang } from "./studioText";
import { messages } from "./messages";

type Session = {
  id: string;
  name: string;
  version: string;
  transport: string;
  scopes: string;
  started: number;
  seen: number;
  ended: number | null;
  tool: string;
  calls: number;
};
type Grant = {
  id: string;
  name: string;
  origin: string;
  created: number;
  seen: number | null;
};
type Overview = {
  supported: boolean;
  sessions: Session[];
  remote?: boolean;
  url?: string;
  clients?: Grant[];
};
export function Consent({
  account,
  lang,
  ticket,
}: {
  account: string;
  lang: Lang;
  ticket: string;
}) {
  const tr = lang === "tr";
  const [app, set] = useState<{ name: string; origin: string }>();
  const [error, fail] = useState(false);
  const [busy, wait] = useState(false);
  const path = "/api/v1/mcp/consent/" + ticket;
  useEffect(() => {
    fetch(path)
      .then((r) => {
        if (!r.ok) throw Error();
        return r.json();
      })
      .then(set)
      .catch(() => fail(true));
  }, [path]);
  async function decide(allow: boolean) {
    wait(true);
    try {
      const response = await fetch(path, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ allow, account }),
      });
      if (!response.ok) throw Error();
      const { redirect } = await response.json();
      location.replace(redirect);
    } catch {
      fail(true);
    }
  }
  return (
    <main className="access">
      <article style={{ overflowWrap: "anywhere" }}>
        <strong>OpenTube · MCP</strong>
        <h1>{tr ? "Okuma izni verilsin mi?" : "Allow read access?"}</h1>
        {error ? (
          <p role="alert">
            {tr
              ? "Bu istek geçersiz veya süresi doldu. Bağlantıyı istemciden yeniden başlat."
              : "Request invalid or expired. Reconnect from your client."}
          </p>
        ) : app ? (
          <>
            <h2>
              <bdi>{app.name}</bdi>
            </h2>
            <p>{tr ? "Geri dönüş adresi" : "Callback host"}</p>
            <code dir="ltr">{app.origin}</code>
            <p>
              {tr
                ? "Uygulama adı istemci tarafından belirtilir. Yalnızca kendin başlattığın ve adresine güvendiğin bağlantıyı onayla."
                : "The app supplies its own name. Approve only connections you initiated and whose callback host you trust."}
            </p>
            <strong>{account}</strong>
            <p>
              {tr
                ? "Bu uygulama kanallarını, videolarını, raporlarını, takip listelerini ve otomasyonlarını okuyabilir. Yorum ve altyazı gibi herkese açık verileri isteyebilir. Değişiklik yapamaz. Erişimi Ayarlar → MCP bağlantıları bölümünden kaldırabilirsin."
                : "This app can read channels, videos, reports, watchlists and automations, and request public comments and captions. It cannot make changes. Revoke access in Settings → MCP connections."}
            </p>
            <div className="controls">
              <button
                className="outline"
                disabled={busy}
                onClick={() => decide(false)}
              >
                {tr ? "Reddet" : "Deny"}
              </button>
              <button
                className="primary"
                disabled={busy}
                onClick={() => decide(true)}
              >
                {tr ? "Okuma izni ver" : "Allow read access"}
              </button>
            </div>
          </>
        ) : (
          <p>{messages[lang].loading}</p>
        )}
        <a href="/app/">{tr ? "OpenTube’a dön" : "Back to OpenTube"}</a>
      </article>
    </main>
  );
}

export function McpSessions({ lang }: { lang: Lang }) {
  const t = translate(lang);
  const [data, set] = useState<Overview>(),
    [error, fail] = useState(false),
    [busy, wait] = useState(false);
  const revision = useRef(0);
  const tr = lang === "tr";
  const [copied, mark] = useState(false);
  async function refresh(clear = false) {
    const id = ++revision.current;
    wait(true);
    try {
      if (clear) await call("mcp/sessions/history", "DELETE");
      const next = await call("mcp/sessions");
      if (next.remote) Object.assign(next, await call("mcp/grants"));
      if (id === revision.current) {
        set(next);
        fail(false);
      }
    } catch {
      if (id === revision.current) fail(true);
    } finally {
      if (id === revision.current) wait(false);
    }
  }
  useEffect(() => {
    refresh();
    const tick = () => {
      if (!document.hidden) refresh();
    };
    const timer = setInterval(tick, 5000);
    document.addEventListener("visibilitychange", tick);
    return () => {
      revision.current++;
      clearInterval(timer);
      document.removeEventListener("visibilitychange", tick);
    };
  }, []);
  const active = data?.sessions.filter((s) => s.ended === null) || [];
  const past = data?.sessions.filter((s) => s.ended !== null) || [];
  const date = (n: number) =>
    new Date(n * 1000).toLocaleString(lang, {
      dateStyle: "short",
      timeStyle: "medium",
    });
  function item(s: Session) {
    return (
      <div key={s.id} className="mcpSession">
        <div className="mcpClient">
          <strong>
            <i className={s.ended === null ? "online" : ""} />
            {s.name || t("unknown")}
          </strong>
          <small>
            {s.transport.toUpperCase()} {s.version && " · " + s.version}
          </small>
        </div>
        <div>
          <small>{t("mcpAccess")}</small>
          <span>
            {s.scopes
              .split(",")
              .map((k) => t("scope_" + k))
              .join(" · ")}
          </span>
        </div>
        <div>
          <small>
            {t("mcpTool")} · {s.calls}
          </small>
          <code>{s.tool || "—"}</code>
        </div>
        <div>
          <small>
            {t("mcpStarted")} · {date(s.started)}
          </small>
          <span>
            {s.ended ? t("mcpEnded") : t("mcpLast")} · {date(s.ended || s.seen)}
          </span>
        </div>
      </div>
    );
  }
  return (
    <article className="mcpSessions">
      <div className="mcpTop">
        <Cable />
        <h2>{t("mcpConnections")}</h2>
        {data?.supported && !error && (
          <span className="mcpCount" aria-live="polite">
            {active.length} {t("mcpActive")}
          </span>
        )}
        <button
          className="outline"
          disabled={busy}
          aria-label={t("mcpRefresh")}
          title={t("mcpRefresh")}
          onClick={() => refresh()}
        >
          <RefreshCw />
        </button>
      </div>
      <a
        className="outline"
        href="/rehber/#mcp"
        target="_blank"
        rel="noopener noreferrer"
      >
        {lang === "tr" ? "MCP bağlantı rehberi ↗" : "MCP connection guide ↗"}
      </a>
      {error ? (
        <p role="alert" className="error">
          {t("mcpError")}
        </p>
      ) : !data ? (
        <p>{messages[lang].loading}</p>
      ) : data.remote && data.url ? (
        <>
          <p>
            {tr
              ? "Gemini, Claude, ChatGPT veya başka bir Streamable HTTP istemcisine bu adresi ekle. OpenTube hesabınla okuma izni ver."
              : "Add this address in Gemini, Claude, ChatGPT or another Streamable HTTP client. Grant read access with your OpenTube account."}
          </p>
          <div className="controls">
            <input
              style={{ flex: "1 1 220px" }}
              aria-label="MCP URL"
              value={data.url}
              readOnly
              onFocus={(e) => e.target.select()}
            />
            <button
              className="outline"
              onClick={async () => {
                try {
                  await navigator.clipboard.writeText(data.url!);
                  mark(true);
                  setTimeout(() => mark(false), 2000);
                } catch {
                  document
                    .querySelector<HTMLInputElement>('[aria-label="MCP URL"]')
                    ?.select();
                }
              }}
            >
              {copied
                ? tr
                  ? "Kopyalandı"
                  : "Copied"
                : tr
                  ? "Adresi kopyala"
                  : "Copy URL"}
            </button>
          </div>
          {!data.clients?.length && <p>{t("mcpEmpty")}</p>}
          {data.clients?.map((client) => (
            <div className="inviteRow" key={client.id}>
              <div>
                <strong>
                  <bdi>{client.name}</bdi>
                </strong>{" "}
                · <bdi>{client.origin}</bdi>
                <br />
                <small>
                  {tr ? "Salt okunur" : "Read only"} ·{" "}
                  {client.seen ? t("mcpLast") : t("mcpStarted")} ·{" "}
                  {date(client.seen || client.created)}
                </small>
              </div>
              <button
                className="outline"
                disabled={busy}
                onClick={async () => {
                  if (
                    !confirm(
                      tr
                        ? "Bu bağlantının erişimi kaldırılsın mı?"
                        : "Revoke this connection?",
                    )
                  )
                    return;
                  try {
                    await call("mcp/grants/" + client.id, "DELETE");
                    await refresh();
                  } catch {
                    fail(true);
                  }
                }}
              >
                {tr ? "Erişimi kaldır" : "Revoke access"}
              </button>
            </div>
          ))}
        </>
      ) : !data.supported ? (
        <p>{t("mcpCommunity")}</p>
      ) : (
        <>
          {active.length ? (
            active.map(item)
          ) : (
            <div className="mcpEmpty">
              <Plug />
              <div>
                <strong>{t("mcpEmpty")}</strong>
                <small>{t("mcpHelp")}</small>
              </div>
            </div>
          )}
          <details>
            <summary>
              <History />
              {t("mcpPast")} ({past.length})
            </summary>
            {past.length > 0 && (
              <button
                className="outline"
                disabled={busy}
                onClick={() => {
                  if (confirm(t("mcpConfirm"))) refresh(true);
                }}
              >
                {t("clear")}
              </button>
            )}
            <small>{t("mcpRetention")}</small>
            <div className="mcpPast">{past.map(item)}</div>
          </details>
          <small>{t("mcpNotice")}</small>
        </>
      )}
    </article>
  );
}
