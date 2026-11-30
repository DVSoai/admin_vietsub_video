# CLAUDE.md

Guidance for Claude Code (claude.ai/code) when working in this repository.

## Project

Local admin dashboard for a Vietnamese vietsub/dubbing channel. Jobs are GitHub-issue-like; each job runs through an n8n-style **node workflow**. Hooks send Telegram messages or webhooks. **Approval gates** stop a job until a logged-in user approves.

The heavy work (download, ASR, AI translation, burn-in) is done by the separate **engine** repo `vietsub_video`, **only** through its CLI `python -m app.cli` (contract: `docs/ENGINE_CLI.md`, source of truth `vietsub_video/docs/CLI.md`).

All user-facing text, docs, test names and commit messages are in **Vietnamese**. Commit messages must not include `Co-Authored-By` lines.

## Commands

- Run: `run.bat` (creates `.venv`, installs, builds web if needed, starts on 127.0.0.1:8787) or `.venv\Scripts\python -m server`.
- Backend tests: `.venv\Scripts\python -m pytest -q`. `tests/test_engine_real.py` auto-skips without a real `ENGINE_DIR`.
- Frontend: `cd web`, then `npm run dev` (Vite on :5173, proxies `/api` to :8787), `npm run typecheck`, `npm run build` (outputs `web/dist`, served by FastAPI).
- Add a shadcn component: `cd web && npx shadcn@latest add <name>`. Files go to `src/components/ui/`; don't hand-edit them beyond small fixes.

## Architecture

- `server/main.py`:
  - `create_app(settings, engine=None, http=None, start_threads=True)` builds FastAPI around an `Api` object (db, auth, engine, notifier, executor, runner, bot). Tests pass `FakeEngine` and `start_threads=False`, then drive jobs with `api.runner.run_once()`.
  - All routes are under `/api`. Everything else serves the SPA from `web/dist`.
- **Auth** (`auth.py`):
  - Password hashing with scrypt; session tokens live in the `vs_session` cookie (HttpOnly, SameSite=Strict), and the DB stores only their sha256.
  - Roles are `admin` / `member`. Use `current_user` / `admin_user` dependencies on every route.
  - Every non-GET `/api` request must carry `X-Requested-With: vietsub-admin` (CSRF guard middleware). The web client adds it in `web/src/api.ts`.
  - TEMPORARY: the admin account is defined in `.env` (`ADMIN_USERNAME` / `ADMIN_PASSWORD` / `ADMIN_DISPLAY_NAME`).
    - At startup, `Auth.sync_env_admin()` creates or updates it in the DB with `users.source='env'`, rehashes the password if `.env` changed, and drops its sessions.
    - The API refuses to change its password, role or active flag, or delete it (`ENV_LOCKED`).
    - `/api/auth/setup` returns 409.
    - The user plans to move accounts fully server-side later. Keep the env path isolated so it can be removed.
  - Without env admin: first run `POST /api/auth/setup` creates the only admin.
  - Tests must blank `ADMIN_*` (see `make()` in `tests/test_server.py`) so a developer's real `.env` doesn't leak in.
- **Workflow engine** (`workflow.py`):
  - The graph is `{nodes:[{id,type,name,x,y,params}], edges:[{from,port,to}], notes:[...]}`. `validate()` runs before every save and every run.
  - `Executor.run(job_id)` walks the graph from the trigger matching `job.source`. Each node returns `Result(port, output, vars, wait)`, and `vars` merge into `job.vars`.
  - `wait=True` (gate) means `state='waiting'` and `cursor` keeps the node. `Api.decide()` writes `cursor[0].decision`, requeues the job, and the gate returns port `approved`/`rejected`.
  - On failure the job becomes `failed`, the cursor keeps the failed node so "retry" resumes there, and the `trigger.error` branch runs.
  - `MAX_VISITS` guards loops.
- **Nodes** (`nodes.py`):
  - `register(NodeType(type, label, group, run, params, ports, inputs, retries))`. `params` drive the UI form, so no UI change is needed for a new node.
  - Templates `{job.id}` / `{vars.x}` only look up values (`render()`); never eval.
  - IF/Switch use `lookup()` + `compare()` with no eval.
- **Engine bridge** (`engine.py`):
  - `Engine.run(cmd, args, on_record, stop)` spawns the engine CLI with a `--stop-file`, parses JSON Lines, and raises `EngineError(code)`.
  - Exit codes 2/3/130 are not retryable; 130 means stopped.
  - Never build shell strings; args are a list.
- `runner.py`: a background thread claims `queued` jobs (`WORKERS`, default 1 because of a single GPU). On startup, `running` jobs become `failed` ("bấm Chạy lại").
- `hooks.py`:
  - `Notifier.emit(event, job, extra)` matches enabled hooks by event plus `match` (label / node_type / workflow_id) and delivers to Telegram or webhook.
  - Webhooks are HMAC-signed with `WEBHOOK_SECRET`. Every delivery is logged in `hook_deliveries`.
- `bot.py`:
  - The Telegram long-poll bot only accepts numeric chat IDs in `TELEGRAM_CHAT_IDS`.
  - Approve buttons require the clicker's Telegram ID to be linked to a dashboard user.
- **Frame check** (`nodes.py` `engine.detect_logo` / `engine.preview`, `gate.approve` with `attach_preview`):
  - `vars.render_overrides` = `{cover, regions[], logo}` is written to `<film>/.vietsub_admin/job-<id>/overrides.json` and passed as `--overrides` to engine `preview` / `render`.
  - Render saves it to `series_presets` (keyed by `job.series`); `detect_logo` reuses the preset instead of detecting again.
  - API: `GET /api/jobs/{id}/preview/{idx}/{raw|before|after}`, `PUT /api/jobs/{id}/overrides` (validated by `clean_overrides`), `POST /api/jobs/{id}/preview` (re-render stills synchronously), `/api/series-presets`.
  - Telegram photos go through `Notifier.telegram_photos` (multipart).
  - Web: `components/FramePreview.tsx` (before/after viewer + drag-to-edit region editor in % coords).
- **CapCut ending** (`engine.capcut_pack`, seed `vietsub_capcut()` = default workflow “Vietsub → Gói CapCut”): the user exports in CapCut Pro, so the default flow ends with engine `capcut-pack` then gate `gate3` “Xuất trong CapCut” (approve = done, reject = rebuild pack). “Vietsub xuất MP4 tự động” keeps `engine.render`. `_seed_v3` adds the CapCut workflow to older DBs. Never automate CapCut itself (no project-file writes, no private TTS API).
- `db.py`: one SQLite file (WAL) guarded by an RLock. JSON columns (`labels`, `vars`, `cursor`, `graph`, `output`, `match`, `config`) are auto (de)serialized.
- **Web** (`web/src`):
  - Stack: React 19, TS, Vite, Tailwind v4, shadcn/ui (Radix, preset nova), lucide-react, `@xyflow/react` (React Flow v13), react-router (HashRouter).
  - `api.ts` holds the types and fetch wrapper. `lib/hooks.ts` has `usePoll` (polling refresh). `components/common.tsx` has `StatusBadge`, `PageHeader`, `Field`, `ErrorAlert`.
  - The node canvas lives in `pages/WorkflowEditor.tsx`; its CSS is the `.fnode*` classes at the end of `styles.css`.

## Rules

- Keep the engine boundary: no imports from `vietsub_video`; only `Engine.run`. If the engine CLI protocol changes, bump/handle `SUPPORTED_PROTOCOL`.
- The approval gate must never be bypassable by default workflows. Nothing publishes publicly automatically.
- New API routes need an auth dependency and a test in `tests/test_server.py`. New node types need a test using `FakeEngine`.
- Secrets live only in `.env` (gitignored). Never log tokens or passwords; hook deliveries store message text, not tokens.
- Output naming follows the engine (`name.zh.srt`, `name.vi.srt`, `name.vietsub.mp4`). Render never overwrites; it uses `-v2`, `-v3`.
- See `docs/QUY_UOC.md` for code style, naming and commit conventions.
