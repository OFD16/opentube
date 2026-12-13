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
  write: boolean;
};
type Overview = {
  supported: boolean;
  sessions: Session[];
  remote?: boolean;
  url?: string;
  clients?: Grant[];
};
function EditorNotice({ tr }: { tr: boolean }) {
  return (
    <p>
      {tr
        ? "İstemci tarama başlatabilir, CSV içe aktarabilir, grupları ve koleksiyonları düzenleyebilir, bildirimleri okundu yapabilir, sohbetleri ve dosyaları okuyabilir. Kayıtlı yapay zekâ hizmetlerini kullanabilir ve ücret oluşabilir. Silme, otomasyon, e-posta, davet, yedek ve bağlantı ayarları için ayrıca panelde onay gerekir."
        : "The client can scan, import CSV, edit groups and collections, mark alerts read, read chats and files, and use saved AI services which may incur charges. Deletion, automation changes, mail, invitations, backup and connection settings need separate dashboard approval."}
    </p>
  );
}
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
  const [app, set] = useState<{
    name: string;
    origin: string;
    canWrite: boolean;
  }>();
  const [write, edit] = useState(false);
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
        body: JSON.stringify({ allow, account, write }),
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
        <h1>{tr ? "Bağlantı izinleri" : "Connection permissions"}</h1>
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
                ? "Bu uygulama kanallarını, videolarını, raporlarını, takip listelerini ve otomasyonlarını okuyabilir. Yorum ve altyazı gibi herkese açık verileri isteyebilir. Erişimi Ayarlar → MCP bağlantıları bölümünden kaldırabilirsin."
                : "This app can read channels, videos, reports, watchlists and automations, and request public comments and captions. Revoke access in Settings → MCP connections."}
            </p>
            {app.canWrite ? (
              <>
                <label
                  style={{ display: "flex", alignItems: "center", gap: 10 }}
                >
                  <input
                    type="checkbox"
                    disabled={busy}
                    checked={write}
                    style={{ width: 18, height: 18 }}
                    onChange={(e) => edit(e.target.checked)}
                  />
                  {tr ? "Düzenleme izni ver" : "Allow editing"}
                </label>
                {write ? (
                  <EditorNotice tr={tr} />
                ) : (
                  <p>
                    {tr
                      ? "Şu anda yalnızca okuma izni veriyorsun."
                      : "Only read access is selected."}
                  </p>
                )}
              </>
            ) : (
              <p>
                {tr
                  ? "Bu istemci yalnızca okuma izni istedi. Daha sonra Ayarlar → MCP bağlantıları bölümünden düzenleme izni verebilirsin."
                  : "This client requested read access only. You can grant editing later in Settings → MCP connections."}
              </p>
            )}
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
                {write
                  ? tr
                    ? "Okuma ve düzenlemeye izin ver"
                    : "Allow reading and editing"
                  : tr
                    ? "Okuma izni ver"
                    : "Allow read access"}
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

export function McpSessions({
  lang,
  account,
}: {
  lang: Lang;
  account?: string;
}) {
  const t = translate(lang);
  const [data, set] = useState<Overview>(),
    [error, fail] = useState(false),
    [busy, wait] = useState(false);
  const revision = useRef(0);
  const tr = lang === "tr";
  const [copied, mark] = useState(false);
  const [review, setReview] = useState("");
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState("");
  async function setPermission(client: Grant) {
    setSaving(true);
    setNotice("");
    try {
      await call(
        "mcp/grants/" + client.id + "/write",
        client.write ? "DELETE" : "PUT",
        client.write ? undefined : { account, allow: true, write: true },
      );
      setReview("");
      setNotice(
        tr
          ? "Yetki güncellendi. İstemcide araç listesi değişmediyse listeyi yenile."
          : "Access updated. Refresh the client’s tool list if needed.",
      );
      await refresh();
    } catch {
      setNotice(
        tr
          ? "Yetki güncellenemedi. Bağlantıyı ve oturumunu kontrol et."
          : "Could not update access. Check the connection and your session.",
      );
    } finally {
      setSaving(false);
    }
  }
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
              ? "Gemini, Claude, ChatGPT veya başka bir Streamable HTTP istemcisine bu adresi ekle. Girişte okuma veya düzenleme iznini seç. Mevcut bağlantıların izinlerini aşağıdan değiştirebilirsin."
              : "Add this address in Gemini, Claude, ChatGPT or another Streamable HTTP client. Choose read or edit access when signing in. Manage access for existing connections below."}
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
          {notice && <p role="status">{notice}</p>}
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
                  {client.write
                    ? tr
                      ? "Okuma ve düzenleme"
                      : "Read and edit"
                    : tr
                      ? "Salt okunur"
                      : "Read only"}{" "}
                  · {client.seen ? t("mcpLast") : t("mcpStarted")} ·{" "}
                  {date(client.seen || client.created)}
                </small>
              </div>
              <button
                className="outline"
                disabled={busy || saving}
                onClick={() => {
                  if (client.write) {
                    if (
                      confirm(
                        tr
                          ? "Düzenleme izni kaldırılsın mı? Bekleyen değişiklikler geçersiz olur."
                          : "Remove edit access? Pending changes will become invalid.",
                      )
                    )
                      void setPermission(client);
                  } else {
                    setNotice("");
                    setReview(client.id);
                  }
                }}
              >
                {client.write
                  ? tr
                    ? "Salt okunur yap"
                    : "Make read only"
                  : tr
                    ? "Düzenleme izni ver"
                    : "Allow editing"}
              </button>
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
              {review === client.id && !client.write && (
                <section
                  style={{
                    flexBasis: "100%",
                    background: "var(--bg)",
                    padding: 16,
                    borderRadius: 12,
                  }}
                >
                  <strong>
                    {tr ? "Düzenleme yetkisini onayla" : "Confirm edit access"}
                  </strong>
                  <p>
                    <bdi>{client.name}</bdi> · <bdi>{client.origin}</bdi> ·{" "}
                    {account}
                  </p>
                  <p>
                    {tr
                      ? "Bu bağlantının mevcut anahtarları hemen düzenleme yetkisi kazanacak. Yalnızca uygulamayı ve adresi tanıyorsan onayla."
                      : "This connection’s existing tokens will gain edit access immediately. Confirm only if you recognize the app and callback host."}
                  </p>
                  <EditorNotice tr={tr} />
                  <div className="controls">
                    <button
                      className="outline"
                      disabled={saving}
                      onClick={() => setReview("")}
                    >
                      {tr ? "Vazgeç" : "Cancel"}
                    </button>
                    <button
                      className="primary"
                      disabled={saving || !account}
                      onClick={() => setPermission(client)}
                    >
                      {tr
                        ? "Okuma ve düzenlemeye izin ver"
                        : "Allow reading and editing"}
                    </button>
                  </div>
                </section>
              )}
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
