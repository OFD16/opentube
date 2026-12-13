import { useEffect, useState } from "react";
import { call } from "./Studio";
import { messages } from "./messages";
import { translate, type Lang } from "./studioText";
import { Cloud, HardDrive, Settings2 } from "lucide-react";

type Preset = { name: string; engine: string; endpoint: string; group: string };
type Catalog = {
  presets: Preset[];
  slots: number;
  protocols: Record<string, string>;
  hosted: boolean;
};
type Profile = {
  kind: "ai";
  provider: string;
  label: string;
  engine: string;
  model: string;
  endpoint: string;
  enabled: boolean;
  secret: string;
  auth: string;
  hasSecret: boolean;
  timeout: number;
};
type Summary = {
  enabled: boolean;
  slot: number;
  model: string;
  provider: string;
};
const protocols: Record<string, string> = {
  ollama: "Ollama",
  openai: "OpenAI Chat Completions",
  responses: "OpenAI Responses",
  gemini: "Google Gemini",
  anthropic: "Anthropic Messages",
  cohere: "Cohere Chat v2",
};

export function Profiles({ lang }: { lang: Lang }) {
  const [slot, select] = useState(0),
    [catalog, setCatalog] = useState<Catalog>(),
    [error, fail] = useState(false),
    [saved, list] = useState<Summary[]>([]);
  const t = translate(lang);
  useEffect(() => {
    call("provider-catalog")
      .then(setCatalog)
      .catch(() => fail(true));
    function reload() {
      call("providers?include_disabled=true")
        .then(list)
        .catch(() => fail(true));
    }
    reload();
    window.addEventListener("opentube-profiles", reload);
    return () => window.removeEventListener("opentube-profiles", reload);
  }, []);
  if (error) return <p role="alert">{t("connection")}</p>;
  if (!catalog) return <p>{messages[lang].loading}</p>;
  return (
    <article className="providerSetup">
      <div className="controls">
        <h2>{t("profile")}</h2>
        <select
          aria-label={t("profile")}
          value={slot}
          onChange={(e) => select(+e.target.value)}
        >
          {Array.from({ length: catalog.slots }, (_, i) => {
            const item = saved.find((v) => v.slot === i);
            return (
              <option key={i} value={i}>
                {i === 0 ? t("generic") : "#" + i}
                {item
                  ? " · " +
                    item.provider +
                    " · " +
                    item.model +
                    (item.enabled ? "" : " · " + t("disabledProfile"))
                  : ""}
              </option>
            );
          })}
        </select>
      </div>
      <ProfileForm lang={lang} slot={slot} key={slot} catalog={catalog} />
    </article>
  );
}

function blank(p: Preset): Profile {
  return {
    kind: "ai",
    provider: p.name,
    engine: p.engine,
    endpoint: p.endpoint,
    model: "",
    auth: "auto",
    secret: "",
    hasSecret: false,
    timeout: 40,
    label: "",
    enabled: false,
  };
}
function ProfileForm({
  lang,
  slot,
  catalog,
}: {
  lang: Lang;
  slot: number;
  catalog: Catalog;
}) {
  const { presets, protocols: paths } = catalog;
  const t = translate(lang);
  const initial = blank(presets[0]);
  const [form, set] = useState(initial),
    [busy, wait] = useState(true),
    [dirty, edit] = useState(false),
    [status, report] = useState(""),
    [models, list] = useState<string[]>([]),
    [saved, isSaved] = useState(false);
  const active = presets.find((p) => p.name === form.provider);
  const custom = !active;
  const suffix = "?slot=" + slot;
  const options = (group: string) =>
    presets
      .filter((p) => p.group === group)
      .sort((a, b) => a.name.localeCompare(b.name));
  function restore(data: Partial<Profile>) {
    const p = data.provider
      ? presets.find((x) => x.name === data.provider)
      : presets.find(
          (x) => x.engine === data.engine && x.endpoint === data.endpoint,
        );
    set(
      data.engine
        ? { ...initial, ...data, provider: p?.name || "custom", secret: "" }
        : initial,
    );
    isSaved(!!data.engine);
    edit(false);
  }
  useEffect(() => {
    call("settings/ai" + suffix)
      .then(restore)
      .catch(() => report("connection"))
      .finally(() => wait(false));
  }, []);
  function change(update: Partial<Profile>) {
    const reset =
      "endpoint" in update ||
      "engine" in update ||
      "auth" in update ||
      "provider" in update;
    if (reset) list([]);
    set({
      ...form,
      ...(reset ? { secret: "", hasSecret: false } : {}),
      ...update,
    });
    edit(true);
    report("");
  }
  function choose(value: string) {
    const preset = presets.find((p) => p.name === value);
    change({
      ...blank(
        preset || {
          name: "custom",
          engine: "openai",
          endpoint: "",
          group: "custom",
        },
      ),
      enabled: true,
    });
  }
  async function run(action: string) {
    if (action === "delete" && !confirm(t("delete"))) return;
    wait(true);
    report("");
    const data = {
      ...form,
      endpoint: form.endpoint.trim().replace(/\/+$/, ""),
      model: form.model.trim(),
      label: form.label.trim(),
      secret: form.secret.trim(),
    };
    try {
      if (action === "models") {
        list([]);
        const result = await call(
          "providers/" + slot + "/models",
          "POST",
          data,
        );
        list(result);
        if (!result.length) report("modelListFailed");
        return;
      }
      if (action === "save")
        restore(await call("settings" + suffix, "PUT", data));
      if (action === "test") await call("settings/ai/test" + suffix, "POST");
      if (action === "delete") {
        await call("settings/ai" + suffix, "DELETE");
        restore({});
        list([]);
      }
      if (action !== "test")
        window.dispatchEvent(new Event("opentube-profiles"));
      report("done");
    } catch (e) {
      const msg = (e as Error).message;
      report(
        msg === "invalid"
          ? "invalidProvider"
          : t(msg) === msg
            ? "connection"
            : msg,
      );
    } finally {
      wait(false);
    }
  }
  const Icon = custom
    ? Settings2
    : active.group === "local"
      ? HardDrive
      : Cloud;
  const path = paths[form.engine] || "";
  return (
    <fieldset disabled={busy} className="providerForm">
      <div className="providerChoice">
        <label>
          {t("engine")}
          <select
            value={form.provider}
            onChange={(e) => choose(e.target.value)}
          >
            <option value="custom">{t("customProvider")}</option>
            {["local", "cloud"].map((group) => (
              <optgroup
                key={group}
                label={t(group === "local" ? "localAI" : "cloudAI")}
              >
                {options(group).map((p) => (
                  <option key={p.name} value={p.name}>
                    {p.name}
                  </option>
                ))}
              </optgroup>
            ))}
          </select>
        </label>
        <label>
          {t("profileLabel")}
          <input
            maxLength={80}
            value={form.label}
            placeholder={active?.name || t("customProvider")}
            onChange={(e) => change({ label: e.target.value })}
          />
        </label>
      </div>
      <div className="protocolHint">
        <Icon />
        <strong>{protocols[form.engine]}</strong>
        <code>{path}</code>
      </div>
      <div className="providerChoice">
        <label>
          {t("apiProtocol")}
          <select
            value={form.engine}
            disabled={!custom}
            onChange={(e) =>
              change({ engine: e.target.value, auth: "auto", model: "" })
            }
          >
            {Object.keys(paths).map((k) => (
              <option key={k} value={k}>
                {protocols[k]}
              </option>
            ))}
          </select>
        </label>
        <label>
          {t("authentication")}
          <select
            value={form.auth}
            onChange={(e) => change({ auth: e.target.value })}
          >
            <option value="auto">{t("automatic")}</option>
            <option value="bearer">Bearer</option>
            {["x-api-key", "api-key", "x-goog-api-key"].map((k) => (
              <option key={k}>{k}</option>
            ))}
            <option value="none">{t("noKey")}</option>
          </select>
        </label>
      </div>
      <label>
        {t("endpoint")}
        <input
          type="url"
          value={form.endpoint}
          autoComplete="off"
          placeholder={
            form.provider === "Azure OpenAI"
              ? "https://RESOURCE.openai.azure.com/openai/v1"
              : "https://example.com/v1"
          }
          readOnly={active?.group === "cloud" && !!active.endpoint}
          onChange={(e) => change({ endpoint: e.target.value })}
        />
      </label>
      {custom && <small>{t("customHint")}</small>}
      {active?.group === "local" &&
        form.endpoint.includes("host.docker.internal") && (
          <small>{t("dockerAI")}</small>
        )}
      {catalog.hosted && <small>{t("hostedAI")}</small>}
      {form.auth !== "none" && (
        <label>
          {t("apiKey")}
          <input
            type="password"
            autoComplete="new-password"
            value={form.secret}
            placeholder={form.hasSecret ? "••••••••" : ""}
            onChange={(e) => change({ secret: e.target.value })}
          />
        </label>
      )}
      <div className="modelPicker">
        <label>
          {t("model")}
          <input
            value={form.model}
            maxLength={200}
            placeholder={t("enterModel")}
            onChange={(e) => change({ model: e.target.value })}
          />
        </label>
        <button
          type="button"
          className="outline"
          disabled={!form.endpoint.trim()}
          onClick={() => run("models")}
        >
          {t("models")}
        </button>
      </div>
      {models.length > 0 && (
        <select
          aria-label={t("chooseModel")}
          value={models.includes(form.model) ? form.model : ""}
          onChange={(e) => change({ model: e.target.value })}
        >
          <option value="" disabled>
            {t("chooseModel")} · {models.length}
          </option>
          {models.map((m) => (
            <option key={m}>{m}</option>
          ))}
        </select>
      )}
      <div className="controls">
        <label>
          {t("timeout")}
          <input
            type="number"
            min="1"
            max="120"
            value={form.timeout}
            onChange={(e) => change({ timeout: +e.target.value })}
          />
        </label>
        <label>
          <input
            type="checkbox"
            checked={form.enabled}
            onChange={(e) => change({ enabled: e.target.checked })}
          />
          {t("enabled")}
        </label>
      </div>
      <small>{t("providerNotice")}</small>
      <div className="controls">
        <button
          className="primary"
          disabled={
            !form.endpoint.trim() ||
            !form.model.trim() ||
            form.timeout < 1 ||
            form.timeout > 120
          }
          onClick={() => run("save")}
        >
          {t("save")}
        </button>
        <button
          className="outline"
          disabled={dirty || !form.enabled || !saved}
          onClick={() => run("test")}
        >
          {t("test")}
        </button>
        {saved && (
          <button className="outline" onClick={() => run("delete")}>
            {messages[lang].remove}
          </button>
        )}
      </div>
      {busy && <p role="status">{messages[lang].loading}</p>}
      {status && (
        <p role="status" className={status === "done" ? "" : "error"}>
          {t(status)}
        </p>
      )}
    </fieldset>
  );
}
