"""Gemini client (AI Mode). Uses the plain REST API via httpx and asks for JSON output.
The LLM only extracts fields and phrases questions. It never sets prices or approves orders."""
import json
import logging
import httpx

from ..config import settings

log = logging.getLogger("printflow")
URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

EXTRACT_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "product": {"type": "STRING", "nullable": True},
        "quantity": {"type": "INTEGER", "nullable": True},
        "size": {"type": "STRING", "nullable": True},
        "paper_gsm": {"type": "INTEGER", "nullable": True},
        "color": {"type": "STRING", "nullable": True},
        "sides": {"type": "STRING", "nullable": True},
        "finishing": {"type": "STRING", "nullable": True},
        "folding": {"type": "STRING", "nullable": True},
        "design": {"type": "STRING", "nullable": True},
        "deadline_text": {"type": "STRING", "nullable": True},
        "deadline_date": {"type": "STRING", "nullable": True},
        "contradictions": {"type": "ARRAY", "items": {"type": "STRING"}},
        "wants_to_confirm": {"type": "BOOLEAN"},
    },
}


class LLMError(Exception):
    pass


def _call(prompt: str, schema: dict | None = None, temperature: float = 0.1) -> str:
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": temperature}}
    if schema:
        body["generationConfig"].update({"responseMimeType": "application/json", "responseSchema": schema})
    try:
        r = httpx.post(URL.format(model=settings.GEMINI_MODEL), params={"key": settings.GEMINI_API_KEY},
                       json=body, timeout=25)
        r.raise_for_status()
        return r.json()["candidates"][0]["content"]["parts"][0]["text"]
    except Exception as e:  # network, quota, bad key, blocked output...
        log.warning("Gemini call failed: %s", e)
        raise LLMError(str(e))


def extract(message: str, products: list[dict], current: dict, pending: str | None, today: str,
            history: list[str]) -> dict:
    catalogue = "\n".join(f"- {p['name']}: options {json.dumps(p['options'])}" for p in products)
    prompt = f"""You extract printing-order specifications for a print shop. Today is {today}.
Products offered and allowed option values:
{catalogue}

Specifications collected so far: {json.dumps(current)}
The assistant last asked about: {pending or 'nothing yet'}
Recent conversation:
{chr(10).join(history[-6:])}

New customer message: \"\"\"{message}\"\"\"

Rules:
- Only fill fields the customer actually stated in the NEW message (or clearly answered for the last question). Use null otherwise. Never guess.
- Use the exact option strings above where possible. design is "Customer File" or "Design Service".
- deadline_date must be ISO YYYY-MM-DD computed from today; deadline_text is the customer's wording.
- If the message contradicts itself (e.g. single and double sided), describe it in contradictions.
- wants_to_confirm is true only if the customer is clearly accepting a quotation."""
    return json.loads(_call(prompt, EXTRACT_SCHEMA))


def phrase_question(product: str | None, field: str, template: str, collected: dict) -> str:
    prompt = f"""You are a friendly assistant for an Indian print shop. Ask the customer ONE short follow-up
question to collect '{field}' for their {product or 'printing'} order. Base it on this template and keep any
listed options exactly: "{template}". Already collected: {json.dumps(collected)}.
Reply with only the question, max 30 words, no prices."""
    text = _call(prompt, temperature=0.4).strip().strip('"')
    if not text or len(text) > 300:
        raise LLMError("bad question")
    return text
