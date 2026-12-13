import { useState } from "react";
import {
  ArrowUpRight,
  ChartNoAxesCombined,
  Eye,
  Plus,
  Search,
  Users,
  Video,
  Compass,
  ArrowRight,
} from "lucide-react";
import type { Lang } from "./studioText";
import { messages } from "./messages";
import "./overview.css";

export type OverviewRow = {
  id: string;
  name: string;
  handle: string | null;
  views: number | null;
  measured: number;
  videos: number;
  subscribers: number | null;
  captured: number;
};
const picks = [
  ["Evrim Ağacı", "evrimagaci", "TR", "tr", "science"],
  ["Marques Brownlee", "MKBHD", "US", "en", "tech"],
  ["BBC Earth", "BBCearth", "GB", "en", "nature"],
  ["Webtekno", "webtekno", "TR", "tr", "tech"],
  ["Kurzgesagt", "kurzgesagt", "DE", "en", "science"],
  ["TRT Belgesel", "trtbelgesel", "TR", "tr", "nature"],
  ["National Geographic", "NatGeo", "US", "en", "nature"],
  ["Computerphile", "Computerphile", "GB", "en", "tech"],
  ["QuantumFracture", "QuantumFracture", "ES", "es", "science"],
  ["ARTE", "arte", "FR", "fr", "nature"],
  ["ARTEde", "ARTEde", "DE", "de", "nature"],
  ["CienciaDeSofa", "cienciaDeSofa", "ES", "es", "science"],
];
export function Overview({
  data,
  lang,
  add,
  show,
  demo,
  loading,
}: {
  data: OverviewRow[];
  lang: Lang;
  add: (value: string) => void;
  show: (id: string) => void;
  demo: () => void;
  loading: boolean;
}) {
  const tr = lang === "tr",
    t = messages[lang];
  const [filters, setFilters] = useState(["", "", ""]);
  const [search, type] = useState("");
  const [expanded, toggle] = useState(false);
  const countries = new Intl.DisplayNames([lang], { type: "region" });
  const languages = new Intl.DisplayNames([lang], { type: "language" });
  const categories: Record<string, string> = {
    science: tr ? "Bilim" : "Science",
    tech: tr ? "Teknoloji" : "Technology",
    nature: tr ? "Belgesel" : "Documentary",
  };
  const names = [
    (v: string) => countries.of(v),
    (v: string) => languages.of(v),
    (v: string) => categories[v],
  ];
  const placeholders = tr
    ? ["Tüm ülkeler", "Tüm diller", "Tüm kategoriler"]
    : ["All countries", "All languages", "All categories"];
  const matches = picks.filter(
    (row) =>
      filters.every((f, i) => !f || row[i + 2] === f) &&
      (row[0] + " @" + row[1])
        .toLowerCase()
        .includes(search.trim().toLowerCase()),
  );
  const fmt = (n: number | null) => (n == null ? "—" : n.toLocaleString(lang));
  const total = (key: "subscribers" | "views" | "videos" | "measured") =>
    data.reduce((sum, r) => sum + (r[key] ?? 0), 0);
  const views = total("views"),
    measured = total("measured");
  const focusSearch = () => {
    const input = document.querySelector<HTMLInputElement>("header form input");
    input?.focus();
    input?.select();
  };
  const stats = [
    [Compass, t.nav[1], data.length],
    [
      Users,
      t.stats[0],
      data.some((r) => r.subscribers != null) ? total("subscribers") : null,
    ],
    [Video, t.videos, total("videos")],
    [Eye, t.stats[1], measured ? views : null],
  ] as const;
  return (
    <div className="overview">
      {data.length > 0 ? (
        <>
          <div className="overviewHeading">
            <h1>{t.nav[0]}</h1>
            <button className="primary" onClick={focusSearch}>
              <Plus />
              {tr ? "Kanal ekle" : "Add channel"}
            </button>
          </div>
          <div className="stats">
            {stats.map(([Icon, label, n]) => (
              <article key={label}>
                <div>
                  <Icon />
                  {label}
                </div>
                <strong>{fmt(n)}</strong>
              </article>
            ))}
          </div>
          <article className="ranking">
            <h2>
              <ChartNoAxesCombined />
              {tr ? "Kanal performansı" : "Channel performance"}
            </h2>
            <p>
              {tr
                ? "Kayıtlı videoların son izlenme sayıları. Aboneler kanallar arasında ortak olabilir."
                : "Latest view counts for saved videos. Subscribers may overlap across channels."}{" "}
              {measured < total("videos") &&
                (tr
                  ? "İzlenmesi bilinmeyen videolar dahil edilmedi."
                  : "Videos without view counts are excluded from views.")}
            </p>
            {data.slice(0, expanded ? data.length : 6).map((row, i) => (
              <button
                className="rankingRow"
                key={row.id}
                disabled={loading}
                onClick={() => show(row.id)}
              >
                <span className={"pickIcon tone" + (i % 4)}>
                  {row.name.slice(0, 1)}
                </span>
                <span className="rankName">
                  {row.name}
                  <small>
                    {fmt(row.subscribers)} {t.stats[0]} · {fmt(row.videos)}{" "}
                    {t.videos}
                  </small>
                </span>
                <span className="track">
                  <span
                    style={{
                      width:
                        (views ? ((row.views ?? 0) * 100) / views : 0) + "%",
                    }}
                  />
                </span>
                <span className="rankValue">
                  {fmt(row.views)}
                  <small>{t.views}</small>
                </span>
                <ArrowRight />
              </button>
            ))}
            {data.length > 6 && (
              <button className="outline" onClick={() => toggle(!expanded)}>
                {expanded
                  ? tr
                    ? "Daha az göster"
                    : "Show less"
                  : tr
                    ? "Tüm kanallar"
                    : "All channels"}
              </button>
            )}
          </article>
        </>
      ) : (
        <div className="startBanner">
          <div>
            <span className="workspaceLabel">
              <ChartNoAxesCombined />
              {t.nav[0]}
            </span>
            <h1>{tr ? "İlk kanalını ekle" : "Add your first channel"}</h1>
            <p>
              {tr
                ? "Bir YouTube bağlantısı veya @kanal adıyla başla. Eklediğin kanalların abone, video ve izlenme toplamlarını burada göreceksin."
                : "Start with a YouTube URL or @handle. See subscribers, videos and views across your channels here."}
            </p>
            <div className="controls">
              <button
                className="startAdd"
                disabled={loading}
                onClick={focusSearch}
              >
                <Plus />
                {tr ? "Kanal ekle" : "Add channel"}
              </button>
              <button className="trySample" disabled={loading} onClick={demo}>
                {t.sample}
                <ArrowUpRight />
              </button>
            </div>
          </div>
          <svg className="welcomeArt" viewBox="0 0 300 180" aria-hidden="true">
            <g transform="rotate(-6 150 90)">
              <rect
                x="38"
                y="22"
                width="220"
                height="140"
                rx="18"
                fill="#ffffff14"
                stroke="#ffffff55"
              />
              {[36, 60, 40, 84, 70, 110].map((v, i) => (
                <rect
                  key={i}
                  x={58 + i * 32}
                  y={145 - v}
                  width="20"
                  height={v}
                  rx="6"
                  fill={i === 5 ? "#7efbd0" : "#b3a3ff"}
                  opacity={0.46 + i * 0.1}
                />
              ))}
            </g>
            <circle cx="74" cy="49" r="33" fill="#f7f6ff" />
            <path d="M66 34 89 49 66 64Z" fill="#6647ea" />
          </svg>
        </div>
      )}
      <div className="overviewHeading">
        <h2>
          <Compass />
          {tr ? "Kanal önerileri" : "Channel suggestions"}
        </h2>
        <label className="pickSearch">
          <Search />
          <input
            value={search}
            placeholder={tr ? "Önerilerde ara" : "Search suggestions"}
            aria-label={tr ? "Önerilerde ara" : "Search suggestions"}
            onChange={(e) => type(e.target.value)}
          />
        </label>
      </div>
      <div className="pickFilters">
        {placeholders.map((label, i) => (
          <select
            aria-label={label}
            value={filters[i]}
            key={i}
            onChange={(e) =>
              setFilters(filters.map((f, j) => (i === j ? e.target.value : f)))
            }
          >
            <option value="">{label}</option>
            {Array.from(new Set(picks.map((row) => row[i + 2]))).map(
              (value) => (
                <option key={value} value={value}>
                  {names[i](value)}
                </option>
              ),
            )}
          </select>
        ))}
        {(filters.some(Boolean) || search) && (
          <button
            onClick={() => {
              setFilters(["", "", ""]);
              type("");
            }}
          >
            {tr ? "Temizle" : "Reset"}
          </button>
        )}
      </div>
      <div className="pickGrid">
        {matches.map(([name, handle, country, language, category], i) => {
          const saved = data.find(
            (row) =>
              row.handle?.replace(/^@/, "").toLowerCase() ===
              handle.toLowerCase(),
          );
          return (
            <article className="pick" key={handle}>
              <div className="pickTop">
                <span className={"pickIcon tone" + (i % 4)}>
                  {name
                    .split(" ")
                    .map((x) => x[0])
                    .slice(0, 2)
                    .join("")}
                </span>
                <div>
                  <strong>{name}</strong>
                  <small>@{handle}</small>
                </div>
                <a
                  href={"https://www.youtube.com/@" + handle}
                  target="_blank"
                  rel="noreferrer"
                  aria-label={name + " · YouTube"}
                >
                  <ArrowUpRight />
                </a>
              </div>
              <div className="pickFoot">
                <small>
                  {countries.of(country)} · {languages.of(language)} ·{" "}
                  {categories[category]}
                </small>
                <button
                  className="outline"
                  aria-label={
                    name + " · " + (saved ? (tr ? "Aç" : "Open") : t.go)
                  }
                  disabled={loading}
                  onClick={() => (saved ? show(saved.id) : add("@" + handle))}
                >
                  {saved ? <ArrowRight /> : <Plus />}
                  {saved ? (tr ? "Aç" : "Open") : tr ? "Ekle" : "Add"}
                </button>
              </div>
            </article>
          );
        })}
      </div>
      {!matches.length && (
        <p>
          {tr
            ? "Bu filtrelerle öneri bulunamadı. Üstteki arama alanına kanal bağlantısı girebilirsin."
            : "No suggestions match. Paste a channel URL in the search bar above."}
        </p>
      )}
    </div>
  );
}
