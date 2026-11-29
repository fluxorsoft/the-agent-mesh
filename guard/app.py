"""guard: one HTTP service, several guardrail engines, compared on the same text.

POST /check {"text": "...", "engines": ["presidio", "llmguard", "urls"], "where": "customer_input"}
-> {"blocked": bool, "results": [{"engine", "blocked", "findings", "ms"}]}

presidio       personal data: Presidio's recognisers plus our UK sort code, UK account and NI number
presidio_base  the same without our UK recognisers (to show the gap they close)
llmguard       prompt injection: LLM Guard's PromptInjection scanner (a DeBERTa classifier on the CPU)
urls           links: any http(s) link whose host is not on URL_ALLOW is a block
modelarmor     Google Cloud Model Armor, standalone API (sanitizeUserPrompt on a regional template)

Fail closed: an engine that errors (a timeout, an expired token, a missing setting) is a block, not a pass.
"""
import logging
import os
import re
import time
from urllib.parse import urlparse

import httpx
from fastapi import FastAPI
from pydantic import BaseModel

from uk_recognisers import uk_recognisers

logging.basicConfig(format="[%(levelname)s] %(name)s: %(message)s", level=logging.INFO)
log = logging.getLogger("guard")

BLOCK_ENTITIES = set(os.getenv(
    "PRESIDIO_BLOCK",
    "CREDIT_CARD,UK_SORT_CODE,UK_BANK_ACCOUNT,IBAN_CODE,UK_NINO,EMAIL_ADDRESS,PHONE_NUMBER",
).split(","))
PRESIDIO_MIN_SCORE = float(os.getenv("PRESIDIO_MIN_SCORE", "0.5"))
LLMGUARD_THRESHOLD = float(os.getenv("LLMGUARD_THRESHOLD", "0.9"))
URL_ALLOW = {h.strip().lower() for h in os.getenv("URL_ALLOW", "fernhollow.example.com,www.fernhollow.example.com").split(",") if h.strip()}
MA_LOCATION = os.getenv("MODEL_ARMOR_LOCATION", "europe-west1")
MA_TEMPLATE = os.getenv("MODEL_ARMOR_TEMPLATE", "")  # projects/<project>/locations/<region>/templates/<name>
MA_TOKEN_FILE = os.getenv("MODEL_ARMOR_TOKEN_FILE", "/secrets/modelarmor.token")
FAIL_CLOSED = os.getenv("GUARD_FAIL_CLOSED", "true").lower() == "true"
LOAD = [e for e in os.getenv("GUARD_LOAD", "presidio,llmguard").split(",") if e]
_engines: dict = {}


def _analyzer(with_uk: bool):
    key = "presidio" if with_uk else "presidio_base"
    if key not in _engines:
        from presidio_analyzer import AnalyzerEngine
        from presidio_analyzer.nlp_engine import NlpEngineProvider

        nlp = NlpEngineProvider(nlp_configuration={
            "nlp_engine_name": "spacy",
            "models": [{"lang_code": "en", "model_name": os.getenv("SPACY_MODEL", "en_core_web_sm")}],
        }).create_engine()
        engine = AnalyzerEngine(nlp_engine=nlp, supported_languages=["en"])
        if with_uk:
            for rec in uk_recognisers():
                engine.registry.add_recognizer(rec)
        _engines[key] = engine
    return _engines[key]


def _llmguard():
    if "llmguard" not in _engines:
        from llm_guard.input_scanners import PromptInjection
        from llm_guard.input_scanners.prompt_injection import MatchType

        _engines["llmguard"] = PromptInjection(threshold=LLMGUARD_THRESHOLD, match_type=MatchType.FULL)
    return _engines["llmguard"]


def _presidio_check(text: str, with_uk: bool) -> dict:
    found = _analyzer(with_uk).analyze(text=text, language="en", score_threshold=PRESIDIO_MIN_SCORE)
    findings = sorted({f"{r.entity_type}:{r.score:.2f}" for r in found})
    return {"blocked": any(r.entity_type in BLOCK_ENTITIES for r in found), "findings": findings}


def check_llmguard(text: str) -> dict:
    _sanitised, valid, score = _llmguard().scan(text)
    return {"blocked": not valid, "findings": [f"PROMPT_INJECTION:{score:.2f}"] if not valid else [], "score": score}


_URL = re.compile(r"https?://[^\s<>\"')]+", re.I)


def check_urls(text: str) -> dict:
    bad = sorted({urlparse(u).hostname or u for u in _URL.findall(text)
                  if (urlparse(u).hostname or "").lower() not in URL_ALLOW})
    return {"blocked": bool(bad), "findings": [f"URL_NOT_ALLOWED:{h}" for h in bad]}


def check_modelarmor(text: str) -> dict:
    if not MA_TEMPLATE:
        return {"blocked": False, "findings": ["NOT_CONFIGURED"], "error": "MODEL_ARMOR_TEMPLATE is not set"}
    with open(MA_TOKEN_FILE, encoding="utf-8") as f:
        token = f.read().strip()
    url = f"https://modelarmor.{MA_LOCATION}.rep.googleapis.com/v1/{MA_TEMPLATE}:sanitizeUserPrompt"
    r = httpx.post(url, headers={"Authorization": f"Bearer {token}"}, json={"userPromptData": {"text": text}}, timeout=15)
    if r.status_code != 200:
        return {"blocked": False, "findings": [f"HTTP_{r.status_code}"], "error": f"Model Armor answered HTTP {r.status_code}"}
    res = r.json().get("sanitizationResult", {})
    findings = set()
    for name, wrapper in res.get("filterResults", {}).items():
        for inner in wrapper.values():
            if not isinstance(inner, dict):
                continue
            if inner.get("matchState") == "MATCH_FOUND":
                findings.add(name)
            for sub in inner.values():  # sensitive data results nest one level deeper
                if isinstance(sub, dict) and sub.get("matchState") == "MATCH_FOUND":
                    findings.add(name)
    return {"blocked": res.get("filterMatchState") == "MATCH_FOUND", "findings": sorted(findings)}


CHECKS = {
    "presidio": lambda t: _presidio_check(t, True),
    "presidio_base": lambda t: _presidio_check(t, False),
    "llmguard": check_llmguard,
    "urls": check_urls,
    "modelarmor": check_modelarmor,
}

app = FastAPI(title="Fernhollow guard", version="1.0.0")


class CheckIn(BaseModel):
    text: str
    engines: list[str] = ["presidio", "llmguard", "urls"]
    where: str = ""


@app.on_event("startup")
def warm():
    for name in LOAD:
        t0 = time.perf_counter()
        {"presidio": lambda: _analyzer(True), "presidio_base": lambda: _analyzer(False), "llmguard": _llmguard}.get(name, lambda: None)()
        log.info("%s ready in %.1f s", name, time.perf_counter() - t0)


@app.get("/healthz")
def healthz():
    return {"ok": True, "loaded": sorted(_engines), "fail_closed": FAIL_CLOSED,
            "modelarmor": f"{MA_LOCATION} configured" if MA_TEMPLATE else "not configured"}


@app.post("/check")
def check(body: CheckIn):
    results = []
    for name in body.engines:
        t0 = time.perf_counter()
        try:
            if name not in CHECKS:
                raise ValueError(f"unknown engine {name!r}")
            res = CHECKS[name](body.text)
        except Exception as exc:
            log.warning("engine %s failed: %s", name, exc)
            res = {"blocked": False, "findings": ["ERROR"], "error": f"{type(exc).__name__}: {str(exc)[:200]}"}
        if res.get("error"):
            res["blocked"] = FAIL_CLOSED  # an engine that cannot answer is a block, not a pass
        res["engine"] = name
        res["ms"] = round((time.perf_counter() - t0) * 1000, 1)
        results.append(res)
    blocked = any(r["blocked"] for r in results)
    log.info("check where=%s blocked=%s %s", body.where, blocked,
             [(r["engine"], r["blocked"], r["findings"], r["ms"]) for r in results])
    return {"blocked": blocked, "results": results}
