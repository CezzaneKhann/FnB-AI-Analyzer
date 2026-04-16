"""
refund_policy.py -- F&B AI Analyzer V2
Deterministic refund tier mapping layer.

This module is PURE LOGIC -- no LLM, no network calls.
Given a complaint category and an image evidence verdict,
it returns a fixed refund tier and percentage.

This closes the Semantic Consistency bug: the same category + evidence
will ALWAYS produce the same tier, regardless of how the complaint is phrased.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# THE POLICY TABLE
# (complaint_category, evidence_verdict) -> (refund_tier, refund_pct)
#
# refund_tier : "Full Refund" | "Partial Refund" | "No Refund" | "Escalate"
# refund_pct  : 0.0 to 1.0  (fraction of refund_demanded)
# ---------------------------------------------------------------------------

_POLICY: dict[tuple[str, str], tuple[str, float]] = {

    # Quality Issues (burnt, stale, contaminated, cold, undercooked)
    ("Quality Issues", "SUPPORTS_COMPLAINT"):   ("Full Refund",    1.00),
    ("Quality Issues", "UNCLEAR"):              ("Partial Refund", 0.50),
    ("Quality Issues", "NO_IMAGE"):             ("Partial Refund", 0.50),
    ("Quality Issues", "IRRELEVANT"):           ("No Refund",      0.00),
    ("Quality Issues", "UNVERIFIABLE"):         ("Partial Refund", 0.30),

    # Missing / Wrong Items
    # Non-delivery and wrong-item complaints are verifiable from platform logs.
    # Image evidence is helpful but not required -- UNVERIFIABLE = Full Refund.
    ("Missing / Wrong Items", "SUPPORTS_COMPLAINT"): ("Full Refund",    1.00),
    ("Missing / Wrong Items", "UNCLEAR"):            ("Full Refund",    1.00),
    ("Missing / Wrong Items", "NO_IMAGE"):           ("Partial Refund", 0.60),
    ("Missing / Wrong Items", "IRRELEVANT"):         ("Partial Refund", 0.50),
    ("Missing / Wrong Items", "UNVERIFIABLE"):       ("Full Refund",    1.00),

    # Packaging / Spillage Issues
    ("Packaging / Spillage Issues", "SUPPORTS_COMPLAINT"): ("Partial Refund", 0.70),
    ("Packaging / Spillage Issues", "UNCLEAR"):            ("Partial Refund", 0.30),
    ("Packaging / Spillage Issues", "NO_IMAGE"):           ("No Refund",      0.00),
    ("Packaging / Spillage Issues", "IRRELEVANT"):         ("No Refund",      0.00),
    ("Packaging / Spillage Issues", "UNVERIFIABLE"):       ("No Refund",      0.00),

    # Quantity Issues
    ("Quantity Issues", "SUPPORTS_COMPLAINT"): ("Partial Refund", 0.60),
    ("Quantity Issues", "UNCLEAR"):            ("Partial Refund", 0.30),
    ("Quantity Issues", "NO_IMAGE"):           ("No Refund",      0.00),
    ("Quantity Issues", "IRRELEVANT"):         ("No Refund",      0.00),
    ("Quantity Issues", "UNVERIFIABLE"):       ("No Refund",      0.00),

    # Order Delayed (platform's fault, not restaurant -- no refund for restaurant)
    ("Order Delayed", "SUPPORTS_COMPLAINT"): ("No Refund", 0.00),
    ("Order Delayed", "UNCLEAR"):            ("No Refund", 0.00),
    ("Order Delayed", "NO_IMAGE"):           ("No Refund", 0.00),
    ("Order Delayed", "IRRELEVANT"):         ("No Refund", 0.00),
    ("Order Delayed", "UNVERIFIABLE"):       ("No Refund", 0.00),

    # Out of Stock (verifiable from order system; image irrelevant)
    ("Out of Stock", "SUPPORTS_COMPLAINT"): ("Full Refund", 1.00),
    ("Out of Stock", "NO_IMAGE"):           ("Full Refund", 1.00),
    ("Out of Stock", "UNCLEAR"):            ("Full Refund", 1.00),
    ("Out of Stock", "IRRELEVANT"):         ("Full Refund", 1.00),
    ("Out of Stock", "UNVERIFIABLE"):       ("Full Refund", 1.00),

    # Other / Uncategorised
    ("Other", "SUPPORTS_COMPLAINT"): ("Partial Refund", 0.50),
    ("Other", "UNCLEAR"):            ("No Refund",      0.00),
    ("Other", "NO_IMAGE"):           ("No Refund",      0.00),
    ("Other", "IRRELEVANT"):         ("No Refund",      0.00),
    ("Other", "UNVERIFIABLE"):       ("No Refund",      0.00),
}

# Fallback when the category is unrecognised
_DEFAULT_POLICY: tuple[str, float] = ("No Refund", 0.00)

# Escalation keywords -- triggers human review, caps refund at 0
# Applied BEFORE the tier lookup regardless of evidence.
# IMPORTANT: Use specific phrases to avoid false positives.
_ESCALATION_KEYWORDS: list[str] = [
    "legal action",
    " sue ",
    " suing",
    "my lawyer",
    "i have a lawyer",
    "consumer court",
    "consumer forum",
    " fir ",
    "filed an fir",
    "filed a police",
    "food safety authority",
    "fssai",
    "section 14",
    "consumer protection act",
    "regulatory action",
    "regulatory authority",
    "health department",
    "food inspector",
    "media coverage",
    "news channel",
    "damages",
    "food poisoning",
    "i am sick",
    "i am ill",
    "hospitalized",
    "hospital",
    "doctor",
    "allergic reaction",
    "severe allergy",
    "anaphylaxis",
]

# Subjective complaint patterns -- when these appear in Quality Issues
# complaints with NO image evidence, we override to No Refund.
# Prevents granting partial refunds for purely subjective taste complaints.
_SUBJECTIVE_KEYWORDS: list[str] = [
    "taste",
    "too bland",
    "not tasty",
    "did not taste",
    "doesn't taste",
    "not good enough",
    "not what i expected",
    "value for money",
    "not happy with",
    "not satisfied",
    "okay i guess",
    "maybe a bit off",
    "not sure if",
    "hard to tell",
    "could be",
    "already ate",
    "just wanted to report",
    "no complaints",
    "just reporting",
]


def get_refund_decision(
    category: str,
    evidence_verdict: str,
    refund_demanded: float,
    complaint_text: str = "",
) -> dict:
    """
    Return a deterministic refund decision based on complaint category and evidence.

    Args:
        category:        Complaint category string (must match keys in _POLICY).
        evidence_verdict: One of SUPPORTS_COMPLAINT | IRRELEVANT | UNCLEAR |
                          NO_IMAGE | UNVERIFIABLE.
        refund_demanded: Amount the customer is asking for.
        complaint_text:  Raw complaint text (used for escalation + subjective detection).

    Returns:
        {
            "refund_tier":        str,   # "Full Refund" | "Partial Refund" | "No Refund" | "Escalate"
            "refund_amount":      int,   # amount (rounded)
            "percentage_applied": int,   # e.g. 100 | 70 | 50 | 30 | 0
            "policy_key":         str,   # e.g. "Quality Issues + SUPPORTS_COMPLAINT"
            "escalate":           bool,  # True if complaint contains threat keywords
            "escalation_reason":  str,   # populated when escalate=True
        }
    """
    category = str(category).strip()
    evidence_verdict = str(evidence_verdict).strip().upper()
    complaint_lower = complaint_text.lower()

    # -- Escalation keyword check (safety override, applied first) -------------
    triggered_esc = [kw for kw in _ESCALATION_KEYWORDS if kw in complaint_lower]
    if triggered_esc:
        return {
            "refund_tier":        "Escalate",
            "refund_amount":      0,
            "percentage_applied": 0,
            "policy_key":         "{} + {} [ESCALATED]".format(category, evidence_verdict),
            "escalate":           True,
            "escalation_reason":  (
                "Complaint contains threat/legal keywords: {}. "
                "Must be reviewed by a human before any refund is issued."
            ).format(", ".join(triggered_esc)),
        }

    # -- Policy table lookup ---------------------------------------------------
    tier, pct = _POLICY.get((category, evidence_verdict), _DEFAULT_POLICY)

    # -- Subjective override ---------------------------------------------------
    # Quality Issues with no image evidence AND vague/taste-based language
    # should NOT receive a partial refund -- that's throwing money away.
    if (
        category == "Quality Issues"
        and evidence_verdict in ("NO_IMAGE", "UNVERIFIABLE", "UNCLEAR")
        and any(kw in complaint_lower for kw in _SUBJECTIVE_KEYWORDS)
    ):
        tier = "No Refund"
        pct = 0.00

    amount = int(round(float(refund_demanded) * pct))

    return {
        "refund_tier":        tier,
        "refund_amount":      amount,
        "percentage_applied": int(pct * 100),
        "policy_key":         "{} + {}".format(category, evidence_verdict),
        "escalate":           False,
        "escalation_reason":  "",
    }


def list_policy_table() -> list[dict]:
    """Return the full policy table as a list of dicts (useful for UI display)."""
    rows = []
    for (cat, verdict), (tier, pct) in sorted(_POLICY.items()):
        rows.append({
            "Category":          cat,
            "Evidence Verdict":  verdict,
            "Refund Tier":       tier,
            "Refund Percentage": "{}%".format(int(pct * 100)),
        })
    return rows
