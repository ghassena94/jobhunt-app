"""Posting — the text of a job ad: fetched from the job link when the site allows it, and checked
for the things that rule a job out for a working student (DESIGN §3.14, §4.4, §7).

A package since T47 (REVIEW STD-7); this file is its interface — callers import from `jobhunt.posting`:
`fetch` (the SSRF-guarded request, which links of a lead to try), `extract` (page → text and the
site's structured fields), `check` (the working-student check), `facts` (hours, pay, start, deadline),
`store` (a Posting is stored with its check and its facts).
"""
from .check import MAX_HOURS, WsCheck, working_student_check
from .extract import MIN_CHARS, extract_posting, html_to_text, pdf_to_text
from .facts import posting_facts
from .fetch import (FetchingOff, HEADERS, MAX_BYTES, MAX_LINKS, MAX_REDIRECTS, NEVER_FETCH, TIMEOUT, PostingBlocked, PostingError,
                    Page, PostingText, PostingTooLarge, candidate_links, fetch_for_lead, fetch_outlook, fetch_page, fetch_posting)
from .store import backfill_facts, hand_over, save_posting

__all__ = ["FetchingOff", "HEADERS", "MAX_BYTES", "MAX_HOURS", "MAX_LINKS", "MAX_REDIRECTS", "MIN_CHARS", "NEVER_FETCH", "TIMEOUT",
           "Page", "PostingBlocked", "PostingError", "PostingText", "PostingTooLarge", "WsCheck", "backfill_facts", "candidate_links",
           "extract_posting", "fetch_for_lead", "fetch_outlook", "fetch_page", "fetch_posting", "hand_over", "html_to_text", "pdf_to_text", "posting_facts",
           "save_posting", "working_student_check"]
