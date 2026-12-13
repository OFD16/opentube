import { useState } from "react";
export function Recovery({
  token,
  tr,
  back,
}: {
  token: string;
  tr: boolean;
  back: () => void;
}) {
  const [status, set] = useState(""),
    [busy, wait] = useState(false);
  const title = token
    ? tr
      ? "Yeni şifre belirle"
      : "Set a new password"
    : tr
      ? "Şifremi unuttum"
      : "Forgot password";
  return (
    <>
      <h1>{title}</h1>
      {status === "ok" ? (
        <p role="status">
          {token
            ? tr
              ? "Şifren değişti. Tekrar giriş yap."
              : "Password updated. Sign in again."
            : tr
              ? "Hesap kayıtlıysa ve e-posta gönderimi ayarlıysa 30 dakika geçerli bir bağlantı alacaksın. Spam klasörünü de kontrol et."
              : "If the account exists and email is configured, you’ll receive a link valid for 30 minutes. Check your spam folder too."}
        </p>
      ) : (
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            const { email, password, confirm } = Object.fromEntries(
              new FormData(e.currentTarget),
            );
            if (token && password !== confirm) {
              set(tr ? "Şifreler eşleşmiyor." : "Passwords do not match.");
              return;
            }
            wait(true);
            set("");
            try {
              const res = await fetch(
                "/api/v1/auth/password/" + (token ? "reset" : "forgot"),
                {
                  method: "POST",
                  headers: { "Content-Type": "application/json" },
                  body: JSON.stringify(
                    token ? { token, password } : { email, en: !tr },
                  ),
                },
              );
              set(
                res.ok
                  ? "ok"
                  : res.status === 429
                    ? tr
                      ? "Çok fazla deneme. Daha sonra tekrar dene."
                      : "Too many attempts. Try again later."
                    : token
                      ? tr
                        ? "Bağlantı geçersiz veya süresi dolmuş. Yeni bağlantı iste."
                        : "Invalid or expired link. Request a new one."
                      : tr
                        ? "E-posta adresini kontrol et."
                        : "Check the email address.",
              );
            } catch {
              set(tr ? "Bağlantı kurulamadı." : "Connection failed.");
            } finally {
              wait(false);
            }
          }}
        >
          {token ? (
            <>
              {["password", "confirm"].map((name, i) => (
                <label key={name}>
                  {i
                    ? tr
                      ? "Yeni şifreyi tekrarla"
                      : "Confirm new password"
                    : tr
                      ? "Yeni şifre · en az 12 karakter"
                      : "New password · 12 characters minimum"}
                  <input
                    type="password"
                    required
                    minLength={12}
                    maxLength={256}
                    name={name}
                    autoComplete="new-password"
                  />
                </label>
              ))}
            </>
          ) : (
            <label>
              {tr ? "Kayıtlı e-posta adresin" : "Account email"}
              <input
                required
                type="email"
                maxLength={254}
                name="email"
                autoComplete="email"
              />
            </label>
          )}
          {status && <p role="alert">{status}</p>}
          <button className="primary" disabled={busy}>
            {token
              ? title
              : tr
                ? "Sıfırlama bağlantısı gönder"
                : "Send reset link"}
          </button>
        </form>
      )}
      <button className="switch" onClick={back}>
        {tr ? "Girişe dön" : "Back to sign in"}
      </button>
    </>
  );
}
