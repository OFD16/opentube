import { useEffect, useState } from "react";
import { UserPlus, Copy, Trash2 } from "lucide-react";
import type { Lang } from "./studioText";
import { call } from "./Studio";

export function Invitations({ lang }: { lang: Lang }) {
  const tr = lang === "tr";
  const [items, setItems] = useState<{ id: string; expires: number }[]>([]);
  const [issued, setIssued] = useState<{ code: string; id: string }>();
  const code = issued?.code || "";
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");
  async function update(action?: string) {
    setBusy(true);
    setNote("");
    try {
      if (action === "create") setIssued(await call("auth/invites", "POST"));
      else if (action) {
        await call("auth/invites/" + action, "DELETE");
      }
      const list: { id: string; expires: number }[] =
        await call("auth/invites");
      setItems(list);
      setIssued((old) =>
        list.some((i) => i.id === old?.id) ? old : undefined,
      );
    } catch {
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
  return (
    <article className="invites">
      <h2>
        <UserPlus />
        {tr ? "Davetler" : "Invitations"}
      </h2>
      <p>
        {tr
          ? "Her bağlantı tek kişilik ve 24 saat geçerli. Bağlantıyı yalnızca oluşturduğun anda görebilirsin."
          : "Each link works once and expires after 24 hours. It is only visible when created."}
      </p>
      <div className="controls">
        <button
          className="primary"
          disabled={busy}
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
            #{item.id.slice(0, 8)} · {tr ? "Son kullanım" : "Expires"}{" "}
            {new Date(item.expires * 1000).toLocaleString(lang)}
          </span>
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
    </article>
  );
}
