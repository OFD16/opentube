import { Brief } from "./Brief";
import { AssistantProvider, ChatDock } from "./Assistant";
import {
  WatchGroups,
  Studio,
  Format,
  History,
  Inspector,
  call,
} from "./Studio";
import { translate } from "./studioText";
import { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  Compass,
  Library,
  Clock,
  Bell,
  MessagesSquare,
  Clapperboard,
  Settings2,
  Columns2,
  LayoutDashboard,
  TvMinimalPlay,
  Zap,
  Bookmark,
  Search,
  ArrowRight,
  Moon,
  Sun,
  PanelLeft,
  Users,
  Eye,
  ChartColumn,
  Activity,
  RefreshCw,
  Check,
  Download,
  Mountain,
  Trash2,
  HardDrive,
  Info,
  X,
  ExternalLink,
} from "lucide-react";
import "@fontsource-variable/manrope";
import "./style.css";
import { messages } from "./messages";
import { Compare, summarize } from "./Compare";
import { ChannelLogo } from "./ChannelLogo";
import { Art } from "./Art";
type Video = {
  format: string;
  speed: number | null;
  id: string;
  title: string;
  published: number | null;
  views: number | null;
  duration: number | null;
  score: number | null;
  baseline: number | null;
  n: number;
  captured: number;
};
export type Channel = {
  id: string;
  name: string;
  handle: string;
  followed: number;
  captured: number;
  subscribers: number | null;
};
export type Report = Channel & { videos: Video[]; scanned: number };
const api = "/api/v1/channels";
async function request(path: string, method = "GET", body?: object) {
  const res = await fetch(path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await res.json();
  if (!res.ok)
    throw Error(typeof data.detail === "string" ? data.detail : "invalid");
  return data;
}
const duration = (s: number | null) =>
  s == null
    ? "—"
    : [Math.floor(s / 3600), Math.floor(s / 60) % 60, Math.floor(s % 60)]
        .slice(s >= 3600 ? 0 : 1)
        .map((n, i) => (i ? String(n).padStart(2, "0") : n))
        .join(":");
import { Accounts, SignOut } from "./Accounts";
import { Overview, type OverviewRow } from "./Overview";
const scanLimits = [60, 120, 240, 500, 1000];
function ChannelScan({
  channel,
  lang,
  loading,
  onScan,
}: {
  channel: Report;
  lang: "tr" | "en";
  loading: boolean;
  onScan: (mode: string) => Promise<Report | undefined>;
}) {
  const tr = lang === "tr";
  const [kind, setKind] = useState(
    channel.videos.some((v) => v.format === "video") ? "video" : "short",
  );
  const [limit, setLimit] = useState(0);
  const [added, setAdded] = useState<number | null>(null);
  const count = channel.videos.filter((v) => v.format === kind).length;
  const depth = limit || scanLimits.find((n) => n > count) || 1000;
  return (
    <div className="controls">
      <select
        aria-label={tr ? "İçerik türü" : "Content type"}
        disabled={loading}
        value={kind}
        onChange={(e) => {
          setKind(e.target.value);
          setLimit(0);
          setAdded(null);
        }}
      >
        <option value="video">Video</option>
        <option value="short">Shorts</option>
      </select>
      <select
        aria-label={tr ? "Kanal tarama sınırı" : "Channel scan limit"}
        disabled={loading}
        value={depth}
        onChange={(e) => {
          setLimit(Number(e.target.value));
          setAdded(null);
        }}
      >
        {scanLimits.map((n) => (
          <option key={n} value={n}>
            {tr ? "Son" : "Latest"} {n}
          </option>
        ))}
      </select>
      <button
        className="primary"
        disabled={loading}
        onClick={async () => {
          setAdded(null);
          const next = await onScan(kind + ":" + depth);
          if (next) {
            const ids = new Set(channel.videos.map((v) => v.id));
            setAdded(next.videos.filter((v) => !ids.has(v.id)).length);
            setLimit(0);
          }
        }}
      >
        {depth > count
          ? tr
            ? "Daha fazla tara"
            : "Scan more"
          : tr
            ? "Yeniden tara"
            : "Rescan"}
      </button>
      <small role="status">
        {tr ? count + " kayıtlı" : count + " saved"}
        {added !== null &&
          (tr
            ? " · " + added + " yeni video eklendi"
            : " · " + added + " new videos added")}
      </small>
    </div>
  );
}

function App({ user, canInvite }: { user?: string; canInvite?: boolean }) {
  const [lang, setLang] = useState<"tr" | "en">(
      localStorage.lang === "en" ? "en" : "tr",
    ),
    t = messages[lang];
  const [dark, setDark] = useState(localStorage.theme === "dark"),
    [menu, setMenu] = useState(false),
    [page, setPage] = useState(() =>
      /^#video=[A-Za-z0-9_-]{11}$/.test(location.hash) ? 10 : 0,
    ),
    [job, setJob] = useState(""),
    [scanMode, setScanMode] = useState("video:60"),
    [fmt, setFmt] = useState(""),
    [query, setQuery] = useState(""),
    [list, setList] = useState<Channel[]>([]),
    [overview, setOverview] = useState<OverviewRow[]>([]),
    [single, setSingle] = useState(false),
    [current, setCurrent] = useState<Report>(),
    [loading, setLoading] = useState(true),
    [error, setError] = useState(""),
    [filter, setFilter] = useState(""),
    [sort, setSort] = useState("views"),
    [threshold, setThreshold] = useState(5),
    [days, setDays] = useState(0),
    [offset, setOffset] = useState(0),
    [detail, setDetail] = useState<Video>();
  const [activity, setActivity] = useState<{
    unread: number;
    active: number;
    next: number;
    worker: boolean;
  }>();
  useEffect(() => {
    let open = true;
    const get = () =>
      call("notifications")
        .then((x) => {
          if (open) setActivity(x);
        })
        .catch(() => {});
    get();
    const timer = setInterval(get, 10000);
    return () => {
      open = false;
      clearInterval(timer);
    };
  }, [page]);
  const num = (n: number | null | undefined) =>
    n == null ? "—" : n.toLocaleString(lang, { maximumFractionDigits: 1 });
  const score = (v: Video) => (v.score == null ? "—" : num(v.score) + "×");
  const date = (s: number | null) =>
    s
      ? new Date(s * 1000).toLocaleDateString(lang, {
          day: "numeric",
          month: "short",
          year: "numeric",
        })
      : "—";
  async function scan(query: string, mode = scanMode) {
    const [kind, limit] = mode.split(":");
    const { job_id } = await call("jobs", "POST", {
      query,
      shorts: kind === "short",
      limit: Number(limit),
      lang,
    });
    setJob(job_id);
    try {
      while (true) {
        await new Promise((r) => setTimeout(r, 650));
        const result = await call("jobs/" + job_id);
        if (result.status === "cancelled") return;
        if (result.status === "failed") throw Error(result.error);
        if (result.status === "succeeded")
          return request(api + "/" + result.channel + "/videos");
      }
    } finally {
      setJob("");
    }
  }
  function navigate(p: number) {
    if (location.hash.startsWith("#video="))
      history.replaceState(null, "", location.pathname + location.search);
    setFmt("");
    setPage(p);
    setSingle(false);
    setMenu(false);
    setFilter("");
    setDays(0);
    setOffset(0);
    setSort(p === 2 ? "score" : "views");
    window.scrollTo(0, 0);
  }
  async function run(
    action: () => Promise<Report | undefined>,
    jump = true,
    inspect = true,
  ) {
    setLoading(true);
    setError("");
    try {
      const result = await action();
      if (result) setCurrent(result);
      const [channels, totals] = await Promise.all([
        request(api),
        request("/api/v1/overview"),
      ]);
      setList(channels);
      setOverview(totals);
      if (jump && result) {
        navigate(0);
        setSingle(inspect);
      }
      return result;
    } catch (e) {
      const k = (e as Error).message;
      setError(
        ["invalid", "busy", "unavailable", "csvError"].includes(k)
          ? k
          : "error",
      );
    } finally {
      setLoading(false);
    }
  }
  async function latest() {
    const first = ((await request(api)) as Channel[]).find(
      (channel) => channel.id !== "demo",
    );
    if (!first) {
      setCurrent(undefined);
      return;
    }
    return request(api + "/" + first.id + "/videos");
  }
  useEffect(() => {
    run(latest, false);
  }, []);
  useEffect(() => {
    localStorage.theme = dark ? "dark" : "light";
    localStorage.lang = lang;
    document.documentElement.lang = lang;
    document.body.className = localStorage.theme;
  }, [dark, lang]);
  const c = current,
    videos = c?.videos || [],
    { counts, total, size, mid } = summarize(videos);
  const top = videos.find((v) => v.views === counts[size - 1]);
  const [groupIds, filterGroup] = useState<string[] | null>(null);
  const visible = list.filter(
    (a) => page !== 3 || (a.followed && (!groupIds || groupIds.includes(a.id))),
  );
  const rows = videos
    .filter(
      (v) =>
        (!fmt || v.format === fmt) &&
        (page !== 2 || (v.score != null && v.score >= threshold)) &&
        v.title
          .toLocaleLowerCase(lang)
          .includes(filter.toLocaleLowerCase(lang)) &&
        (!days ||
          (v.published && Date.now() / 1000 - v.published <= days * 86400)),
    )
    .sort(
      (a, b) =>
        (b[sort as "score" | "views" | "published"] ?? -1) -
        (a[sort as "score" | "views" | "published"] ?? -1),
    );
  function download() {
    const csv = [
      [t.video, t.views, t.date, t.time, t.score],
      ...rows.map((v) => [
        v.title,
        v.views,
        date(v.published),
        duration(v.duration),
        v.score,
      ]),
    ]
      .map((r) =>
        r
          .map(
            (val) =>
              '"' +
              String(val ?? "")
                .replace(/^[\s]*[=+@-]/, "'$&")
                .replaceAll('"', '""') +
              '"',
          )
          .join(","),
      )
      .join("\r\n");
    const link = document.createElement("a");
    link.href = URL.createObjectURL(
      new Blob(["\ufeff" + csv], { type: "text/csv;charset=utf-8" }),
    );
    link.download = c?.id + ".csv";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  }
  const series = videos.slice().reverse(),
    max = Math.max(1, counts[size - 1] || 0),
    step = Math.pow(10, Math.floor(Math.log10(max)) - 1),
    ceiling = Math.ceil(max / step / 4) * step * 4;
  const y = (n: number) => 166 - (160 * n) / ceiling,
    x = (i: number) =>
      series.length === 1 ? 300 : (i * 600) / (series.length - 1);
  const paths = series
    .map((v, i) => (v.views == null ? "|" : x(i) + "," + y(v.views)))
    .join(" ")
    .split("|")
    .map((p) => p.trim())
    .filter(Boolean);
  const compactVideo = ({
    id,
    title,
    score,
    views,
    published,
    format,
  }: Video) => ({ id, title, score, views, published, format });
  const showOverview = (page === 0 && !single) || (page === 2 && !c);
  const base = {
    page: t.nav[page],
    chat: page === 9,
    label:
      detail?.title ||
      (!showOverview && [0, 2, 9].includes(page) && c ? c.name : t.nav[page]),
    ...(!showOverview && [0, 2, 9].includes(page) && c
      ? {
          channel: c.name,
          channel_id: c.id,
          subscribers: c.subscribers,
          filter,
          days,
          fmt,
          threshold: page === 2 ? threshold : undefined,
          videos: rows
            .slice(offset, offset + (page === 9 ? 30 : 10))
            .map(compactVideo),
        }
      : {}),
    ...(showOverview
      ? {
          channels: overview.slice(0, 50),
          metrics: {
            channels: overview.length,
            views: overview.reduce((s, r) => s + (r.views ?? 0), 0),
            videos: overview.reduce((s, r) => s + r.videos, 0),
          },
        }
      : {}),
    ...([1, 3].includes(page)
      ? {
          channels: visible
            .slice(0, 50)
            .map(({ id, name, subscribers, followed }) => ({
              id,
              name,
              subscribers,
              followed,
            })),
          filter,
        }
      : {}),
    ...(detail
      ? {
          video_id: detail.id,
          title: detail.title,
          video: compactVideo(detail),
        }
      : {}),
  };
  return (
    <AssistantProvider
      lang={lang}
      base={base}
      go={(p) => {
        setDetail(undefined);
        navigate(p);
      }}
    >
      <div className={menu ? "shell toggle" : "shell"}>
        <aside>
          <a className="brand" href="/tanitim/" title="OpenTube">
            <b>
              <i />
            </b>
            <strong>OpenTube</strong>
          </a>
          <nav>
            {[
              LayoutDashboard,
              TvMinimalPlay,
              Zap,
              Bookmark,
              Columns2,
              Compass,
              Library,
              Clock,
              Bell,
              MessagesSquare,
              Clapperboard,
              Settings2,
            ].map((Icon, i) => (
              <button
                key={i}
                title={t.nav[i]}
                className={page === i ? "active" : ""}
                onClick={() => navigate(i)}
              >
                <Icon />
                <span>{t.nav[i]}</span>
                {i === 8 && !!activity?.unread && (
                  <small className="unread">{activity.unread}</small>
                )}
                {i === 3 && (
                  <small>{list.filter((a) => a.followed).length}</small>
                )}
              </button>
            ))}
          </nav>
          {user && <SignOut lang={lang} email={user} />}
          <div className="local">
            <HardDrive />
            <span title={user}>{user || t.local}</span>
          </div>
        </aside>
        {menu && (
          <button
            aria-label={t.close}
            className="shade"
            onClick={() => setMenu(false)}
          />
        )}
        <section>
          <header>
            <button aria-label={t.menu} onClick={() => setMenu(!menu)}>
              <PanelLeft />
            </button>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                run(() => scan(query), true, false);
              }}
            >
              <Search />
              <input
                required
                maxLength={300}
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder={t.search}
                aria-label={t.search}
              />
              <select
                className="scan-mode"
                aria-label={translate(lang)("period")}
                value={scanMode}
                onChange={(e) => setScanMode(e.target.value)}
              >
                {[
                  ...scanLimits.map((n) => "video:" + n),
                  "short:30",
                  ...scanLimits.map((n) => "short:" + n),
                ].map((o) => (
                  <option key={o} value={o}>
                    {o
                      .replace("video:", "Video · ")
                      .replace("short:", "Shorts · ")}
                  </option>
                ))}
              </select>
              <button disabled={loading} className="primary" aria-label={t.go}>
                <span>{t.go}</span>
                <ArrowRight />
              </button>
            </form>
            <button
              className="lang"
              onClick={() => setLang(lang === "tr" ? "en" : "tr")}
            >
              {lang === "tr" ? "EN" : "TR"}
            </button>
            <button aria-label={t.theme} onClick={() => setDark(!dark)}>
              {dark ? <Sun /> : <Moon />}
            </button>
          </header>
          <main>
            <div role="status">
              {loading && <p>{t.loading}</p>}
              {job && (
                <button
                  className="outline"
                  onClick={() => call("jobs/" + job, "DELETE")}
                >
                  {translate(lang)("cancel")}
                </button>
              )}
              {error && <p className="error">{t[error as "error"]}</p>}
            </div>
            {showOverview ? (
              <Overview
                invite={canInvite ? () => navigate(11) : undefined}
                lang={lang}
                data={overview}
                loading={loading}
                add={(q) => run(() => scan(q), true, false)}
                show={(id) => run(() => request(api + "/" + id + "/videos"))}
                demo={() =>
                  run(() =>
                    request(
                      list.some((a) => a.id === "demo")
                        ? api + "/demo/videos"
                        : "/api/v1/sample",
                    ),
                  )
                }
              />
            ) : page >= 5 ? (
              <Studio
                account={user}
                canInvite={canInvite}
                key={page}
                lang={lang}
                page={page}
                c={c}
                go={navigate}
                channels={list}
                scan={(q) => run(() => scan(q))}
              />
            ) : page === 4 ? (
              <Compare
                load={request}
                channels={list}
                active={c?.id}
                lang={lang}
              />
            ) : page === 1 || page === 3 ? (
              <>
                <h1>{t.nav[page]}</h1>
                {page === 3 && (
                  <WatchGroups
                    key={list
                      .filter((a) => a.followed)
                      .map((a) => a.id)
                      .join(",")}
                    lang={lang}
                    channels={list.filter((a) => a.followed)}
                    onFilter={filterGroup}
                  />
                )}
                {page === 1 && (
                  <div className="controls">
                    <label className="outline">
                      {translate(lang)("importCsv")}
                      <input
                        type="file"
                        accept=".csv"
                        disabled={loading}
                        onChange={(e) => {
                          const file = e.target.files?.[0];
                          if (file) {
                            const form = new FormData();
                            form.append("file", file);
                            run(
                              () => call("import", "POST", form),
                              true,
                              false,
                            );
                            e.target.value = "";
                          }
                        }}
                      />
                    </label>
                    <a href="/template.csv" download>
                      {translate(lang)("template")}
                    </a>
                  </div>
                )}
                {!visible.length && <p>{page === 3 ? t.watchEmpty : t.add}</p>}
                {visible.map((a) => (
                  <article className="item" key={a.id}>
                    <button
                      disabled={loading}
                      onClick={() =>
                        run(() => request(api + "/" + a.id + "/videos"))
                      }
                    >
                      <ChannelLogo id={a.id} name={a.name} /> {a.name}{" "}
                      {a.id === "demo" && <em>{t.demo}</em>}
                      <ArrowRight />
                    </button>
                    <button
                      disabled={loading}
                      onClick={() =>
                        run(async () => {
                          await request(api + "/" + a.id + "/watch", "PUT", {
                            followed: !a.followed,
                          });
                          if (c?.id === a.id)
                            return request(api + "/" + a.id + "/videos");
                        }, false)
                      }
                    >
                      {a.followed ? <Check /> : <Bookmark />}
                      {a.followed ? t.following : t.follow}
                    </button>
                    {page === 1 && (
                      <button
                        aria-label={t.remove}
                        disabled={loading}
                        onClick={() =>
                          confirm(t.confirm) &&
                          run(async () => {
                            await request(api + "/" + a.id, "DELETE");
                            return latest();
                          }, false)
                        }
                      >
                        <Trash2 />
                      </button>
                    )}
                  </article>
                ))}
                {page === 1 && !list.some((a) => a.id === "demo") && (
                  <button onClick={() => run(() => request("/api/v1/sample"))}>
                    {t.sample}
                  </button>
                )}
              </>
            ) : (
              c && (
                <>
                  {page === 0 && (
                    <button
                      className="overviewBack"
                      onClick={() => navigate(0)}
                    >
                      ← {t.nav[0]}
                    </button>
                  )}
                  <div className="profile">
                    {c.id === "demo" ? (
                      <div className="avatar">
                        <Mountain />
                      </div>
                    ) : (
                      <ChannelLogo id={c.id} name={c.name} large />
                    )}
                    <div className="identity">
                      <h1>
                        {c.name} {c.id === "demo" && <em>{t.demo}</em>}
                      </h1>
                      <small>
                        {c.handle || c.id} · {c.videos.length} {t.scanned}
                      </small>
                    </div>
                    <a
                      className="outline"
                      href={
                        "/api/v1/reports/" +
                        c.id +
                        "?days=" +
                        days +
                        "&format=" +
                        fmt
                      }
                    >
                      PDF
                    </a>
                    {c.id !== "demo" && !c.id.startsWith("csv-") && (
                      <button
                        className="outline"
                        disabled={loading}
                        title={t.sync}
                        onClick={() =>
                          run(
                            () =>
                              request(
                                api + "/" + c.id + "/sync?lang=" + lang,
                                "POST",
                              ),
                            false,
                          )
                        }
                      >
                        <RefreshCw />
                      </button>
                    )}
                    <button
                      disabled={loading}
                      className={c.followed ? "outline" : "primary"}
                      onClick={() =>
                        run(
                          () =>
                            request(api + "/" + c.id + "/watch", "PUT", {
                              followed: !c.followed,
                            }),
                          false,
                        )
                      }
                    >
                      {c.followed ? <Check /> : <Bookmark />}
                      {c.followed ? t.following : t.follow}
                    </button>
                  </div>
                  {page === 0 && (
                    <>
                      {c.id.startsWith("UC") && (
                        <ChannelScan
                          key={c.id}
                          channel={c}
                          lang={lang}
                          loading={loading}
                          onScan={(mode) =>
                            run(async () => {
                              const updated = await scan(
                                "https://www.youtube.com/channel/" + c.id,
                                mode,
                              );
                              if (updated) {
                                setFmt(mode.split(":")[0]);
                                setFilter("");
                                setDays(0);
                                setOffset(0);
                              }
                              return updated;
                            }, false)
                          }
                        />
                      )}
                      {activity &&
                        (!activity.worker ||
                          !!activity.active ||
                          !!activity.unread) && (
                          <div className="controls schedule-summary">
                            {!activity.worker && (
                              <span>{translate(lang)("workerOff")}</span>
                            )}
                            {!!activity.next && (
                              <button onClick={() => navigate(7)}>
                                <Clock />
                                {activity.active} · {translate(lang)("next")} ·{" "}
                                {new Date(activity.next * 1000).toLocaleString(
                                  lang,
                                )}
                              </button>
                            )}
                            {!!activity.unread && (
                              <button onClick={() => navigate(8)}>
                                <Bell />
                                {activity.unread} {t.nav[8]}
                              </button>
                            )}
                          </div>
                        )}
                      <div className="stats">
                        {[Users, Eye, ChartColumn, Activity].map((Icon, i) => (
                          <article key={i}>
                            <div>
                              <Icon />
                              {t.stats[i]}
                            </div>
                            <strong>
                              {num(
                                [
                                  c.subscribers,
                                  size ? total : null,
                                  size ? Math.round(total / size) : null,
                                  mid,
                                ][i],
                              )}
                            </strong>
                          </article>
                        ))}
                      </div>
                      <div className="panels">
                        <article className="graph">
                          <div className="row">
                            <h2>{t.plot}</h2>
                            <small>● {t.views}</small>
                          </div>
                          {size ? (
                            <div className="plot">
                              <div>
                                {[4, 3, 2, 1, 0].map((i) => (
                                  <small key={i}>
                                    {Intl.NumberFormat(lang, {
                                      notation: "compact",
                                    }).format((i * ceiling) / 4)}
                                  </small>
                                ))}
                              </div>
                              <svg
                                viewBox="0 0 600 172"
                                preserveAspectRatio="none"
                                role="img"
                                aria-label={t.chart}
                              >
                                <defs>
                                  <linearGradient id="fill" x2="0" y2="1">
                                    <stop
                                      stopColor="#7657ff"
                                      stopOpacity=".35"
                                    />
                                    <stop
                                      offset="1"
                                      stopColor="#7657ff"
                                      stopOpacity=".02"
                                    />
                                  </linearGradient>
                                </defs>
                                {[0, 1, 2, 3, 4].map((i) => (
                                  <path
                                    key={i}
                                    d={"M0 " + (6 + i * 40) + "h600"}
                                    stroke="var(--line)"
                                    strokeDasharray="4 4"
                                  />
                                ))}
                                {paths.map((p, i) => (
                                  <g key={i}>
                                    <polygon
                                      points={
                                        p.split(",")[0] +
                                        ",166 " +
                                        p +
                                        " " +
                                        p.split(" ").at(-1)?.split(",")[0] +
                                        ",166"
                                      }
                                      fill="url(#fill)"
                                    />
                                    <polyline
                                      points={p}
                                      fill="none"
                                      stroke="#7354ff"
                                      strokeWidth="3"
                                      strokeLinejoin="round"
                                      vectorEffect="non-scaling-stroke"
                                    />
                                  </g>
                                ))}
                                {series.map(
                                  (v, i) =>
                                    v.views != null && (
                                      <circle
                                        key={i}
                                        cx={x(i)}
                                        cy={y(v.views)}
                                        r={v === top ? 5 : 3}
                                        fill="#7354ff"
                                        stroke="white"
                                        onClick={() => setDetail(v)}
                                      >
                                        <title>
                                          {v.title + " · " + num(v.views)}
                                        </title>
                                      </circle>
                                    ),
                                )}
                              </svg>
                            </div>
                          ) : (
                            <p>{t.empty}</p>
                          )}
                          <div className="axis">
                            {series
                              .filter(
                                (_, i) =>
                                  i === 0 ||
                                  i === series.length - 1 ||
                                  i === Math.floor(series.length / 2),
                              )
                              .map((v) => (
                                <small key={v.id}>{date(v.published)}</small>
                              ))}
                          </div>
                        </article>
                        <article className="featured">
                          <h2>
                            <Zap />
                            {t.best}
                          </h2>
                          {top && (
                            <button onClick={() => setDetail(top)}>
                              <div className="cover">
                                <Art id={top.id} />
                                <b>{duration(top.duration)}</b>
                              </div>
                              <div className="row">
                                <strong>{top.title}</strong>
                                {top.score != null && <em>{score(top)}</em>}
                              </div>
                              <small>
                                {num(top.views)} {t.views.toLowerCase()}
                              </small>
                            </button>
                          )}
                        </article>
                      </div>
                    </>
                  )}
                  {page === 0 && <History key={c.id} c={c} lang={lang} />}
                  <article className="table">
                    <div className="tools">
                      <h2>
                        {page === 2 ? t.nav[2] : t.videos}{" "}
                        <small>{rows.length}</small>
                      </h2>
                      {page === 2 && (
                        <label>
                          {t.threshold}{" "}
                          <input
                            type="number"
                            min={0}
                            step=".5"
                            value={threshold}
                            onChange={(e) => {
                              setThreshold(+e.target.value);
                              setOffset(0);
                            }}
                          />
                          ×
                        </label>
                      )}
                      <label>
                        <Search />
                        <input
                          placeholder={t.filter}
                          aria-label={t.filter}
                          value={filter}
                          onChange={(e) => {
                            setFilter(e.target.value);
                            setOffset(0);
                          }}
                        />
                      </label>
                      <select
                        aria-label={t.date}
                        value={days}
                        onChange={(e) => {
                          setDays(+e.target.value);
                          setOffset(0);
                        }}
                      >
                        {[0, 7, 30, 90, 365].map((n) => (
                          <option value={n} key={n}>
                            {n ? n + " " + t.days : t.all}
                          </option>
                        ))}
                      </select>
                      <Format
                        lang={lang}
                        value={fmt}
                        set={(v) => {
                          setFmt(v);
                          setOffset(0);
                        }}
                      />
                      <select
                        aria-label={t.sort}
                        value={sort}
                        onChange={(e) => {
                          setSort(e.target.value);
                          setOffset(0);
                        }}
                      >
                        <option value="views">{t.views}</option>
                        <option value="score">{t.score}</option>
                        <option value="published">{t.newest}</option>
                      </select>
                      <button
                        className="outline"
                        title={t.export}
                        aria-label={t.export}
                        onClick={download}
                      >
                        <Download />
                      </button>
                    </div>
                    <div className="scroll">
                      <table>
                        <thead>
                          <tr>
                            <th>{t.video}</th>
                            <th>{t.date}</th>
                            <th>{t.time}</th>
                            <th>{t.views}</th>
                            <th title={t.rule}>
                              {t.score} <Info size={13} />
                            </th>
                          </tr>
                        </thead>
                        <tbody>
                          {rows.slice(offset, offset + 10).map((v) => (
                            <tr key={v.id}>
                              <td>
                                <button
                                  className="video-link"
                                  title={v.title}
                                  onClick={() => setDetail(v)}
                                >
                                  <span className="thumb">
                                    <Art id={v.id} />
                                  </span>
                                  <span className="video-title">{v.title}</span>
                                </button>
                              </td>
                              <td>{date(v.published)}</td>
                              <td>{duration(v.duration)}</td>
                              <td>
                                <strong>{num(v.views)}</strong>
                              </td>
                              <td>
                                <em
                                  className={(v.score || 0) >= 5 ? "" : "muted"}
                                >
                                  {score(v)}
                                </em>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                    {!rows.length && <p>{t.empty}</p>}
                    {rows.length > 10 && (
                      <div className="pager">
                        <button
                          disabled={!offset}
                          onClick={() => setOffset(offset - 10)}
                        >
                          {t.back}
                        </button>
                        {offset + 1}–{Math.min(offset + 10, rows.length)} /{" "}
                        {rows.length}
                        <button
                          disabled={offset + 10 >= rows.length}
                          onClick={() => setOffset(offset + 10)}
                        >
                          {t.next}
                        </button>
                      </div>
                    )}
                  </article>
                  <p>
                    {t.updated} · {new Date(c.captured).toLocaleString(lang)} ·{" "}
                    {videos.length - size} {t.missing}
                    <br />
                    {t.approx}
                  </p>
                </>
              )
            )}
          </main>
        </section>
        {detail && (
          <dialog
            ref={(el) => {
              if (el && !el.open) el.showModal();
            }}
            aria-labelledby="video-name"
            onClick={(event) => {
              const dialog = event.currentTarget;
              if (event.target !== dialog) return;
              const { left, right, top, bottom } =
                dialog.getBoundingClientRect();
              if (
                event.clientX < left ||
                event.clientX > right ||
                event.clientY < top ||
                event.clientY > bottom
              )
                dialog.close();
            }}
            onClose={() => setDetail(undefined)}
          >
            <button
              autoFocus
              aria-label={t.close}
              onClick={(event) =>
                event.currentTarget.closest("dialog")?.close()
              }
            >
              <X />
            </button>
            <h2 id="video-name">{detail.title}</h2>
            <p>
              {date(detail.published)} · {duration(detail.duration)} ·{" "}
              {num(detail.views)} {t.views} · {score(detail)}
            </p>
            <strong>
              {detail.n} {t.refs} · {t.median} {num(detail.baseline)}
            </strong>
            {detail.speed != null && (
              <p>
                {translate(lang)("diff")} · {num(detail.speed)}{" "}
                {translate(lang)("speed")}
              </p>
            )}
            <details>
              <summary>{t.score}</summary>
              <p>{t.rule}</p>
            </details>
            {detail.id.startsWith("csv-") && (
              <Brief rows={videos} chosen={detail} tr={lang === "tr"} />
            )}
            {!detail.id.startsWith("csv-") && (
              <Inspector
                key={detail.id}
                lang={lang}
                id={detail.id}
                title={detail.title}
                channel={c}
              />
            )}
            <p>
              {t.updated} · {new Date(detail.captured).toLocaleString(lang)}
            </p>
            {!detail.id.startsWith("sample") &&
              !detail.id.startsWith("csv-") && (
                <a
                  target="_blank"
                  rel="noreferrer"
                  href={"https://www.youtube.com/watch?v=" + detail.id}
                >
                  {t.open} <ExternalLink size={14} />
                </a>
              )}
            <ChatDock />
          </dialog>
        )}
        {!detail && page !== 9 && <ChatDock />}
      </div>
    </AssistantProvider>
  );
}
createRoot(document.getElementById("root")!).render(
  <Accounts>
    {(user, canInvite) => <App user={user} canInvite={canInvite} />}
  </Accounts>,
);
