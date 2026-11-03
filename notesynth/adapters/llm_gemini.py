"""
The only file that knows which LLM provider is in use (IR section 2.3.5.2).
Swap providers by writing another adapter with the same synthesise() shape.
"""
import json

from google import genai
from google.genai import types

from ..config import GEMINI_API_KEY, GEMINI_MODEL

from .common import PROMPT, SCHEMA, clean_claims, listing


class GeminiAdapter:
    provider = "gemini"

    def __init__(self, model: str = GEMINI_MODEL):
        if not GEMINI_API_KEY:
            raise RuntimeError("GEMINI_API_KEY is empty - add it to .env")
        self.model = model
        self.client = genai.Client(api_key=GEMINI_API_KEY)

    def synthesise(self, topic: str, units: dict[int, str]) -> list[dict]:
        try:
            resp = self.client.models.generate_content(
                model=self.model,
                contents=PROMPT.format(topic=topic, units=listing(units)),
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=SCHEMA,
                    temperature=0.2,
                ),
            )
        except Exception as e:
            if "not found" in str(e).lower() or "404" in str(e):
                raise RuntimeError(
                    f"Model '{self.model}' is not available to your key. Run\n"
                    "  python spikes/spike_02b_ocr_bakeoff.py --list-models\n"
                    "and set GEMINI_MODEL=<one of those> in .env"
                ) from e
            raise

        return clean_claims(json.loads(resp.text).get("claims", []), units)
