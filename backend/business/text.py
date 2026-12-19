import re
import unicodedata
from dataclasses import dataclass

ARABIC_DIACRITICS = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED]")
TIMESTAMP_RE = re.compile(r"(?:(?P<h>\d{1,2}):)?(?P<m>\d{1,2}):(?P<s>\d{2})")
TOKEN_RE = re.compile(r"[\w+#./-]+", re.UNICODE)
STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "do",
    "does",
    "for",
    "how",
    "i",
    "in",
    "is",
    "of",
    "or",
    "the",
    "to",
    "what",
    "why",
    "with",
    "هل",
    "او",
    "اي",
    "في",
    "ما",
    "ماذا",
    "من",
    "هو",
    "هي",
    "كيف",
    "ليش",
    "لماذا",
    "مع",
}


@dataclass
class ParsedInterval:
    question: str
    start_seconds: int
    end_seconds: int | None = None


def normalize_text(value: str) -> str:
    text = unicodedata.normalize("NFKC", value)
    text = ARABIC_DIACRITICS.sub("", text)
    text = text.replace("ـ", "")
    text = (
        text.replace("أ", "ا")
        .replace("إ", "ا")
        .replace("آ", "ا")
        .replace("ى", "ي")
        .replace("ؤ", "و")
        .replace("ئ", "ي")
    )
    text = re.sub(r"[^\w\s+#./-]", " ", text, flags=re.UNICODE)
    text = re.sub(r"\s+", " ", text).strip().lower()
    return text


def extract_meaningful_tokens(value: str) -> list[str]:
    normalized = normalize_text(value)
    tokens: list[str] = []
    seen: set[str] = set()
    for token in TOKEN_RE.findall(normalized):
        if token in STOPWORDS or len(token) < 2:
            continue
        if token not in seen:
            tokens.append(token)
            seen.add(token)
    return tokens


def parse_timestamp_to_seconds(value: str) -> int:
    match = TIMESTAMP_RE.search(value)
    if not match:
        raise ValueError(f"No timestamp found in {value!r}")
    hours = int(match.group("h") or 0)
    minutes = int(match.group("m"))
    seconds = int(match.group("s"))
    return hours * 3600 + minutes * 60 + seconds


def seconds_to_timestamp(seconds: int | None) -> str:
    if seconds is None:
        return "end"
    hours, remainder = divmod(seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def parse_description_intervals(description: str) -> list[ParsedInterval]:
    parsed: list[ParsedInterval] = []
    for raw_line in description.splitlines():
        line = raw_line.strip()
        match = TIMESTAMP_RE.search(line)
        if not line or not match:
            continue

        start = parse_timestamp_to_seconds(match.group(0))
        question = (line[: match.start()] + " " + line[match.end() :]).strip(" -–—:|")
        question = re.sub(r"\s+", " ", question).strip()
        if question:
            parsed.append(ParsedInterval(question=question, start_seconds=start))

    parsed.sort(key=lambda item: item.start_seconds)
    unique: list[ParsedInterval] = []
    seen_starts: set[int] = set()
    for item in parsed:
        if item.start_seconds not in seen_starts:
            seen_starts.add(item.start_seconds)
            unique.append(item)

    for idx, item in enumerate(unique[:-1]):
        item.end_seconds = max(unique[idx + 1].start_seconds - 1, item.start_seconds)
    return unique
