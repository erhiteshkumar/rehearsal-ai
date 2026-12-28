"""Check generated customer claims against case data before synthesis."""
import re
import unicodedata

from contracts.scenario import ID_END, ORDER_ID, RUPEE_NUMBER, Scenario, fact_tokens
from sarvam_adapters.translate import SarvamError

# Match the supported numeric formats even when speech uses a currency suffix.
_UNIT = (r"(?:INR|Rs\.?|rupees?|रुपय[\u0900-\u097f]*|रुपए|रूपये|रु\.?"
         r"|ரூபா[\u0b80-\u0bff]*|రూపాయ[\u0c00-\u0c7f]*|টাকা[\u0980-\u09ff]*"
         r"|રૂપિય[\u0a80-\u0aff]*|ರೂಪಾಯ[\u0c80-\u0cff]*|ਰੁਪ[\u0a00-\u0a7f]*|രൂപ[\u0d00-\u0d7f]*|ଟଙ୍କା[\u0b00-\u0b7f]*)")
_AMOUNT = re.compile(
    rf"(?:₹|(?<!\w){_UNIT})\s*(?P<prefix>{RUPEE_NUMBER})"
    rf"|(?<![\w.,-])(?P<suffix>{RUPEE_NUMBER})\s*{_UNIT}(?!\w)", re.I,
)
# Reject unparsed currency claims, malformed identifiers and other long numbers.
# Short times such as "5 बजे" are legitimate in this exercise.
_UNPARSED = re.compile(
    rf"₹|(?<!\w){_UNIT}(?!\w)|[A-Za-z]+[-‐‑–—]\d|(?<!\w)RH\s*\d|\d{{3}}",
    re.I,
)


def restore_order_id(scenario: Scenario, text: str) -> str:
    """Rewrite forms such as "RH2048" or "RH 2048" as the real ID. Other IDs are left alone."""
    for fact in scenario.facts:
        if fact.id == "order_id":
            letters, digits = fact.value.split("-")
            text = re.sub(
                rf"(?<![\w-]){re.escape(letters)}[\s‐‑–—-]*{re.escape(digits)}{ID_END}",
                fact.value, text, flags=re.IGNORECASE,
            )
    return text


def check_facts(scenario: Scenario, reply: str, text: str) -> None:
    facts = {f.id: f.value for f in scenario.facts if not f.agent_only}
    if not facts.keys() & {"order_id", "order_value"}:
        return  # Nothing exact to protect, and years or tool versions are normal in an interview.
    expected_id = facts.get("order_id")
    expected_amount = fact_tokens("order_value", facts.get("order_value", ""))
    text = unicodedata.normalize("NFKC", text)

    # A correction must explicitly negate an ID from this reply and immediately
    # supply the canonical ID. Never whitelist the whole conversation.
    if expected_id:
        for candidate in ORDER_ID.findall(reply):
            if candidate != expected_id:
                text = re.sub(
                    rf"(?<![\w-]){re.escape(candidate)}\s+नहीं[,।]?\s+"
                    rf"{re.escape(expected_id)}(?![\w-])",
                    expected_id, text,
                )

    def remove_amount(match: re.Match) -> str:
        value = match["prefix"] or match["suffix"]
        if fact_tokens("order_value", "₹" + value) != expected_amount:
            raise SarvamError("105B reply changed a case fact.")
        return " "

    remaining = _AMOUNT.sub(remove_amount, text)
    if any(token != expected_id for token in ORDER_ID.findall(remaining)):
        raise SarvamError("105B reply changed a case fact.")
    if _UNPARSED.search(ORDER_ID.sub(" ", remaining)):
        raise SarvamError("105B reply contains an unverified amount or ID.")
