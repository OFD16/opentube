import { useScreen } from "./Assistant";
import { Format } from "./Studio";
import { useEffect, useState } from "react";
import type { Channel, Report } from "./main";
import { messages } from "./messages";

export function summarize(videos: Report["videos"]) {
  const counts = videos
    .flatMap((v) => (v.views === null ? [] : [v.views]))
    .sort((a, b) => a - b);
  const size = counts.length;
  const total = counts.reduce((a, b) => a + b, 0);
  const mid = size
    ? (counts[Math.floor(size / 2)] + counts[Math.floor((size - 1) / 2)]) / 2
    : null;
  return { counts, size, total, mid };
}

type Props = {
  channels: Channel[];
  active?: string;
  lang: keyof typeof messages;
  load: (path: string) => Promise<Report>;
};
export function Compare({ channels, active, lang, load }: Props) {
  const options = channels.filter((c) => c.id !== "demo");
  const first = options.find((c) => c.id === active) ?? options[0];
  const [pair, setPair] = useState([
    first?.id,
    options.find((c) => c.id !== first?.id)?.id,
  ]);
  const [fmt, setFmt] = useState("");
  const [days, setDays] = useState(0);
  const [reports, setReports] = useState<Report[]>();
  const [failed, setFailed] = useState(false);
  const t = messages[lang];
  useEffect(() => {
    if (!pair[1]) return;
    let cancelled = false;
    setReports(undefined);
    setFailed(false);
    Promise.all(pair.map((id) => load("/api/v1/channels/" + id + "/videos")))
      .then((result) => {
        if (!cancelled) setReports(result);
      })
      .catch(() => {
        if (!cancelled) setFailed(true);
      });
    return () => {
      cancelled = true;
    };
  }, [pair, load]);
  const cutoff = Date.now() / 1000 - days * 86400;
  const results = reports?.map((c) => {
    const videos = c.videos.filter(
      (v) =>
        (!fmt || v.format === fmt) &&
        (!days || (v.published !== null && v.published >= cutoff)),
    );
    const { size, total, mid } = summarize(videos);
    const average = size ? total / size : null;
    return {
      ...c,
      missing: videos.length - size,
      values: [
        c.subscribers,
        videos.length,
        size ? total : null,
        average,
        mid,
        average !== null && c.subscribers
          ? (average * 1000) / c.subscribers
          : null,
      ],
    };
  });
  useScreen({
    pair,
    fmt,
    days,
    comparison: results?.map(({ id, name, values }) => ({ id, name, values })),
    columns: [t.stats[0], t.videos, ...t.stats.slice(1), t.perK],
  });
  return (
    <div className="comparison">
      <h1>{t.nav[4]}</h1>
      {options.length < 2 ? (
        <p>{t.compareHint}</p>
      ) : (
        <>
          <Format lang={lang} value={fmt} set={setFmt} />
          <div className="pairs">
            {pair.map((id, i) => (
              <select
                aria-label={t.pick + " " + (i + 1)}
                key={i}
                value={id}
                onChange={(e) => {
                  const value = e.target.value;
                  setPair(
                    value === pair[1 - i]
                      ? [pair[1], pair[0]]
                      : pair.map((old, k) => (k === i ? value : old)),
                  );
                }}
              >
                {options.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name} {c.handle}
                  </option>
                ))}
              </select>
            ))}
            <select
              aria-label={t.period}
              value={days}
              onChange={(e) => setDays(Number(e.target.value))}
            >
              {[0, 7, 30, 90, 365].map((n) => (
                <option key={n} value={n}>
                  {n ? n + " " + t.days : t.all}
                </option>
              ))}
            </select>
          </div>
          {failed ? (
            <p role="alert">{t.error}</p>
          ) : !results ? (
            <p role="status">{t.loading}</p>
          ) : (
            <>
              <article>
                <div className="duo">
                  {results.map((r) => (
                    <div key={r.id}>
                      <h2>{r.name}</h2>
                      <small>
                        {t.updated} ·{" "}
                        {new Date(r.captured).toLocaleString(lang)}
                        <br />
                        {r.missing} {t.missing}
                      </small>
                    </div>
                  ))}
                </div>
                {[t.stats[0], t.videos, ...t.stats.slice(1), t.perK].map(
                  (name, i) => {
                    const max = Math.max(
                      ...results.map((r) => r.values[i] ?? 0),
                    );
                    return (
                      <div key={name} className="metric">
                        <small>{name}</small>
                        <div className="duo">
                          {results.map((r) => {
                            const n = r.values[i];
                            return (
                              <div key={r.id}>
                                <strong>
                                  {n == null
                                    ? "—"
                                    : n.toLocaleString(lang, {
                                        maximumFractionDigits: 1,
                                      })}
                                </strong>
                                <div aria-hidden className="track">
                                  <div
                                    style={{
                                      width:
                                        (max && n ? (100 * n) / max : 0) + "%",
                                    }}
                                  />
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      </div>
                    );
                  },
                )}
              </article>
              <p>
                {t.scope} {t.approx}
              </p>
            </>
          )}
        </>
      )}
    </div>
  );
}
