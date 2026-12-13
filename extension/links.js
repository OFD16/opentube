export function videoId(value) {
  try {
    const u = new URL(value);
    if (
      !["https:", "http:"].includes(u.protocol) ||
      u.port ||
      u.username ||
      u.password
    )
      return;
    const parts = u.pathname.split("/").filter(Boolean);
    let id;
    if (u.hostname === "youtu.be") id = parts[0];
    else if (
      [
        "youtube.com",
        "www.youtube.com",
        "m.youtube.com",
        "music.youtube.com",
        "www.youtube-nocookie.com",
      ].includes(u.hostname)
    ) {
      id =
        parts[0] === "watch"
          ? u.searchParams.get("v")
          : ["shorts", "live", "embed"].includes(parts[0])
            ? parts[1]
            : null;
    }
    if (id && /^[a-zA-Z0-9_-]{11}$/.test(id)) return id;
  } catch {
    return;
  }
}
export function origin(value, local) {
  const u = new URL(value);
  const loopback = ["localhost", "127.0.0.1", "[::1]"].includes(u.hostname);
  if (
    u.username ||
    u.password ||
    !["/", "/app", "/app/"].includes(u.pathname) ||
    u.search ||
    u.hash ||
    (local && !loopback) ||
    !(u.protocol === "https:" || (local && u.protocol === "http:"))
  )
    throw Error();
  return u.origin;
}
