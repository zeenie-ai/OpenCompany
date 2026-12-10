"""A failure's text in a log line is an excerpt.

A node's error can hold a whole response body. An agent that fetched a page
behind a bot challenge got the challenge page back as the error, and the
framework's failure lines printed all of it, twice per request.
"""

from services.plugin.base import LOG_FAILURE_MAX_CHARS, log_excerpt


def test_a_text_that_fits_is_logged_whole():
    assert log_excerpt("HTTP 404: {'error': 'unknown city'}") == "HTTP 404: {'error': 'unknown city'}"


def test_a_long_text_is_cut_and_its_length_is_said():
    text = "x" * (LOG_FAILURE_MAX_CHARS * 100)

    excerpt = log_excerpt(text)

    assert excerpt.startswith(text[:LOG_FAILURE_MAX_CHARS])
    assert excerpt.endswith(f"({len(text):,} characters)")
    assert len(excerpt) < LOG_FAILURE_MAX_CHARS * 2


def test_an_exception_is_logged_by_its_message():
    assert log_excerpt(ValueError("bad input")) == "bad input"
