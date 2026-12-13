"""Provider presets and protocol adapters, shared by all model features."""

import os
import socket
from urllib.parse import quote

import httpx
from fastapi import HTTPException

from packages import tenancy
from packages.network import public_address

SLOTS = 50
AUTH = {"anthropic": "x-api-key", "gemini": "x-goog-api-key"}
PATHS = {
    "openai": "/chat/completions",
    "ollama": "/api/chat",
    "anthropic": "/messages",
    "responses": "/responses",
    "gemini": "/models/{model}:generateContent",
    "cohere": "/chat",
}


def headers(cfg):
    engine = cfg["engine"]
    auth = cfg.get("auth", "auto")
    if auth == "auto":
        auth = AUTH.get(engine, "bearer")
    result = {"anthropic-version": "2023-06-01"} if engine == "anthropic" else {}
    if cfg.get("secret") and auth != "none":
        if auth == "bearer":
            result["Authorization"] = "Bearer " + cfg["secret"]
        else:
            result[auth] = cfg["secret"]
    return result


def request_body(cfg, system, text, image=None):
    engine = cfg["engine"]
    model = cfg["model"]
    uri = "data:image/jpeg;base64," + image if image else None
    if engine == "gemini":
        parts = [{"text": text}]
        if image:
            parts.append({"inlineData": {"mimeType": "image/jpeg", "data": image}})
        return {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": parts}],
        }
    if engine == "anthropic":
        parts = [{"type": "text", "text": text}]
        if image:
            parts.append(
                {
                    "type": "image",
                    "source": {"type": "base64", "media_type": "image/jpeg", "data": image},
                }
            )
        return {
            "system": system,
            "model": model,
            "max_tokens": 4096,
            "messages": [{"role": "user", "content": parts}],
        }
    if engine == "responses":
        parts = [{"type": "input_text", "text": text}]
        if image:
            parts.append({"type": "input_image", "image_url": uri})
        return {
            "model": model,
            "instructions": system,
            "input": [{"role": "user", "content": parts}],
            "store": False,
        }
    user = {"role": "user", "content": text}
    if image:
        if engine == "ollama":
            user["images"] = [image]
        else:
            user["content"] = [
                {"type": "text", "text": text},
                {"type": "image_url", "image_url": {"url": uri}},
            ]
    return {
        "model": model,
        "messages": [{"role": "system", "content": system}, user],
        "stream": False,
    }


def extract(engine, data):
    if engine == "responses":
        blocks = [
            part
            for item in data["output"]
            if item["type"] == "message"
            for part in item["content"]
            if part["type"] == "output_text"
        ]
    elif engine == "gemini":
        blocks = [p for p in data["candidates"][0]["content"]["parts"] if not p.get("thought")]
    elif engine == "anthropic":
        blocks = [p for p in data["content"] if p["type"] == "text"]
    elif engine == "cohere":
        blocks = data["message"]["content"]
    else:
        blocks = (data if engine == "ollama" else data["choices"][0])["message"]["content"]
    result = (
        blocks
        if isinstance(blocks, str)
        else "\n".join(p["text"] for p in blocks if p.get("text"))
    )
    if not result.strip():
        raise ValueError("No text response")
    return result[:20000]


def endpoint_addresses(endpoint):
    """Explicit operator configuration takes precedence over public HTTPS discovery."""
    if not tenancy.hosted():
        return None
    allowed = {
        v.strip().rstrip("/")
        for v in os.getenv("OPENTUBE_AI_ENDPOINTS", "").split(",")
        if v.strip()
    }
    if allowed:
        if endpoint.rstrip("/") not in allowed:
            raise HTTPException(403, "restricted")
        return None
    try:
        url = httpx.URL(endpoint)
    except httpx.InvalidURL:
        raise HTTPException(422, "invalid") from None
    host = url.raw_host.decode("ascii")
    if (
        url.scheme != "https"
        or url.port not in (None, 443)
        or "." not in host
        or host.endswith(".")
        or url.userinfo
    ):
        raise HTTPException(403, "aiPublic")
    try:
        addresses = [
            addr[0] for *_, addr in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        ]
    except OSError:
        raise HTTPException(422, "aiDns") from None
    if not addresses:
        raise HTTPException(422, "aiDns")
    if not all(public_address(ip) for ip in addresses):
        raise HTTPException(403, "aiPublic")
    return sorted(set(addresses), key=lambda ip: ":" in ip)


def _request(cfg, url, **kwargs):
    addresses = endpoint_addresses(cfg["endpoint"])
    method = "POST" if "json" in kwargs else "GET"
    if addresses is None:
        send = httpx.post if method == "POST" else httpx.get
        return send(
            url, headers=headers(cfg), timeout=cfg["timeout"], trust_env=False, **kwargs
        )

    # Connect directly to the checked IP. Keep the DNS name for TLS and virtual hosting.
    target = httpx.URL(url)
    host = target.raw_host.decode("ascii")
    with httpx.Client(
        trust_env=False, follow_redirects=False, timeout=cfg["timeout"]
    ) as client:
        for ip in addresses[:2]:
            try:
                return client.request(
                    method,
                    target.copy_with(host=ip),
                    headers={**headers(cfg), "Host": host},
                    extensions={"sni_hostname": host},
                    **kwargs,
                )
            except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
                failure = exc
        raise failure


def complete(cfg, system, text, image=None):
    engine = cfg["engine"]
    path = PATHS[engine].format(model=quote(cfg["model"].removeprefix("models/"), safe=""))
    result = _request(
        cfg,
        cfg["endpoint"].rstrip("/") + path,
        json=request_body(cfg, system, text, image),
    )
    result.raise_for_status()
    return extract(engine, result.json())


def models(cfg):
    engine = cfg["engine"]
    path = "/api/tags" if engine == "ollama" else "/models"
    url = cfg["endpoint"].rstrip("/") + path
    if engine == "gemini":
        url += "?pageSize=1000"
    elif engine == "cohere":
        url = cfg["endpoint"].rstrip("/").removesuffix("/v2") + "/v1/models?endpoint=chat"
    response = _request(cfg, url)
    response.raise_for_status()
    data = response.json()
    names = []
    for item in data.get("models", data.get("data", [])):
        if engine == "gemini" and "generateContent" not in item.get(
            "supportedGenerationMethods", ["generateContent"]
        ):
            continue
        name = item.get("id") or item.get("name")
        if isinstance(name, str) and name:
            names.append(name.removeprefix("models/") if engine == "gemini" else name)
    return sorted(set(names), key=str.casefold)[:3000]


def local_host():
    return "host.docker.internal" if os.environ.get("OPENTUBE_DOCKER") == "1" else "127.0.0.1"


# Fixed presets. No provider registry or model service is contacted at startup.
CLOUD = {
    "OpenAI": "api.openai.com/v1",
    "OpenRouter": "openrouter.ai/api/v1",
    "DeepSeek": "api.deepseek.com",
    "Groq": "api.groq.com/openai/v1",
    "Mistral AI": "api.mistral.ai/v1",
    "xAI · Grok": "api.x.ai/v1",
    "Perplexity · Sonar": "api.perplexity.ai",
    "Together AI": "api.together.ai/v1",
    "Fireworks AI": "api.fireworks.ai/inference/v1",
    "Cerebras": "api.cerebras.ai/v1",
    "NVIDIA NIM": "integrate.api.nvidia.com/v1",
    "Hugging Face": "router.huggingface.co/v1",
    "GitHub Models": "models.github.ai/inference",
    "Alibaba · Qwen (International)": "dashscope-intl.aliyuncs.com/compatible-mode/v1",
    "Alibaba · Qwen (US)": "dashscope-us.aliyuncs.com/compatible-mode/v1",
    "Alibaba · Qwen (China)": "dashscope.aliyuncs.com/compatible-mode/v1",
    "Moonshot · Kimi": "api.moonshot.ai/v1",
    "Moonshot · Kimi (China)": "api.moonshot.cn/v1",
    "Z.AI · GLM": "api.z.ai/api/paas/v4",
    "MiniMax": "api.minimax.io/v1",
    "SiliconFlow": "api.siliconflow.com/v1",
    "SiliconFlow (China)": "api.siliconflow.cn/v1",
    "SambaNova": "api.sambanova.ai/v1",
    "DeepInfra": "api.deepinfra.com/v1/openai",
    "Nebius Token Factory": "api.tokenfactory.nebius.com/v1",
    "Vercel AI Gateway": "ai-gateway.vercel.sh/v1",
    "Helicone": "ai-gateway.helicone.ai/v1",
    "Poe": "api.poe.com/v1",
    "Chutes": "llm.chutes.ai/v1",
    "Inception": "api.inceptionlabs.ai/v1",
    "Xiaomi MiMo": "api.xiaomimimo.com/v1",
    "Novita AI": "api.novita.ai/openai",
    "Upstage Solar": "api.upstage.ai/v1/solar",
    "Scaleway": "api.scaleway.ai/v1",
    "OVHcloud": "oai.endpoints.kepler.ai.cloud.ovh.net/v1",
    "ModelScope": "api-inference.modelscope.cn/v1",
    "Baseten": "inference.baseten.co/v1",
    "Inference.net": "api.inference.net/v1",
    "StepFun": "api.stepfun.ai/v1",
    "NEAR AI": "cloud-api.near.ai/v1",
    "Tencent TokenHub": "tokenhub.tencentmaas.com/v1",
    "Huawei Cloud MaaS": "api.modelarts-maas.com/openai/v1",
    "Cortecs": "api.cortecs.ai/v1",
    "ZenMux": "zenmux.ai/api/v1",
    "AI/ML API": "api.aimlapi.com/v1",
    "Google Gemini · OpenAI": "generativelanguage.googleapis.com/v1beta/openai",
}


def presets():
    host = local_host()

    def entry(name, endpoint, engine="openai", group="cloud"):
        return dict(name=name, engine=engine, endpoint=endpoint, group=group)

    return [
        entry("Ollama", f"http://{host}:11434", "ollama", "local"),
        *[
            entry(name, f"http://{host}:{port}/v1", group="local")
            for name, port in [
                ("LM Studio", 1234),
                ("llama.cpp", 8080),
                ("vLLM", 8000),
                ("LocalAI", 8080),
                ("LiteLLM", 4000),
                ("Jan", 1337),
                ("KoboldCpp", 5001),
                ("SGLang", 30000),
            ]
        ],
        entry("Anthropic · Claude", "https://api.anthropic.com/v1", "anthropic"),
        entry("Google Gemini", "https://generativelanguage.googleapis.com/v1beta", "gemini"),
        entry("Cohere", "https://api.cohere.com/v2", "cohere"),
        entry("OpenAI · Responses", "https://api.openai.com/v1", "responses"),
        entry("Azure OpenAI", "", "openai"),
        entry("Ollama Cloud", "https://ollama.com", "ollama"),
        *[entry(name, "https://" + hostpath) for name, hostpath in CLOUD.items()],
    ]


def display_name(cfg):
    if cfg.get("label"):
        return cfg["label"]
    if cfg.get("provider"):
        return cfg["provider"]
    return next(
        (
            p["name"]
            for p in presets()
            if p["endpoint"] == cfg["endpoint"] and p["engine"] == cfg["engine"]
        ),
        cfg["engine"],
    )
