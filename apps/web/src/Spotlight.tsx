import { useState, useEffect } from "react";
import {
  UsersRound,
  Puzzle,
  Bot,
  ArrowUpRight,
  ChevronLeft,
  ChevronRight,
  Pause,
  Play,
} from "lucide-react";
import "./spotlight.css";

export function Spotlight({
  tr,
  invite,
}: {
  tr: boolean;
  invite?: () => void;
}) {
  const [index, select] = useState(0);
  const [paused, pause] = useState(
    () => matchMedia("(prefers-reduced-motion: reduce)").matches,
  );
  const [hover, hold] = useState(false);
  const [copied, setCopied] = useState(false);
  const [fallback, setFallback] = useState("");
  const publicLink = ["localhost", "127.0.0.1", "[::1]"].includes(
    location.hostname,
  )
    ? "https://github.com/OFD16/opentube"
    : location.origin + "/tanitim/";
  const slides = [
    {
      icon: UsersRound,
      title: tr ? "Arkadaşlarını davet et" : "Invite your friends",
      body: invite
        ? tr
          ? "Tek kullanımlık bir bağlantı oluştur. Arkadaşın kendi çalışma alanında başlasın."
          : "Create a one-time link so a friend can start in their own workspace."
        : tr
          ? "OpenTube’u arkadaşlarına tanıt. Community sürümünü kendi bilgisayarında ücretsiz kullanmaya devam et."
          : "Share OpenTube with friends. Keep using Community for free on your own computer.",
      action: invite
        ? tr
          ? "Davet oluştur"
          : "Create invitation"
        : copied
          ? tr
            ? "Kopyalandı"
            : "Copied"
          : tr
            ? "Tanıtım bağlantısını kopyala"
            : "Copy project link",
    },
    {
      icon: Puzzle,
      title: tr ? "YouTube açıkken analiz et" : "Analyze while watching",
      body: tr
        ? "Chrome ve Edge eklentisiyle yorumları ve altyazıları ayrı bir pencerede incele."
        : "Explore comments and captions in a separate window with the Chrome and Edge extension.",
      action: tr ? "Eklentiyi keşfet" : "Get the extension",
      href: "/rehber/#extension",
      newTab: true,
    },
    {
      icon: Bot,
      title: tr ? "Ajanını OpenTube’a bağla" : "Connect your agent",
      body: tr
        ? "MCP ile öne çıkan videoları bulmak için hazır bir görev seç."
        : "Use a ready-made MCP prompt to find standout videos.",
      action: tr ? "Görevleri gör" : "Browse prompts",
      href: "/tanitim/#ajanlar",
    },
  ];
  const slide = slides[index],
    Icon = slide.icon;
  useEffect(() => {
    if (paused || hover) return;
    const timer = setInterval(() => select((i) => (i + 1) % 3), 9500);
    return () => clearInterval(timer);
  }, [paused, hover]);
  function step(delta: number) {
    pause(true);
    select((i) => (i + delta + 3) % 3);
    setCopied(false);
    setFallback("");
  }
  async function share() {
    pause(true);
    if (invite) {
      invite();
      return;
    }
    try {
      await navigator.clipboard.writeText(publicLink);
      setCopied(true);
    } catch {
      setFallback(publicLink);
    }
  }
  return (
    <div
      className={"spotlight spot" + index}
      role="region"
      aria-label={tr ? "OpenTube ipuçları" : "OpenTube tips"}
      onMouseEnter={() => hold(true)}
      onMouseLeave={() => hold(false)}
      onFocus={(e) => {
        if (e.target.matches(":focus-visible")) pause(true);
      }}
    >
      <span className="spotIcon">
        <Icon />
      </span>
      <div className="spotCopy" key={index}>
        <strong>{slide.title}</strong>
        <p>{slide.body}</p>
        {fallback && (
          <input
            aria-label={tr ? "Tanıtım bağlantısı" : "Project link"}
            readOnly
            value={fallback}
            onFocus={(e) => e.target.select()}
          />
        )}
      </div>
      {slide.href ? (
        <a
          className="spotAction"
          href={slide.href}
          target={slide.newTab ? "_blank" : undefined}
          rel={slide.newTab ? "noopener noreferrer" : undefined}
        >
          {slide.action}
          <ArrowUpRight />
        </a>
      ) : (
        <button className="spotAction" onClick={share}>
          {slide.action}
          <ArrowUpRight />
        </button>
      )}
      <div className="spotNav">
        <button
          aria-label={tr ? "Önceki slayt" : "Previous slide"}
          onClick={() => step(-1)}
        >
          <ChevronLeft />
        </button>
        <span>{index + 1} / 3</span>
        <button
          aria-label={tr ? "Sonraki slayt" : "Next slide"}
          onClick={() => step(1)}
        >
          <ChevronRight />
        </button>
        <button
          aria-label={
            paused
              ? tr
                ? "Slaytları oynat"
                : "Play slides"
              : tr
                ? "Slaytları duraklat"
                : "Pause slides"
          }
          onClick={() => pause(!paused)}
        >
          {paused ? <Play /> : <Pause />}
        </button>
      </div>
    </div>
  );
}
