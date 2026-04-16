"""
vision_verifier.py -- F&B AI Analyzer V2
Real image content verification using Llama 4 Scout (multimodal) on Groq.
Same GROQ_API_KEY. No new API provider. No added cost.

HOW IT WORKS:
  1. We fetch the image ourselves (requests library) -> base64 encode it
  2. Pass the base64 data-URI to Llama 4 Scout via the Groq API
  This bypasses Groq's inability to access external URLs directly.

Verdict options:
  SUPPORTS_COMPLAINT  -- image clearly shows the complained problem
  IRRELEVANT          -- image is unrelated to the complaint
  UNCLEAR             -- image is blurry, too dark, or ambiguous
  NO_IMAGE            -- no URL provided
  UNVERIFIABLE        -- URL broken, expired, or image could not be loaded
"""

import base64
import json
import os
import re

import requests
from groq import Groq
from dotenv import load_dotenv

load_dotenv()
_client = Groq(api_key=os.getenv("GROQ_API_KEY"))

VISION_MODEL = "meta-llama/llama-4-scout-17b-16e-instruct"

# Maps verdict -> confidence modifier used by the deterministic policy layer
VERDICT_CONFIDENCE = {
    "SUPPORTS_COMPLAINT": "HIGH",
    "UNCLEAR":            "MEDIUM",
    "NO_IMAGE":           "NONE",
    "IRRELEVANT":         "NONE",
    "UNVERIFIABLE":       "LOW",
}

_VISION_PROMPT = """\
You are an evidence verification specialist for a food delivery refund system.

A customer filed this complaint:
"{complaint}"

Examine the image carefully and decide whether it supports this complaint.

Return ONLY valid JSON -- no markdown, no explanation outside the JSON:
{{
    "verdict": "SUPPORTS_COMPLAINT" | "IRRELEVANT" | "UNCLEAR" | "UNVERIFIABLE",
    "evidence_quality": "HIGH" | "MEDIUM" | "LOW",
    "vision_reasoning": "<one sentence: what you see and why it does/does not support the complaint>"
}}

Verdict definitions:
- SUPPORTS_COMPLAINT : Image clearly shows the problem described (burnt food, wrong/missing item, damage, contamination, spill, etc.)
- IRRELEVANT         : Image is unrelated -- shows something with nothing to do with the complaint (e.g. random animal photo, unrelated scene)
- UNCLEAR            : Image exists but is too blurry, dark, cropped, or ambiguous to assess
- UNVERIFIABLE       : You cannot see or interpret the image at all\
"""


def _fetch_as_base64(url: str, timeout: int = 12) -> tuple[str, str] | None:
    """
    Download the image at `url` and return (base64_string, mime_type).
    Returns None if the download fails or content is not an image.
    Retries once with backoff on rate-limit (429) or temporary server errors.
    """
    import time
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
        "Accept": "image/webp,image/apng,image/*,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://www.google.com/",
    }
    for attempt in range(3):
        try:
            resp = requests.get(url, headers=headers, timeout=timeout)
            if resp.status_code in (429, 503):
                # Rate-limited - wait and retry
                wait = (attempt + 1) * 2  # 2s, 4s, 6s
                time.sleep(wait)
                continue
            resp.raise_for_status()
            content_type = resp.headers.get("Content-Type", "image/jpeg")
            mime = content_type.split(";")[0].strip()
            if not mime.startswith("image/"):
                mime = "image/jpeg"
            b64 = base64.b64encode(resp.content).decode("utf-8")
            return b64, mime
        except requests.exceptions.RequestException:
            if attempt == 2:
                return None
            time.sleep(1)
    return None


def verify_image(image_url: str | None, complaint_text: str) -> dict:
    """
    Verify whether an image actually supports a customer complaint.

    Args:
        image_url:      HTTP(S) URL of the customer-provided image (or None / empty).
        complaint_text: The raw complaint text for context.

    Returns:
        {
            "verdict":             str,  # one of the 5 verdict constants
            "evidence_quality":    str,  # "HIGH" | "MEDIUM" | "LOW" | "N/A"
            "vision_reasoning":    str,  # human-readable explanation
            "confidence_modifier": str   # "HIGH" | "MEDIUM" | "LOW" | "NONE"
        }
    """
    # -- No image provided --------------------------------------------------
    if not image_url or not str(image_url).strip().startswith("http"):
        return {
            "verdict": "NO_IMAGE",
            "evidence_quality": "N/A",
            "vision_reasoning": "No image URL provided by the customer.",
            "confidence_modifier": "NONE",
        }

    # -- Download image and convert to base64 --------------------------------
    fetch_result = _fetch_as_base64(str(image_url).strip())
    if fetch_result is None:
        return {
            "verdict": "UNVERIFIABLE",
            "evidence_quality": "LOW",
            "vision_reasoning": "Image URL could not be loaded or is broken.",
            "confidence_modifier": "LOW",
        }

    b64_data, mime_type = fetch_result
    data_uri = "data:{};base64,{}".format(mime_type, b64_data)

    # -- Call Llama 4 Scout with base64 image --------------------------------
    try:
        response = _client.chat.completions.create(
            model=VISION_MODEL,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": _VISION_PROMPT.format(complaint=complaint_text),
                        },
                        {
                            "type": "image_url",
                            "image_url": {"url": data_uri},
                        },
                    ],
                }
            ],
            temperature=0,
            max_tokens=256,
        )

        raw = response.choices[0].message.content.strip()

        # Strip markdown code fences if the model wraps in ```json ... ```
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
            raw = raw.strip()

        # Sometimes the model returns text with JSON embedded -- extract it
        if not raw.startswith("{"):
            match = re.search(r"\{.*\}", raw, re.DOTALL)
            if match:
                raw = match.group(0)

        result = json.loads(raw)

        verdict = str(result.get("verdict", "UNVERIFIABLE")).upper().strip()
        if verdict not in VERDICT_CONFIDENCE:
            verdict = "UNVERIFIABLE"

        return {
            "verdict": verdict,
            "evidence_quality": result.get("evidence_quality", "LOW"),
            "vision_reasoning": result.get(
                "vision_reasoning",
                "Vision model returned an unrecognised response."
            ),
            "confidence_modifier": VERDICT_CONFIDENCE[verdict],
        }

    except json.JSONDecodeError as exc:
        return {
            "verdict": "UNVERIFIABLE",
            "evidence_quality": "LOW",
            "vision_reasoning": "Vision model response could not be parsed: " + str(exc)[:80],
            "confidence_modifier": "LOW",
        }
    except Exception as exc:
        return {
            "verdict": "UNVERIFIABLE",
            "evidence_quality": "LOW",
            "vision_reasoning": "Vision API error: " + str(exc)[:120],
            "confidence_modifier": "LOW",
        }
