import { useId } from "react";
export function Art({ id }: { id: string }) {
  const uid = useId();
  if (id.startsWith("csv-"))
    return (
      <span
        style={{
          display: "grid",
          placeItems: "center",
          color: "var(--accent)",
        }}
      >
        CSV
      </span>
    );
  if (!id.startsWith("sample"))
    return (
      <img
        loading="lazy"
        alt=""
        referrerPolicy="no-referrer"
        src={"https://i.ytimg.com/vi/" + id + "/mqdefault.jpg"}
      />
    );
  const n = Number(id.slice(6));
  return (
    <svg
      viewBox="0 0 480 270"
      preserveAspectRatio="xMidYMid slice"
      aria-hidden
      style={{ filter: "hue-rotate(" + (n - 2) * 67 + "deg)" }}
    >
      <defs>
        <linearGradient id={uid} x2="0.25" y2="1">
          <stop stopColor="#090d36" />
          <stop offset=".4" stopColor="#12487a" />
          <stop offset=".7" stopColor="#48d4c4" />
          <stop offset="1" stopColor="#bbb1fe" />
        </linearGradient>
        <linearGradient id={uid + "a"} x2="0" y2="1">
          <stop stopColor="#00ffc4" stopOpacity="0" />
          <stop offset=".85" stopColor="#50ffba" stopOpacity=".76" />
          <stop offset="1" stopColor="#c8ffda" stopOpacity="0" />
        </linearGradient>
      </defs>
      <rect width="480" height="270" fill={"url(#" + uid + ")"} />
      {Array.from({ length: 190 }, (_, i) => (
        <circle
          key={i}
          cx={(i * 73) % 481}
          cy={(i * i * 23) % 173}
          r={(i % 4) * 0.24}
          fill="white"
          opacity=".72"
        />
      ))}
      {[0, 1, 2].map((i) => (
        <path
          key={i}
          transform={"translate(0 " + (i * 14 - 10) + ")"}
          opacity={1 - i * 0.23}
          d="M-20 -80 H510 V24 Q382 124 320 80 T189 74 Q100 150 -20 146Z"
          fill={"url(#" + uid + "a)"}
        />
      ))}
      <path
        fill="#365481"
        d="M0 182L106 111 191 171 249 121 340 188 480 89V270H0Z"
      />
      <path
        fill="#d4eefc"
        d="M56 144L106 111 141 136 110 125 91 139 99 124ZM195 169L249 121 300 159 254 139 245 150 244 136Z"
      />
      <path
        fill="#172a51"
        d="M0 106L50 156 75 150 170 202 310 200 394 116 411 120 480 61V270H0Z"
      />
      <path fill="#47749b" d="M0 200H480V270H0Z" />
      <path
        fill="#8be3db"
        opacity=".65"
        d="M147 201H324L210 211 291 214 163 222 258 226 97 239 174 217 121 211 242 206Z"
      />
      <path fill="#08132b" d="M0 155L112 207 302 246 480 201V270H0Z" />
      {Array.from({ length: 38 }, (_, i) => {
        let x = i * 13,
          h = 9 + ((i * 43) % 34);
        return (
          <path
            key={i}
            transform={
              "translate(" + x + " " + (244 - Math.abs(x - 276) * 0.23) + ")"
            }
            fill="#08132b"
            d={"M-10 6L0 -" + h + " 10 6Z"}
          />
        );
      })}
    </svg>
  );
}
