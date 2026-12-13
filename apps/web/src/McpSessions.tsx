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
type Overview = { supported: boolean; sessions: Session[] };

export function McpSessions({ lang }: { lang: Lang }) {
  const t = translate(lang);
  const [data, set] = useState<Overview>(),
    [error, fail] = useState(false),
    [busy, wait] = useState(false);
  const revision = useRef(0);
  async function refresh(clear = false) {
    const id = ++revision.current;
    wait(true);
    try {
      if (clear) await call("mcp/sessions/history", "DELETE");
      const next = await call("mcp/sessions");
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
