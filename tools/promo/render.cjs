// Render from the repository root with node tools/promo/render.cjs [vertical] [proof]
const { createCanvas, loadImage } = require("@napi-rs/canvas");
const { spawn } = require("node:child_process"),
  { once } = require("node:events"),
  fs = require("node:fs");
const english = process.argv.includes("en");
const assets = "apps/web/public/launch/" + (english ? "en/" : "");
const vertical = process.argv.includes("vertical"),
  proof = process.argv.includes("proof");
const W = vertical ? 900 : 1600,
  H = vertical ? 1600 : 900,
  scale = proof ? 0.45 : 1.2;
const canvas = createCanvas(W * scale, H * scale),
  g = canvas.getContext("2d");
const mint = "#67f5c3",
  ink = "#11122a",
  lilac = "#b9afff",
  white = "#ffffff",
  violet = "#6746ef",
  cloud = "#f6f5ff";
const x0 = W / 2,
  y0 = H / 2,
  clip = (n, a = 0, b = 1) => Math.max(a, Math.min(b, n));
const soft = (t) => 0.5 - 0.5 * Math.cos(Math.PI * clip(t)),
  ease = (t) => 1 - (1 - clip(t)) ** 4;
let photos = {};
function box(x, y, w, h, r, color) {
  g.beginPath();
  g.roundRect(x, y, w, h, r);
  g.fillStyle = color;
  g.fill();
}
function line(
  str,
  x,
  y,
  px,
  color = white,
  weight = 700,
  align = "left",
  max = W - 140,
) {
  g.font = weight + " " + px + "px 'Segoe UI','Arial',sans-serif";
  const width = g.measureText(str).width;
  if (width > max)
    g.font =
      weight + " " + (px * max) / width + "px 'Segoe UI','Arial',sans-serif";
  g.fillStyle = color;
  g.textAlign = align;
  g.textBaseline = "middle";
  g.fillText(str, x, y);
}
function mark(x, y, s) {
  box(x, y, s, s, s * 0.29, violet);
  g.beginPath();
  g.moveTo(x + s * 0.39, y + s * 0.26);
  g.lineTo(x + s * 0.39, y + s * 0.74);
  g.lineTo(x + s * 0.75, y + s * 0.5);
  g.closePath();
  g.fillStyle = white;
  g.fill();
}
function tag(str, x, y, color = mint) {
  line(str, x, y, vertical ? 27 : 22, color, 700);
}
function btn(label, x, y, w, col = mint, fg = ink) {
  box(x, y, w, 64, 32, col);
  line(label, x + w / 2, y + 30, 28, fg, 700, "center", w - 28);
}
function isolate(cb) {
  g.save();
  cb();
  g.restore();
}
function appear(t, cb, amount = 50) {
  if (t <= 0) return;
  isolate(() => {
    const p = ease(t / 0.74);
    g.globalAlpha *= p;
    g.translate(0, amount * (1 - p));
    cb();
  });
}
function arrow(x, y, t) {
  isolate(() => {
    g.translate(x, y);
    if (t > 0 && t < 0.52) {
      g.strokeStyle = "#7754ff";
      g.lineWidth = 5 * (1 - t / 0.52);
      g.beginPath();
      g.arc(0, 0, 15 + 100 * t, 0, 2 * Math.PI);
      g.stroke();
    }
    g.beginPath();
    g.moveTo(0, 0);
    g.lineTo(13, 51);
    g.lineTo(23, 34);
    g.lineTo(38, 53);
    g.lineTo(47, 45);
    g.lineTo(31, 27);
    g.lineTo(52, 23);
    g.closePath();
    g.lineWidth = 6;
    g.strokeStyle = white;
    g.stroke();
    g.fillStyle = ink;
    g.fill();
  });
}
function photo(name, src, x, y, w, h, zoom = 1, focusX = 0.5, focusY = 0.5) {
  const im = photos[name];
  isolate(() => {
    g.shadowBlur = 32;
    g.shadowColor = "#0b073d40";
    g.shadowOffsetY = 15;
    box(x, y, w, h, 26, white);
    g.shadowBlur = 0;
    g.shadowOffsetY = 0;
    g.clip();
    const [a, b, c, d] = src;
    const ratio = Math.max(w / c, h / d) * zoom,
      sw = w / ratio,
      sh = h / ratio;
    g.drawImage(
      im,
      a + (c - sw) * focusX,
      b + (d - sh) * focusY,
      sw,
      sh,
      x,
      y,
      w,
      h,
    );
  });
}
function background(k, time) {
  const light = [2, 4, 7].includes(k);
  g.fillStyle = light ? cloud : ink;
  g.fillRect(0, 0, W, H);
  let cx = W * (0.76 + 0.19 * Math.sin(time * 0.52)),
    cy = H * (0.44 + 0.25 * Math.cos(time * 0.68));
  const grad = g.createRadialGradient(
    cx,
    cy,
    10,
    cx,
    cy,
    Math.max(W, H) * 0.82,
  );
  grad.addColorStop(0, light ? "#e5dfed" : "#4933a3");
  grad.addColorStop(1, light ? "#eeebff00" : "#18163100");
  g.fillStyle = grad;
  g.fillRect(0, 0, W, H);
  g.lineWidth = 1.2;
  g.strokeStyle = light ? "#6546ef17" : "#cfccff18";
  for (let i = 0; i < 16; i++) {
    g.beginPath();
    g.moveTo(-10, H * 0.8 + i * 14);
    g.bezierCurveTo(
      W * 0.28,
      H * (0.78 + 0.19 * Math.sin(time * 0.8)) + i * 17,
      W * 0.72,
      H * 0.3 - i * 15,
      W + 20,
      H * 0.52 + i * 16,
    );
    g.stroke();
  }
}
function headline(lines, t, light = false) {
  const x = vertical ? 70 : 84,
    y = vertical ? 290 : 300;
  lines.forEach((str, i) =>
    appear(t - 0.09 * i, () =>
      line(
        str,
        x,
        y + i * (vertical ? 96 : 86),
        vertical ? 83 : 78,
        i ? (light ? violet : mint) : light ? ink : white,
        800,
        "left",
        vertical ? 750 : 610,
      ),
    ),
  );
}
function caption(lines, t, light = false) {
  lines.forEach((s, i) =>
    appear(t - 0.45, () =>
      line(
        s,
        vertical ? 72 : 86,
        (vertical ? 506 : 535) + i * 47,
        vertical ? 33 : 31,
        light ? "#494a68" : "#dbd8f7",
        500,
        "left",
        vertical ? 750 : 580,
      ),
    ),
  );
}
function figure(t, draw) {
  const x = vertical ? 65 : 747,
    y = vertical ? 663 : 165,
    w = vertical ? 770 : 780,
    h = vertical ? 636 : 580;
  appear(t - 0.22, () => draw(x, y, w, h), 90);
}
function graph(t) {
  const x = vertical ? 65 : 732,
    y = vertical ? 665 : 203,
    w = vertical ? 760 : 772,
    h = 515;
  box(x, y, w, h, 32, "#232248");
  line("Atlas Films", x + 40, y + 52, 27);
  line(
    english ? "SAMPLE DATA" : "ÖRNEK VERİ",
    x + w - 40,
    y + 52,
    18,
    lilac,
    700,
    "right",
  );
  const v = [
    0.06, 0.1, 0.14, 0.4, 0.14, 0.06, 0.13, 0.21, 0.45, 0.1, 0.21, 0.16, 0.12,
    0.21, 0.08, 0.09, 0.98, 0.15,
  ];
  const point = (i) => [x + 45 + ((w - 90) * i) / 17, y + h - 57 - v[i] * 300];
  for (let i = 0; i < 5; i++)
    box(x + 42, y + 158 + 74 * i, w - 84, 1, 0, "#ffffff29");
  g.lineWidth = 6;
  g.lineJoin = "round";
  g.strokeStyle = mint;
  g.beginPath();
  let p = soft((t - 0.24) / 1.86) * 17;
  for (let i = 0; i <= p; i++) g.lineTo(...point(i));
  if (p < 17) {
    const j = Math.floor(p),
      a = point(j),
      b = point(j + 1);
    g.lineTo(a[0] + (b[0] - a[0]) * (p - j), a[1] + (b[1] - a[1]) * (p - j));
  }
  g.stroke();
  const [px, py] = point(16);
  appear(t - 1.78, () => {
    box(px - 10, py - 10, 20, 20, 10, mint);
    btn(english ? "8.5×" : "8,5×", px - 150, py - 80, 144);
  });
}
function frame(frame) {
  const time = frame / 30,
    k = Math.min(8, Math.floor(time / 4)),
    t = time - k * 4,
    light = [2, 4, 7].includes(k);
  g.setTransform(scale, 0, 0, scale, 0, 0);
  background(k, time);
  const top = vertical ? 154 : 72;
  if (k < 8) {
    mark(71, top - 23, 46);
    line("OpenTube", 132, top - 2, 34, light ? ink : white, 800);
    line(
      "0" + (k + 1) + "  /  08",
      W - 70,
      top,
      22,
      light ? violet : lilac,
      700,
      "right",
    );
  }
  if (k === 0) {
    headline(
      [
        english ? "Which video" : "Hangi video",
        english ? "stood out?" : "öne çıktı?",
      ],
      t,
    );
    caption(
      [
        english ? "18 videos. One spike." : "18 video. Tek bir zirve.",
        english ? "See what sets it apart." : "Farkı sayılarla gör.",
      ],
      t,
    );
    graph(t);
  }
  if (k === 1) {
    headline(
      [
        english ? "Explore your" : "Kanalına",
        english ? "channel." : "yakından bak.",
      ],
      t,
    );
    caption(
      [
        english ? "Track views, medians and" : "İzlenme, medyan ve performans",
        english ? "performance in one place." : "aynı ekranda.",
      ],
      t,
    );
    figure(t, (x, y, w, h) => {
      const pz = soft((t - 0.85) / 2.3);
      photo(
        "overview",
        [0, 0, 1440, 990],
        x,
        y,
        w,
        h,
        1 + 0.65 * pz,
        0.85 + 0.12 * pz,
        0.3,
      );

      const p = soft((t - 0.9) / 1.7);
      appear(t - 0.86, () =>
        arrow(x + w * (0.2 + 0.64 * p), y + h * (0.85 - 0.16 * p), t - 2.65),
      );
    });
  }
  if (k === 2) {
    headline(
      [
        english ? "8.5 times" : "Medyanın",
        english ? "the median." : "8,5 katı.",
      ],
      t,
      true,
    );
    caption(
      [
        english
          ? "Compare the same format"
          : "Aynı formattaki videoları benzer",
        english ? "at a similar age." : "yayın yaşlarında karşılaştır.",
      ],
      t,
      true,
    );
    figure(t, (x, y, w, h) => {
      box(x, y, w, h, 30, white);
      photo("overview", [1039, 425, 343, 182], x + 24, y + 23, 217, 132);
      line(
        english ? "Chasing the northern lights" : "Kuzey ışıklarının peşinde",
        x + 266,
        y + 64,
        32,
        ink,
        700,
        "left",
        w - 300,
      );
      line(
        english
          ? "Atlas Films   /   Sample data"
          : "Atlas Films   /   Örnek veri",
        x + 266,
        y + 115,
        25,
        "#615e7e",
      );
      [
        [english ? "Median" : "Medyan", english ? "10,000" : "10.000", 0.1176],
        [english ? "Views" : "İzlenme", english ? "85,000" : "85.000", 1],
      ].forEach(([l, n, r], i) => {
        const yy = y + 227 + i * 120;
        line(l, x + 40, yy, 28, ink);
        line(n, x + w - 40, yy, 35, ink, 800, "right");
        box(x + 40, yy + 35, w - 80, 22, 11, "#eeebff");
        const ww = (w - 80) * r * ease((t - 0.53 - i * 0.5) / 1.45);
        if (ww > 2)
          box(
            x + 40,
            yy + 35,
            ww,
            22,
            Math.min(11, ww / 2),
            i ? violet : "#b0a1fd",
          );
      });
      appear(t - 1.8, () =>
        btn(english ? "8.5×" : "8,5×", x + w - 200, y + h - 113, 160),
      );
    });
  }
  if (k === 3) {
    headline(
      [
        english ? "Listen to" : "Yorumlara",
        english ? "your viewers." : "kulak ver.",
      ],
      t,
    );
    caption(
      [
        english ? "Pick a video and read" : "Videoyu seç. İzleyicilerin",
        english ? "your audience’s questions." : "sorularını bir arada oku.",
      ],
      t,
    );
    figure(t, (x, y, w, h) => {
      if (t < 1.3) {
        photo(
          "outlier",
          [250, 164, 1145, 224],
          x,
          y + 110,
          w,
          230,
          1 + 0.18 * soft(t / 1.3),
          0.1,
          0.5,
        );
        arrow(
          x + 470 - 275 * soft(t / 1.1),
          y + 442 - 190 * soft(t / 1.1),
          t - 1.08,
        );
      } else
        appear(
          t - 1.3,
          () => {
            photo(
              "comments",
              [449, 208, 542, 596],
              x,
              y,
              w,
              h,
              1 + 0.08 * soft(t - 1.7),
              0.2,
              0.96,
            );
          },
          75,
        );
    });
  }
  if (k === 4) {
    headline(
      [
        english ? "One question." : "Bir sorudan",
        english ? "A fresh idea." : "yeni bir fikir.",
      ],
      t,
      true,
    );
    caption(
      [
        english
          ? "Turn a viewer’s question"
          : "İzleyicinin merak ettiği konuyu",
        english ? "into your next video." : "bir sonraki videona taşı.",
      ],
      t,
      true,
    );
    figure(t, (x, y, w, h) => {
      appear(t - 0.35, () => {
        box(x, y + 10, w, 145, 28, white);
        tag(
          english ? "COMMENT  /  01" : "YORUM  /  01",
          x + 35,
          y + 48,
          violet,
        );
        line(
          english
            ? "How did you film the northern lights?"
            : "Kuzey ışıklarını nasıl çektiniz?",
          x + 35,
          y + 98,
          35,
          ink,
          700,
          "left",
          w - 60,
        );
      });
      appear(t - 0.93, () => {
        box(x + 76, y + 176, w - 76, 145, 28, white);
        tag(
          english ? "COMMENT  /  02" : "YORUM  /  02",
          x + 111,
          y + 216,
          violet,
        );
        line(
          english
            ? "What camera settings did you use?"
            : "Kamera ayarları neler?",
          x + 111,
          y + 264,
          35,
          ink,
        );
      });
      appear(t - 1.72, () => {
        box(x, y + 360, w, 197, 30, violet);
        tag(english ? "VIDEO IDEA" : "VİDEO FİKRİ", x + 35, y + 405);
        line(
          english ? "5 camera settings" : "Gece çekimi için",
          x + 35,
          y + 463,
          44,
        );
        line(
          english ? "for night shoots" : "5 kamera ayarı",
          x + 35,
          y + 511,
          44,
        );
      });
    });
  }
  if (k === 5) {
    headline(
      [
        english ? "Automate" : "Takibi",
        english ? "your alerts." : "otomatikleştir.",
      ],
      t,
    );
    caption(
      [
        english ? "Check every day at 9 AM." : "Her sabah 09.00’da kontrol et.",
        english ? "Flag videos at 5× or above." : "5× ve üzerini bildir.",
      ],
      t,
    );
    figure(t, (x, y, w, h) => {
      photo(
        "rules",
        [250, 149, 1100, 330],
        x,
        y + 37,
        w,
        275,
        1 + 0.1 * soft(t - 1),
        0.4,
        0.44,
      );
      appear(t - 0.97, () => {
        box(x + 36, y + 282, w - 72, 218, 26, white);
        tag(
          english ? "RULE PREVIEW" : "KURAL ÖNİZLEMESİ",
          x + 72,
          y + 334,
          violet,
        );
        line(
          english
            ? "9 AM    /    Last 24 hours    /    ≥ 5×"
            : "09.00    /    Son 24 saat    /    ≥ 5×",
          x + 70,
          y + 403,
          38,
          ink,
          800,
          "left",
          w - 140,
        );
      });
      appear(t - 2, () =>
        btn(
          english ? "Confirm and enable" : "Onayla ve etkinleştir",
          x + w - 416,
          y + 456,
          348,
        ),
      );
      arrow(
        x + w - 90 - 100 * soft(t - 1.7),
        y + 585 - 90 * soft(t - 1.7),
        t - 2.71,
      );
    });
  }
  if (k === 6) {
    headline(
      [
        english ? "Work with" : "Ajanınla",
        english ? "your agent." : "birlikte çalış.",
      ],
      t,
    );
    caption(
      [
        english ? "Query channels via MCP." : "MCP ile kanallarını sorgula.",
        english ? "Review changes first." : "Değişiklikleri sen onayla.",
      ],
      t,
    );
    figure(t, (x, y, w, h) => {
      box(x, y, w, h, 28, "#101026");
      tag(
        english
          ? "●  MCP    /    SAMPLE REQUEST"
          : "●  MCP    /    ÖRNEK İSTEK",
        x + 36,
        y + 58,
      );
      [
        english ? "Find my videos" : "Kanalımdaki 5× üzeri",
        english ? "above 5×." : "videoları bul.",
      ].forEach((s, i) => {
        const p = clip((t - 0.48 - i * 0.69) / 0.68);
        line(
          s.slice(0, Math.floor(p * s.length)) + (p > 0 && p < 1 ? "▏" : ""),
          x + 36,
          y + 160 + i * 63,
          46,
          white,
          700,
        );
      });
      appear(t - 1.9, () =>
        line("✓   detect_outliers", x + 36, y + 325, 31, mint),
      );
      appear(t - 2.32, () => {
        box(x + 25, y + 388, w - 50, 131, 20, "#302e55");
        line(
          english ? "Chasing the northern lights" : "Kuzey ışıklarının peşinde",
          x + 52,
          y + 449,
          32,
          white,
          700,
          "left",
          w - 260,
        );
        btn(english ? "8.5×" : "8,5×", x + w - 177, y + 421, 122);
      });
    });
  }
  if (k === 7) {
    headline(
      [english ? "You’re in" : "Kontrol", english ? "control." : "sende."],
      t,
      true,
    );
    caption(
      [
        english
          ? "Run locally with Docker."
          : "Docker ile kendi bilgisayarında kur.",
        english
          ? "Copy a prompt from the guide."
          : "Rehberden ajan komutunu kopyala.",
      ],
      t,
      true,
    );
    figure(t, (x, y, w, h) => {
      photo(
        "site",
        [0, 0, 1440, 930],
        x,
        y,
        w,
        h,
        1 + 0.07 * soft(t - 1),
        0.33,
        0.4,
      );
      appear(t - 1.52, () =>
        btn(
          english ? "Setup guide   ↗" : "Kurulum rehberi   ↗",
          x + 68,
          y + h - 113,
          364,
          violet,
          white,
        ),
      );
      arrow(
        x + 608 - 247 * soft(t - 1.5),
        y + h - 19 - 55 * soft(t - 1.5),
        t - 2.55,
      );
    });
  }
  if (k === 8) {
    appear(t, () => {
      mark(x0 - 60, y0 - 267, 120);
      line("OpenTube", x0, y0 - 39, vertical ? 125 : 147, white, 800, "center");
    });
    appear(t - 0.32, () =>
      line(
        english ? "Find your next video." : "Sıradaki videonu keşfet.",
        x0,
        y0 + 97,
        vertical ? 49 : 55,
        mint,
        700,
        "center",
      ),
    );
    appear(t - 0.76, () => {
      btn("github.com/OFD16/opentube", x0 - 260, y0 + 186, 520, white);
      line(
        "PolyForm Noncommercial 1.0.0",
        x0,
        y0 + 300,
        23,
        lilac,
        500,
        "center",
      );
    });
  }
  if (k < 8) {
    const baseline = vertical ? 1390 : 831;
    box(74, baseline, W - 148, 5, 2, light ? "#d9d1ff" : "#554d75");
    box(
      74,
      baseline,
      ((W - 148) * time) / 32 + 0.2,
      5,
      2,
      light ? violet : mint,
    );
  }
  if (k > 0 && t < 0.37) {
    const p = ease(t / 0.37);
    g.fillStyle = k % 2 ? mint : violet;
    g.fillRect(W * p, 0, W, H);
  }
  if (k < 8 && t > 3.73) {
    const p = soft((t - 3.73) / 0.27);
    g.fillStyle = k % 2 ? violet : mint;
    g.fillRect(0, 0, W * p, H);
  }
}
async function main() {
  for (const id of ["overview", "outlier", "comments", "rules", "site"]) {
    const path =
      id === "site"
        ? english
          ? "data/site-preview-en.png"
          : "data/site-preview.png"
        : assets + id + ".png";
    photos[id] = await loadImage(path);
  }
  if (proof) {
    const sheet = createCanvas(canvas.width * 3, canvas.height * 3),
      c = sheet.getContext("2d");
    for (let i = 0; i < 9; i++) {
      frame(i * 120 + 96);
      c.drawImage(
        canvas,
        (i % 3) * canvas.width,
        Math.floor(i / 3) * canvas.height,
      );
    }
    fs.writeFileSync(
      "data/proof" + (english ? "-en" : "") + (vertical ? "-v" : "") + ".png",
      sheet.toBuffer("image/png"),
    );
    return;
  }
  frame(95);
  if (!vertical)
    fs.writeFileSync(assets + "cover.jpg", canvas.toBuffer("image/jpeg", 93));
  const dest = vertical
    ? english
      ? "promo/OpenTube-Reels-EN.mp4"
      : "promo/OpenTube-Reels.mp4"
    : assets + "opentube.mp4";
  const encoder = spawn(
    "ffmpeg",
    [
      "-hide_banner",
      "-loglevel",
      "error",
      "-y",
      "-f",
      "rawvideo",
      "-pix_fmt",
      "rgba",
      "-s",
      canvas.width + "x" + canvas.height,
      "-r",
      "30",
      "-i",
      "pipe:0",
      "-f",
      "s16le",
      "-ar",
      "48000",
      "-ac",
      "2",
      "-i",
      "data/score.pcm",
      "-c:v",
      "libx264",
      "-threads",
      "4",
      "-crf",
      "18",
      "-preset",
      "veryfast",
      "-pix_fmt",
      "yuv420p",
      "-c:a",
      "aac",
      "-b:a",
      "192k",
      "-movflags",
      "+faststart",
      dest,
    ],
    { stdio: ["pipe", "inherit", "inherit"] },
  );
  for (let i = 0; i < 1080; i++) {
    frame(i);
    if (!encoder.stdin.write(canvas.data())) await once(encoder.stdin, "drain");
    if (i % 120 === 0) console.log(dest, i);
  }
  encoder.stdin.end();
  const [code] = await once(encoder, "close");
  if (code !== 0) throw Error("Encoding failed");
}
main().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
