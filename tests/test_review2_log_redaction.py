"""Independent review 2 — the log redaction masked a key in a record's message but not in the
traceback that `log.exception` prints under it: an exception whose text holds the key (an HTTP
library quoting a header, a subprocess error quoting its environment) put it into the log. S8."""
import io
import logging

from jobhunt.config import install_log_redaction

KEY = "sk-ant-api03-AAAABBBBCCCCDDDDEEEE"


def logged(emit) -> str:
    install_log_redaction()
    out = io.StringIO()
    handler = logging.StreamHandler(out)
    handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
    log = logging.getLogger("jobhunt.review2")
    log.addHandler(handler)
    try:
        emit(log)
    finally:
        log.removeHandler(handler)
    return out.getvalue()


def test_a_key_in_the_text_of_a_logged_exception_is_masked():
    def emit(log):
        try:
            raise RuntimeError(f"401 for header x-api-key: {KEY}")
        except RuntimeError:
            log.exception("CV run %s crashed", 7)

    text = logged(emit)
    assert "CV run 7 crashed" in text and "Traceback" in text and "RuntimeError: 401 for header x-api-key: sk-ant-***" in text
    assert KEY not in text and "AAAABBBB" not in text


def test_a_key_in_the_cause_of_a_logged_exception_and_in_stack_info_is_masked():
    def emit(log):
        try:
            try:
                raise ValueError(f"bad key {KEY}")
            except ValueError as inner:
                raise RuntimeError("request failed") from inner
        except RuntimeError as exc:
            log.error("failed", exc_info=exc)
        secret = KEY                                # a local the stack line below does not print, but the message does
        log.warning("where am I (%s)", secret, stack_info=True)

    text = logged(emit)
    assert "ValueError: bad key sk-ant-***" in text and "Stack (most recent call last)" in text
    assert "AAAABBBB" not in text


def test_a_traceback_without_a_key_is_printed_as_it_is():
    def emit(log):
        try:
            raise KeyError("missing")
        except KeyError:
            log.exception("lookup failed")

    text = logged(emit)
    assert "KeyError: 'missing'" in text and "sk-ant" not in text
