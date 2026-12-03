# Quizly Backend

Django REST backend for the Quizly frontend of the Developer Akademie.
It turns a YouTube URL into a quiz with ten questions: the audio track is
downloaded, transcribed locally and sent to Gemini Flash to build the quiz.

Status: registration, cookie authentication, refresh and logout are implemented
and tested. Quiz models, admin, owned lists and owner-restricted detail, update
and deletion are available. YouTube URL validation and audio downloads are
available with local transcription. Quiz creation connects this pipeline to
Gemini generation, response validation and atomic storage. All nine API
operations are implemented; final frontend acceptance and setup review follow.

See [Installation](#installation) to get started and the
[development diary](DEVELOPMENT_DIARY.md) for verified progress and open work.

## Requirements

- Python 3.12 (the version used for local setup and Whisper practice)
- FFmpeg installed globally (required by yt-dlp and Whisper)
- deno (JavaScript runtime used by yt-dlp)
- A Gemini API key from https://ai.google.dev/

macOS with Homebrew:

```bash
brew install ffmpeg python@3.12 deno
```

## Installation

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

Generate a Django secret key and put it into `.env` in double quotes:

```bash
python -c 'from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())'
```

Add your Gemini API key to `.env` as well. Django loads `.env`
automatically; keep this file private.

Create the database tables:

```bash
python manage.py migrate
```

## Start the backend

```bash
python manage.py runserver
```

The API runs at http://127.0.0.1:8000/api/.

## Frontend

The frontend is provided separately by the Developer Akademie:
https://github.com/Developer-Akademie-Backendkurs/project.Quizly

Reviewed frontend revision: `ae8e8637e39d328e3b8a55670db77f121deffb49`.
Keep its checkout in a separate directory, such as `../Quizly_Frontend`.
Frontend files are not included in this backend repository.

Start it with Live Server on http://127.0.0.1:5500 and open it through
`127.0.0.1`, not `localhost`, so the authentication cookies are sent.

## API reference

The [official endpoint documentation](https://cdn.developerakademie.com/courses/Backend/EndpointDoku/index.html?name=quizly)
defines the requests, responses and permissions used for acceptance checks.

## Authentication

- `POST /api/register/`: send `username`, `email`, `password` and
  `confirmed_password`. Success returns HTTP 201; invalid fields return 400.
- `POST /api/login/`: send `username` and `password`. Success returns HTTP 200
  with account data. Invalid credentials return a generic HTTP 401 response;
  missing or invalid request fields return 400.
- Login sets `access_token` (5 minutes) and `refresh_token` (1 day) as
  HttpOnly, SameSite=Lax cookies with path `/`. Tokens are not in the JSON body.
- Cookies use Secure when `DJANGO_DEBUG=False`. Local HTTP development uses
  `DJANGO_DEBUG=True`. Browser clients must send `credentials: "include"`.
- Authentication requests with an Origin header must come from the backend
  or a configured frontend origin. Other origins return HTTP 403.
- Protected API views authenticate through the `access_token` cookie.
  Missing, invalid, expired or revoked credentials return HTTP 401.
- `POST /api/token/refresh/`: an empty request with the `refresh_token` cookie
  sets a new access cookie and returns `{"detail": "Token refreshed"}`.
  It works even when the access cookie is absent or expired.
- `POST /api/logout/`: revokes the current login, blacklists its refresh token
  and deletes both cookies. A valid refresh cookie can complete logout when
  access has expired. Other logins remain valid.

Each login has a small server-side session record. Its identifier is included
in both signed tokens. Logout removes this record, so all access tokens from
that login are rejected immediately, including tokens issued by refresh.
After upgrading from the initial cookie-login implementation, run migrations
and log in again; older tokens have no session record.

## Quiz administration

After migrating, create a local admin account:

```bash
python manage.py createsuperuser
```

Open `http://127.0.0.1:8000/admin/` to manage quizzes and individual questions.
Quiz lists show owners and timestamps; both lists support searching. Question
forms require four distinct nonempty answer strings and a matching correct
answer. Timestamps are read-only.

Quizzes can be prepared incrementally in the admin. API generation validates
all ten questions before saving them together. Direct ORM writes must
be validated explicitly; `save()` does not automatically call `full_clean()`.

## Tests

Run the Django tests in the activated backend environment:

```bash
python manage.py test
```

For repeatable Postman checks, start the disposable test backend in a separate
terminal with the backend environment activated:

```bash
python -m auth_app.tests.server
```

It uses a temporary database on port 8001. Stop it with Ctrl+C after testing.
Run the collections in order with the Postman CLI, or import them into Postman:

```bash
postman collection run postman/quizly-auth.postman_collection.json --env-var base_url=http://127.0.0.1:8001/api/ --no-report-events
postman collection run postman/quizly-sessions.postman_collection.json --no-report-events
```

Each collection creates a randomly named account. Passwords and tokens exist
only as runtime variables. The session collection uses a protected test probe
that is available only on the disposable test server, not in the normal API.
See [test results](postman/TEST_RESULTS.md) for the verified scope and counts.

## Quiz API

- `POST /api/quizzes/` accepts `{"url": "https://www.youtube.com/watch?v=ID"}`
  and returns HTTP 201 with the complete generated quiz. It downloads audio,
  transcribes locally and generates ten questions with Gemini. The authenticated
  account becomes the owner; client-provided content or ownership is rejected.
- `GET /api/quizzes/` returns an array of the current user's quizzes with questions.
- `GET /api/quizzes/{id}/` returns the owned quiz with nested questions.
- `PATCH /api/quizzes/{id}/` accepts `title` and/or `description` and returns
  the full quiz. Other fields are rejected with HTTP 400.
- `DELETE /api/quizzes/{id}/` returns an empty HTTP 204 and deletes its questions.

All operations require the access cookie. Foreign quizzes return 403; missing
quizzes return 404. Creation rejects invalid input and expected pipeline or
storage failures with HTTP 400. Each generated quiz and its questions are saved
in one database transaction; a failed write rolls back the entire new quiz.
External services run before that transaction starts. Temporary audio is removed
after transcription, including when later generation or saving fails.

The POST response includes question timestamps in addition to the usual read
fields, matching the official creation example. Generation runs synchronously;
its duration depends on video length, local hardware and service availability.

For seeded quiz tests, start `python -m quiz_app.tests.server` in a separate
terminal. It prints the path to a temporary environment file. Run:

```bash
postman collection run postman/quizly-quizzes.postman_collection.json --environment <printed-environment-path> --no-report-events
```

The fixture server creates two fictional owners and three quizzes in a
fresh temporary database. Restart it before repeating the collection, which
removes a deletion fixture. Credentials and test data are removed when it stops.

The separate creation collection checks a complete creation request:

```bash
postman collection run postman/quizly-creation.postman_collection.json --environment <printed-environment-path> --timeout-request 240000 --no-report-events
```

Run it after the other collections. It requires network access, FFmpeg,
Whisper weights and a working Gemini configuration; Gemini quota or usage
charges may apply. It checks creation, persisted reads and ownership, then
deletes its generated test quiz. It stops if creation fails, so later checks
do not run with a missing quiz identifier.

For repeatable integration checks without external services, start the quiz
test server with `python -m quiz_app.tests.server --stub-generation` instead.
This explicitly replaces audio download, transcription and the provider response
with fixed fictional data. Validation, authentication, permissions, cleanup and
database storage still run normally. It does not enable a mode in the normal
application. Report these fixture runs separately from real video checks.
The Django suite also covers service failures and transaction rollback.

## Audio and transcription

Set `WHISPER_MODEL` in `.env` to select the local model (default: `base`).
`tiny` is faster for quick checks. The first use downloads the model weights;
later runs reuse Whisper's local cache. Transcription runs on the CPU and
requires the globally installed FFmpeg executable. Accuracy varies with the
recording and model size.

Try the pipeline in the Django shell:

```bash
python manage.py shell
```

```python
from quiz_app.api.utils import transcribe_youtube

video_url, transcript = transcribe_youtube("https://youtu.be/jNQXAC9IVRw")
print(video_url, transcript)
```

Supported YouTube video links are normalized to `https://www.youtube.com/watch?v=ID`.
The helper downloads only audio, transcribes locally and removes its temporary
directory on success or failure. Model weights stay cached outside the repository.
`POST /api/quizzes/` uses this helper before generating and saving the quiz.

## Quiz generation

Set `GEMINI_API_KEY` and `GEMINI_MODEL` in `.env`. Use an available Gemini Flash
model for your project; the model is selected explicitly without fallback.
The helper sends the transcript to Gemini, so only use content you may share
with that service. Each request has a 60-second timeout and no automatic retry.

In the Django shell, generate quiz content from an existing transcript:

```python
from quiz_app.api.generation import generate_quiz

content = generate_quiz(transcript)
```

The result contains `title`, `description` and exactly ten `questions`.
Each question has `question_title`, four distinct nonempty `question_options`
and an `answer` matching one option. Title and description are limited to
255 and 150 characters. The helper trims surrounding whitespace and rejects
invalid JSON, incomplete fields and invalid question data before returning.
JSON responses wrapped in a single Markdown code fence are also accepted.

Provider and network failures raise a controlled validation error without
including provider details. The generation helper itself does not save records;
the creation pipeline validates the complete result and saves it atomically.
Validation checks the structure; it does not prove that every generated fact
or correct answer matches the transcript.

## Known limitations

- Full live video-to-quiz acceptance remains open. Creation and frontend
  integration were also checked with explicitly fixed service responses;
  see [test results](postman/TEST_RESULTS.md) for the separate outcomes.
- The supplied frontend keeps quiz answers in page memory. Reloading resets
  the current game; no backend endpoint stores playing progress.
- Its normal quiz page's back control requests a `null` quiz identifier and
  falls back to the library. This needs a frontend correction; the backend
  returns the expected 404. The supplied frontend checkout is unchanged.
