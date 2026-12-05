# Test results

## Day 10 – Fresh install – 5 December 2026

- Cloned the public GitHub repository, created a Python 3.12 environment,
  installed the pinned dependencies and migrated an empty SQLite database.
  The startup check used the example configuration with a new Django key.
- The running server returned 200 for the admin login page. Registration,
  login, the owned quiz list, invalid URL handling, token refresh and logout
  returned the expected statuses. The quiz list returned 401 after logout.
- All 136 Django tests and all four Postman collections passed from the
  fresh setup. Postman ran 121 requests with 248 assertions. Its creation
  run used fixed service responses. The real-video result is recorded on Day 9.
- Dependency, migration, Django system, PEP 8 and Git whitespace checks
  passed. The submission repository is public and uses `main`.

## Day 9 – API regression and live creation – 4 December 2026

- Matched all nine documented methods and paths to Django views. The regression
  covered request fields, responses, invalid input, cookie authentication,
  ownership and missing quizzes where applicable.
- All 136 Django tests passed, including edits to quiz metadata and individual
  questions through the Django admin forms. All four Postman collections passed
  121 requests and 248 assertions against an isolated backend. That run
  replaced audio download, transcription and provider output for creation.
- A separate Django API client request on a temporary database used the real
  YouTube video `8a3r-cG8Wic`, Whisper and Gemini. Download took 6.9 seconds,
  transcription 4.5 seconds and generation 12.3 seconds. The API returned 201,
  saved one quiz for the authenticated owner and stored all ten questions.
  A subsequent detail request returned 200 with all ten questions.
- Checked off creation in the official API documentation and confirmed all
  nine checkboxes after reloading Safari. The Day 8 frontend back-navigation
  defect remains documented.
- PEP 8, Django system checks, migration consistency, dependency checks and
  Git whitespace checks passed. Handwritten classes and functions have
  docstrings, and the longest function spans 14 lines. Removed two unused
  scaffold view modules.

## Day 8 – Frontend workflows – 3 December 2026

The supplied frontend revision `ae8e8637e39d328e3b8a55670db77f121deffb49`
was checked in an isolated browser. A temporary copy used port 5500 and pointed
to a disposable backend on port 8001. The supplied checkout and regular
development database were preserved. Creation below used fixed external-service
responses; authentication, validation, permissions and storage were real.

| Workflow | Observed result |
| --- | --- |
| Registration | Fictional account created; redirect to login |
| Login | HTTP 200; library opened; both auth cookies HttpOnly and SameSite=Lax |
| Failed login | Wrong password returned 401, showed an error and set no access cookie |
| Automatic refresh | Removing only the test access cookie produced GET 401, refresh 200 and retried GET 200 without a login redirect |
| Logout | HTTP 200, both cookies removed and login opened; later library and refresh requests returned 401 and redirected to login |
| Invalid URL | HTTP 400 and visible error; later fixture creation still worked |
| Fixture creation | HTTP 201; canonical video URL, ten persisted questions and detail redirect |
| Owned library | The new account saw its own three test quizzes, not the other owners' fixtures |
| Detail and video | Saved metadata and the matching YouTube embed loaded |
| Metadata autosave | Keyboard-triggered title/description PATCH requests returned 200; reload retained both edits |
| Date groups | Today's quiz and yesterday's fixture appeared in separate groups; an eight-day-old quiz appeared only in the full list |
| Playing | Ten questions, no advance without selection, no previous-question underflow; saved answers restored on backward navigation |
| Evaluation | Deliberately wrong answers 2 and 7 produced 8/10 and 80.0%; answer view showed eight correct and two wrong |
| Correct answers and restart | Two correction rows showed the correct option; restart cleared selections and returned to question one |
| Reload during play | Returned to question one without selections; game progress is page-local |
| Back to quiz view | Failed: requested `/api/quizzes/null/`, received 404 and returned to the library |
| Deletion | HTTP 204 and removal from the full list; database inspection confirmed the ten questions were deleted and other fixtures remained |

The back-navigation defect is in the supplied frontend's
[`backToOverview()`](https://github.com/Developer-Akademie-Backendkurs/project.Quizly/blob/ae8e8637e39d328e3b8a55670db77f121deffb49/shared/js/quiz.js#L241).
On the normal playing URL, it initializes the ID to `null` and reads the real
query parameter only in the all-quizzes mode. The backend correctly rejects
the malformed identifier. No extra backend route was added to accommodate it,
and the original frontend was not modified.

The real creation collection was attempted once before using fixtures. Its
creation request hit the client timeout (`--timeout-request 240000`); HTTP 201
was not observed and no new quiz was present when the test database was
inspected. This does not identify which external stage caused the delay and
does not establish another Gemini 503. Day 7's confirmed 503 is historical
evidence. The official POST checkbox remains open; eight of nine are checked.

Regression: 136 Django tests passed. All four saved Postman collections passed:
33/99 registration/login, 32/59 sessions, 36/61 quiz management and 20/29
fixture creation (requests/assertions), totaling 121 requests and 248 assertions.
The creation collection was repeated after its small error-reporting fix and
again passed all 20 requests and 29 assertions; those repeats are not added to
the regression total. A deliberate refused-connection probe retained the
expected request/HTTP failure, stopped after one request and produced no JSON
parse error or dependent request. Missing responses are no longer parsed as
quiz JSON. No backend application change was justified by these checks.

Django system, migration and dependency checks passed. The test browser and
both temporary servers were closed; their frontend copies, databases and
the copied fixture credential file were removed. The existing development
server was left running. No complete frontend acceptance is claimed while
the back-navigation defect and real creation check remain open.

## Day 7 – Quiz creation – 2 December 2026

- Complete Django suite: 136 tests passed, including 17 new creation/storage
  tests. These cover HTTP 201 and exact creation fields, question timestamps,
  persisted reads, canonical URLs, ownership, authentication, trusted origins,
  malformed input, rejected server fields and external-service failures.
- A forced second-question write failure rolled back both the quiz and the
  first question. An invalid final answer prevented all writes. Audio cleanup
  passed after download, transcription, generation and storage failures.
  Transaction tests confirmed external work happens before the atomic block.
- Successful Postman runs:

  | Collection | Requests | Assertions | Failures |
  | --- | ---: | ---: | ---: |
  | Registration/login | 33 | 99 | 0 |
  | Sessions | 32 | 59 | 0 |
  | Quiz management | 36 | 61 | 0 |
  | Creation with fixed responses | 20 | 29 | 0 |
  | Total | 121 | 248 | 0 |

The creation run used `python -m quiz_app.tests.server --stub-generation`.
Only external audio/transcription/provider IO was replaced; requests used real
cookie authentication, validation, permissions and a disposable database.
The default test server still uses real services; the normal API has no fixture
switch. Creation checks verified saved reads, denied foreign access and cleanup
of the created test quiz. Runtime credentials were not saved in collections.

Safari checks used a separate frontend copy on port 5500 and disposable backend
on port 8001. Invalid URLs returned 400 with a visible error. With fixed service
responses, creation returned 201, redirected to the new quiz overview and showed
its saved title, description and video. Reload preserved the data. The supplied
frontend checkout and regular development database were not changed.

Live acceptance remains open. The first live creation collection returned 400
at creation and failed 12 of 29 assertions, including dependent checks with no
created identifier. The collection now stops when creation fails. A direct
diagnostic successfully downloaded and transcribed the public `8a3r-cG8Wic`
video into 2631 characters in 13.0 seconds, then confirmed Gemini HTTP 503.
A subsequent real browser attempt also failed at generation. A targeted probe
of an offered alternate Flash model returned the same 503; local configuration
was left unchanged. This does not establish a quota or credential cause.
Tracked per-video audio directories were removed. The earlier successful direct
generation check below does not establish a successful full live API workflow.

All nine operations are implemented. The official POST checkbox stays unchecked
until the real end-to-end creation check passes; eight of nine are checked.
Migration/dependency/system checks, PEP 8 for changed modules, docstrings,
the 14-line function limit and Git whitespace checks passed. Test browsers and
temporary servers were closed and their disposable files removed.

## Day 7 – Earlier generation-helper check – 2 December 2026

- Complete Django suite: 119 tests passed, including 21 new generation tests.
- Checked plain and fenced JSON, metadata limits, exact fields, ten questions,
  four distinct nonempty options, whitespace normalization and matching answers.
  Rejected malformed/empty responses and invalid input before provider access.
- Checked explicit key/model configuration, JSON response mode, the 60-second
  timeout, disabled automatic retries and client cleanup. Replaced the provider
  to test credential/rate-limit/service errors and transport failures without
  exposing provider details. These tests use no network or database access.
- Live Gemini Flash check: a short solar-system text produced ten validated
  questions in 29.1 seconds, with a 24-character title and 91-character summary.
  The ten correct answers matched the supplied facts on manual review. This
  checks this sample, not the factual accuracy of future generated quizzes.
- Re-ran all three saved Postman collections on a disposable database:

  | Collection | Requests | Assertions | Failures |
  | --- | ---: | ---: | ---: |
  | Registration/login | 33 | 99 | 0 |
  | Sessions | 32 | 59 | 0 |
  | Quiz management | 36 | 61 | 0 |
  | Total | 101 | 219 | 0 |

- Django system checks, migration consistency and dependency checks passed.
  The new modules passed PEP 8, docstring and 14-line function checks;
  Git whitespace checks passed.

At this earlier checkpoint, the live check generated content without saving
it. The API was unchanged and Postman verified existing operations. Storage,
quiz POST and the full frontend creation workflow were still pending;
eight of nine operations were complete. No browser check was claimed then.

## Day 6 – 1 December 2026

- Complete Django suite: 98 tests passed, including eight URL/download tests
  and twelve transcription/model/cleanup tests.
- Accepted common watch, short, embed, mobile and live links; rejected malformed
  IDs, ambiguous IDs, foreign hosts, credentials and unsupported schemes.
- Mocked download errors, missing/empty files and paths outside the output
  directory. Invalid URLs were rejected before contacting the downloader.
- Tested CPU model selection, missing FFmpeg/files, unsupported models,
  model-loading and inference failures, and empty/malformed transcripts.
- Cleanup tests used real temporary directories with replaced services:
  success, partial download failure and transcription failure removed audio.
- Live download: `jNQXAC9IVRw`, 252182 bytes, 19.021 seconds, Opus audio only.
- Complete live run: canonical URL, downloaded audio and local Whisper base
  transcription produced 190 characters. Instrumented temporary-directory
  tracking confirmed no per-video files remained. Runtime was 14.2 seconds,
  including the initial base-model download. This checks execution and cleanup;
  transcription quality depends on model and recording.
- Dependency consistency, PEP 8 and function-length checks passed.

The final suite replaces network/model services and requires no API key or model
download. The separate live check used the real downloader and Whisper model.
No API operation changed; the checklist remains at eight of nine operations.

## Day 5 – 27 November 2026

| Check | Result |
| --- | --- |
| Quiz tests | 28 passed: models, admin and API |
| Complete Django suite | 78 tests passed, including the 50 auth tests |
| Quiz Postman collection | 36 requests, 61 assertions, zero failures |
| Migration and code checks | No pending model changes; PEP 8 and 14-line limit passed |
| Browser | Admin edits, library/detail, metadata autosave and deletion passed |

The API tests cover exact nested response fields, array lists, ownership,
401/403/404 behavior, partial updates, invalid and protected fields, empty
204 responses, cascading deletion, origin restrictions and unsupported methods.
Related question loading used the same query count for one and six quizzes.
The storage/admin tests cover relationships, timestamps and question validation.

Postman used two owners and seeded quizzes on a disposable backend. It verified
that denied writes left data intact and deletion did not affect foreign quizzes.
Runtime credentials were kept in a temporary environment file, not the collection.
Start `python -m quiz_app.tests.server` for repeatable seeded checks. Pass its
printed environment path with `--environment` to the quiz collection. Restart
this server before rerunning because the collection deletes its test fixture.

Browser checks used a temporary frontend copy on port 5500 and backend on 8001.
The library displayed only owned quizzes, the detail page loaded its embedded
video, and title/description changes survived reloading. Deleting through the
frontend returned 204 and removed the entry. Earlier admin edits were also
verified in an isolated browser. No production test data was added.

The four quiz read/update/delete operations were checked off in Safari:
eight of nine documented operations complete. Quiz generation remains pending.

## Day 4 – 26 November 2026

Executed in order: initial Django suite, existing Postman regression, new
session collection, browser workflow, then a final Django run including a
check that the test probe is absent from the normal API. All checks passed.

| Check | Result |
| --- | --- |
| Django suite | 50 tests passed |
| Registration/login Postman regression | 33 requests, 99 assertions passed |
| Session lifecycle Postman collection | 32 requests, 59 assertions passed |
| Postman total | 65 requests, 158 assertions, zero failures |
| Migration checks | Session and blacklist migrations applied; no pending model changes |
| Code checks | Authentication files passed PEP 8; functions/methods at most 14 lines |
| Browser | Registration, login, automatic refresh, logout and subsequent 401 responses passed |

The Django tests cover missing, malformed, expired and wrong-type cookies,
active-account checks, session ownership and expiry, origin restrictions,
refresh without valid access, blacklist enforcement and immediate access
revocation. They also verify that another login remains valid and the
test-only probe is absent from the normal application URL configuration.

Both Postman collections ran locally with reporting disabled, against a
disposable database on port 8001. The session collection clears its cookie jar
before each request and supplies only the selected runtime token fixtures.
It verifies original and refreshed access tokens are rejected immediately
after logout, refresh reuse fails, and a second login remains independent.
Neither collection contains saved account credentials or token values.

The browser used a temporary frontend copy on port 5500, pointing to the
disposable backend on port 8001. Observed sequence after removing access:
protected request 401, refresh 200, retried protected request 200. The library
remained open and both cookies were HttpOnly. Logout via the frontend returned
to login, removed both cookies, and subsequent protected/refresh calls were
401. The quiz-list request still returns 404 until quiz endpoints are built.

The protected probe is part of the test URL configuration only; no extra
application endpoint was introduced. Test browser and temporary servers were
closed after verification. Production-style cookie flags and expired-token
cases were verified in Django tests; real HTTPS deployment was not tested.

Refresh and logout were checked off in the official endpoint documentation
in Safari. Four of nine documented operations are complete. No official
Academy collection or full-project acceptance result is claimed.

## Day 3 – Historical result

Date: 25 November 2026. Scope: Day 3, registration and cookie login.

| Check | Result |
| --- | --- |
| Django test suite | 23 tests passed |
| Postman CLI 1.73.0 | 33 requests, 99 assertions passed; zero failures |
| Django migration check | No model changes detected |
| PEP 8 check | New authentication API and test files passed pycodestyle |
| Function length check | All authentication functions and methods at most 14 lines, including docstrings |
| Browser check | Frontend registration, login, redirects and HttpOnly cookie storage passed |

## Django coverage

- Registration success and exact response fields; hashed password storage.
- Required, blank and null fields; invalid email/username; duplicate username
  and case-insensitive duplicate email; password confirmation; malformed JSON.
- Preservation of password whitespace and rejection of privilege escalation.
- Login success and exact response fields, with no password or token in JSON.
- JWT signatures, account identifiers, token types, unique token identifiers
  and access/refresh lifetimes.
- HttpOnly, SameSite, Path, Max-Age and Secure cookie settings.
- Wrong password, unknown user and inactive account use the same HTTP 401 error.
- Repeated login, stale cookies/headers and unsupported HTTP methods.
- Origin restrictions and credentialed frontend CORS preflights.

## Postman run

Executed the saved collection using the local Postman CLI with
`--no-report-events`, against `http://127.0.0.1:8001/api/`.
The temporary server used a fresh disposable SQLite database, separate from
the existing development server on port 8000. No Postman account was used.

The collection checks registration, duplicate and malformed input, required
fields, credential failures, rejected origins/methods and successful login.
It inspects both Set-Cookie headers and decoded JWT claims. Signature
verification and inactive-user behavior are covered by Django tests.
Runtime credentials and cookie values are not stored in the collection.

Registration and login were checked off in the official endpoint documentation
in Safari after the successful runs. The other seven operations remain open.

## Remaining scope

The browser check used a temporary copy of the supplied frontend on port 5500,
with only its API address changed to the disposable backend on port 8001.
Registration returned 201 and redirected to login; login returned 200 and
redirected to the library. Browser inspection confirmed both cookies have
HttpOnly=true, SameSite=Lax, Path=/ and Secure=false for local HTTP.
`document.cookie` was empty. No token values were included in the report.

The library's quiz-list request returned 404 because quiz endpoints are not
implemented yet. Protected cookie authentication, refresh and logout follow
on Day 4; the complete quiz workflow follows later. No official Academy test
collection or project-wide acceptance result is claimed.
