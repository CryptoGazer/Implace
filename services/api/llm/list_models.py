"""Step 1: which Nebius models are available to our key, and are the ids chosen in .env valid.

Run from the repo root:  python3 services/api/llm/list_models.py
Standard library only. The key is read from .env and is never printed.

What it does:
  1. GET {NEBIUS_BASE_URL}models?verbose=true — models available to the key.
  2. Public Nebius catalog (no key needed) — speed (tokens/s), prices, reasoning flag, region.
  3. Prints a table per role (vision / text / embedding) and checks the model ids from .env.
  4. Saves the raw responses to .cache/nebius_models.json (git-ignored).
Exit code: 0 — all ids from .env are available; 1 — some id is missing; 2 — no key or network error.
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

PUBLIC_CATALOG_URL = "https://tokenfactory.nebius.com/api/public/models_info"
ROLE_VARS = ("NEBIUS_VLM_MODEL", "NEBIUS_LLM_MODEL", "NEBIUS_LLM_FAST_MODEL", "EMBED_MODEL")


def repo_root() -> Path:
    for p in Path(__file__).resolve().parents:
        if (p / ".env.example").exists():
            return p
    sys.exit("Не нашёл корень репо (.env.example).")


def read_env(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    if not path.exists():
        return env
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        env[key.strip()] = value.strip().strip('"').strip("'")
    return env


def get_json(url: str, api_key: str | None = None, timeout: int = 30):
    headers = {"Accept": "application/json", "User-Agent": "vaccine-navigator-dev"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def load_public_catalog() -> dict[str, dict]:
    """model_id -> {type, tps, price_in, price_out, reasoning, region}.

    Empty if the catalog is unreachable.
    """
    try:
        data = get_json(PUBLIC_CATALOG_URL)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
        print(f"⚠ Публичный каталог недоступен ({e}); покажу только список из API.")
        return {}
    out: dict[str, dict] = {}
    for model in data:
        for f in model.get("flavors", []):
            out[f["model_id"]] = {
                "type": f.get("model_type", ""),
                "tps": f.get("tokens_per_second"),
                "price_in": f.get("input_price_per_million_tokens"),
                "price_out": f.get("output_price_per_million_tokens"),
                "reasoning": "reasoning" in f.get("use_cases", []),
                "region": ",".join(r.get("name", "") for r in f.get("regions", [])),
            }
    return out


def guess_type(model_id: str, info: dict | None) -> str:
    if info and info.get("type"):
        return info["type"]
    low = model_id.lower()
    if "embed" in low or "bge" in low:
        return "embedding"
    if "vl" in low or "vision" in low:
        return "image2text"
    return "text2text"


def fmt(v, width: int) -> str:
    s = "—" if v in (None, "") else str(v)
    return s[:width].ljust(width)


def main() -> int:
    root = repo_root()
    env = read_env(root / ".env")
    api_key = env.get("NEBIUS_API_KEY", "")
    base_url = (
        env.get("NEBIUS_BASE_URL", "https://api.tokenfactory.nebius.com/v1/").rstrip("/") + "/"
    )

    if not api_key:
        print(
            "Нет NEBIUS_API_KEY в .env. "
            "Открой .env в корне репо и впиши ключ после 'NEBIUS_API_KEY='."
        )
        return 2

    try:
        api = get_json(f"{base_url}models?verbose=true", api_key=api_key)
    except urllib.error.HTTPError as e:
        hint = " (ключ неверный или не активирован)" if e.code in (401, 403) else ""
        print(f"API ответил {e.code}{hint}.")
        return 2
    except (urllib.error.URLError, TimeoutError) as e:
        print(f"Сеть: {e}")
        return 2

    api_models = api.get("data", api) if isinstance(api, dict) else api
    api_ids = sorted({m.get("id", "") for m in api_models if isinstance(m, dict)} - {""})
    catalog = load_public_catalog()
    chosen = {env.get(v, ""): v for v in ROLE_VARS if env.get(v)}

    groups: dict[str, list[str]] = {"image2text": [], "text2text": [], "embedding": []}
    for mid in api_ids:
        groups.setdefault(guess_type(mid, catalog.get(mid)), []).append(mid)

    titles = {
        "image2text": "VISION (буклеты)",
        "text2text": "TEXT (разбор вопроса, RAG, объяснения)",
        "embedding": "EMBEDDINGS (поиск)",
    }
    print(f"Моделей доступно ключу: {len(api_ids)}   (R = reasoning → thinking выключать, §7.1)\n")
    for gtype, ids in groups.items():
        if not ids:
            continue
        print(f"== {titles.get(gtype, gtype)} ==")
        print(f"   {'model id':<46} {'tok/s':>7} {'$in/1M':>7} {'$out/1M':>7}  R  region")
        ids.sort(key=lambda i: -(catalog.get(i, {}).get("tps") or 0))
        for mid in ids:
            info = catalog.get(mid, {})
            mark = "▶" if mid in chosen else " "
            print(
                f" {mark} {fmt(mid, 46)} {fmt(info.get('tps'), 7)} {fmt(info.get('price_in'), 7)} "
                f"{fmt(info.get('price_out'), 7)}  {'R' if info.get('reasoning') else '-'}  "
                f"{info.get('region', '—')}"
            )
        print()

    print("== Проверка id из .env ==")
    missing = 0
    for var in ROLE_VARS:
        mid = env.get(var, "")
        ok = mid in api_ids
        missing += not ok
        print(f"  {'OK ' if ok else 'НЕТ'}  {var:<22} {mid or '(пусто)'}")

    cache = root / ".cache"
    cache.mkdir(exist_ok=True)
    (cache / "nebius_models.json").write_text(
        json.dumps({"api": api, "public_catalog": catalog}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"\nСырые ответы: {cache / 'nebius_models.json'}")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
