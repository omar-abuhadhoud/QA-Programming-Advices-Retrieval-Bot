from backend.business.text import (
    extract_meaningful_tokens,
    normalize_text,
    parse_description_intervals,
    parse_timestamp_to_seconds,
    seconds_to_timestamp,
)


def test_normalize_text_preserves_programming_terms() -> None:
    value = normalize_text("ما هو الـ Dependency Injection في C# و ASP.NET Core؟")

    assert "dependency injection" in value
    assert "c#" in value
    assert "asp.net core" in value


def test_extract_meaningful_tokens_removes_stopwords() -> None:
    assert extract_meaningful_tokens("ما هي خارطة الويب") == ["خارطة", "الويب"]
    assert extract_meaningful_tokens("What is Dependency Injection in C#?") == [
        "dependency",
        "injection",
        "c#",
    ]


def test_parse_timestamp_to_seconds() -> None:
    assert parse_timestamp_to_seconds("01:02:03") == 3723
    assert parse_timestamp_to_seconds("12:34") == 754


def test_seconds_to_timestamp() -> None:
    assert seconds_to_timestamp(754) == "12:34"
    assert seconds_to_timestamp(3723) == "1:02:03"
    assert seconds_to_timestamp(None) == "end"


def test_parse_description_intervals_sets_end_times() -> None:
    description = """
    00:10 ما هو Dependency Injection؟
    01:20 - Repository Pattern
    1:02:03 Docker مع PostgreSQL
    """

    intervals = parse_description_intervals(description)

    assert [item.start_seconds for item in intervals] == [10, 80, 3723]
    assert intervals[0].end_seconds == 79
    assert intervals[1].end_seconds == 3722
    assert intervals[2].end_seconds is None
    assert intervals[0].question == "ما هو Dependency Injection؟"
