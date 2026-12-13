import {
  lazy,
  Suspense,
  createContext,
  useContext,
  useState,
  useEffect,
  useLayoutEffect,
  useRef,
  type ReactNode,
} from "react";
import {
  MessageCircle,
  Plus,
  Trash2,
  X,
  Send,
  Paperclip,
  SlidersHorizontal,
  Maximize2,
  Sparkles,
  Play,
  History,
} from "lucide-react";
import { translate, type Lang } from "./studioText";
import { messages } from "./messages";
import { call } from "./Studio";

type Screen = Record<string, unknown> & { label?: string; video_id?: string };
type Model = {
  slot: number;
  provider: string;
  model: string;
  endpoint: string;
};
type Card = {
  metrics?: { label: string; value: string }[];
  thumbnail?: boolean;
  attachment_turn?: number;
  suggestions: string[];
  questions: { label: string; options: string[] }[];
  video_id?: string;
};
type Turn = {
  id: number;
  prompt: string;
  reply: string;
  created: number;
  context: Screen;
  tools: { name: string; ok: boolean; channel_id?: string }[];
  action?: string;
  card?: Card;
  mime?: string;
  name?: string;
};
type Thread = { id: string; title: string; updated: number };
function useController(lang: Lang, base: Screen, go: (p: number) => void) {
  const t = translate(lang);
  const [profiles, models] = useState<Model[]>([]),
    [selected, choose] = useState(0),
    [opened, open] = useState(false);
  const [thread, pick] = useState(""),
    [threads, list] = useState<Thread[]>([]),
    [turns, show] = useState<Turn[]>([]);
  const [pendingText, setPendingText] = useState(""),
    [message, write] = useState(""),
    [file, attach] = useState<File>(),
    [busy, wait] = useState(false),
    [error, fail] = useState("");
  const [share, allow] = useState(true),
    [tools, enable] = useState(true);
  const [label, setLabel] = useState("");
  const extra = useRef<Screen>({});
  const profile = profiles.find((p) => p.slot === selected) || profiles[0];
  async function refresh() {
    try {
      models(await call("providers"));
      list(await call("conversations"));
    } catch {
      fail("connection");
    }
  }
  useEffect(() => {
    refresh();
    window.addEventListener("opentube-profiles", refresh);
    window.addEventListener("focus", refresh);
    return () => {
      window.removeEventListener("opentube-profiles", refresh);
      window.removeEventListener("focus", refresh);
    };
  }, []);
  useEffect(() => {
    if (!thread || busy) return;
    let active = true;
    call("conversations/" + thread)
      .then((data) => {
        if (active) show(data);
      })
      .catch(() => {
        if (active) fail("connection");
      });
    return () => {
      active = false;
    };
  }, [thread, opened, base.page, busy]);
  function start(id = "") {
    pick(id);
    show([]);
    fail("");
    write("");
    attach(undefined);
  }
  async function remove() {
    if (!thread || !confirm(t("deleteChat"))) return;
    wait(true);
    try {
      await call("conversations/" + thread, "DELETE");
      start();
      await refresh();
    } catch {
      fail("connection");
    } finally {
      setPendingText("");
      wait(false);
    }
  }
  async function send(text: string) {
    if (!text.trim() || !profile || busy) return;
    if (text.length > 3000 || (file && file.size > 40 * 1024 * 1024)) {
      fail("size");
      return;
    }
    const screen = share ? { ...base, ...extra.current } : {};
    setPendingText(text);
    const payload = {
      text: text.trim(),
      thread: thread || null,
      lang,
      slot: profile.slot,
      tools,
      screen,
    };
    wait(true);
    fail("");
    try {
      const data = new FormData();
      if (file) {
        data.append("file", file);
        data.append("message", JSON.stringify(payload));
      }
      const response = await call(
        file ? "conversations/upload" : "conversations",
        "POST",
        file ? data : payload,
      );
      pick(response.thread);
      write("");
      attach(undefined);
      await refresh();
    } catch (e) {
      fail((e as Error).message);
    } finally {
      setPendingText("");
      wait(false);
    }
  }
  function navigate(page: number) {
    open(false);
    go(page);
  }
  return {
    lang,
    t,
    profiles,
    profile,
    choose,
    opened,
    open,
    thread,
    threads,
    turns,
    pendingText,
    message,
    write,
    file,
    attach,
    busy,
    error,
    share,
    allow,
    tools,
    enable,
    label: label || base.label,
    extra,
    setLabel,
    start,
    remove,
    send,
    navigate,
  };
}
const AssistantContext = createContext<ReturnType<typeof useController> | null>(
  null,
);
export function AssistantProvider({
  lang,
  base,
  go,
  children,
}: {
  lang: Lang;
  base: Screen;
  go: (p: number) => void;
  children: ReactNode;
}) {
  const value = useController(lang, base, go);
  return (
    <AssistantContext.Provider value={value}>
      {children}
    </AssistantContext.Provider>
  );
}
export function useAssistant() {
  return useContext(AssistantContext)!;
}
export function useScreen(data: Screen) {
  const { extra, setLabel } = useAssistant();
  useLayoutEffect(() => {
    extra.current = data;
    setLabel(data.label || "");
  });
  useLayoutEffect(
    () => () => {
      extra.current = {};
      setLabel("");
    },
    [extra, setLabel],
  );
}

function Playback({ id }: { id: string }) {
  const [play, set] = useState(false);
  const { t } = useAssistant();
  if (!/^[\w-]{11}$/.test(id)) return null;
  return play ? (
    <iframe
      title={t("showVideo")}
      allowFullScreen
      referrerPolicy="strict-origin-when-cross-origin"
      src={"https://www.youtube-nocookie.com/embed/" + id + "?autoplay=1"}
      allow="autoplay; encrypted-media; picture-in-picture"
    />
  ) : (
    <button className="outline" onClick={() => set(true)}>
      <Play />
      {t("showVideo")} · YouTube
    </button>
  );
}

function Interactive({ card }: { card: Card }) {
  const { send, t, busy } = useAssistant();
  const [answers, fill] = useState<Record<number, string>>({});
  return (
    <>
      {card.video_id && <Playback id={card.video_id} />}
      {card.questions.length > 0 && (
        <form
          className="questions"
          onSubmit={(e) => {
            e.preventDefault();
            send(
              card.questions
                .map((q, i) => q.label + " " + answers[i])
                .join("\n"),
            );
          }}
        >
          {card.questions.map((q, i) => (
            <div key={i}>
              <strong>{q.label}</strong>
              <div className="quick">
                {q.options.map((option, j) => (
                  <button
                    type="button"
                    key={j}
                    aria-pressed={answers[i] === option}
                    onClick={() => fill({ ...answers, [i]: option })}
                  >
                    {option}
                  </button>
                ))}
              </div>
              <input
                required
                maxLength={500}
                aria-label={q.label}
                value={answers[i] || ""}
                onChange={(e) => fill({ ...answers, [i]: e.target.value })}
              />
            </div>
          ))}
          <button className="primary" disabled={busy}>
            {t("submitCard")}
          </button>
        </form>
      )}
      <div className="quick">
        {card.suggestions.map((s, i) => (
          <button disabled={busy} key={i} onClick={() => send(s)}>
            {s}
          </button>
        ))}
      </div>
    </>
  );
}

function Attachment({ turn }: { turn: Turn }) {
  const { thread } = useAssistant();
  const src = "/api/v1/conversations/" + thread + "/files/" + turn.id;
  return (
    <>
      {" "}
      {turn.mime && (
        <div className="chatMedia">
          {turn.mime.startsWith("image") ? (
            <img src={src} loading="lazy" alt={turn.name} />
          ) : turn.mime.startsWith("video") ? (
            <video controls preload="none" src={src} />
          ) : turn.mime.startsWith("audio") ? (
            <audio controls preload="none" src={src} />
          ) : null}
          <a href={src} download={turn.name}>
            {turn.name}
          </a>
        </div>
      )}
    </>
  );
}

const ChatMarkdown = lazy(() => import("./ChatMarkdown"));
function Exchange({ turn, last }: { turn: Turn; last: boolean }) {
  const { thread, turns, lang, t, navigate } = useAssistant();
  const prior = turns.find((v) => v.id === turn.card?.attachment_turn);
  return (
    <div className="exchange">
      <div className="mine">
        <Attachment turn={turn} />
        {turn.prompt}
      </div>
      <small>
        {new Date(turn.created * 1000).toLocaleString(lang)} ·{" "}
        {turn.context.label || String(turn.context.page || "")}
      </small>
      {turn.tools.length > 0 && (
        <div className="trace">
          {turn.tools.map((a, i) => (
            <code key={i}>
              {a.ok ? "✓" : "×"} {a.name}
            </code>
          ))}
        </div>
      )}
      <Suspense
        fallback={<div>{lang === "tr" ? "Yükleniyor…" : "Loading…"}</div>}
      >
        <ChatMarkdown text={turn.reply} lang={lang} />
      </Suspense>
      {typeof turn.context.guide === "string" && (
        <a
          className="outline reportDownload"
          target="_blank"
          rel="noopener noreferrer"
          href={"/rehber/#" + encodeURIComponent(turn.context.guide)}
        >
          {turn.context.guide === "mcp" ? "MCP · " : ""}
          {lang === "tr" ? "Rehberi aç ↗" : "Open guide ↗"}
        </a>
      )}
      {turn.tools.map((tool, i) =>
        tool.channel_id ? (
          <a
            className="outline reportDownload"
            key={i}
            href={
              "/api/v1/conversations/" +
              thread +
              "/exports/" +
              turn.id +
              "/" +
              i
            }
            download
          >
            {tool.name === "export_pdf" ? "PDF" : "CSV"} ↓
          </a>
        ) : null,
      )}
      {!!turn.card?.metrics?.length && (
        <div className="chatMetrics">
          {turn.card.metrics.map((m, i) => (
            <div key={i}>
              <small>{m.label}</small>
              <strong>{m.value}</strong>
            </div>
          ))}
        </div>
      )}
      {turn.card?.thumbnail && turn.card.video_id && (
        <img
          loading="lazy"
          alt={t("thumbnail")}
          src={
            "https://i.ytimg.com/vi/" + turn.card.video_id + "/mqdefault.jpg"
          }
        />
      )}
      {prior && <Attachment turn={prior} />}
      {turn.action && (
        <strong>
          {t(turn.action === "expired" ? "expiredAction" : turn.action)}
        </strong>
      )}
      {turn.action === "pending" && (
        <button onClick={() => navigate(11)} className="outline">
          {t("review")}
        </button>
      )}
      {turn.card &&
        (last ? (
          <Interactive card={turn.card} />
        ) : (
          <>
            {turn.card.video_id && <Playback id={turn.card.video_id} />}
            {turn.card.questions.map((q, i) => (
              <p key={i}>{q.label}</p>
            ))}
          </>
        ))}
    </div>
  );
}
export function ChatView({
  full = false,
  children,
}: {
  full?: boolean;
  children?: ReactNode;
}) {
  const {
    t,
    lang,
    profiles,
    profile,
    choose,
    open,
    thread,
    threads,
    turns,
    pendingText,
    message,
    write,
    file,
    attach,
    busy,
    error,
    share,
    allow,
    tools,
    enable,
    label,
    start,
    remove,
    send,
    navigate,
    extra,
  } = useAssistant();
  const bottom = useRef<HTMLDivElement>(null);
  const upload = useRef<HTMLInputElement>(null);
  const [settings, toggle] = useState(false);
  const [preview, previewFile] = useState("");
  useEffect(() => {
    if (!file?.type.startsWith("image/")) {
      previewFile("");
      return;
    }
    const url = URL.createObjectURL(file);
    previewFile(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);
  useEffect(() => {
    const div = bottom.current;
    if (div) div.scrollTop = div.scrollHeight;
  }, [turns, busy]);
  const ready = !!profile;
  return (
    <div
      className={full ? "chatView fullChat" : "chatView floatingChat"}
      role="region"
      aria-label={t("chatOpen")}
      onKeyDown={(e) => {
        if (!full && e.key === "Escape") {
          e.preventDefault();
          e.stopPropagation();
          open(false);
        }
      }}
    >
      <div className="chatBar">
        <Sparkles />
        <strong>OpenTube AI</strong>
        <button
          disabled={busy}
          title={t("newChat")}
          aria-label={t("newChat")}
          onClick={() => start()}
        >
          <Plus />
          {full && t("newChat")}
        </button>
        {!full && (
          <>
            <button
              aria-label={messages[lang].nav[9]}
              onClick={() => navigate(9)}
            >
              <Maximize2 />
            </button>
            <button aria-label={t("chatClose")} onClick={() => open(false)}>
              <X />
            </button>
          </>
        )}
      </div>
      <div className="chatBar threadBar">
        <History />
        <select
          disabled={busy}
          aria-label={t("threads")}
          value={thread}
          onChange={(e) => start(e.target.value)}
        >
          <option value="">
            {t("threads")} · {threads.length}
          </option>
          {threads.map((row) => (
            <option key={row.id} value={row.id}>
              {row.title}
            </option>
          ))}
        </select>
        {thread && (
          <button disabled={busy} aria-label={t("deleteChat")} onClick={remove}>
            <Trash2 />
          </button>
        )}
      </div>
      <div className="chatLog" ref={bottom} aria-live="polite">
        {!ready && (
          <div className="chatWelcome">
            <Sparkles />
            <p>{t("noAI")}</p>
            <button
              className="primary"
              onClick={() => {
                if (!full) navigate(9);
                requestAnimationFrame(() =>
                  document
                    .getElementById("modelSetup")
                    ?.scrollIntoView({ behavior: "smooth" }),
                );
              }}
            >
              {t("connectAI")}
            </button>
          </div>
        )}
        {ready && !turns.length && !busy && (
          <div className="chatWelcome">
            <Sparkles />
            <h3>{t("chatIntro")}</h3>
            <div className="quick">
              {[
                ...(share && extra.current.video_id ? ["askComments"] : []),
                "askScreen",
                "askIdeas",
              ].map((k) => (
                <button key={k} onClick={() => send(t(k))}>
                  {t(k)}
                </button>
              ))}
            </div>
          </div>
        )}
        {turns.map((turn, i) => (
          <Exchange
            key={turn.id}
            turn={turn}
            last={i === turns.length - 1 && ready}
          />
        ))}
        {busy && (
          <>
            {pendingText && <div className="mine">{pendingText}</div>}
            <p>{messages[lang].loading}</p>
          </>
        )}
      </div>
      {error && (
        <small className="error" role="alert">
          {t(error) === error ? messages[lang].error : t(error)}
        </small>
      )}
      {(ready || full) && (
        <div className="composer">
          {ready && (
            <>
              <div className="chatBar">
                <button
                  aria-label={t("chatOptions")}
                  aria-expanded={settings}
                  onClick={() => toggle(!settings)}
                >
                  <SlidersHorizontal />
                </button>
                <span title={label}>{share ? label : "—"}</span>
                <select
                  disabled={busy}
                  value={profile.slot}
                  aria-label={t("profile")}
                  title={profile.endpoint}
                  onChange={(e) => choose(+e.target.value)}
                >
                  {profiles.map((p) => (
                    <option key={p.slot} value={p.slot}>
                      {p.provider} · {p.model} · {p.endpoint}
                    </option>
                  ))}
                </select>
              </div>
              {settings && (
                <div className="chatOptions">
                  <label>
                    <input
                      type="checkbox"
                      checked={share}
                      onChange={(e) => allow(e.target.checked)}
                    />
                    {t("useScreen")}
                  </label>
                  <label>
                    <input
                      type="checkbox"
                      checked={tools}
                      onChange={(e) => enable(e.target.checked)}
                    />
                    {t("tools")}
                  </label>
                  <p>{t("fileHint")}</p>
                </div>
              )}
              <small>{t("chatPrivacy")}</small>
            </>
          )}
          {file && (
            <div className="chatBar">
              {preview && <img src={preview} alt="" />}
              <span>{file.name}</span>
              <button
                disabled={busy}
                aria-label={t("cancel")}
                onClick={() => attach(undefined)}
              >
                <X />
              </button>
            </div>
          )}
          <div className="composeLine">
            {ready && (
              <>
                <input
                  ref={upload}
                  type="file"
                  hidden
                  accept=".jpg,.jpeg,.png,.webp,.txt,.csv,.md,.json,.srt,.vtt,.mp4,.webm,.wav,.m4a,.mp3"
                  onChange={(e) => {
                    attach(e.target.files?.[0]);
                    e.target.value = "";
                  }}
                />
                <button
                  disabled={busy}
                  title={t("attach")}
                  aria-label={t("attach")}
                  onClick={() => upload.current?.click()}
                >
                  <Paperclip />
                </button>
              </>
            )}
            <textarea
              rows={2}
              disabled={busy}
              maxLength={3000}
              placeholder={ready ? t("chatHint") : t("prompt")}
              value={message}
              onChange={(e) => write(e.target.value)}
              onKeyDown={(e) => {
                if (
                  ready &&
                  e.key === "Enter" &&
                  !e.shiftKey &&
                  !e.nativeEvent.isComposing
                ) {
                  e.preventDefault();
                  send(message);
                }
              }}
            />
            {ready && (
              <button
                className="primary"
                aria-label={t("sendChat")}
                onClick={() => send(message)}
                disabled={busy || !message.trim()}
              >
                <Send />
              </button>
            )}
          </div>
          {children}
        </div>
      )}
    </div>
  );
}
export function ChatDock() {
  const { t, opened, open, profile } = useAssistant();
  return opened ? (
    <ChatView />
  ) : (
    <button
      className={"chatFab" + (profile ? " ready" : "")}
      title={profile ? t("chatReady") : t("connectAI")}
      aria-label={t("chatOpen")}
      onClick={() => open(true)}
    >
      <MessageCircle />
      <i />
    </button>
  );
}
