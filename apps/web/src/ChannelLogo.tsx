import { useState } from "react";
import picks from "./channelPicks.json";

export function ChannelLogo({
  id,
  name,
  tone = 0,
  large = false,
}: {
  id: string;
  name: string;
  tone?: number;
  large?: boolean;
}) {
  const [failed, fail] = useState("");
  const known = picks.find((row) => row[5] === id)?.[6];
  const src =
    known ||
    (/^UC[\w-]{22}$/.test(id) ? "/api/v1/channels/" + id + "/avatar" : "");
  return (
    <span
      aria-hidden="true"
      className={
        "channelLogo " + (large ? "avatar" : "pickIcon tone" + (tone % 4))
      }
    >
      {src && failed !== src ? (
        <img
          src={src}
          alt=""
          loading="lazy"
          referrerPolicy="no-referrer"
          onError={() => fail(src)}
        />
      ) : (
        name
          .split(/\s+/)
          .slice(0, 2)
          .map((s) => s[0])
          .join("")
      )}
    </span>
  );
}
