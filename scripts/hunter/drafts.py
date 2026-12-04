import re

from hunter.factcheck import Problem

def _problem(severity: str, code: str, message: str) -> Problem:
    return Problem(place=code, problem=message, fix="", severity=severity)


STOCK_PHRASES = [
    "i am thrilled to apply", "i believe i would be a great fit",
    "i look forward to hearing from you", "passionate", "dynamic team",
    "excited to apply", "perfect fit", "team player",
    "з великим задоволенням подаю", "з нетерпінням чекаю", "динамічн", "командний гравець", "ідеально підходжу", "із задоволенням приєднаюся до вашої команди",
]
FAN_PHRASES = ["dream company", "huge fan", "always admired", "grew up playing", "love your games", "компанія мрії", "мрію працювати", "завжди захоплювався", "великий шанувальник", "обожнюю ваші ігри"]
PLACEHOLDERS = ("[", "{", "<", "TODO", "XXX")


def sentences(text: str) -> list[str]:
    t = re.sub(r"\b(e\.g|i\.e)\.", lambda m: m.group(0).replace(".", "\0"), text)
    parts = re.split(r"(?<=[.!?])\s+", t.strip())
    return [p.replace("\0", ".") for p in parts if p]


def check_shape(text, role, company, posting_title, min_sentences=5, max_sentences=7):
    out = []
    n = len(sentences(text))
    if not min_sentences <= n <= max_sentences:
        out.append(_problem("block", "sentence_count", f"{n} sentences, need {min_sentences}-{max_sentences}"))
    low = text.lower()
    if role.lower() not in low:
        out.append(_problem("block", "role_missing", f"role '{role}' not named"))
    if company.lower() not in low:
        out.append(_problem("block", "company_missing", f"company '{company}' not named"))
    for ph in STOCK_PHRASES:
        if ph in low:
            out.append(_problem("block", "stock_phrase", ph))
    for ph in FAN_PHRASES:
        if ph in low:
            out.append(_problem("block", "fan_phrase", ph))
    for ph in PLACEHOLDERS:
        if ph in text:
            out.append(_problem("block", "placeholder", ph))
    if role.lower() not in posting_title.lower():
        out.append(_problem("note", "role_translated", f"role '{role}' differs from posting title '{posting_title}'"))
    return out
