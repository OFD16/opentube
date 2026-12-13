import { memo, useState, useMemo, useRef, type ReactNode } from "react";
import Markdown from "react-markdown";
import gfm from "remark-gfm";
import { Copy, Check } from "lucide-react";
import type { RootContent } from "hast";
import { createLowlight } from "lowlight";
import json from "highlight.js/lib/languages/json";
import bash from "highlight.js/lib/languages/bash";
import python from "highlight.js/lib/languages/python";
import javascript from "highlight.js/lib/languages/javascript";
import typescript from "highlight.js/lib/languages/typescript";
import yaml from "highlight.js/lib/languages/yaml";
import sql from "highlight.js/lib/languages/sql";
import css from "highlight.js/lib/languages/css";
import xml from "highlight.js/lib/languages/xml";
import powershell from "highlight.js/lib/languages/powershell";
import "./chatMarkdown.css";

const syntax = createLowlight({
  json,
  bash,
  python,
  javascript,
  typescript,
  yaml,
  sql,
  css,
  xml,
  powershell,
});
function token(node: RootContent, i: number): ReactNode {
  if (node.type === "text") return node.value;
  if (node.type !== "element") return null;
  const cls = node.properties.className;
  return (
    <span key={i} className={Array.isArray(cls) ? cls.join(" ") : undefined}>
      {node.children.map(token)}
    </span>
  );
}
function isJSON(value: string) {
  if (!/^\s*[\[{]/.test(value)) return false;
  try {
    JSON.parse(value);
    return true;
  } catch {
    return false;
  }
}
function CodeBlock({
  source,
  language,
  tr,
}: {
  source: string;
  language: string;
  tr: boolean;
}) {
  const [status, setStatus] = useState("");
  const ref = useRef<HTMLElement>(null);
  const lang = language.toLowerCase() || (isJSON(source) ? "json" : "");
  const content = useMemo(() => {
    try {
      if (source.length < 50000 && lang && syntax.registered(lang)) {
        let display = source;
        if (lang === "json" && isJSON(source)) {
          const data = JSON.parse(source);
          // Preserve large IDs and duplicate keys. Copy always uses the original.
          if (JSON.stringify(data) === source.trim())
            display = JSON.stringify(data, null, 2);
        }
        return syntax.highlight(lang, display).children.map(token);
      }
    } catch {
      /* Unrecognized syntax still renders as text. */
    }
    return source;
  }, [source, lang]);
  async function copy() {
    try {
      await navigator.clipboard.writeText(source);
      setStatus(tr ? "Kopyalandı" : "Copied");
    } catch {
      if (ref.current) window.getSelection()?.selectAllChildren(ref.current);
      setStatus(tr ? "Elle kopyala" : "Copy manually");
    }
    window.setTimeout(() => setStatus(""), 2200);
  }
  return (
    <div className="chatCode">
      <div className="codeBar">
        <span>{lang || (tr ? "Kod" : "Code")}</span>
        <button type="button" onClick={copy}>
          {status.startsWith(tr ? "Kopyalandı" : "Copied") ? (
            <Check />
          ) : (
            <Copy />
          )}
          <span aria-live="polite">{status || (tr ? "Kopyala" : "Copy")}</span>
        </button>
      </div>
      <pre tabIndex={0}>
        <code ref={ref}>{content}</code>
      </pre>
    </div>
  );
}
export default memo(function ChatMarkdown({
  text,
  lang,
}: {
  text: string;
  lang: string;
}) {
  const tr = lang === "tr";
  return (
    <div className="answer chatMarkdown">
      {isJSON(text) ? (
        <CodeBlock source={text} language="json" tr={tr} />
      ) : (
        <Markdown
          remarkPlugins={[gfm]}
          skipHtml
          components={{
            img: ({ alt }) => <span>{alt}</span>,
            a: ({ href, children }) =>
              href && /^(https?:\/\/|\/(?![\/\\]))/i.test(href) ? (
                <a href={href} target="_blank" rel="noopener noreferrer">
                  {children}
                </a>
              ) : (
                <>{children}</>
              ),
            table: ({ children }) => (
              <div className="mdTable">
                <table>{children}</table>
              </div>
            ),
            pre: ({ node, children }) => {
              const code = node?.children[0];
              if (
                code?.type !== "element" ||
                code.tagName !== "code" ||
                code.children[0]?.type !== "text"
              )
                return <pre>{children}</pre>;
              const language =
                String(code.properties.className || "").match(
                  /language-([\w.+#-]{1,32})/,
                )?.[1] || "";
              return (
                <CodeBlock
                  tr={tr}
                  source={code.children[0].value.replace(/\n$/, "")}
                  language={language}
                />
              );
            },
          }}
        >
          {text}
        </Markdown>
      )}
    </div>
  );
});
