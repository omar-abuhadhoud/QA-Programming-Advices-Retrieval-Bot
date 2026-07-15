import re
from dataclasses import dataclass

from app.core.config import settings
from app.services.retrieval import RankedInterval
from app.services.text import normalize_text

ARABIC_LETTERS_RE = re.compile(r"[\u0621-\u064A]")
LATIN_LETTERS_RE = re.compile(r"[a-z]")
WORD_RE = re.compile(r"[\w+#./-]+", re.UNICODE)

GREETING_WORDS = {
    "hi",
    "hello",
    "hey",
    "thanks",
    "thank",
    "مرحبا",
    "اهلا",
    "اهلين",
    "سلام",
    "شكرا",
    "يعطيك",
}

GREETING_RESPONSE = "أهلا! أرسل سؤالك البرمجي وسأبحث لك عن أقرب مقاطع مناسبة."
UNCLEAR_RESPONSE = "لم أفهم السؤال بوضوح. أرسل سؤالا برمجيا محددا لأبحث لك عن أفضل المقاطع."
UNRELATED_RESPONSE = "أستطيع مساعدتك في الأسئلة البرمجية وأسئلة الكورسات التقنية فقط."
NO_MATCH_RESPONSE = "لم أجد نتيجة قريبة بما يكفي. جرّب صياغة السؤال بشكل أوضح أو أكثر تحديدا."


@dataclass(frozen=True)
class QueryGuardResult:
    should_retrieve: bool
    message: str | None = None


def check_query_before_retrieval(question: str) -> QueryGuardResult:
    normalized = normalize_text(question)
    if not normalized:
        return QueryGuardResult(False, UNCLEAR_RESPONSE)

    words = WORD_RE.findall(normalized)
    if _is_greeting(words):
        return QueryGuardResult(False, GREETING_RESPONSE)

    if _looks_like_gibberish(normalized, words):
        return QueryGuardResult(False, UNCLEAR_RESPONSE)

    return QueryGuardResult(True)


def low_confidence_message(ranked: list[RankedInterval]) -> str | None:
    if not ranked:
        return NO_MATCH_RESPONSE

    top = ranked[0]
    if settings.reranker_provider != "none":
        if top.final_score >= settings.reranker_score_threshold:
            return None
        return NO_MATCH_RESPONSE

    has_semantic_match = top.semantic_score >= 0.25
    has_keyword_match = top.keyword_score >= 0.12
    if not has_semantic_match and not has_keyword_match:
        return NO_MATCH_RESPONSE

    return None


def _is_greeting(words: list[str]) -> bool:
    if not words or len(words) > 3:
        return False
    return any(word in GREETING_WORDS for word in words)


def _looks_like_gibberish(normalized: str, words: list[str]) -> bool:
    letters = ARABIC_LETTERS_RE.findall(normalized) + LATIN_LETTERS_RE.findall(normalized)
    if len(letters) < 2:
        return True

    if re.search(r"(.)\1{4,}", normalized):
        return True

    long_words = [word for word in words if len(word) >= 12]
    if long_words and not any(ARABIC_LETTERS_RE.search(word) for word in long_words):
        for word in long_words:
            vowels = sum(1 for char in word if char in "aeiou")
            if vowels == 0 or vowels / len(word) < 0.15:
                return True

    return False
