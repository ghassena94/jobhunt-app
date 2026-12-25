"""Opening another job resets everything the drawer keeps about the job before (`drawer.js`): a warning, an error or
a language worked out for one job never shows on another. Checked on the source: every key a view stores on `ctx` is
in the reset of `openLead`, unless it is the drawer's own or is recomputed on every render."""
import re
from pathlib import Path

JS = Path(__file__).resolve().parents[1] / "jobhunt" / "web" / "js"
NOT_PER_JOB = {"leadId", "tab", "detail", "openPanel", "cvLanguageViewLabel"}   # set by openLead itself / each render


def stored_keys() -> set[str]:
    keys = set()
    for f in JS.rglob("*.js"):
        src = f.read_text()
        keys |= set(re.findall(r"\bctx\.([A-Za-z]+)\s*(?:=(?!=)|\?\?=|\|\|=)", src))
        for block in re.findall(r"Object\.assign\(ctx,\s*\{(.*?)\}\s*\)", src, re.S):
            keys |= set(re.findall(r"\b([A-Za-z]+)\s*:", block))
        keys |= set(re.findall(r"(?:languageNote|commentChanged)\(ctx,\s*'([A-Za-z]+)'", src))
    return keys


def test_opening_another_job_resets_every_key_a_view_keeps():
    src = (JS / "drawer.js").read_text()
    reset = re.search(r"Object\.assign\(ctx,\s*\{\s*leadId: lead\.id,(.*?)\}\);", src, re.S).group(1)
    reset_keys = set(re.findall(r"\b([A-Za-z]+)\s*:", reset))
    assert {"letterLanguageView", "cvLanguageView", "cvPrepError", "lastBody"} <= reset_keys
    assert stored_keys() - NOT_PER_JOB - reset_keys == set()
