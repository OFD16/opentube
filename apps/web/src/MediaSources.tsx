import { useEffect, useState } from "react";
import type { Channel, Report } from "./main";
import { call, Inspector } from "./Studio";
import { translate, type Lang } from "./studioText";
import { Link2, Library, FileUp } from "lucide-react";

export function youtubeId(input: string) {
  try {
    const u = new URL(/^https?:\/\//i.test(input) ? input : "https://" + input);
    if (
      !["https:", "http:"].includes(u.protocol) ||
      u.username ||
      u.password ||
      u.port
    )
      return;
    const host = u.hostname.replace(/^(www|m|music)\./, "");
    const parts = u.pathname.split("/").filter(Boolean);
    let id =
      host === "youtu.be"
        ? parts[0]
        : ["youtube.com", "youtube-nocookie.com"].includes(host)
          ? parts[0] === "watch"
            ? u.searchParams.get("v")
            : ["shorts", "embed", "live"].includes(parts[0])
              ? parts[1]
              : null
          : null;
    if (id && /^[\w-]{11}$/.test(id)) return id;
  } catch {
    return;
  }
}

export function MediaSources({
  lang,
  c,
  channels,
}: {
  lang: Lang;
  c?: Report;
  channels: Channel[];
}) {
  const t = translate(lang);
  const [initial] = useState(
    () => /^#video=([A-Za-z0-9_-]{11})$/.exec(location.hash)?.[1] || "",
  );
  const [mode, select] = useState(initial ? "linkSource" : "savedSource"),
    [cid, choose] = useState(c?.id || ""),
    [report, setReport] = useState(c),
    [video, pick] = useState(initial),
    [url, write] = useState(initial ? "https://youtu.be/" + initial : ""),
    [error, fail] = useState(""),
    [revision, bump] = useState(0);
  function clearLink() {
    if (location.hash.startsWith("#video="))
      history.replaceState(null, "", location.pathname + location.search);
  }
  const list =
    channels.some((item) => item.id === c?.id) || !c
      ? channels
      : [c, ...channels];
  useEffect(() => {
    if (!cid && c) choose(c.id);
  }, [c, cid]);
  useEffect(() => {
    let active = true;
    if (!cid) return;
    if (cid === c?.id) {
      setReport(c);
      return;
    }
    setReport(undefined);
    call("channels/" + encodeURIComponent(cid) + "/videos")
      .then((x) => {
        if (active) setReport(x);
      })
      .catch(() => {
        if (active) fail("connection");
      });
    return () => {
      active = false;
    };
  }, [cid, c]);
  const selected = report?.videos.find((v) => v.id === video);
  return (
    <>
      <article className="sourceBox">
        <div className="controls">
          {[
            ["savedSource", Library],
            ["linkSource", Link2],
            ["fileSource", FileUp],
          ].map(([k, Icon]) => (
            <button
              key={String(k)}
              aria-pressed={mode === k}
              className={mode === k ? "primary" : "outline"}
              onClick={() => {
                clearLink();
                select(String(k));
                pick("");
                fail("");
              }}
            >
              <Icon />
              {t(String(k))}
            </button>
          ))}
        </div>
        {mode === "savedSource" ? (
          <div className="sourceGrid">
            <label>
              {t("picked")}
              <select
                aria-label={t("picked")}
                value={cid}
                onChange={(e) => {
                  choose(e.target.value);
                  pick("");
                  fail("");
                }}
              >
                {list.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              {t("chooseVideo")}
              <select
                aria-label={t("chooseVideo")}
                value={video}
                disabled={!report}
                onChange={(e) => pick(e.target.value)}
              >
                <option value="">{t("chooseVideo")}</option>
                {report?.videos.map((v) => (
                  <option
                    key={v.id}
                    disabled={v.id.startsWith("csv-")}
                    value={v.id}
                  >
                    {v.title}
                  </option>
                ))}
              </select>
            </label>
          </div>
        ) : mode === "linkSource" ? (
          <form
            className="sourceGrid"
            onSubmit={(e) => {
              e.preventDefault();
              const id = youtubeId(url.trim());
              pick(id || "");
              fail(id ? "" : "badLink");
              bump((n) => n + 1);
            }}
          >
            <input
              aria-label={t("linkSource")}
              value={url}
              onChange={(e) => {
                clearLink();
                write(e.target.value);
                pick("");
                fail("");
              }}
              placeholder="https://youtu.be/…"
            />
            <button className="primary" disabled={!url.trim()}>
              {t("analyze")}
            </button>
          </form>
        ) : (
          <p>{t("filesExplained")}</p>
        )}
        {mode !== "fileSource" && <p>{t("autoComments")}</p>}
        {error && (
          <p role="alert" className="error">
            {t(error)}
          </p>
        )}
        {video && (
          <>
            <h2>{selected?.title || video}</h2>
            {!video.startsWith("sample") && (
              <a
                href={"https://www.youtube.com/watch?v=" + video}
                target="_blank"
                rel="noreferrer"
              >
                YouTube ↗
              </a>
            )}
          </>
        )}
      </article>
      {video ? (
        <Inspector
          key={video + revision}
          id={video}
          lang={lang}
          auto
          title={selected?.title || video}
          channel={selected ? report : undefined}
        />
      ) : (
        <Inspector key={mode} lang={lang} files={mode === "fileSource"} />
      )}
    </>
  );
}
