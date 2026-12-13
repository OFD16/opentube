import { Suggestions } from "./Studio";
import { useEffect, useState } from "react";
import { Brief, ranked, type Clip } from "./Brief";
import picks from "./channelPicks.json";
import type { Lang } from "./studioText";
type Goal = { keywords: string; examples: string; lang: Lang };
type Group = { id: string; name: string; example: boolean; videos: Clip[] };
type Plan = {
  goal: Goal;
  pending: boolean;
  started: number;
  result?: { groups: Group[]; failed: string[] };
};
export function readGoal(form: FormData, lang: Lang) {
  const keywords = String(form.get("keywords") || "").trim(),
    examples = String(form.get("examples") || "").trim();
  return keywords || examples ? { keywords, examples, lang } : undefined;
}
export function GoalFields({ tr, goal }: { tr: boolean; goal?: Goal }) {
  return (
    <div className="goalFields">
      <label>
        {tr ? "Konular · en fazla 5" : "Topics · up to 5"}
        <input
          name="keywords"
          maxLength={160}
          defaultValue={goal?.keywords}
          placeholder={tr ? "kahve, evde espresso" : "coffee, home espresso"}
        />
      </label>
      <label>
        {tr ? "Örnek kanallar · en fazla 3" : "Example channels · up to 3"}
        <input
          name="examples"
          list="channelIdeas"
          defaultValue={goal?.examples}
          maxLength={300}
          placeholder="@evrimagaci, @veritasium"
        />
      </label>
      <datalist id="channelIdeas">
        {picks.map(([name, handle]) => (
          <option key={handle} value={"@" + handle}>
            {name}
          </option>
        ))}
      </datalist>
      <small>
        {tr
          ? "Virgülle ayır. Konular ve @kanallar öneri bulmak için YouTube’da aranır."
          : "Separate with commas. Topics and @handles are searched on YouTube for recommendations."}
      </small>
    </div>
  );
}
export function Creator({
  lang,
  add,
  loading,
}: {
  lang: Lang;
  add: (s: string) => void;
  loading: boolean;
}) {
  const tr = lang === "tr";
  const [plan, set] = useState<Plan | null>(),
    [edit, open] = useState(false),
    [busy, wait] = useState(false),
    [error, fail] = useState("");
  const [index, select] = useState(0);
  async function run(method: string, body?: Goal, signal?: AbortSignal) {
    if (method !== "GET") wait(true);
    try {
      const res = await fetch("/api/v1/creator", {
        method,
        signal,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (!res.ok)
        throw Error(
          res.status === 429
            ? tr
              ? "15 saniye sonra tekrar dene."
              : "Retry in 15 seconds."
            : res.status === 422
              ? tr
                ? "En fazla 5 konu ve 3 geçerli @kanal veya kanal URL’si gir."
                : "Use up to 5 topics and 3 valid @handles or channel URLs."
              : tr
                ? "Hedef yüklenemedi."
                : "Could not load goal.",
        );
      const next = await res.json();
      if (signal?.aborted) return;
      fail("");
      set(next);
      if (method !== "GET") {
        select(0);
        open(false);
      }
    } catch (err) {
      if (!signal?.aborted) fail((err as Error).message);
    } finally {
      if (method !== "GET") wait(false);
    }
  }
  useEffect(() => {
    if (plan !== undefined && !plan?.pending) return;
    const controller = new AbortController();
    const timer = setTimeout(
      () => run("GET", undefined, controller.signal),
      plan ? 2200 : 0,
    );
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [plan]);
  const groups = plan?.result?.groups || [],
    group = groups[index] || groups[0];
  return (
    <article className="creator">
      <div className="controls">
        <h2>{tr ? "Kanal planım" : "Channel plan"}</h2>
        {!edit && (
          <button
            className={plan ? "outline" : "primary"}
            disabled={busy || plan?.pending}
            onClick={() => open(true)}
          >
            {plan
              ? tr
                ? "Düzenle"
                : "Edit"
              : tr
                ? "Hedef belirle"
                : "Set a goal"}
          </button>
        )}
        {plan && !edit && !plan.pending && (
          <button
            className="outline"
            disabled={busy}
            onClick={() => run("PUT", { ...plan.goal, lang })}
          >
            {tr ? "Tekrar tara" : "Refresh"}
          </button>
        )}
      </div>
      {error && (
        <p role="alert">
          {error}{" "}
          <button onClick={() => run("GET")}>{tr ? "Yenile" : "Reload"}</button>
        </p>
      )}
      {edit ? (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const goal = readGoal(new FormData(e.currentTarget), lang);
            if (goal) run("PUT", goal);
            else
              fail(
                tr ? "Bir konu veya kanal ekle." : "Add a topic or channel.",
              );
          }}
        >
          <GoalFields tr={tr} goal={plan?.goal} />
          <div className="controls">
            <button className="primary" disabled={busy}>
              {tr ? "Rakipleri analiz et" : "Analyze competitors"}
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => {
                open(false);
                fail("");
              }}
            >
              {tr ? "Vazgeç" : "Cancel"}
            </button>
            {plan && (
              <button
                type="button"
                disabled={busy}
                onClick={() => {
                  if (
                    confirm(
                      tr
                        ? "Hedef ve öneriler silinsin mi?"
                        : "Delete goal and recommendations?",
                    )
                  )
                    run("DELETE");
                }}
              >
                {tr ? "Planı sil" : "Delete plan"}
              </button>
            )}
          </div>
        </form>
      ) : !plan ? (
        <p>
          {tr
            ? "Ne hakkında video çekmek istiyorsun? Benzer kanalları, öne çıkan kapakları ve ilk başlık fikrini bul."
            : "What will you film? Find related channels, standout covers and a first title idea."}
        </p>
      ) : (
        <>
          <p>
            {[plan.goal.keywords, plan.goal.examples]
              .filter(Boolean)
              .join(" · ")}{" "}
            · {new Date(plan.started * 1000).toLocaleString(lang)}
          </p>
          {plan.pending ? (
            <p role="status">
              {tr
                ? "YouTube’da benzer videolar aranıyor…"
                : "Finding similar videos on YouTube…"}
            </p>
          ) : !group ? (
            <p>
              {tr
                ? "Örnek bulunamadı. Daha kısa bir konu veya başka bir kanal dene."
                : "No samples found. Try a shorter topic or another channel."}
            </p>
          ) : (
            <>
              <div className="controls">
                <small>{tr ? "En yüksek izlenme" : "Peak views"}</small>
                {groups.map((g, i) => (
                  <button
                    key={g.id}
                    className={g === group ? "primary" : "outline"}
                    onClick={() => select(i)}
                  >
                    {g.name}{" "}
                    {ranked(g.videos).length > 0 &&
                      " · " +
                        new Intl.NumberFormat(lang, {
                          notation: "compact",
                        }).format(ranked(g.videos)[0].views!)}
                  </button>
                ))}
              </div>
              <Brief
                tr={tr}
                rows={group.videos}
                chosen={ranked(group.videos)[0] || group.videos[0]}
                topic={plan.goal.keywords.split(",")[0]}
              />
              <Suggestions
                key={group.id + plan.started}
                kind="strategy"
                lang={lang}
                rows={[
                  {
                    text: JSON.stringify({
                      goal: plan.goal.keywords,
                      selected: group.name,
                    }),
                  },
                  ...groups.flatMap((g) =>
                    ranked(g.videos)
                      .slice(0, 3)
                      .map(({ title, views }) => ({
                        text: JSON.stringify({ channel: g.name, title, views }),
                      })),
                  ),
                ]}
              />
              <div className="controls">
                <small>
                  {group.example
                    ? tr
                      ? "Son yüklemeler"
                      : "Recent uploads"
                    : tr
                      ? "Arama örneği"
                      : "Search sample"}{" "}
                  · {group.videos.length} {tr ? "video" : "videos"}
                </small>
                <button
                  className="outline"
                  disabled={loading}
                  onClick={() =>
                    add("https://www.youtube.com/channel/" + group.id)
                  }
                >
                  {tr ? "Kanalı ekle ve tara" : "Add and scan"}
                </button>
              </div>
            </>
          )}
          {!!plan.result?.failed.length && (
            <small>
              {tr ? "Taranamadı" : "Unavailable"} ·{" "}
              {plan.result.failed.join(", ")}
            </small>
          )}
        </>
      )}
    </article>
  );
}
