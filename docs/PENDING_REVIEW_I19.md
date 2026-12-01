# Pending: Opus review of iteration 19 (not yet fixed — Fable paused 30 Nov 2026)

Input for the next engineering round (T185+). Source: independent Opus review, 103 public GETs, none to LinkedIn.

## Security / citizenship (most severe first)
1. **LinkedIn block bypass with Unicode dots** (`linkedin。com` U+3002, `linkedin．com` U+FF0E): `never_fetched` (posting/fetch.py:61-65) checks the raw hostname; httpx IDNA-normalises to linkedin.com; `VettedBackend.connect_tcp` (fetch.py:130) does not re-check. Also `careers.pickable` (careers.py:376-392), `candidate_links` (fetch.py:265-283), redirect targets. Fix: decide on `httpx.URL(u).host` everywhere + re-check in `connect_tcp`. Add `lnkd.in`, `linkedin.cn` to NEVER_FETCH.
2. **join.com reader broken live**: `careers._join` (careers.py:184-199) expects `__NEXT_DATA__`; site now serves `<script type="application/json" id="island-page-data">` with `pageData.jobs.items` (same item keys). Fixture hides the drift; add a "board changed shape" warning for 200-but-unparseable.
3. **Personio > 2 MB** (`1komma5grad.jobs.personio.de/xml`) → PostingTooLarge → "did not answer", not cached, re-downloaded each click. Parse position blocks from a capped prefix, or say "too large" and cache.
4. **Robots agent vs User-Agent mismatch**: `PAGE_HEADERS` (fetch.py:26-31,167) sends Chrome UA, robots evaluated for "JobHunt" (careers.py:40). Use `User-Agent: JobHunt/<version> (personal job search tool)` for `fetch_page`; document the choice for user-initiated `fetch_posting` in DESIGN §7. SmartRecruiters API robots allows only LinkedInBot → remove or document as blocked.
5. **No per-host rate limit / no total deadline**: ≥1 s between requests per registrable domain, ~20 s per search, ~60 s per click, honour 429 Retry-After; PAGE_TIMEOUT=5 is per-read (1 byte/s drip took 12.1 s).
6. **Bad redirect crashes search**: `Location: https://ｊｏｂｓ.example.com/` → UnicodeEncodeError outside the try (`client.build_request`, fetch.py:178); `_Web._ask` only catches PostingError; one bad board aborts the five-job batch.
7. (low) gzip bomb memory spike before the 2 MB cut (fetch.py:197-203) → `Accept-Encoding: identity` or bounded decompressor.
8. (low) Recruitee robots redirect to HTML parsed as allow-all → require text/plain; `robots_allow` substring agent match (careers.py:463) → exact token (RFC 9309); `64:ff9b::/96` NAT64 treated as public (fetch.py:74-81).

## Hit rate (15 LinkedIn-only companies): 2 found, 1 correct (~7 %)
Upvest ✓ (Ashby); Buena ✗ (internship for a Werkstudent lead); inno2grid missed (join.com bug); 1KOMMA5° wrong message (2 MB); Raisin/Pliant/Pflegia boards exist but don't list the job → "possibly gone" was shown 0 times; others: no board under guessed name.

## Small regressions / UX
- Checklist "Follow-up date set" label wraps to 4 lines at 390 px.
- Candidate employment text duplicated ("working student Werkstudent").
- "Immatrikulationsbescheinigung bitte nachreichen" → should be "later".
- Start dates "Sommersemester 2027", "Q2 2027" not parsed.
- Prepare dialog skips LinkedIn-only jobs without offering the board search.

## Ideas (value/effort)
1. Fix join.com reader + shape-change warning.
2. Board search inside "Prepare all" for LinkedIn-only jobs (auto only with exactly one student candidate, score ≥ 1.2; else ask).
3. Find the board from the company's own careers page links (beats name guessing).
4. Read big Personio files from a prefix.
5. "Possibly gone" for existing boards that don't list the job; push those down in the five; citizenship fixes (honest UA, pacing, deadline).
