import { useState, useEffect } from "react";
import { Art } from "./Art";
import type { Analysis } from "./Studio";
import "./creator.css";
export type Clip = {
  id: string;
  title: string;
  views: number | null;
  format?: string;
};
const stop = new Set(
  "nasıl neden için neler hangi kadar çok ve ile bir daha var bu değil mi mı mu mü nasıl son bana en ilk the for from this that with how what why and are you your into video videos shorts".split(
    " ",
  ),
);
function words(text: string, tr: boolean) {
  return (
    text.toLocaleLowerCase(tr ? "tr" : "en").match(/[\p{L}\p{N}]+/gu) || []
  ).filter((w) => w.length > 1 && !stop.has(w) && !/^(\d+)$/.test(w));
}
export function ranked(rows: Clip[]) {
  return rows
    .filter((v) => v.views != null)
    .sort((a, b) => b.views! - a.views!);
}
function keywords(rows: Clip[], tr: boolean) {
  const counts = new Map<string, number>();
  for (const row of rows)
    for (const word of new Set(words(row.title, tr)))
      counts.set(word, (counts.get(word) || 0) + 1);
  return [...counts].sort((a, b) => b[1] - a[1]).slice(0, 5);
}
function CoverNotes({ video, tr }: { video: string; tr: boolean }) {
  const [data, set] = useState<Analysis>();
  useEffect(() => {
    const ctrl = new AbortController();
    fetch("/api/v1/videos/" + video + "/thumbnail", { signal: ctrl.signal })
      .then((res) => (res.ok ? res.json() : undefined))
      .then(set)
      .catch(() => {});
    return () => ctrl.abort();
  }, [video]);
  if (data?.contrast == null) return null;
  const count = data.ocr?.trim() ? data.ocr.trim().split(/\s+/).length : 0;
  return (
    <div className="coverNotes">
      <b>{tr ? "Kapak" : "Cover"}</b>
      {data.colors?.slice(0, 3).map((c) => (
        <i key={c} style={{ backgroundColor: c }} title={c} />
      ))}
      <span>
        {data.contrast < 35
          ? tr
            ? "Yakın tonlar"
            : "Similar tones"
          : data.contrast > 60
            ? tr
              ? "Belirgin açık-koyu farkı"
              : "Strong tonal contrast"
            : tr
              ? "Orta ton farkı"
              : "Moderate tonal contrast"}
        {count > 0 &&
          " · " +
            (tr ? "Algılanan yazı" : "Detected text") +
            " “" +
            data.ocr!.trim().replace(/\s+/g, " ").slice(0, 44) +
            "”"}
      </span>
    </div>
  );
}
export function Brief({
  rows,
  chosen,
  tr,
  topic,
  analysis,
  id,
}: {
  rows: Clip[];
  chosen?: Clip;
  tr: boolean;
  topic?: string;
  analysis?: Analysis;
  id?: string;
}) {
  const sample = ranked(
    chosen?.format ? rows.filter((v) => v.format === chosen.format) : rows,
  );
  const leader = sample[0],
    active = chosen || leader;
  const top = sample.slice(0, 5);
  const terms = keywords(top.length ? top : active ? [active] : [], tr);
  const title = active?.title || analysis?.title || "";
  const tags = words(title, tr);
  const focus =
    topic ||
    tags.slice(0, 3).join(" ") ||
    analysis?.topics?.[0]?.term ||
    analysis?.keywords?.[0]?.[0] ||
    words(analysis?.ocr || "", tr)
      .slice(0, 2)
      .join(" ");
  const headline = leader?.title || title;
  const compare = /\b(vs|versus|or)\b|karşılaştır|hangisi|yoksa/i.test(
    headline,
  );
  const number = headline.match(/\d+(?:[.,]\d+)?/);
  const question = headline.includes("?");
  const hook = compare
    ? tr
      ? "İki seçenek arasında karar vaat ediyor."
      : "It promises a choice between alternatives."
    : number
      ? tr
        ? "“" + number[0] + "” sayısı beklentiyi somutlaştırıyor."
        : "“" + number[0] + "” sets a concrete expectation."
      : question
        ? tr
          ? "Soru cevabı açık bırakıyor."
          : "The question leaves the answer open."
        : headline.length > 65
          ? tr
            ? "Başlık uzun. Sonucu ilk 45 karaktere taşı."
            : "Long title. Move the payoff into the first 45 characters."
          : tr
            ? "İlk kelimelerde izleyicinin kazanımını belirt."
            : "Lead with the viewer’s payoff.";
  const subject = focus
    ? focus.charAt(0).toLocaleUpperCase(tr ? "tr" : "en") + focus.slice(1)
    : "";
  const draft = compare
    ? tr
      ? subject + " • Hangisiyle başlamalı?"
      : subject + " • Which should you start with?"
    : number
      ? tr
        ? subject + " • Başlamadan önce 3 kritik karar"
        : subject + " • 3 decisions before you start"
      : tr
        ? subject + " • İlk denemede neyi farklı yapardım?"
        : subject + " • What would I change on day one?";
  const ref = leader || active;
  const mid = Math.floor(sample.length / 2);
  const median = sample.length
    ? (sample[mid].views! +
        sample[Math.floor((sample.length - 1) / 2)].views!) /
      2
    : 0;
  const a = analysis;
  const comment =
    a?.items?.find((r) => r.flags?.includes("request")) ||
    a?.items?.find((r) => r.flags?.includes("question")) ||
    a?.items?.find((r) => r.flags?.includes("complaint"));
  const img = ref?.id || id;
  const pos = sample.findIndex((v) => v.id === chosen?.id);
  const selectedTerms =
    chosen && pos !== 0 ? tags.filter((w) => terms.some(([k]) => k === w)) : [];
  if (
    !img &&
    !title &&
    !focus &&
    a?.contrast == null &&
    !a?.windows &&
    !a?.items?.length
  )
    return null;
  return (
    <section className="brief">
      {img && (
        <div className="briefLead">
          <div className="miniCover">
            <Art id={img} />
          </div>
          <div>
            <small>
              {leader && sample.length > 1
                ? tr
                  ? "En çok izlenen · " + sample.length + " video"
                  : "Most viewed · " + sample.length + " videos"
                : tr
                  ? "Seçili örnek"
                  : "Video sample"}
            </small>
            <strong>{ref?.title || title || img}</strong>
            {leader && (
              <span>
                {leader.views!.toLocaleString(tr ? "tr" : "en")}{" "}
                {tr ? "izlenme" : "views"}
                {sample.length >= 3 && median > 0
                  ? " · " +
                    (leader.views! / median).toFixed(1) +
                    "× " +
                    (tr ? "medyan" : "median")
                  : ""}
              </span>
            )}
          </div>
        </div>
      )}
      {img && /^[a-zA-Z0-9_-]{11}$/.test(img) && !img.startsWith("csv-") && (
        <CoverNotes key={img} tr={tr} video={img} />
      )}
      {headline && (
        <p>
          <b>{tr ? "Başlıkta dikkat çeken" : "Title hook"}</b> {hook}
        </p>
      )}
      {!!terms.length && (
        <p>
          <b>{tr ? "Öne çıkan kelimeler" : "Title keywords"}</b>{" "}
          {terms.map(([w, n]) => w + (n > 1 ? " ×" + n : "")).join(" · ")}{" "}
          {top.length > 1 && (
            <small>
              ({tr ? "ilk " : "top "}
              {top.length})
            </small>
          )}
        </p>
      )}
      {pos > 0 && (
        <p>
          <b>{tr ? "Seçtiğin video" : "Your selection"}</b> {pos + 1}/
          {sample.length} {tr ? "sırada" : "by views"}
          {selectedTerms.length > 0 &&
            " · " +
              (tr ? "Ortak kelimeler" : "Shared words") +
              " " +
              [...new Set(selectedTerms)].slice(0, 3).join(", ")}
        </p>
      )}
      {focus && (
        <>
          <p>
            <b>{tr ? "Başlık denemesi" : "Title to test"}</b> {draft}
          </p>
          <p>
            <b>{tr ? "Kapak denemesi" : "Cover to test"}</b>{" "}
            {compare
              ? tr
                ? "İki seçeneği yan yana koy. “Hangisi?” dışında metin kullanma."
                : "Show both options side by side with just “Which one?”"
              : tr
                ? "“" +
                  focus +
                  "” için sonucu yakın planda göster. Yazısız sürümü “İlk deneme” ile karşılaştır."
                : "Show the outcome for “" +
                  focus +
                  "” up close. Test no text against “First try”."}
          </p>
        </>
      )}
      {a?.contrast != null && (
        <p>
          <b>{tr ? "Seçili görsel" : "Selected image"}</b>{" "}
          {(a.ocr?.trim().split(/\s+/).length || 0) > 5
            ? tr
              ? "Kapakta 5’ten fazla kelime algılandı. Tek ifadeye indir."
              : "Over 5 words detected. Trim to one phrase."
            : a.contrast < 35
              ? tr
                ? "Tonlar birbirine yakın. Açık ve koyu alanları ayır."
                : "Low tonal spread. Separate light and dark areas."
              : tr
                ? "Küçük önizlemede ana nesnenin ayırt edildiğini kontrol et."
                : "Check the focal point at preview size."}
        </p>
      )}
      {a?.windows?.["5"] != null && (
        <p>
          <b>{tr ? "İlk 5 saniye" : "First 5 seconds"}</b> {a.windows["5"]}{" "}
          {tr ? "kesme." : "cuts."}{" "}
          {a.windows["5"] === 0
            ? tr
              ? "Sonucu açılış karesinde göster."
              : "Show the outcome on frame one."
            : tr
              ? "En net sonucu ilk kesmeden önce göster."
              : "Show the payoff before the first cut."}
        </p>
      )}
      {a?.counts && !!a.items?.length && (
        <p>
          <b>{tr ? "İzleyici sinyali" : "Audience signal"}</b> {a.items.length}{" "}
          {tr ? "yorum" : "comments"} · {a.counts.question || 0}{" "}
          {tr ? "soru" : "questions"} · {a.counts.complaint || 0}{" "}
          {tr ? "şikâyet" : "complaints"}
          {comment && (
            <>
              <br />
              {tr ? "Sonraki videoda yanıtla" : "Address in your next video"} ·
              “{comment.text.slice(0, 135)}”
            </>
          )}
        </p>
      )}
      {!!a?.keywords?.length && !a.counts && (
        <p>
          <b>{tr ? "İçerikte sık geçenler" : "Frequent terms"}</b>{" "}
          {a.keywords
            .slice(0, 4)
            .map(([w, n]) => w + " ×" + n)
            .join(" · ")}
        </p>
      )}
      {img && (
        <small>
          {tr
            ? "Kapak tıklanma oranı yok. İzlenme, kapağın etkisini tek başına göstermez."
            : "No thumbnail CTR. Views alone cannot isolate cover performance."}
        </small>
      )}
    </section>
  );
}
