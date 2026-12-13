import { useEffect, useState } from "react";
import { UserPlus, Copy, Trash2 } from "lucide-react";
import type { Lang } from "./studioText";
import { call } from "./Studio";

type Summary = {
  manager: boolean;
  remaining: number | null;
  quota: number;
  active: {
    id: string;
    expires: number;
    mine: boolean;
    emailed?: boolean;
    issuer: string | null;
  }[];
  joined: number;
  recent: { joined: number; issuer: string | null; guest: string }[];
};
export function Invitations({ lang, mail }: { lang: Lang; mail?: boolean }) {
  const tr = lang === "tr";
  const [summary, setSummary] = useState<Summary>();
  const [limit, setLimit] = useState("");
  const items = summary?.active ?? [];
  const full = summary?.remaining === 0;
  async function refresh() {
    const data: Summary = await call("auth/invites?summary=true");
    setSummary(data);
    setLimit(String(data.quota));
    setIssued((old) =>
      data.active.some((i) => i.id === old?.id) ? old : undefined,
    );
  }
  const [issued, setIssued] = useState<{ code: string; id: string }>();
  const code = issued?.code || "";
  const [busy, setBusy] = useState(false);
  const [sent, markSent] = useState<string[]>([]);
  const [note, setNote] = useState("");
  async function update(action?: string) {
    setBusy(true);
    setNote("");
    try {
      if (action === "policy") {
        await call("auth/invites/policy", "PUT", { quota: Number(limit) });
        setNote(tr ? "Davet limiti kaydedildi." : "Invitation limit saved.");
      } else if (action === "create")
        setIssued(await call("auth/invites", "POST"));
      else if (action) await call("auth/invites/" + action, "DELETE");
      await refresh();
    } catch (error) {
      if (error instanceof Error && error.message === "inviteLimit") {
        setNote(tr ? "Davet hakkın kalmadı." : "No invitations remaining.");
        await refresh().catch(() => {});
        return;
      }
      setNote(
        tr
          ? "Davetler güncellenemedi. Yetkini kontrol et."
          : "Unable to update invitations. Check permissions.",
      );
    } finally {
      setBusy(false);
    }
  }
  useEffect(() => {
    update();
  }, []);
  const link = location.origin + "/app/#invite=" + code;
  async function copy(value: string) {
    try {
      await navigator.clipboard.writeText(value);
      setNote(tr ? "Kopyalandı" : "Copied");
    } catch {
      setNote(tr ? "Bağlantıyı seçip kopyala." : "Select and copy the link.");
    }
  }
  async function copyExisting(id: string) {
    setBusy(true);
    setNote("");
    setIssued(undefined);
    try {
      const invitation = await call("auth/invites/" + id + "/copy", "POST");
      setIssued(invitation);
      await copy(location.origin + "/app/#invite=" + invitation.code);
    } catch {
      setNote(
        tr
          ? "Davet alınamadı. Kullanılmış veya süresi dolmuş olabilir."
          : "Invitation unavailable. It may have been used or expired.",
      );
      await refresh().catch(() => {});
    } finally {
      setBusy(false);
    }
  }
  return (
    <article className="invites">
      <h2>
        <UserPlus />
        {tr ? "Davetler" : "Invitations"}
      </h2>
      {summary && (
        <>
          <div className="inviteStats">
            <span>
              {tr ? "Kalan hak" : "Remaining"}
              <strong>
                {summary.manager
                  ? tr
                    ? "Sınırsız"
                    : "Unlimited"
                  : summary.remaining + " / " + summary.quota}
              </strong>
            </span>
            <span>
              {tr ? "Bekleyen" : "Pending"}
              <strong>{items.length}</strong>
            </span>
            <span>
              {tr ? "Katılan" : "Joined"}
              <strong>{summary.joined}</strong>
            </span>
          </div>
          {summary.manager ? (
            <details className="invitePolicy">
              <summary>
                {tr
                  ? "Yönetici · Kullanıcı başına davet limiti"
                  : "Admin · Invitation limit per member"}{" "}
                ({summary.quota})
              </summary>
              <p>
                {tr
                  ? "Mevcut ve yeni normal kullanıcılar için geçerlidir. Limiti düşürmek mevcut bağlantıları iptal etmez."
                  : "Applies to current and new members. Lowering the limit preserves existing links."}
              </p>
              <div className="controls">
                <label>
                  {tr ? "Davet limiti" : "Invite limit"}
                  <input
                    type="number"
                    min={0}
                    max={10000}
                    value={limit}
                    onChange={(e) => setLimit(e.target.value)}
                  />
                </label>
                <button
                  className="outline"
                  disabled={
                    busy ||
                    !/^\d+$/.test(limit) ||
                    Number(limit) > 10000 ||
                    Number(limit) === summary.quota
                  }
                  onClick={() => update("policy")}
                >
                  {tr ? "Limiti kaydet" : "Save limit"}
                </button>
              </div>
            </details>
          ) : (
            <p>
              {tr
                ? "Bekleyen her bağlantı bir hak ayırır. Kullanılmadan iptal edilen veya süresi dolan bağlantıların hakkı geri gelir. Katılan kişiler birer hakkı kalıcı olarak kullanır."
                : "A pending link reserves one invitation. Expired or revoked unused links restore it. Each successful signup uses one permanently."}
            </p>
          )}
        </>
      )}
      <p>
        {tr
          ? "Her bağlantı tek kişilik ve 24 saat geçerli. Aktif davetlerini tekrar kopyalamak ek hak kullanmaz."
          : "Each link works once and expires after 24 hours. Copying an active invitation uses no extra slots."}
      </p>
      <div className="controls">
        <button
          className="primary"
          disabled={busy || !summary || full}
          onClick={() => update("create")}
        >
          {tr ? "Davet oluştur" : "Create invitation"}
        </button>
        <button className="outline" disabled={busy} onClick={() => update()}>
          {tr ? "Yenile" : "Refresh"}
        </button>
      </div>
      {code && (
        <div className="inviteLink">
          <strong>#{issued?.id.slice(0, 8)}</strong>
          <input
            readOnly
            value={link}
            aria-label={tr ? "Davet bağlantısı" : "Invitation link"}
            onFocus={(e) => e.target.select()}
          />
          {mail &&
            issued &&
            (sent.includes(issued.id) ||
            items.some((i) => i.id === issued.id && i.emailed) ? (
              <p>
                {tr
                  ? "Davet e-posta ile gönderildi."
                  : "Invitation sent by email."}
              </p>
            ) : (
              <form
                key={issued.id}
                className="controls"
                style={{
                  height: "auto",
                  padding: 0,
                  background: "none",
                  border: 0,
                }}
                onSubmit={async (e) => {
                  e.preventDefault();
                  const email = String(
                    new FormData(e.currentTarget).get("email"),
                  ).trim();
                  setBusy(true);
                  setNote("");
                  try {
                    await call("auth/invites/" + issued.id + "/email", "POST", {
                      email,
                      en: !tr,
                    });
                    markSent((old) => [...old, issued.id]);
                  } catch (err) {
                    const reason = (err as Error).message;
                    if (reason === "inviteSent")
                      markSent((old) => [...old, issued.id]);
                    else
                      setNote(
                        reason === "rateLimit"
                          ? tr
                            ? "Gönderim sınırına ulaştın. Daha sonra tekrar dene."
                            : "Sending limit reached. Try again later."
                          : tr
                            ? "E-posta gönderilemedi. Bağlantıyı kopyalayabilirsin."
                            : "Email delivery failed. You can still copy the link.",
                      );
                  } finally {
                    setBusy(false);
                  }
                }}
              >
                <input
                  style={{ flex: "1 1 200px", minWidth: 0 }}
                  type="email"
                  maxLength={254}
                  name="email"
                  required
                  aria-label={tr ? "Davet alıcısı" : "Invite recipient"}
                  placeholder="name@example.com"
                />
                <button className="primary" disabled={busy}>
                  {tr ? "E-posta ile gönder" : "Send by email"}
                </button>
              </form>
            ))}
          <div className="controls">
            <button className="outline" onClick={() => copy(link)}>
              <Copy />
              {tr ? "Bağlantıyı kopyala" : "Copy link"}
            </button>
            <button className="outline" onClick={() => copy(code)}>
              {tr ? "Kodu kopyala" : "Copy code"}
            </button>
            <button onClick={() => setIssued(undefined)}>
              {tr ? "Gizle" : "Hide"}
            </button>
          </div>
        </div>
      )}
      <div role="status">{note}</div>
      <h3>
        {tr ? "Aktif davetler" : "Active invitations"} · {items.length}
      </h3>
      {items.map((item) => (
        <div key={item.id} className="inviteRow">
          <span>
            {summary?.manager && (item.issuer || (tr ? "Sunucu" : "Server"))} #
            {item.id.slice(0, 8)} · {tr ? "Son kullanım" : "Expires"}{" "}
            {new Date(item.expires * 1000).toLocaleString(lang)}
          </span>
          {item.mine && (
            <button
              className="outline"
              disabled={busy}
              onClick={() => copyExisting(item.id)}
            >
              <Copy />
              {tr ? "Tekrar kopyala" : "Copy again"}
            </button>
          )}
          <button
            className="outline"
            disabled={busy}
            onClick={() => {
              if (
                confirm(
                  tr ? "Bu davet iptal edilsin mi?" : "Revoke this invitation?",
                )
              )
                update(item.id);
            }}
          >
            <Trash2 />
            {tr ? "İptal et" : "Revoke"}
          </button>
        </div>
      ))}
      {!!summary?.recent.length && (
        <details className="invitePolicy">
          <summary>
            {tr ? "Davetle katılanlar" : "Joined by invitation"} ·{" "}
            {summary.recent.length}
          </summary>
          {summary.recent.map((entry, i) => (
            <div className="inviteRow" key={i}>
              <span>
                {entry.issuer && entry.issuer + " → "}
                {entry.guest}
              </span>
              <small>
                {new Date(entry.joined * 1000).toLocaleString(lang)}
              </small>
            </div>
          ))}
        </details>
      )}
    </article>
  );
}
