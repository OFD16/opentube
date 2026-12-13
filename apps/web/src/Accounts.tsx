import { Recovery } from "./Recovery";
import { GoalFields, readGoal } from "./Creator";
import { Consent } from "./McpSessions";
import { useState, useEffect, type ReactNode } from "react";
import { LogOut, Play } from "lucide-react";
import { translate, type Lang } from "./studioText";

type Session = {
  mode: "open" | "invite" | "community";
  user?: { email: string; canInvite?: boolean };
};
export function Accounts({
  children,
}: {
  children: (user?: string, canInvite?: boolean) => ReactNode;
}) {
  const [token] = useState(
    () => /^#reset=([A-Za-z0-9_-]{43})$/.exec(location.hash)?.[1] || "",
  );
  const [recover, forgot] = useState(!!token);
  const [invite] = useState(
    () => /^#invite=([A-Za-z0-9_-]{43})$/.exec(location.hash)?.[1] || "",
  );
  const [session, setSession] = useState<Session>(),
    [busy, setBusy] = useState(false),
    [register, setRegister] = useState(!!invite),
    [error, setError] = useState("");
  const [lang, select] = useState<Lang>(
    localStorage.lang === "en" ? "en" : "tr",
  );
  const t = translate(lang);
  useEffect(() => {
    if (invite || token)
      history.replaceState(null, "", location.pathname + location.search);
    async function check() {
      try {
        const res = await fetch("/api/v1/auth/session", { cache: "no-store" });
        if (!res.ok) throw Error();
        const current = await res.json();
        setSession((previous) => {
          if (previous?.user && previous.user.email !== current.user?.email)
            location.reload();
          return current;
        });
      } catch {
        setError("connection");
      }
    }
    check();
    window.addEventListener("focus", check);
    const timer = setInterval(check, 60000);
    return () => {
      clearInterval(timer);
      window.removeEventListener("focus", check);
    };
  }, []);
  const ticket = /^#mcp=([A-Za-z0-9_-]{43})$/.exec(location.hash)?.[1];
  if (ticket && session?.user)
    return (
      <Consent
        key={ticket}
        account={session.user.email}
        lang={lang}
        ticket={ticket}
      />
    );
  if (session?.mode === "community" || (!recover && session?.user))
    return <>{children(session.user?.email, session.user?.canInvite)}</>;
  if (!session && !error) return null;
  return (
    <main className="access">
      <article>
        <div className="row">
          <a className="brand" href="/tanitim/" title="OpenTube">
            <b>
              <Play size={17} fill="white" />
            </b>
            <strong>OpenTube</strong>
          </a>
          <button
            onClick={() => {
              localStorage.lang = lang === "tr" ? "en" : "tr";
              select(localStorage.lang);
            }}
          >
            {lang === "tr" ? "EN" : "TR"}
          </button>
        </div>
        {recover ? (
          <Recovery
            token={token}
            tr={lang === "tr"}
            back={() => (token ? location.reload() : forgot(false))}
          />
        ) : (
          <>
            <h1>{t(register ? "register" : "login")}</h1>
            <p>{t("personalSpace")}</p>
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                const form = new FormData(e.currentTarget);
                const goal = register ? readGoal(form, lang) : undefined;
                const data = {
                  email: form.get("email"),
                  password: form.get("password"),
                  invite: form.get("invite") || "",
                  goal,
                };
                setBusy(true);
                setError("");
                try {
                  const res = await fetch(
                    "/api/v1/auth/" + (register ? "register" : "login"),
                    {
                      method: "POST",
                      headers: { "Content-Type": "application/json" },
                      body: JSON.stringify(data),
                    },
                  );
                  const body = await res.json();
                  if (!res.ok) {
                    setError(
                      body.detail === "invalid"
                        ? "invalidAccount"
                        : body.detail,
                    );
                    return;
                  }
                  location.reload();
                } catch {
                  setError("connection");
                } finally {
                  setBusy(false);
                }
              }}
            >
              <label>
                {t("mailAddress")}
                <input
                  autoComplete="email"
                  required
                  name="email"
                  type="email"
                  maxLength={254}
                />
              </label>
              <label>
                {t("password")}
                <input
                  autoComplete={register ? "new-password" : "current-password"}
                  required
                  name="password"
                  minLength={12}
                  maxLength={256}
                  type="password"
                />
              </label>
              {register && session?.mode === "invite" && (
                <label>
                  {t("invite")}
                  <input
                    name="invite"
                    required
                    type="password"
                    autoComplete="off"
                    defaultValue={invite}
                  />
                </label>
              )}
              {register && (
                <details>
                  <summary>
                    {lang === "tr"
                      ? "Kanal hedefim (isteğe bağlı)"
                      : "Channel goal (optional)"}
                  </summary>
                  <GoalFields tr={lang === "tr"} />
                </details>
              )}
              {register && <small>{t("passwordHelp")}</small>}
              {error && (
                <p role="alert" className="error">
                  {t(error)}
                </p>
              )}
              <button className="primary" disabled={busy || !session}>
                {t(register ? "register" : "login")}
              </button>
            </form>
            <button
              className="switch"
              onClick={() => {
                setRegister(!register);
                setError("");
              }}
            >
              {t(register ? "login" : "register")}
            </button>
            {!register && (
              <button
                className="switch"
                onClick={() => {
                  forgot(true);
                  setError("");
                }}
              >
                {lang === "tr" ? "Şifremi unuttum" : "Forgot password"}
              </button>
            )}
          </>
        )}
      </article>
    </main>
  );
}
export function SignOut({ lang, email }: { lang: Lang; email: string }) {
  const [error, setError] = useState(false);
  return (
    <>
      <button
        className="signout"
        title={email}
        aria-label={translate(lang)("logout")}
        onClick={async () => {
          try {
            const res = await fetch("/api/v1/auth/session", {
              method: "DELETE",
            });
            if (!res.ok) throw Error();
            location.reload();
          } catch {
            setError(true);
          }
        }}
      >
        <LogOut />
        <span>{translate(lang)("logout")}</span>
      </button>
      {error && <small role="alert">{translate(lang)("connection")}</small>}
    </>
  );
}
