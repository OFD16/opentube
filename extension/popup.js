import { origin, videoId } from "./links.js";
const el = (id) => document.getElementById(id);
const prefs = await chrome.storage.local.get({
  local: "http://localhost:3000",
  own: "",
  hosted: "https://opentube.com.tr",
  profile: "local",
  lang: chrome.i18n.getUILanguage().startsWith("tr") ? "tr" : "en",
});
const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
const id = videoId(tab?.url);
const profile = el("profile"),
  url = el("url");
profile.value = prefs.profile;
function switchProfile() {
  url.value =
    prefs[profile.value] ||
    (profile.value === "hosted" ? "https://opentube.com.tr" : "");
  url.placeholder =
    profile.value === "local" ? "http://localhost:3000" : "https://…";
  el("error").textContent = "";
}
switchProfile();
profile.onchange = switchProfile;
const t = (tr, en) => (prefs.lang === "tr" ? tr : en);
function render() {
  document.documentElement.lang = prefs.lang;
  el("lang").textContent = t("EN", "TR");
  el("current").textContent = t("Seçili video", "Selected video");
  el("video").textContent = id
    ? tab.title || id
    : t("Önce bir YouTube videosu aç.", "Open a YouTube video first.");
  el("destination").textContent = t("Çalışma alanı", "Workspace");
  el("address").textContent = t("OpenTube adresi", "OpenTube address");
  const options = [
    t("Bu bilgisayar", "This computer"),
    t("Kendi sunucum", "Self-hosted"),
    t("OpenTube hesabım", "Hosted account"),
  ];
  Array.from(profile.options).forEach((o, i) => (o.textContent = options[i]));
  el("note").textContent = t(
    "Güvendiğin adresi gir. Analiz için yalnızca video kimliği aktarılır. Giriş, açılan sitede yapılır.",
    "Use a trusted address. Only the video ID is passed for analysis. Sign in on the destination site.",
  );
  el("analyze").textContent = t("Videoyu analiz et ↗", "Analyze video ↗");
  el("analyze").disabled = !id;
  el("account").textContent = t(
    "Adresi kaydet ve hesabı aç",
    "Save address and open account",
  );
}
render();
el("lang").onclick = () => {
  prefs.lang = t("en", "tr");
  chrome.storage.local.set({ lang: prefs.lang });
  render();
};
async function launch(analyze) {
  const key = profile.value;
  let host;
  try {
    host = origin(url.value.trim(), key === "local");
  } catch {
    el("error").textContent = t(
      "Yerel kullanım için localhost veya 127.0.0.1 gir. Sunucu için https://opentube.com.tr gibi bir HTTPS adresi kullan. Yalnızca /app/ yolu kabul edilir.",
      "Use localhost or 127.0.0.1 locally, or HTTPS for servers. Only the optional /app/ path is supported.",
    );
    return;
  }
  if (analyze && !id) return;
  await chrome.storage.local.set({ profile: key, [key]: host });
  const dest = host + "/app/" + (analyze ? "#video=" + id : "");
  if (analyze)
    await chrome.windows.create({
      url: dest,
      type: "popup",
      width: 620,
      height: 860,
    });
  else await chrome.tabs.create({ url: dest });
  window.close();
}
el("analyze").onclick = () => launch(true);
el("account").onclick = () => launch(false);
