# Verification record

Verified locally on November 17, 2026 with Python 3.12.14.

## Automated checks

- 45 Python tests passed: 11 API tests, 20 recommendation tests, 14 evaluation tests.
- JavaScript syntax checked with `node --check app/static/app.js`.
- API tests cover persistent accounts/ratings, session behavior, input validation, group authorization, concurrent joins at capacity, readiness gating, result snapshots and staleness, selection, reopening, leaving, deletion, origin checks, secure-cookie configuration, and auth rate limits.
- Recommendation tests cover explicit ratings, Pearson neighbor predictions, overlap shrinkage, minimum support, score bounds, self-exclusion, unknowns, constraints, deterministic ordering, and input preservation.
- Evaluation tests cover global holdout leakage, coverage, sparse data, deterministic splitting, validation, and CLI behavior.
- The test run emitted upstream Starlette/httpx deprecation warnings; all tests passed.

## Browser checks

Checked against a separate QA database, not the starter database:

- Created an account through the interface.
- Saved five individual game ratings.
- Created a four-seat group and received its join code.
- Signed in as a separate participant and joined using that code.
- Verified all four participants were present and ready before host generation.
- Generated recommendations with both explicit scores and collaborative predictions.
- Confirmed an unrated game received a supported estimate using two similar players.
- Selected a game and verified the shared choice banner.
- Refreshed a saved recommendation snapshot.
- Inspected the interface at desktop and 390px mobile width; the mobile group page had no horizontal overflow.
- Browser console reported no errors or warnings in the tested flow.

One loading-state issue was corrected: the game-night form now appears after its list has loaded, preventing an asynchronous rerender from replacing a focused join-code input.

The supplied screenshot shows fictional QA participants and ratings. These fixtures test the application flow; they do not establish prediction accuracy or real-world group satisfaction. No QA accounts, ratings, sessions, or databases are included in the source ZIP. The starter database had zero users at handoff preparation.

## Remaining evaluation

Collect genuine user ratings and run `evaluate.py` to report held-out prediction coverage and MAE against the training-only game-mean baseline. Test group satisfaction with real groups after playing. No real-data accuracy result is claimed. This is a local MVP; production hosting and operational security validation remain separate work.

## Responsive frontend update — November 21, 2026

Fixed a missing closing tag that placed the game library inside the three-column setup strip. The catalog now fills the main content area and adapts from one to four columns according to available width.

Additional fixes include readable phone controls, 44px-high rating buttons, wrapping long profile/game-night names, stacked phone actions, viewport-height dialogs with sticky close controls, and keyboard focus restoration after updates. Active navigation and filters expose their state to assistive technology. The skip link preserves the current route.

Verified in Chromium using a separate fictional QA database:

- 57 layout checks across registration, library, game nights, lobby, recommendations, profile, and explanation screens at widths of 320, 390, 600, 768, 820, 900, 1024, and 1440 CSS pixels, plus an 844×390 landscape check. No horizontal overflow in these checks.
- A four-player flow covering registration, six ratings, searching/filtering, empty results, game-night creation, readiness, generation, and game selection.
- Long unbroken 40-character player names and 60-character game-night titles.
- Scrollable dialogs at 320×568, Escape dismissal, focus restoration after rating/filter updates, and focus restoration after asynchronous table reopening.
- Mobile emulation and anchor scrolling beneath the sticky navigation.
- Fifteen rendered HTML template variants checked for balanced nesting.
- No browser page errors in the checked flow. JavaScript syntax validation passed. All 45 Python tests passed again, with the same two upstream deprecation warnings.

These are local Chromium checks, not a claim of testing every physical device or browser. Test accounts and browser session files remain outside the source archive.

## Recommendation audit — November 21, 2026

See `QA_REPORT.md` for the full audit. Latest complete suite: **72 tests passed** (29 model, 15 API, 21 evaluation, 7 classroom demo), with two existing upstream deprecation warnings.

Verified exact-zero Pearson rejection, real target-dependent CF predictions, the paper’s 4.282499 result through HTTP and the browser, saved trace arithmetic, model-version invalidation, current-catalog readiness, and separate demo cookies. Model lab scenarios and CSV metric reconstruction passed. All five exported PNG graphs were visually inspected; SVG equivalents and source data are included. Synthetic evaluation does not establish real-world recommendation accuracy.
