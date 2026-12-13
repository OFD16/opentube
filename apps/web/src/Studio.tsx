import { Brief, ranked } from "./Brief";
import { Invitations } from "./Invitations";
import { McpSessions } from "./McpSessions";
import { Profiles } from "./Providers";
import { ChatView, useAssistant, useScreen } from "./Assistant";
import { MediaSources } from "./MediaSources";
import { useState, useEffect, type ReactNode } from "react";
import { Art } from "./Art";
import { messages } from "./messages";
import { translate, type Lang } from "./studioText";
import type { Report } from "./main";
import { Bookmark, Check } from "lucide-react";

export async function call(path: string, method = "GET", data?: unknown) {
  const form = data instanceof FormData;
  const res = await fetch("/api/v1/" + path, {
    method,
    headers: form ? {} : { "Content-Type": "application/json" },
    body: form ? data : JSON.stringify(data),
  });
  const body = await res.json();
  if (!res.ok)
    throw Error(typeof body.detail === "string" ? body.detail : "error");
  return body;
}

type Props = {
  account?: string;
  canInvite?: boolean;
  lang: Lang;
  page: number;
  c?: Report;
  channels: import("./main").Channel[];
  go: (p: number) => void;
  scan: (s: string) => void;
};
type Item = Report["videos"][number] & {
  channel: string;
  subscribers: number | null;
  label: string | null;
  channel_id: string;
};
function useTask(lang: Lang) {
  const [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  const t = translate(lang),
    m = messages[lang];
  async function task(fn: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await fn();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const status = (
    <div role="status">
      {busy && <p>{m.loading}</p>}
      {error && (
        <p className="error">
          {error === "unavailable"
            ? m.unavailable
            : t(error) === error
              ? m.error
              : t(error)}
        </p>
      )}
    </div>
  );
  return { task, status, error, busy, t, m };
}

export function Format({
  lang,
  value,
  set,
}: {
  lang: Lang;
  value: string;
  set: (s: string) => void;
}) {
  const t = translate(lang);
  return (
    <select
      aria-label={t("format")}
      value={value}
      onChange={(e) => set(e.target.value)}
    >
      <option value="">{t("all")}</option>
      <option value="video">Video</option>
      <option value="short">Shorts</option>
    </select>
  );
}

function Discovery({ lang, page, scan }: Props) {
  const { task, status, busy, t, m } = useTask(lang);
  const [items, setItems] = useState<Item[]>([]),
    [q, setQ] = useState(""),
    [remote, setRemote] = useState(false),
    [enrich, check] = useState(false),
    [fmt, setFmt] = useState(""),
    [max, setMax] = useState(""),
    [min, setMin] = useState(""),
    [age, setAge] = useState(0),
    [sort, setSort] = useState("speed"),
    [count, setCount] = useState(20);
  function load(live = false) {
    task(async () => {
      const results = live
        ? await call("discover/search?enrich=" + enrich, "POST", {
            query: q,
            lang,
          })
        : await call("discover");
      setRemote(live);
      setItems(results);
      setCount(20);
    });
  }
  useEffect(() => load(), []);
  const speed = (v: Item) =>
    v.speed ??
    (v.views != null && v.published && Date.now() / 1000 > v.published
      ? (v.views * 3600) / (Date.now() / 1000 - v.published)
      : null);
  const value = (v: Item) =>
    sort === "speed" ? speed(v) : v[sort as "views" | "score" | "published"];
  const rows = items
    .filter(
      (v) =>
        (page !== 6 || v.label) &&
        (!fmt || v.format === fmt) &&
        (!max || (v.subscribers !== null && v.subscribers <= +max)) &&
        (!min || (v.views !== null && v.views >= +min)) &&
        (!age ||
          (v.published && v.published >= Date.now() / 1000 - age * 86400)) &&
        (remote ||
          [v.title, v.label, v.channel]
            .join(" ")
            .toLocaleLowerCase(lang)
            .includes(q.toLocaleLowerCase(lang))),
    )
    .sort((a, b) => (value(b) ?? -Infinity) - (value(a) ?? -Infinity));
  const totals = new Map<string, number>();
  for (const v of rows)
    if (v.channel_id && v.views != null)
      totals.set(v.channel_id, (totals.get(v.channel_id) || 0) + v.views);
  useScreen({
    filter: q,
    fmt,
    min,
    max,
    age,
    sort,
    results: rows
      .slice(0, Math.min(count, 30))
      .map(({ id, title, channel, channel_id, views, score, label }) => ({
        id,
        title,
        channel,
        channel_id,
        views,
        score,
        label,
      })),
  });
  const volume = [...totals.values()].reduce((sum, v) => sum + v, 0);
  return (
    <>
      <div className="controls">
        <input
          placeholder={m.filter}
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        {page === 5 && (
          <>
            <button
              className="primary"
              disabled={busy || !q.trim()}
              onClick={() => load(true)}
            >
              {t("live")}
            </button>
            <label>
              <input
                type="checkbox"
                checked={enrich}
                onChange={(e) => check(e.target.checked)}
              />
              {t("real")}
            </label>
            <button
              className="outline"
              onClick={() => {
                setQ("");
                load();
              }}
            >
              {t("local")}
            </button>
          </>
        )}
      </div>
      <div className="controls">
        <Format lang={lang} value={fmt} set={setFmt} />
        <input
          type="number"
          min={0}
          placeholder={t("maxSubs")}
          value={max}
          onChange={(e) => setMax(e.target.value)}
        />
        <input
          type="number"
          min={0}
          placeholder={t("minViews")}
          value={min}
          onChange={(e) => setMin(e.target.value)}
        />
        <select aria-label={t("age")} onChange={(e) => setAge(+e.target.value)}>
          {[0, 1, 7, 30, 90, 365].map((n) => (
            <option key={n} value={n}>
              {n ? n + " " + m.days : m.all}
            </option>
          ))}
        </select>
        <select aria-label={m.sort} onChange={(e) => setSort(e.target.value)}>
          {["speed", "views", "published", "score"].map((s, i) => (
            <option key={s} value={s}>
              {[t("speed"), m.views, m.date, m.score][i]}
            </option>
          ))}
        </select>
      </div>
      {status}
      <p>
        {remote ? "YouTube" : t("local")} · {items.length} {m.scanned} ·{" "}
        {rows.length} {t("results")} · {t("missing")}
      </p>
      {volume > 0 && (
        <p>
          {t("matched")} · {totals.size} · {t("competition")} ·{" "}
          {((100 * Math.max(...totals.values())) / volume).toFixed(1)}%
        </p>
      )}
      {!rows.length && !busy && <p>{m.empty}</p>}
      {rows.slice(0, count).map((v) => (
        <article className="hit" key={v.id}>
          <div className="thumb">
            <Art id={v.id} />
          </div>
          <div>
            <strong>{v.title}</strong>
            <br />
            <small>
              {v.channel} {v.channel_id === "demo" && m.demo} ·{" "}
              {v.subscribers?.toLocaleString(lang) ?? "—"} {m.stats[0]} ·{" "}
              {v.views?.toLocaleString(lang) ?? "—"} {m.views}
            </small>
            <br />
            <small>
              {speed(v)?.toLocaleString(lang, { maximumFractionDigits: 1 }) ??
                "—"}{" "}
              {t("speed")} · {t(v.speed != null ? "diff" : "avg")}{" "}
              {v.label && " · " + v.label}
            </small>
          </div>
          <div className="actions">
            {!v.id.startsWith("sample") && !v.id.startsWith("csv-") && (
              <a
                target="_blank"
                rel="noreferrer"
                href={"https://youtu.be/" + v.id}
              >
                YouTube
              </a>
            )}
            {remote ? (
              <button
                disabled={!v.channel_id}
                onClick={() =>
                  scan("https://youtube.com/channel/" + v.channel_id)
                }
              >
                {m.go}
              </button>
            ) : (
              <button
                aria-label={t("saved")}
                onClick={() => {
                  const label = v.label ? "" : prompt(t("tag"), t("saved"));
                  if (label !== null)
                    task(async () => {
                      await call(
                        "collections/" +
                          v.id +
                          "?label=" +
                          encodeURIComponent(label),
                        "PUT",
                      );
                      setItems(
                        items.map((x) => (x === v ? { ...x, label } : x)),
                      );
                    });
                }}
              >
                {v.label ? <Check /> : <Bookmark />}
              </button>
            )}
          </div>
        </article>
      ))}
      {rows.length > count && (
        <button onClick={() => setCount(count + 20)}>{m.next}</button>
      )}
    </>
  );
}

type Rule = {
  group_id?: number | null;
  edit_id?: number | null;
  name: string;
  mode: string;
  schedule: string;
  expression: string;
  zone: string;
  hours: number;
  threshold: number;
  email: boolean;
  discover: boolean;
  keyword: string;
  min_views: number;
  max_subs: number;
  include_empty: boolean;
  refresh: boolean;
  recipient?: string;
};
type Draft = { rule: Rule; token: string; next: string[] };
type Dashboard = {
  rules: { id: number; spec: Rule; due: number; enabled: number }[];
  runs: {
    id: number;
    rule_id: number;
    scheduled: number;
    state: string;
    scanned: number;
    matches: number;
    delivery: string;
    result: string;
  }[];
  alerts: {
    id: number;
    video: string;
    title: string;
    score: number;
    created: number;
    seen: number;
  }[];
};
function Automation({ lang, page, c, go }: Props) {
  const { task, status, busy, t, m, error } = useTask(lang);
  const { profile, message } = useAssistant();
  const slot = profile?.slot ?? 0;
  const [data, setData] = useState<Dashboard>({
      rules: [],
      runs: [],
      alerts: [],
    }),
    [draft, setDraft] = useState<Draft>();
  useEffect(() => setDraft(undefined), [message, slot]);
  useScreen(
    page === 7
      ? {
          rules: data.rules.slice(0, 20).map(({ id, spec, enabled }) => ({
            id,
            enabled,
            name: spec.name,
            schedule: spec.expression,
            mode: spec.mode,
            threshold: spec.threshold,
          })),
          runs: data.runs
            .slice(0, 10)
            .map(({ id, state, scanned, matches }) => ({
              id,
              state,
              scanned,
              matches,
            })),
        }
      : page === 8
        ? { alerts: data.alerts.slice(0, 30) }
        : {},
  );
  const [rule, setRule] = useState<Rule>({
    name: m.nav[2],
    mode: "alert",
    schedule: "cron",
    expression: "0 9 * * *",
    zone: "Europe/Istanbul",
    hours: 24,
    threshold: 5,
    email: false,
    discover: false,
    keyword: "",
    max_subs: 50000,
    min_views: 10000,
    include_empty: false,
    refresh: true,
  });
  const [smtp, setSmtp] = useState(false);
  const [groups, setGroups] = useState<WatchGroup[]>([]);
  async function reload() {
    setData(await call("automations"));
  }
  useEffect(() => {
    task(async () => {
      await reload();
      setSmtp((await call("settings/smtp")).enabled);
      setGroups(await call("watchlists"));
    });
    const timer = setInterval(() => reload().catch(() => {}), 6000);
    return () => clearInterval(timer);
  }, []);
  const date = (n: number) =>
    n ? new Date(n * 1000).toLocaleString(lang) : "—";
  function change(values: Partial<Rule>) {
    setDraft(undefined);
    setRule({ ...rule, ...values });
  }
  function field(k: keyof Rule, label: string, type = "text") {
    return (
      <label>
        {t(label)}
        <input
          type={type}
          min={0}
          step="any"
          value={String(rule[k])}
          onChange={(e) =>
            change({
              [k]: type === "number" ? +e.target.value : e.target.value,
            })
          }
        />
      </label>
    );
  }
  const action = (path: string) =>
    task(async () => {
      await call(path, "POST");
      await reload();
    });
  const schedule = (r: Rule) => (
    <p>
      {t("target")} ·{" "}
      {r.group_id
        ? (groups.find((g) => g.id === r.group_id)?.name ?? "#" + r.group_id)
        : m.all}{" "}
      · {r.expression} ({t(r.schedule)}) · {r.zone}
      <br />
      {t(r.mode)} · {r.hours} h{" "}
      {r.mode === "alert"
        ? " · ≥ " + r.threshold + "×"
        : r.mode === "niche"
          ? " · " +
            r.keyword +
            " · " +
            m.stats[0] +
            " ≤ " +
            r.max_subs +
            " · " +
            m.views +
            " ≥ " +
            r.min_views
          : " · PDF"}{" "}
      · {r.email ? r.recipient : "App"} ·{" "}
      {r.refresh ? t("refresh") : t("local")} {r.discover && t("liveRule")}
      {r.include_empty ? " · " + t("empty") : ""}
    </p>
  );
  return (
    <>
      {page === 7 && (
        <article>
          <div className="row">
            <h2>
              {rule.edit_id ? t("edit") + " #" + rule.edit_id : t("rule")}
            </h2>
            {rule.edit_id && (
              <button
                className="outline"
                onClick={() => change({ edit_id: null })}
              >
                {t("cancel")}
              </button>
            )}
          </div>
          <div className="fields">
            {field("name", "name")}
            <label>
              {t("group")}
              <select
                value={rule.group_id ?? 0}
                onChange={(e) => change({ group_id: +e.target.value || null })}
              >
                <option value={0}>{m.all}</option>
                {groups.map((g) => (
                  <option key={g.id} value={g.id}>
                    {g.name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              {m.nav[7]}
              <select
                value={rule.mode}
                onChange={(e) => {
                  const mode = e.target.value;
                  change({
                    mode,
                    discover: false,
                    name: t(mode),
                    schedule: mode === "niche" ? "interval" : "cron",
                    expression:
                      mode === "weekly"
                        ? "0 9 * * 1"
                        : mode === "alert"
                          ? "0 9 * * *"
                          : "360",
                    hours: mode === "weekly" ? 168 : 24,
                  });
                }}
              >
                {["alert", "weekly", "niche"].map((k) => (
                  <option key={k} value={k}>
                    {t(k)}
                  </option>
                ))}
              </select>
            </label>
            <label>
              {t("timing")}
              <select
                value={rule.schedule}
                onChange={(e) =>
                  change({
                    schedule: e.target.value,
                    expression:
                      e.target.value === "cron"
                        ? "0 9 * * *"
                        : e.target.value === "interval"
                          ? "360"
                          : "",
                  })
                }
              >
                {["cron", "interval", "once"].map((k) => (
                  <option key={k} value={k}>
                    {t(k)}
                  </option>
                ))}
              </select>
            </label>
            {field(
              "expression",
              rule.schedule,
              rule.schedule === "once" ? "datetime-local" : "text",
            )}
            {field("zone", "zone")}
            {field("hours", "hours", "number")}
            {rule.mode === "alert" && field("threshold", "limit", "number")}
            {rule.mode === "niche" && (
              <>
                {field("keyword", m.filter)}
                <label>
                  <input
                    type="checkbox"
                    checked={rule.discover}
                    onChange={(e) => change({ discover: e.target.checked })}
                  />
                  {t("liveRule")}
                </label>
                {field("max_subs", "maxSubs", "number")}
                {field("min_views", "minViews", "number")}
              </>
            )}
          </div>
          <div className="controls">
            {(["refresh", "email", "include_empty"] as const).map((k) => (
              <label key={k}>
                <input
                  type="checkbox"
                  checked={rule[k]}
                  onChange={(e) => change({ [k]: e.target.checked })}
                />
                {t(k === "include_empty" ? "empty" : k)}
              </label>
            ))}
            {rule.email && !smtp ? (
              <button className="outline" onClick={() => go(11)}>
                {t("smtp")}
              </button>
            ) : (
              <button
                className="primary"
                disabled={busy}
                onClick={() =>
                  task(async () =>
                    setDraft(await call("automations/preview", "POST", rule)),
                  )
                }
              >
                {t("preview")}
              </button>
            )}
          </div>
        </article>
      )}
      {page === 9 && (
        <>
          <ChatView full>
            <div className="quick">
              {[false, true].map((model) =>
                model && !profile ? null : (
                  <button
                    key={String(model)}
                    disabled={busy || !message.trim()}
                    onClick={() =>
                      task(async () => {
                        setDraft(undefined);
                        setDraft(
                          await call("chat/messages", "POST", {
                            text: message,
                            slot,
                            draft: !model,
                            model_draft: model,
                          }),
                        );
                      })
                    }
                  >
                    {t(model ? "modelDraft" : "draft")}
                  </button>
                ),
              )}
            </div>
          </ChatView>
        </>
      )}
      {status}
      {(error === "smtp" || error === "ai") && (
        <button onClick={() => go(11)}>{t(error)}</button>
      )}
      {draft && (
        <article className="preview">
          <h2>
            {draft.rule.edit_id ? "#" + draft.rule.edit_id + " · " : ""}
            {draft.rule.name}
          </h2>
          {schedule(draft.rule)}
          <p>{t("modelOff")}</p>
          <strong>{t("next")}</strong>
          {draft.next.map((n) => (
            <p key={n}>{n}</p>
          ))}
          <div className="controls">
            <button
              className="primary"
              disabled={busy}
              onClick={() =>
                task(async () => {
                  await call("automations/confirm/" + draft.token, "POST");
                  setDraft(undefined);
                  setRule({ ...rule, edit_id: null });
                  await reload();
                  go(7);
                })
              }
            >
              {t("confirm")}
            </button>
            <button onClick={() => setDraft(undefined)}>{t("cancel")}</button>
          </div>
        </article>
      )}
      {page === 9 && (
        <>
          {c?.videos.length ? (
            <article>
              <h2>{c.name}</h2>
              <Suggestions
                lang={lang}
                key={c.id + c.captured}
                kind="strategy"
                rows={c.videos.map(({ title, views, score }) => ({
                  text: JSON.stringify({ title, views, score }),
                }))}
              />
            </article>
          ) : null}
          <div id="modelSetup">
            <h2>{t("connectAI")}</h2>
            <Profiles lang={lang} />
          </div>
        </>
      )}
      {page === 7 && (
        <>
          {data.rules.map((a) => (
            <article key={a.id}>
              <h2>
                #{a.id} {a.spec.name}
              </h2>
              {schedule(a.spec)}
              <small>{a.enabled ? date(a.due) : t("paused")}</small>
              <div className="controls">
                <button
                  className="outline"
                  onClick={() => {
                    change({ ...a.spec, edit_id: a.id });
                    window.scrollTo(0, 0);
                  }}
                >
                  {t("edit")}
                </button>
                {[a.enabled ? "pause" : "resume", "run", "delete"].map((k) => (
                  <button
                    className="outline"
                    disabled={busy || (k === "run" && !a.enabled)}
                    key={k}
                    onClick={() => {
                      if (k !== "delete" || confirm(t("delete")))
                        action("automations/" + a.id + "/" + k);
                    }}
                  >
                    {k === "delete" ? m.remove : t(k)}
                  </button>
                ))}
              </div>
            </article>
          ))}
          <h2>{t("runs")}</h2>
          {!data.runs.length && <p>{m.empty}</p>}
          {data.runs.map((r) => (
            <article key={r.id}>
              <strong>
                #{r.rule_id} · {date(r.scheduled)} · {t(r.state)}{" "}
                {t(r.delivery)}
              </strong>
              <p>
                {r.scanned} {m.scanned} · {r.matches} {t("matches")}
              </p>
              {r.result && <a href={"/api/v1/runs/" + r.id + "/pdf"}>PDF</a>}
              {["failed", "unknown"].includes(r.delivery) && (
                <button
                  onClick={() =>
                    confirm(t("warn")) && action("runs/" + r.id + "/retry")
                  }
                >
                  {t("retry")}
                </button>
              )}
            </article>
          ))}
        </>
      )}
      {page === 8 && (
        <>
          {!data.alerts.length ? (
            <p>{m.empty}</p>
          ) : (
            <button
              className="outline"
              onClick={() =>
                task(async () => {
                  await call("notifications/read", "PUT");
                  await reload();
                })
              }
            >
              {t("read")}
            </button>
          )}
          {data.alerts.map((a) => (
            <article key={a.id}>
              <small>{date(a.created)}</small>
              <h2>
                {!a.seen && "● "}
                {a.title} {a.score != null && <em>{a.score.toFixed(2)}×</em>}
              </h2>
              {a.video &&
                !a.video.startsWith("sample") &&
                !a.video.startsWith("csv-") && (
                  <a
                    href={"https://youtu.be/" + a.video}
                    target="_blank"
                    rel="noreferrer"
                  >
                    {m.open}
                  </a>
                )}
            </article>
          ))}
        </>
      )}
    </>
  );
}
type SystemMail = { available: boolean; selected?: boolean; locked?: boolean };
function MailSettings({
  lang,
  hosted,
  system,
  change,
}: {
  lang: Lang;
  hosted: boolean;
  system?: SystemMail;
  change: (s: SystemMail) => void;
}) {
  const tr = lang === "tr";
  const kind = "smtp",
    suffix = "?slot=0";
  const { task, status, busy, t, m } = useTask(lang);
  const defaults: Record<string, string | number | boolean> = {
    kind,
    host: "",
    port: 587,
    security: "STARTTLS",
    sender: "",
    recipient: "",
    username: "",
    secret: "",
    enabled: false,
  };
  const [profile, set] = useState(defaults),
    [result, done] = useState(""),
    [dirty, edit] = useState(false);
  useEffect(() => {
    task(async () => {
      set({ ...defaults, ...(await call("settings/" + kind + suffix)) });
      if (hosted) change(await call("auth/system-mail"));
    });
  }, []);
  function update(key: string, val: string | number | boolean) {
    set({ ...profile, [key]: val });
    done("");
    edit(true);
  }
  return (
    <article>
      <h2>SMTP</h2>
      {system?.selected !== undefined && (
        <div
          style={{ padding: 14, background: "var(--tint)", borderRadius: 10 }}
        >
          <label style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <input
              style={{ width: "auto" }}
              type="checkbox"
              checked={system.selected}
              disabled={
                busy ||
                system.locked ||
                (!system.selected && (dirty || !profile.enabled))
              }
              onChange={(e) => {
                const enabled = e.currentTarget.checked;
                done("");
                task(async () => {
                  change(await call("auth/system-mail", "PUT", { enabled }));
                  done(t("done"));
                });
              }}
            />
            <strong>
              {tr
                ? "Sistem e-postaları için bu SMTP hesabını kullan"
                : "Use this SMTP account for system emails"}
            </strong>
          </label>
          <small>
            {system.locked
              ? t("mailLocked")
              : system.selected
                ? t("mailActive")
                : tr
                  ? "Önce etkin SMTP ayarlarını kaydet. Seçtiğinde tüm üyelerin şifre sıfırlama ve davet e-postaları bu hesaptan gider."
                  : "Save an enabled SMTP profile first. Once selected, it sends password resets and invitations for all members."}
          </small>
        </div>
      )}
      <p>
        {lang === "tr"
          ? "Alıcı, rapor ve test iletilerinin gönderileceği e-posta adresidir."
          : "Recipient is the email address for reports and test messages."}
      </p>
      {String(profile.host).trim().toLowerCase() === "smtp.resend.com" && (
        <p>
          Resend · STARTTLS 587 ·{" "}
          {lang === "tr"
            ? "Kullanıcı adı resend, parola Resend API anahtarı. Gönderen alan adını Resend’de doğrula."
            : "Username resend, password is your Resend API key. Verify the sender domain in Resend."}
        </p>
      )}
      <fieldset
        style={{ border: 0, padding: 0, margin: 0, minWidth: 0 }}
        disabled={system?.selected}
      >
        <div className="fields">
          {Object.keys(defaults)
            .filter((k) => k !== "kind" && k !== "enabled")
            .map((k) => (
              <label key={k}>
                {t(k)}
                {["host", "sender", "recipient", "port"].includes(k)
                  ? " *"
                  : ""}
                {k === "security" ? (
                  <select
                    value={String(profile[k])}
                    onChange={(e) => update(k, e.target.value)}
                  >
                    {["STARTTLS", "TLS", "local"].map((s) => (
                      <option key={s}>{s}</option>
                    ))}
                  </select>
                ) : (
                  <input
                    required={["host", "sender", "recipient", "port"].includes(
                      k,
                    )}
                    type={
                      ["sender", "recipient"].includes(k)
                        ? "email"
                        : k === "secret"
                          ? "password"
                          : typeof defaults[k] === "number"
                            ? "number"
                            : "text"
                    }
                    placeholder={
                      k === "secret" && profile.hasSecret ? "••••••••" : ""
                    }
                    value={String(profile[k])}
                    onChange={(e) =>
                      update(
                        k,
                        typeof defaults[k] === "number"
                          ? +e.target.value
                          : e.target.value,
                      )
                    }
                  />
                )}
              </label>
            ))}
        </div>
      </fieldset>
      <div className="controls">
        <label>
          <input
            type="checkbox"
            disabled={system?.selected}
            checked={!!profile.enabled}
            onChange={(e) => update("enabled", e.target.checked)}
          />
          {t("enabled")}
        </label>
        {["save", "test", "send", "delete"].map((k) => (
          <button
            key={k}
            disabled={
              busy ||
              (system?.selected && ["save", "delete"].includes(k)) ||
              (["test", "send"].includes(k) && (dirty || !profile.enabled))
            }
            className={k === "save" ? "primary" : "outline"}
            onClick={() => {
              if (
                (k === "delete" && !confirm(t("delete"))) ||
                (k === "send" &&
                  !confirm(t("send") + " · " + profile.recipient + "?"))
              )
                return;
              done("");
              task(async () => {
                if (k === "save")
                  set({
                    ...defaults,
                    ...(await call("settings" + suffix, "PUT", {
                      ...profile,
                      host: String(profile.host).trim(),
                      sender: String(profile.sender).trim(),
                      recipient: String(profile.recipient).trim(),
                    })),
                  });
                else if (k === "delete") {
                  await call("settings/" + kind + suffix, "DELETE");
                  set(defaults);
                } else
                  await call(
                    "settings/" +
                      kind +
                      "/test" +
                      suffix +
                      "&send=" +
                      (k === "send"),
                    "POST",
                  );
                edit(false);
                done(t("done"));
              });
            }}
          >
            {k === "delete" ? m.remove : t(k)}
          </button>
        ))}
      </div>
      {status}
      {result && <p>{result}</p>}
    </article>
  );
}
type RecordRow = {
  text: string;
  start?: number;
  comment?: string;
  number?: number;
  flags?: string[];
  terms?: string[];
};
export function Suggestions({
  lang,
  kind,
  rows,
}: {
  lang: Lang;
  kind: "comments" | "transcript" | "strategy";
  rows: RecordRow[];
}) {
  const { t, status, busy, task } = useTask(lang);
  const [profiles, update] = useState<
    { slot: number; provider: string; model: string; endpoint: string }[]
  >([]);
  const [points, show] = useState<
    { finding: string; suggestion: string; sources: number[] }[]
  >([]);
  useEffect(() => {
    call("providers")
      .then(update)
      .catch(() => {});
  }, []);
  const items = rows
    .slice(0, 100)
    .map(({ text, start }) => ({ text: text.slice(0, 750), start }));
  return (
    <details className="suggestions">
      <summary>
        {t(kind === "strategy" ? "strategyIdeas" : "analyzeAI")}
      </summary>
      {profiles.length === 0 ? (
        <p>{t("addProfile")}</p>
      ) : (
        <>
          <p>
            {t("shareLimit")} ({items.length})
          </p>
          {profiles.map((p) => (
            <button
              key={p.slot}
              className="outline"
              disabled={busy}
              onClick={() =>
                task(async () => {
                  show([]);
                  const response = await call("insights", "POST", {
                    lang,
                    kind,
                    slot: p.slot,
                    items,
                  });
                  show(response.insights);
                })
              }
            >
              {t("sendAnalysis")} · {p.provider} · {p.model} · {p.endpoint}
            </button>
          ))}
        </>
      )}
      {status}
      {points.map((point, i) => (
        <section key={i}>
          <strong>{point.finding}</strong>
          <p>{point.suggestion}</p>
          <details>
            <summary>
              {t("sourceRows")} · {point.sources.join(", ")}
            </summary>
            {point.sources.map((n, j) => (
              <p key={j}>
                #{n} {items[n - 1]?.start != null && items[n - 1].start + "s"} ·{" "}
                {items[n - 1]?.text}
              </p>
            ))}
          </details>
        </section>
      ))}
    </details>
  );
}
export type Analysis = {
  title?: string;
  tracks?: { key: string; name: string; generated: boolean; code: string }[];
  targets?: { name: string; code: string }[];
  source?: string;
  target?: string;
  truncated?: boolean;
  counts?: Record<string, number>;
  topics?: { term: string; count: number }[];

  ocr?: string | null;
  wpm?: number;
  speech_error?: boolean;
  description?: string;
  views?: number;
  likes?: number;
  commentCount?: number;
  engagement?: number;
  language?: string;
  items?: RecordRow[];
  colors?: string[];
  contrast?: number;
  words?: number;
  questions?: number;
  keywords?: [string, number][];
  scenes?: number;
  mean?: number;
  silence?: number;
  cuts?: number[];
  windows?: Record<string, number>;
  cta?: { text: string }[];
};
export function Inspector({
  lang,
  id,
  auto = false,
  files = false,
  title,
  channel,
}: {
  lang: Lang;
  id?: string;
  auto?: boolean;
  files?: boolean;
  title?: string;
  channel?: Report;
}) {
  const [kind, changeKind] = useState("");
  const [sourceTitle, remember] = useState(title === id ? "" : title);

  const { task, status, busy, t, m } = useTask(lang);
  const [capabilities, cap] = useState<{ ocr: boolean; speech: boolean }>();
  const [transcribe, setTranscribe] = useState(false);
  useEffect(() => {
    if (!id)
      call("media/capabilities")
        .then(cap)
        .catch(() => {});
  }, [id]);
  const [result, set] = useState<Analysis>(),
    [query, filter] = useState("");
  const [flag, mark] = useState(""),
    [comments, write] = useState("");
  const [poll, setPoll] = useState(false);
  const [updated, stamp] = useState<Date>();
  function loadKind(k: string, source = "", target = "") {
    if (busy) return;
    task(async () => {
      if (kind !== k) {
        set(undefined);
        stamp(undefined);
        setPoll(false);
      }
      changeKind(k);
      const query =
        k === "transcript" && source
          ? "?" + new URLSearchParams({ source, target })
          : "";
      const next = await call(
        "videos/" + encodeURIComponent(id!) + "/" + k + query,
      );
      if (next.title) remember(next.title);
      set(next);
      stamp(new Date());
      filter("");
      mark("");
    });
  }
  useEffect(() => {
    if (!poll || busy || !id || !["comments", "details"].includes(kind)) return;
    const timer = setInterval(() => {
      if (!document.hidden) loadKind(kind);
    }, 120000);
    return () => clearInterval(timer);
  }, [poll, busy, id, kind]);
  useEffect(() => {
    if (auto && id) loadKind("comments");
  }, [auto, id]);
  const items = result?.items?.filter(
    (x) =>
      (!flag || x.flags?.includes(flag) || x.terms?.includes(flag)) &&
      x.text.toLocaleLowerCase(lang).includes(query.toLocaleLowerCase(lang)),
  );
  const { items: _rows, cta, tracks, targets, ...metrics } = result || {};
  useScreen({
    ...(id ? { video_id: id } : {}),
    ...(title ? { title, label: title } : {}),
    ...(channel ? { channel: channel.name, channel_id: channel.id } : {}),
    kind: result ? kind : undefined,
    ...(result
      ? {
          filter: [flag, query].filter(Boolean).join(" · "),
          metrics: {
            ...metrics,
            description: metrics.description?.slice(0, 2000),
            ocr: metrics.ocr?.slice(0, 1500),
            cuts: metrics.cuts?.slice(0, 40),
            topics: metrics.topics?.map(({ term, count }) => ({ term, count })),
          },
          matched: items?.length,
          items: items
            ?.slice(0, 50)
            .map(({ number, start, text, flags, comment }) => ({
              number,
              start,
              text: text.slice(0, 450),
              flags,
              comment,
            })),
        }
      : {}),
  });
  return (
    <div className="inspector">
      {(id || result) && (
        <Brief
          rows={channel?.videos || []}
          chosen={
            channel?.videos.find((v) => v.id === id) ||
            (id && sourceTitle
              ? { id, title: sourceTitle, views: null }
              : undefined)
          }
          id={id}
          tr={lang === "tr"}
          analysis={result}
        />
      )}
      {id && sourceTitle && (
        <Suggestions
          key={id + sourceTitle}
          kind="strategy"
          lang={lang}
          rows={[
            { text: JSON.stringify({ selected: sourceTitle }) },
            ...ranked(channel?.videos || [])
              .slice(0, 8)
              .map(({ title, views }) => ({
                text: JSON.stringify({ title, views }),
              })),
          ]}
        />
      )}
      {id ? (
        <div className="controls">
          {["details", "transcript", "comments", "thumbnail"]
            .filter(
              (k) =>
                !["thumbnail", "details"].includes(k) ||
                !id.startsWith("sample"),
            )
            .map((k) => (
              <button
                className="outline"
                key={k}
                disabled={busy}
                aria-pressed={kind === k}
                onClick={() => loadKind(k)}
              >
                {t(k)}
              </button>
            ))}
        </div>
      ) : (
        <article>
          <details className="suggestions">
            <summary>{t("pasteComments")}</summary>
            <textarea
              aria-label={t("pasteComments")}
              rows={5}
              placeholder={t("onePerLine")}
              value={comments}
              onChange={(e) => write(e.target.value)}
            />
            <button
              className="primary"
              disabled={busy || !comments.trim()}
              onClick={() =>
                task(async () => {
                  changeKind("comments");
                  const items = comments
                    .split(/\r?\n/)
                    .map((text) => text.trim())
                    .filter(Boolean)
                    .map((text) => ({ text }));
                  set(undefined);
                  mark("");
                  filter("");
                  if (
                    items.length > 100 ||
                    items.some((i) => i.text.length > 3000)
                  )
                    throw Error("onePerLine");
                  set(
                    await call("comments/analyze", "POST", {
                      lang,
                      kind: "comments",
                      items,
                    }),
                  );
                })
              }
            >
              {t("analyzeLocal")}
            </button>
          </details>
          {files && (
            <>
              <p>{t("media")}</p>
              {capabilities && (
                <div className="controls">
                  <small>
                    OCR · {capabilities.ocr ? t("enabled") : t("ocrMissing")}
                  </small>
                  {capabilities.speech ? (
                    <label>
                      <input
                        type="checkbox"
                        checked={transcribe}
                        onChange={(e) => setTranscribe(e.target.checked)}
                      />
                      {t("transcribe")}
                    </label>
                  ) : (
                    <small>{t("speechMissing")}</small>
                  )}
                </div>
              )}
              <input
                type="file"
                accept=".mp4,.mov,.webm,.srt,.vtt,.png,.jpg,.jpeg,.webp"
                disabled={busy}
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (file)
                    task(async () => {
                      set(undefined);
                      filter("");
                      mark("");
                      changeKind("file");
                      if (file.size > 40 * 1024 * 1024) throw Error("size");
                      const form = new FormData();
                      form.append("file", file);
                      set(
                        await call(
                          "media?transcribe=" + transcribe,
                          "POST",
                          form,
                        ),
                      );
                    });
                }}
              />
            </>
          )}
        </article>
      )}
      {status}
      {id && updated && (kind === "comments" || kind === "details") && (
        <div className="controls">
          <small>
            {t("checkedAt")} · {updated.toLocaleTimeString(lang)}
          </small>
          <button
            className="outline"
            disabled={busy}
            onClick={() => loadKind(kind)}
          >
            {t("refreshNow")}
          </button>
          <label>
            <input
              type="checkbox"
              checked={poll}
              onChange={(e) => setPoll(e.target.checked)}
            />{" "}
            {t("liveEvery")}
          </label>
        </div>
      )}
      {result && (
        <article>
          {tracks && (
            <div className="subtitleTools">
              <label>
                {t("captionTrack")}
                <select
                  disabled={busy}
                  value={result.source}
                  onChange={(e) => loadKind("transcript", e.target.value)}
                >
                  {tracks.map((track) => (
                    <option key={track.key} value={track.key}>
                      {track.name} ({track.code}) ·{" "}
                      {t(track.generated ? "autoTrack" : "manualTrack")}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                {t("translateTo")}
                <select
                  disabled={busy || !targets?.length}
                  value={result.target}
                  onChange={(e) =>
                    loadKind("transcript", result.source, e.target.value)
                  }
                >
                  <option value="">{t("originalText")}</option>
                  {targets?.map((target) => (
                    <option key={target.code} value={target.code}>
                      {target.name} ({target.code})
                    </option>
                  ))}
                </select>
              </label>
              <small>
                {t("language")} · {result.language}{" "}
                {result.target && " · " + t("machineTranslation")}{" "}
                {result.truncated && " · " + t("segmentLimit")}
              </small>
            </div>
          )}
          {kind === "comments" && !result.items?.length && (
            <p>{t("noComments")}</p>
          )}
          <details>
            <summary>
              {lang === "tr"
                ? "Ölçümler ve ham veriler"
                : "Metrics and raw data"}
            </summary>
            {result.description !== undefined && (
              <>
                <p style={{ whiteSpace: "pre-wrap" }}>{result.description}</p>
                {(
                  [
                    "views",
                    "likes",
                    "commentCount",
                    "engagement",
                    "language",
                  ] as const
                ).map((key) => (
                  <p key={key}>
                    {key === "views" ? m.views : t(key)} ·{" "}
                    {result[key]?.toLocaleString(lang) ?? "—"}
                  </p>
                ))}
              </>
            )}
            {result.ocr != null && (
              <p style={{ whiteSpace: "pre-wrap" }}>
                OCR · {result.ocr || "—"}
              </p>
            )}
            {result.wpm != null && (
              <p>
                {t("wpm")} · {result.wpm}
              </p>
            )}
            {result.speech_error && <p>{t("speechError")}</p>}
            {result.colors?.map((color) => (
              <div
                key={color}
                style={{ borderLeft: "45px solid " + color, padding: 8 }}
              >
                {color}
              </div>
            ))}
            {(
              [
                "words",
                "questions",
                "contrast",
                "scenes",
                "mean",
                "silence",
                "cuts",
              ] as const
            ).map(
              (k) =>
                result[k] != null && (
                  <p key={k}>
                    {t(k)} ·{" "}
                    {Array.isArray(result[k])
                      ? result[k].join(", ")
                      : result[k]}
                  </p>
                ),
            )}
            {result.windows && (
              <p>
                {t("cuts")} ·{" "}
                {Object.entries(result.windows)
                  .map(([s, n]) => s + " s → " + n)
                  .join(" · ")}
              </p>
            )}
            {result.keywords && (
              <p>
                {result.keywords
                  .map(([word, count]) => word + " (" + count + ")")
                  .join(" · ")}
              </p>
            )}
            {!!result.cta?.length && (
              <p>CTA · {result.cta.map((e) => e.text).join(" · ")}</p>
            )}
          </details>
          {result.items?.length ? (
            <Suggestions
              key={[
                kind,
                result.source,
                result.target,
                updated?.getTime(),
              ].join(":")}
              lang={lang}
              kind={result.counts ? "comments" : "transcript"}
              rows={result.items}
            />
          ) : null}
          {result.counts && (
            <>
              <p>{t("heuristic")}</p>
              <div className="controls">
                {Object.entries(result.counts).map(([k, n]) => (
                  <button
                    key={k}
                    aria-pressed={flag === k}
                    className={flag === k ? "primary" : "outline"}
                    onClick={() => mark(flag === k ? "" : k)}
                  >
                    {t("signal_" + k)} · {n}
                  </button>
                ))}
              </div>
              <div className="controls">
                {result.topics?.map(({ term, count }) => (
                  <button
                    key={term}
                    aria-pressed={flag === term}
                    className={flag === term ? "primary" : "outline"}
                    onClick={() => mark(flag === term ? "" : term)}
                  >
                    #{term} · {count}
                  </button>
                ))}
              </div>
            </>
          )}
          {items && (
            <>
              <input
                placeholder={m.filter}
                value={query}
                onChange={(e) => filter(e.target.value)}
              />
              {!items.length && <p>{m.empty}</p>}
              {items.map((e, i) => (
                <p key={i}>
                  {id && !id.startsWith("sample") ? (
                    <a
                      href={
                        "https://www.youtube.com/watch?v=" +
                        id +
                        (e.comment
                          ? "&lc=" + encodeURIComponent(e.comment)
                          : "&t=" + Math.floor(e.start ?? 0))
                      }
                      target="_blank"
                      rel="noreferrer"
                    >
                      {e.comment ? "#" + (e.number ?? i + 1) : e.start + "s"}
                    </a>
                  ) : e.number ? (
                    "#" + e.number
                  ) : (
                    e.start + "s"
                  )}{" "}
                  · {e.text}
                </p>
              ))}
            </>
          )}
        </article>
      )}
    </div>
  );
}

export function History({ lang, c }: { lang: Lang; c: Report }) {
  const { task, status, t, m } = useTask(lang);
  const [rows, setRows] = useState<
    { captured: number; subscribers: number; scanned: number }[]
  >([]);
  const [rpm, setRpm] = useState(""),
    [high, setHigh] = useState("");
  const valid = rows.filter((r) => r.subscribers != null);
  const latest = valid.at(-1);
  const low = Math.min(...valid.map((r) => r.subscribers));
  const highCount = Math.max(...valid.map((r) => r.subscribers));
  const total = c.videos.reduce((n, v) => n + (v.views ?? 0), 0);
  return (
    <details
      key={c.captured}
      className="growth"
      onToggle={(e) => {
        if (e.currentTarget.open && c.id !== "demo")
          task(async () =>
            setRows(await call("channels/" + c.id + "/history")),
          );
      }}
    >
      <summary>{t("growth")} · RPM</summary>
      {status}
      {valid.length > 1 && latest ? (
        <article>
          <h2>{t("growthView")}</h2>
          <div className="controls">
            {[1, 7, 30].map((days, i) => {
              const since = latest.captured - days * 86400000;
              const prior = valid.filter((row) => row.captured <= since).at(-1);
              return (
                <div className="outline" key={days}>
                  {t(["dailyView", "weeklyView", "monthlyView"][i])} ·{" "}
                  {prior
                    ? (latest.subscribers - prior.subscribers).toLocaleString(
                        lang,
                      )
                    : "—"}
                  {prior && (
                    <small>
                      {" "}
                      · {new Date(prior.captured).toLocaleDateString(lang)}
                    </small>
                  )}
                </div>
              );
            })}
          </div>
          <svg
            viewBox="0 0 600 110"
            width="100%"
            height="110"
            preserveAspectRatio="none"
            role="img"
            aria-label={t("growthView")}
          >
            <polyline
              vectorEffect="non-scaling-stroke"
              stroke="var(--accent)"
              strokeWidth="3"
              fill="none"
              points={valid
                .map((r) =>
                  [
                    ((r.captured - valid[0].captured) * 600) /
                      (latest.captured - valid[0].captured),
                    100 - ((r.subscribers - low) * 90) / (highCount - low || 1),
                  ].join(","),
                )
                .join(" ")}
            />
          </svg>
        </article>
      ) : (
        <p>{t("noHistory")}</p>
      )}
      {rows
        .slice(-15)
        .reverse()
        .map((r, i, arr) => (
          <p key={r.captured}>
            {new Date(r.captured).toLocaleString(lang)} ·{" "}
            {r.subscribers?.toLocaleString(lang) ?? "—"} {m.stats[0]} ·{" "}
            {t("change")}{" "}
            {arr[i + 1]?.subscribers != null && r.subscribers != null
              ? r.subscribers - arr[i + 1].subscribers
              : "—"}{" "}
            · {r.scanned} {m.scanned}
          </p>
        ))}
      <div className="controls">
        <input
          type="number"
          min={0}
          placeholder="Min RPM"
          value={rpm}
          onChange={(e) => setRpm(e.target.value)}
        />
        <input
          type="number"
          min={0}
          placeholder="Max RPM"
          value={high}
          onChange={(e) => setHigh(e.target.value)}
        />
        {rpm &&
          high &&
          +rpm >= 0 &&
          +high >= +rpm &&
          c.videos.some((v) => v.views != null) && (
            <strong>
              RPM × {total.toLocaleString(lang)} / 1000 →{" "}
              {((+rpm * total) / 1000).toLocaleString(lang)} –{" "}
              {((+high * total) / 1000).toLocaleString(lang)}
            </strong>
          )}
      </div>
    </details>
  );
}

export function Studio(props: Props) {
  const { page, lang } = props;
  const [system, setSystem] = useState<SystemMail>();
  let screen: ReactNode;
  if (page === 5 || page === 6) screen = <Discovery {...props} />;
  else if (page <= 9) screen = <Automation {...props} />;
  else if (page === 10)
    screen = <MediaSources lang={lang} channels={props.channels} c={props.c} />;
  else
    screen = (
      <>
        {props.canInvite && (
          <Invitations lang={lang} mail={system?.available} />
        )}
        <McpSessions lang={lang} account={props.account} />
        <Approvals lang={lang} />
        <Profiles lang={lang} />
        <MailSettings
          lang={lang}
          hosted={!!props.account}
          system={system}
          change={setSystem}
        />
        <article>
          <strong>OpenTube · © 2026 Ömer Faruk Demirsoy (OFD16)</strong>
          <p>
            <a
              href="https://github.com/OFD16/opentube/blob/main/LICENSE"
              target="_blank"
              rel="noreferrer"
            >
              PolyForm Noncommercial 1.0.0
            </a>
          </p>
        </article>
        <article>
          <h2>{translate(lang)("backup")}</h2>
          <p>{translate(lang)("backupInfo")}</p>
          <form
            className="backup-action"
            method="post"
            action="/api/v1/storage/backup"
          >
            <button className="primary" type="submit">
              {translate(lang)("downloadBackup")}
            </button>
          </form>
        </article>
      </>
    );
  return (
    <div className="studio">
      <h1>{messages[lang].nav[page]}</h1>
      {screen}
    </div>
  );
}
function ReportPreview({ payload }: { payload: string }) {
  const data = JSON.parse(payload) as {
    recipient: string;
    title: string;
    lines: string[];
  };
  return (
    <>
      <p>
        <strong>{data.recipient}</strong> · {data.title}
      </p>
      <details>
        <summary>PDF · {data.lines.length}</summary>
        {data.lines.map((line, i) => (
          <p key={i}>{line}</p>
        ))}
      </details>
    </>
  );
}
const panelActions: Record<string, [string, string]> = {
  configure: ["Bağlantı ayarlarını kaydet", "Save connection settings"],
  backup: ["Yedeği bu tarayıcıya indir", "Download backup in this browser"],
  delete_item: ["Öğeyi sil", "Delete item"],
  invitation: ["Davet işlemini onayla", "Review invitation changes"],
  test_email: ["Test e-postası gönder", "Send a test email"],
  retry_delivery: ["E-postayı yeniden gönder", "Retry email delivery"],
  clear_sessions: ["Bağlantı geçmişini sil", "Clear connection history"],
  restrict_connection: [
    "Bağlantı yetkisini kısıtla",
    "Restrict connection access",
  ],
};
function Approvals({ lang }: { lang: Lang }) {
  const { task, status, t } = useTask(lang);
  const [rows, set] = useState<
    { token: string; action: string; payload: string }[]
  >([]);
  const [link, setLink] = useState("");
  async function decide(
    row: { token: string; action: string; payload: string },
    accept: boolean,
  ) {
    const url = "approvals/" + row.token + "?accept=" + accept;
    const data = JSON.parse(row.payload);
    if (accept && row.action === "panel" && data.operation === "backup") {
      const response = await fetch("/api/v1/" + url, { method: "POST" });
      if (!response.ok) throw Error("connection");
      const a = document.createElement("a");
      a.download = "opentube.db";
      a.href = URL.createObjectURL(await response.blob());
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    } else {
      const input = document.getElementById(
        "credential-" + row.token,
      ) as HTMLInputElement | null;
      const result = await call(
        url,
        "POST",
        accept && input ? { secret: input.value } : undefined,
      );
      if (result.code) setLink(location.origin + "/app/#invite=" + result.code);
    }
    await load();
  }
  async function load() {
    set(await call("approvals"));
  }
  useEffect(() => {
    task(load);
    const timer = setInterval(() => load().catch(() => {}), 5000);
    return () => clearInterval(timer);
  }, []);
  return (
    <>
      {status}
      {link && (
        <article>
          <strong>
            {lang === "tr" ? "Davet bağlantısı" : "Invitation link"}
          </strong>
          <div className="controls">
            <input readOnly value={link} onFocus={(e) => e.target.select()} />
            <button
              className="outline"
              onClick={() => navigator.clipboard.writeText(link)}
            >
              {lang === "tr" ? "Kopyala" : "Copy"}
            </button>
            <button onClick={() => setLink("")}>
              {lang === "tr" ? "Gizle" : "Hide"}
            </button>
          </div>
        </article>
      )}
      {rows.map((r) => (
        <article key={r.token}>
          <h2>
            MCP ·{" "}
            {r.action === "panel"
              ? (panelActions[JSON.parse(r.payload).operation]?.[
                  lang === "tr" ? 0 : 1
                ] ?? JSON.parse(r.payload).operation)
              : t(r.action)}
          </h2>
          {r.action === "send_report" ? (
            <ReportPreview payload={r.payload} />
          ) : (
            <>
              <pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
                {JSON.stringify(
                  JSON.parse(r.payload),
                  (key, value) => (key === "_grant" ? undefined : value),
                  2,
                )}
              </pre>
              {r.action === "panel" &&
                JSON.parse(r.payload).operation === "configure" && (
                  <label>
                    {lang === "tr"
                      ? "Yukarıdaki sunucu adresini doğrula. Yalnızca bu sunucuya ait parola veya API anahtarını gir."
                      : "Verify the server address above. Enter only a password or API key for that server."}
                    <input
                      id={"credential-" + r.token}
                      type="password"
                      autoComplete="new-password"
                    />
                  </label>
                )}
            </>
          )}
          <div className="controls">
            {[true, false].map((yes) => (
              <button
                key={String(yes)}
                onClick={() => task(() => decide(r, yes))}
              >
                {t(
                  yes
                    ? r.action === "send_report"
                      ? "approveMail"
                      : "confirm"
                    : "cancel",
                )}
              </button>
            ))}
          </div>
        </article>
      ))}
    </>
  );
}
type WatchGroup = { id: number; name: string; ids: string[] };
export function WatchGroups({
  lang,
  channels,
  onFilter,
}: {
  lang: Lang;
  channels: { name: string; id: string }[];
  onFilter: (ids: string[] | null) => void;
}) {
  const { task, status, t, m, busy, error } = useTask(lang);
  const [groups, set] = useState<WatchGroup[]>([]),
    [id, select] = useState(0),
    [checked, mark] = useState<string[]>([]);
  function apply(rows: WatchGroup[], key: number) {
    const group = rows.find((g) => g.id === key);
    select(group?.id ?? 0);
    mark(group?.ids ?? []);
    onFilter(group?.ids ?? null);
  }
  async function load(key: number) {
    const rows = await call("watchlists");
    set(rows);
    apply(rows, key);
  }
  useEffect(() => {
    task(() => load(0));
  }, []);
  const active = groups.find((g) => g.id === id);
  return (
    <div className="watch-groups">
      <div className="controls">
        <select
          value={id}
          aria-label={t("group")}
          onChange={(e) => apply(groups, +e.target.value)}
        >
          <option value={0}>{m.all}</option>
          {groups.map((g) => (
            <option key={g.id} value={g.id}>
              {g.name} ({g.ids.length})
            </option>
          ))}
        </select>
        <button
          className="outline"
          disabled={busy}
          onClick={() => {
            const name = prompt(t("group"));
            if (name?.trim())
              task(async () => {
                const row = await call("watchlists", "POST", { name });
                await load(row.id);
              });
          }}
        >
          + {t("newGroup")}
        </button>
        {active && (
          <button
            disabled={busy}
            onClick={() =>
              confirm(t("delete")) &&
              task(async () => {
                await call("watchlists/" + id, "DELETE");
                await load(0);
              })
            }
          >
            {m.remove}
          </button>
        )}
      </div>
      {active && (
        <details className="growth">
          <summary>{t("members")}</summary>
          <div className="controls">
            {channels.map((c) => (
              <label key={c.id}>
                <input
                  type="checkbox"
                  checked={checked.includes(c.id)}
                  onChange={(e) =>
                    mark(
                      e.target.checked
                        ? [...checked, c.id]
                        : checked.filter((x) => x !== c.id),
                    )
                  }
                />
                {c.name}
              </label>
            ))}
            <button
              disabled={busy}
              className="primary"
              onClick={() =>
                task(async () => {
                  const added = checked.filter((x) => !active.ids.includes(x)),
                    removed = active.ids.filter((x) => !checked.includes(x));
                  if (added.length)
                    await call("watchlists/" + id, "PUT", {
                      add: true,
                      ids: added,
                    });
                  if (removed.length)
                    await call("watchlists/" + id, "PUT", {
                      add: false,
                      ids: removed,
                    });
                  await load(id);
                })
              }
            >
              {t("save")}
            </button>
          </div>
        </details>
      )}
      {error === "inUse" || error === "duplicate" ? <p>{t(error)}</p> : status}
    </div>
  );
}
