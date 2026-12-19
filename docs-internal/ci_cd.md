# CI/CD Pipeline

Internal reference for OpenCompany's GitHub Actions setup. Workflow inventory, release flow, and the composite setup action.

The repo currently ships **seven workflows** plus one composite action. Code scanning is live but has no workflow file: it runs through GitHub's **default CodeQL setup**, which is why alerts land in the Security tab with nothing in `.github/workflows/` to point at (see [Code scanning](#code-scanning)). The other hardening workflows described in earlier revisions of this doc (zizmor, rollback, reusable PyPI publish, cross-platform test-install) are **not yet implemented** — see [Planned (not yet implemented)](#planned-not-yet-implemented) at the end.

---

## Workflow inventory

```
                           +------------------+
  push to main ----------> |     ci.yml       |---+
  PR to main ------------> |                  |   |
                           +------------------+   |
                                                  |    +---------------------+
                                                  +--> |   predeploy.yml     |
                                                  |    |   (workflow_call)   |
  v*.*.* tag push -------> +------------------+   |    |                     |
  manual dispatch -------> |   release.yml    |---+    | - build-and-lint    |
                           |                  |        | - backend-tests     |
                           | predeploy gate,  |        | - cli-tests         |
                           | then publish     |        | - test-build-start  |
                           +------------------+        |   (3 OS)            |
                                  |                    +---------------------+
                                  +-- publish-npm
                                  +-- publish-github-packages

  PR / push to main touching ------> +------------------+  terraform, image-signatures,
  gateway/** or llm_defaults.json    |  gateway-ci.yml  |  dependencies, contract
                                     +------------------+

  a CI, release, desktop or -------> +------------------+  re-runs the failed jobs when
  gateway run ends in failure        | runner-retry.yml |  no runner picked any of them up
                                     +------------------+
```

> Documentation is NOT deployed from this repo: the Mintlify docs live in
> the separate [zeenie-ai/docs-OpenCompany](https://github.com/zeenie-ai/docs-OpenCompany)
> repo and auto-deploy to docs.opencompany.sh via the Mintlify GitHub app
> (that repo's own workflow only runs `mintlify validate` + broken-links).

### Workflow summary

| Workflow | File | Triggers | Purpose |
|----------|------|----------|---------|
| CI | `.github/workflows/ci.yml` | push/PR → main | Delegates to predeploy.yml |
| Predeploy | `.github/workflows/predeploy.yml` | `workflow_call` | build/lint + JS dependency audit + backend tests + CLI tests + cross-OS build/start smoke |
| Release | `.github/workflows/release.yml` | `v*.*.*` tag, `workflow_dispatch` | predeploy gate → publish (npm + GitHub Packages) |
| Desktop CI | `.github/workflows/desktop-ci.yml` | PR touching `desktop/**` or the backend host-contract files; push to main touching `desktop/**` | typecheck + unit + staged-tree invariants + `electron-vite build` + Playwright Electron smoke on ubuntu-22.04 (xvfb) and windows-latest |
| Desktop release | `.github/workflows/desktop-release.yml` | `v*.*.*` tag, `workflow_dispatch` | `prepare` drafts the GitHub Release from the annotated tag's message (first line = title, rest = notes); a 3-runner matrix (windows-latest x64, macos-15 arm64, ubuntu-22.04 x64) checks the synced version against the tag, builds installers with electron-builder and uploads into that one **draft**; `finalize` undrafts once every leg and the predeploy checks (the same reusable workflow `release.yml` runs) are green. Artifacts-only on dispatch unless `publish` is ticked |
| Gateway CI | `.github/workflows/gateway-ci.yml` | PR / push to main touching `gateway/**`, `server/config/llm_defaults.json`, `server/config/speech_defaults.json` or the workflow | The LiteLLM gateway ([LLM Gateway](./llm_gateway.md)): `terraform fmt`/`validate` with the Terraform version the workflow pins, cosign verification of the pinned LiteLLM images, `uv lock --check` and pip-audit for `gateway/uv.lock`, then the contract and pin tests against the local mock stack. Path-filtered, so it is not a required check |
| Runner retry | `.github/workflows/runner-retry.yml` | `workflow_run` (`completed`) of CI, Release, Desktop release, Desktop CI and gateway-ci | When such a run fails and every job that did not pass was cancelled before a runner picked it up, re-runs the failed jobs, up to eight attempts in all. See [Runner retry](#runner-retry) |
| Setup | `.github/actions/setup/action.yml` | (composite) | bun 1.4 + Node 22 (CI-only: bun runs vite / vitest / eslint on it) + Python 3.12 + uv v8 + editable CLI install |

### Toolchain pin

- **`.python-version`** — single source of truth (`3.12`). The composite setup action currently hard-codes `python-version: '3.12'` in `setup-python` rather than reading the file via `python-version-file:`; keep the two values in sync when bumping.

### Required secrets

| Secret | Used by | Description |
|--------|---------|-------------|
| `NPM_TOKEN` | release.yml | npmjs publish access to the public `@zeenie-ai` scope (`publish-npm`) |
| `GITHUB_TOKEN` | release.yml, desktop-release.yml | GitHub Packages publish; desktop installer upload to the draft release and the `finalize` undraft (auto-provided; the desktop workflow needs `contents: write`) |

Desktop builds use no certificates: macOS is signed ad-hoc (`mac.identity: "-"` in `desktop/electron-builder.yml`), Windows is unsigned, and `CSC_IDENTITY_AUTO_DISCOVERY=false` keeps electron-builder from picking a certificate up on its own. After the build, the macOS leg runs `codesign --verify --deep --strict` on the app inside the DMG and the zip, because an app without a sealed signature is "damaged" to macOS once downloaded (issue #154). Moving macOS to Developer ID signing takes more than secrets (entitlements, dropping that workflow flag, a notarization check, and no writes inside the app bundle) — see [desktop_app.md](./desktop_app.md#signing-and-updates).

---

## Composite setup action

**File:** [.github/actions/setup/action.yml](../.github/actions/setup/action.yml)

```yaml
- uses: ./.github/actions/setup
- uses: ./.github/actions/setup
  with:
    node-version: '20'   # overrides Node only
```

| Tool | Version source | Action |
|------|---------------|--------|
| bun | `oven-sh/setup-bun` reads the root `packageManager` pin | `oven-sh/setup-bun`, immutable commit SHA |
| Node.js | the `node-version` input, whose default the action sets — a CI-only convenience: bun runs vite / vitest / eslint on it via their node shebangs (open bun-runtime bugs in vitest and eslint); nothing shipped needs Node | `actions/setup-node`, immutable commit SHA; package cache disabled |
| Python | set in the action, the same version as `.python-version` | `actions/setup-python`, immutable commit SHA |
| uv | `astral-sh/setup-uv`, cache disabled | `astral-sh/setup-uv`, immutable commit SHA |

Each action is pinned by commit SHA, with its release in a comment beside it.

`setup-node`'s `cache:` is intentionally omitted — its post-job cache save fails with a `Path Validation Error` in lanes that didn't run a JS install (CLI / backend test jobs), which would mark the whole job red even when every test passed. No dependency cache is configured for bun either (unchanged from the pnpm era).

After tool install the composite installs the supervisor CLI editably (`uv pip install --system -e .`).

On Windows it ends with one more step, which points `BUN_INSTALL_CACHE_DIR` and `UV_CACHE_DIR` at folders under `RUNNER_TEMP`. A Windows runner's `C:` drive is slow and `D:` is its working drive ([actions/runner-images#8755](https://github.com/actions/runner-images/issues/8755); the checkout and `RUNNER_TEMP` are on `D:`). bun and uv keep their caches on `C:` by default, so every install unpacked there and then copied each file to the checkout, and uv said so in each job (`Failed to hardlink files; falling back to full copy`). From a cache on the checkout's drive both hardlink. The step comes after the CLI install because that one goes to the hosted Python on `C:`. Nothing is kept between runs: these are the same per-job caches in another place, and on a runner without a `D:` drive `RUNNER_TEMP` is on `C:` and nothing changes.

---

## Predeploy validation

**File:** [.github/workflows/predeploy.yml](../.github/workflows/predeploy.yml)

Reusable `workflow_call` workflow with four independent jobs (no plan/change-detection gate, no aggregator — every job runs on every call):

- `build-and-lint` — `bun install --frozen-lockfile` + `bun run build`, then client lint (`bun run --filter react-flow-client lint`), TypeScript check (`... typecheck`), frontend tests (`... test`, vitest), and the JS dependency audit (`bun run audit:deps` at the root, in `desktop/` and in `server/pi/`; see "Dependency update policy" below). Runs on `ubuntu-latest`.
  - **Pi SDK contracts.** Before `bun run test:pi`, the job installs ripgrep
    with Ubuntu's package manager and verifies `rg --version`. The SDK's real
    search tests require it and run with automatic downloads disabled; the
    runner image is not assumed to supply it. The dependency setup and its
    ordering are covered by `test_pi_contracts_install_search_dependency_before_running`.
- `backend-tests` — cross-OS matrix (`ubuntu-latest`, `windows-latest`, `macos-latest`, `fail-fast: false`; RFC-0005 Phase 1) with two jobs on Linux and Windows (`shard`: `temporal` and `rest`) and one on macOS (`shard`: `all`), five in all, named `Backend tests (<os>, <shard>)`. A run lasts as long as its slowest job, and the suite in one job per OS was that job (13m52s on macOS in run 42781699983), so on Linux and Windows the two halves run side by side. macOS keeps the suite in one job because GitHub's macOS arm64 runners are at times short of capacity (the job then carries the notice "Due to capacity constraints, jobs targeting macOS arm64 runners may experience longer queue times"): a waiting job gets a runner only every five minutes, and one still waiting after 15 minutes is cancelled with "The job was not acquired by Runner of type hosted even after multiple attempts". With two macOS jobs here and Build + start's, the third was cancelled that way on 2026-11-11 and 2026-11-13 (runs 43066079086 and 43457944901), each time with no step run; the other two got runners after 5 and 10 minutes. Fewer waiting jobs lose fewer, but one job alone can be cancelled too: with two macOS jobs a run, one or both were cancelled on 2026-11-25, 2026-12-01 and 2026-12-07. [Runner retry](#runner-retry) puts a job cancelled that way back in the queue. On Linux only, in the `rest` job, `uv lock --check` (the committed `server/uv.lock` must match `pyproject.toml`; the desktop app installs from it with `--frozen`) and a pinned `pip-audit` check of the locked Python dependencies including all extras. Then, on every OS:
  - **Pinned Temporal CLI.** In every job, the app's own installer (`services.temporal._install.ensure_temporal_binaries`) puts the CLI pinned in `server/config/temporal_cli.json` into a throwaway `DATA_DIR`, and the step writes its path to `$GITHUB_ENV` as `TEMPORAL_TEST_CLI`. The real-server tests that skip without it then run. Today they all live in `tests/temporal`; the `rest` job installs the CLI too, so one added elsewhere still runs.
  - **Full history.** The checkout uses `fetch-depth: 0`, because two replay tests `git show` older commits.
  - **N-1 replay and identity gate.** In every job that runs `tests/temporal` (`temporal`, and macOS's `all`), before its tests, a step checks that `TEMPORAL_TEST_CLI` reports the pinned version (`_install.binary_versions`), then runs `test_replay_corpus.py`, `test_workflow_identity_golden.py` and `test_run_graph_replay.py`. The job sets `TEMPORAL_REQUIRE_NATIVE_REPLAY=1` (a missing CLI fails the gate instead of skipping it) and `DEBUG=false`. What the gate checks is in [TEMPORAL_ARCHITECTURE.md -> The replay safety net](./TEMPORAL_ARCHITECTURE.md#the-replay-safety-net-rfc-0005-phase-1).
  - **Pi host bundle.** The same jobs build it (`bun --cwd=pi install --frozen-lockfile`, `bun --cwd=pi run build`). Only `tests/temporal` starts the Pi host.
  - **Tests.** `uv sync` + `uv run pytest <target> -v --durations=25 --basetemp="${RUNNER_TEMP}/pytest"` in `server/`, under `shell: bash` on every OS. `--basetemp` keeps every test's temp folder, and so its SQLite files, in the runner's temp folder: on Windows that is on `D:`, the runner's working drive, while the default temp folder is on `C:`, which is slow there (see "Composite setup action"). The `temporal` job's target is `tests/temporal`. The `rest` job's is `tests --ignore=tests/temporal`: the suite with that folder left out, so a new test folder is always in one of the two. macOS's `all` job's target is `tests`, the whole suite in one process. So each half must pass on its own (Linux, Windows) and the suite must pass as one run (macOS): a test that depends on, or is broken by, a test from the other half fails on one of them. The log ends with the 25 slowest test phases (setup, call or teardown), so a slow run names its own cause.
  - **Lock.** `test_backend_tests_run_on_every_os_with_the_pinned_temporal_cli` locks this.
- `cli-tests` — `uv pip install --system pytest pytest-asyncio pyyaml` + `python -m pytest cli/tests/ -v`. Runs on `ubuntu-latest`.
- `test-build-start` — cross-OS matrix (`ubuntu-latest`, `macos-latest`, `windows-latest`, `fail-fast: false`). Runs `bun run build`, then `bun run tsc --version` (proves the per-platform TypeScript 7 Go binary delivered via `optionalDependencies` resolves on every OS — the type-check gate itself runs on ubuntu only; `bun run`, never `bunx`, so it resolves strictly from the root `node_modules/.bin`), then a start smoke test. On Unix it backgrounds `bun run start`, reads `PYTHON_BACKEND_PORT` out of `.env.template` and polls `http://localhost:${APP_PORT}/health` (`curl -sf -m 5`, every 2 s) for up to 90 s, giving up early if the start process exits. It always runs `bun run stop` afterwards, then fails unless `/health` answered. On Windows it starts the supervisor as a background job, waits 15 s, and fails if the job already exited.

---

## Runner retry

**File:** [.github/workflows/runner-retry.yml](../.github/workflows/runner-retry.yml)

A job can fail without running. GitHub's hosted macOS arm64 runners have been
short of capacity since early November 2026
([community discussion 211885](https://github.com/orgs/community/discussions/211885);
the status page shows no incident). A waiting job then gets a runner at once,
after five minutes or after ten, and one still waiting after 15 minutes is
cancelled with the annotation "The job was not acquired by Runner of type
hosted even after multiple attempts". The job lists `runner_id: 0` and no
steps, it has no log, and its run concludes `failure`. On 2026-12-07 run
47835742562 lost a macOS job that way in each of three attempts within an
hour, two of them re-runs started by hand.

Nothing in this repository changed when it began. Measured on 2026-12-08 over
the CI runs since 2026-05-26: from May through October all 325 macOS jobs got
a runner, and `macos-latest` already gave the `macos-26-arm64` image in
September. The first job that got none was on 2026-11-11. In November 4 of
148 got none and 18 waited five or ten minutes; in the first week of December
6 of 21 got none and 6 waited. It follows the time of day: since 2026-11-03
all 54 macOS jobs created between 05:00 and 11:00 UTC started within seconds,
while of the 97 created later in the day 24 waited and 10 got no runner, all
of those 10 created between 13:54 and 17:13 UTC.

`runner-retry.yml` starts those re-runs itself. It follows CI, Release,
Desktop release, Desktop CI and gateway-ci, and its one job runs when a run of
theirs has failed. The job reads the run and lists the jobs of the attempt
that just ended:

- **Every job that did not pass was cancelled with no runner and no step.** It
  calls `gh run rerun <run id> --failed`. Those jobs go back in the queue for
  another 15 minutes, and the jobs that passed are not run again. An attempt
  that ends the same way starts the workflow again, until the run has had
  `MAX_ATTEMPTS` attempts (eight, so two hours in the queue). Then the job
  writes a warning and the run stays failed.
- **Any job failed after it started** (a test failure, a timeout, a runner
  that died). The run is left alone: `--failed` would run that job again too,
  and its failure is for a person to read.
- **The run is at a later attempt than the one that just ended.** Someone
  re-ran it in the meantime, or re-ran a Runner retry run for an old attempt.
  The run is left alone: the re-run call names a run, not an attempt, so it
  would re-run the failed jobs of the newer attempt, whatever failed there.

A run that someone cancelled concludes `cancelled`, not `failure`, so
cancelling a run stops its re-runs. On a release tag the rule covers the
predeploy gate and the desktop legs as well: a job that got no runner is
queued again, and the publish jobs behind it then run as they do after a
re-run by hand. A job that already ran is never run a second time.

Every completed run of a followed workflow leaves a Runner retry run in the
Actions list, `skipped` unless the followed run failed. The job's summary says
what it found and what it did. GitHub allows 50 re-runs of one run, within 30
days of its first attempt.

The job holds `actions: write` and no other permission, checks out nothing,
uses no action, and reads the run id and attempt from its environment. A
`workflow_run` workflow runs with this repository's token even when the run it
follows came from a fork's pull request, so it must not run anything that
comes from that run.

The job names in its report come from that run too, and a pull request from a
fork can name its jobs as it likes. The runner acts on a workflow command such
as `##[error]text` wherever it stands in a line a step prints, and the step
summary is Markdown. So each name is put on one line, the report is printed
between GitHub's `::stop-commands::<token>` and `::<token>::` with a random
token, and the summary holds it as code. The warning annotation, the one
command the step issues itself, names no job.

GitHub's documentation says neither that "re-run failed jobs" includes a job
cancelled before it started nor that an attempt started with a workflow's own
token starts a `workflow_run` workflow again. Both hold, by run histories. In
this repository's run 47835742562, attempt 2 was a "re-run failed jobs"
started by hand, and it ran only the macOS job that no runner had picked up in
attempt 1 (which got none again). In `stalwartlabs/stalwart` run 45708263077
(2026-11-25) attempts 2 and 3 were each started by `github-actions[bot]` from
that repository's own `workflow_run` workflow, and in `saltstack/salt` run
36361008145 (2026-09-28) attempts 2 to 5 were.

Two other answers to the shortage were looked at and not taken:

- **The Intel pool** (`macos-15-intel`), which other projects report as not
  short. Both macOS jobs install the server's dependencies, and cryptography
  and dependency-injector publish no Intel macOS wheels, so each run would
  compile them; and the desktop app is built for Apple Silicon only
  ([desktop_app.md](./desktop_app.md#building)), so the run would test a
  machine nothing ships for.
- **One macOS job a run**, by moving Build + start's steps into the macOS
  backend job. It would halve the runners a run asks for, but the start smoke
  test would then run in a checkout the test suite has already used.

`test_runner_retry_*` in `cli/tests/test_release_pipeline_config.py` lock the
list of followed workflows (every workflow with a trigger of its own) and the
job's permissions, and run the step's script, as the workflow has it, on job
listings shaped like the API's.

---

## Release workflow

**File:** [.github/workflows/release.yml](../.github/workflows/release.yml)

### Triggers

| Trigger | Behaviour |
|---------|-----------|
| Push of `v*.*.*` tag | predeploy gate, then publish to npm + GitHub Packages |
| `workflow_dispatch` | Publish an existing tag again, to one or both registries (inputs `tag`, `registries`); the publish jobs check out that tag, the predeploy gate runs against the dispatching branch. Never cuts a new version |

The workflow default is `contents: read`. Publishing permissions are scoped to the job that needs them: the npmjs job needs nothing beyond `contents: read` (bun authenticates with the `NPM_TOKEN` it writes to `~/.npmrc`; npm provenance attestation, and the `id-token: write` it needed, went away with the npm CLI), while GitHub Packages receives `packages: write`. Checkout credentials are not persisted in either publishing job.

### Job graph

```
predeploy (uses predeploy.yml)
   |
   +-------------------+
   v                   v
publish-npm                    publish-github-packages
   |                              |
   +- build                       +- build
   +- cli version sync            +- cli version sync
   +- write ~/.npmrc + bun pm whoami +- write ~/.npmrc (scope route + token)
   +- publish canonical package   +- publish mirror package
      @zeenie-ai/opencompany         @zeenie-ai/opencompany
      npmjs, bun publish --access public   npm.pkg.github.com, bun publish
```

- Both publish jobs `needs: predeploy`, run on `ubuntu-latest`, and share the same prefix: immutable `actions/checkout` with `persist-credentials: false` → composite setup → `bun install --frozen-lockfile` → `bun run build` → `python -m cli version sync`. Neither job has a `setup-node` step of its own, but the composite setup installs Node (see the table above), which bun uses to run vite during `bun run build`. There is no npm CLI anywhere in the release: bun packs, authenticates and publishes.
- `publish-npm` — writes `//registry.npmjs.org/:_authToken=<NPM_TOKEN>` to `~/.npmrc`, validates it with `bun pm whoami`, then publishes the canonical public npmjs package `@zeenie-ai/opencompany` via `bun publish --access public`. npm provenance attestation was an npm-CLI feature and is gone with it.
- `publish-github-packages` — writes `@zeenie-ai:registry=https://npm.pkg.github.com/` and the `//npm.pkg.github.com/:_authToken=<GITHUB_TOKEN>` line to `~/.npmrc`, then a plain `bun publish`. bun 1.4 ignores `publishConfig.registry`, and it keeps an `.npmrc` token only for the registry that same file points at, so the route and the token must sit together; the v0.2.0 mirror publish went to npmjs with the GitHub token and failed with `missing authentication` before this was known ([errors.md #24](./errors.md#24-github-packages-publish-fails-with-missing-authentication-although-the-job-wrote-a-token-for-npmpkggithubcom)).
- `bun publish` runs the root `prepublishOnly` script in both jobs, so `python -m cli version sync` runs a second time inside the publish step (a no-op after the explicit sync step), followed by a `bun -e` check that `package.json` still has `bin` and `version`. The root `publishConfig` still carries `registry: https://registry.npmjs.org` beside `access: public` (`test_root_package_uses_public_zeenie_scope` locks both), but bun ignores that `registry` key: each job's `~/.npmrc` alone decides where it publishes.

Both registries use `@zeenie-ai/opencompany`, matching the npm and GitHub
organization owned by the project.

Predeploy gates releases with JavaScript dependency audits (the root, `desktop/` and `server/pi/`) and a Python dependency audit. There is currently no PyPI publish, no SLSA `attest-build-provenance` step, no GitHub Release step in `release.yml` itself (the desktop workflow drafts the release from the tag message), and no test-install stage — see [Planned](#planned-not-yet-implemented).

---

## Cutting a release

The tag is the version. Everything else is derived from it, and there is no
CHANGELOG file: the annotated tag's message is the release notes (first line =
release title; the body starts after the blank line that follows it), which
`desktop-release.yml` copies onto the GitHub Release. Nothing publishes until a
`v*.*.*` tag is pushed. A `workflow_dispatch` run never cuts a version: it
publishes an existing tag again (inputs `tag` and `registries`), which is the
retry path when a token had lapsed or one registry failed.

1. **Pre-flight.** `main` green on CI. `NPM_TOKEN` unexpired: the
   `bun pm whoami` preflight fails only the npmjs job, after the predeploy
   gate, while GitHub Packages and the installers still publish, so a lapsed
   token means a partial release (rotate the secret, then dispatch the
   Release workflow with `tag` set to the release and `registries` set to
   the registry that failed). `bun publish --dry-run --access public`
   packs cleanly from the checkout.
2. **Bump.** `python -m cli version sync vX.Y.Z` writes the version into the
   root, client and desktop `package.json`, `pyproject.toml` and
   `cli/__init__.py` (never `server/pyproject.toml`, which `server/uv.lock`
   records). It does not write the root `bun.lock`, whose `client` workspace
   block repeats the client's version: set that line to X.Y.Z by hand. A
   frozen install accepts a stale line, but a plain `bun install` with the
   pinned bun then resolves the client workspace again and rewrites more of
   the lockfile. Commit those files alone as `chore(release): vX.Y.Z`. This commit
   is load-bearing: the desktop workflow ships the committed desktop version
   and refuses to build when it differs from the tag, while the registry jobs
   re-run `version sync` from the tag themselves. `cli/tests/test_version.py`
   fails when the checked-in files disagree.

   The next commit carries the release's replay histories (RFC-0005 Phase 1),
   which the next release's replay gate replays. They are recorded from the
   bump commit, so the bump is committed first: the recorder loads the app
   from a git archive of `--source-commit`, and the set's manifest takes its
   `release` from that commit's `package.json`. With the bump committed, from
   `server/`, with the pinned CLI (installed by `ensure_temporal_binaries`
   into a throwaway `DATA_DIR`, never an installed one):
   `TEMPORAL_TEST_CLI=<pinned temporal binary> uv run python -m tests.temporal.record_fixtures --source-commit HEAD`.
   It writes `server/tests/temporal/fixtures/X.Y.Z/` and refuses to overwrite
   an existing set. Commit that folder as the next commit, and never amend or
   rebase the bump commit afterwards: the manifest names it as
   `origin_commit`, and the replay gate reads that commit's workflow sources.
   `test_the_current_version_has_its_replay_histories` in
   `cli/tests/test_release_pipeline_config.py` fails a version without a set,
   so the bump commit fails CI on its own: push the two commits together.

   The same command with `--golden-only` rewrites
   `fixtures/workflow_identities.json` from that commit, so the next cycle's
   identity checks compare against this release. Run it only when the
   recorded sets hold a history of every production workflow type: the
   rewrite drops the reviewed entries, and the replay gate then fails a type
   that an entry named under `new_types` and no scenario records. v0.3.2 and
   v0.3.3 kept the 0.3.1 baseline for that reason: `ApprovalWorkflow`,
   `AgentInstanceSessionWorkflow` and `AgentInstanceReconcilerWorkflow` have
   no scenario yet. Scenarios added between releases go into a supplementary
   folder. It is recorded from the previous release's commit, on that
   release's SDK
   ([TEMPORAL_ARCHITECTURE.md -> The replay safety net](./TEMPORAL_ARCHITECTURE.md#the-replay-safety-net-rfc-0005-phase-1)).
   The release cut records every scenario, so its own folder holds them too.
3. **Tag.** `git tag -a vX.Y.Z -F notes.md` on the commit that holds the
   histories, or a later one, once CI has passed it. The notes take the shape
   of the previous release's, which
   `git tag -l --format='%(contents)' <previous tag>` prints: a title line, a
   blank line, a summary paragraph, then the sections the release needs
   (0.3.3 had Upgrade notes, Fixes, Security, Changes, Models and Known
   issues).
4. **Push** the branch, then the tag. The tag starts `release.yml` (predeploy
   gate, then npmjs + GitHub Packages) and `desktop-release.yml` (draft with
   the notes, three installer legs and the predeploy checks, undraft once all
   pass) in parallel.
5. **Verify.** The tag starts two runs: list them with
   `gh run list --branch vX.Y.Z` and watch both (`gh run watch <id>`). The
   registry's `latest` dist-tag: npm shows a new version some minutes after
   the publish job ends (eight for 0.3.3, nine for 0.3.2), and
   `opencompany.sh/version`, which `install.sh` reads, follows npm. The
   release page shows the notes with the installers and the three
   `latest*.yml` updater feeds. Once npm and `opencompany.sh/version` both
   answer X.Y.Z, on a clean machine the install script finishes through
   `company provision`.

Semver in 0.x: a change that breaks the install or upgrade path bumps the
minor (0.1 -> 0.2), everything else the patch. There is no un-publish:
`npm deprecate` has no bun equivalent, so a bad release is followed by a
patch release. If a desktop leg or the desktop workflow's predeploy checks
fail, the release stays a draft holding the notes and the successful legs'
assets; re-run the failed jobs and `finalize` undrafts it. A job that failed
only because no runner picked it up is re-run without anyone asking
([Runner retry](#runner-retry)).

---

## Documentation deployment (separate repo)

The public Mintlify docs (docs.opencompany.sh) live in the separate
[zeenie-ai/docs-OpenCompany](https://github.com/zeenie-ai/docs-OpenCompany)
repo. Deployment happens automatically via the Mintlify GitHub app on
pushes to that repo's `main`; its own workflow only validates
(`mintlify validate` + broken-links). This repo previously carried a
`docs.yml` deploy workflow targeting an in-repo `docs-OpenCompany/`
folder — both the folder and the workflow are gone.

---

## Source files

| File | Purpose |
|------|---------|
| `.github/workflows/ci.yml` | CI entry point (delegates to predeploy.yml) |
| `.github/workflows/predeploy.yml` | Reusable validation (build/lint + JS dependency audit + backend tests + CLI tests + OS matrix build/start) |
| `.github/workflows/release.yml` | Tag / manual release: predeploy gate → publish npm + GitHub Packages |
| `.github/workflows/desktop-ci.yml` | Desktop shell checks on PRs: typecheck, unit, invariants, build, Playwright smoke |
| `.github/workflows/desktop-release.yml` | Tag-triggered desktop installers (NSIS / DMG+zip / AppImage+deb) into a draft release, then undraft. Separate from `release.yml` so npm publish is never blocked |
| `.github/workflows/gateway-ci.yml` | LiteLLM gateway checks: Terraform, image signatures, locked and audited test dependencies, contract and pin tests |
| `.github/workflows/runner-retry.yml` | Re-runs a failed run's failed jobs when no runner picked any of them up |
| `.github/actions/setup/action.yml` | Composite: bun + Node + Python + uv + editable CLI install |
| `.github/dependabot.yml` | **Manual dependency updates** — scheduled PRs suppressed; automatic security-update attempts also require the repository setting to be disabled; see below |
| `.python-version` | Toolchain pin (`3.12`) — single source of truth |

---

## Code scanning

CodeQL runs through GitHub's **default setup** (Python + JS/TS), configured
in repository settings rather than by a workflow file. There is no
`codeql.yml` to read, so the only places the configuration is visible are
the Security tab and the `CodeQL` check on each push.

Triage has two outcomes, and picking the right one matters because the
wrong one leaves a permanent lie in the code:

- **Fix it** when the call site can be restructured into a shape the query
  recognises. For `py/path-injection` that shape is normalise-then-prefix-
  check *before* the path is used: join, `os.path.normpath`, then refuse
  anything that does not start with the real base directory plus a
  separator. `core/approot.py::resolve_static_asset` is the worked example
  (alerts #158-160, September 2026).
- **Dismiss it** when the flagged sink is the containment helper itself.
  A guard placed after the `resolve()` cannot clear the taint and an
  interprocedural `fullmatch` in a helper is not treated as a barrier, so
  the alert will return on every scan no matter what is written. Dismiss
  with a comment naming the containment invariant; do not add a decorative
  check that implies the alert was addressed. `nodes/filesystem/_backend.py
  ::resolve_within` and `nodes/_visuals.py` are the standing examples.

Two findings are dismissed as by-design rather than fixed:

| Query | Where | Why |
|---|---|---|
| `js/code-injection` | `server/nodejs/src/index.ts` `/execute` | That route **is** the JavaScript executor behind the `javascriptExecutor` / `typescriptExecutor` nodes, so evaluating request-supplied code is its purpose. It binds to localhost, is spawned and called only by the same-machine backend, and runs code only for requests carrying the token the backend started it with (`NODEJS_EXECUTOR_TOKEN`); `vm` is documented as not a security boundary. |
| `py/path-injection` | containment helpers | See above. |

Inline `// codeql[...]` / `# codeql[...]` comments do **not** suppress
anything under default setup — several sat in the sidecar for months while
the alerts stayed open. Dismiss in the Security tab instead.

The Android port-forward endpoint addresses `py/command-line-injection`
([alert #167](https://github.com/zeenie-ai/OpenCompany/security/code-scanning/167))
by passing a literal argv beginning with `adb` directly to `subprocess.run`
with `shell=False`. CodeQL's
[subprocess model](https://github.com/github/codeql/blob/main/python/ql/lib/semmle/python/frameworks/Stdlib.qll)
can identify the fixed executable in an inline sequence; a separately assigned
argv variable can be treated as an entirely tainted command. FastAPI's
`Query(pattern=...)` is not a command-injection sanitizer in that model.
The handler also independently validates serials and integer port bounds before
starting ADB. See the [Android contract](node-logic-flows/android/_pattern.md#adb-port-forwarding)
and [security regressions](../server/tests/nodes/test_android_port_forward.py).
Alert closure must be confirmed by a successful GitHub scan of the pushed fix;
local test results do not change an alert's server-side state.

## Dependency update policy (Dependabot disabled)

The policy is **no automatic pull requests**, neither version bumps nor
security updates (since 2026-09-12). Every entry in `.github/dependabot.yml`
carries `open-pull-requests-limit: 0` and `ignore: dependency-name: "*"`.
This suppresses scheduled updates but does not disable GitHub's
alert-triggered security-update attempts. Enforce the policy with the
repository setting described below. Dependencies move by hand with tests:

- JS: bump the range in the relevant `package.json` (or its top-level
  `overrides` block for transitive pins: the root, `desktop/` and
  `server/pi/` each have one), `bun install`, `bun run audit:deps` (at the
  root, in `desktop/` and in `server/pi/`), run the suites.
- pip: `uv lock --upgrade-package <name>` in `server/`, `uv sync`, run the
  suites (`predeploy.yml` runs `uv lock --check` and the audit below). The
  gateway's test dependencies (`gateway/uv.lock`) move the same way, in
  `gateway/`; `gateway-ci.yml` runs the same lock check and audit.

The Python gate exports exact pins from `uv.lock` without installing optional
extras. `pip-audit`, at the version `predeploy.yml` pins, queries advisories
with `--strict --disable-pip --no-deps`; it fails on vulnerabilities or
packages it cannot audit. The export is temporary and must not become a second
committed dependency source. To run the same gate locally from `server/`, with
`<version>` the one `predeploy.yml` pins:

```sh
uv export --locked --all-extras --no-hashes --no-emit-project --output-file /tmp/opencompany-audit.txt
uvx --from pip-audit==<version> pip-audit --strict --disable-pip --no-deps -r /tmp/opencompany-audit.txt
```

On Windows, use a file under `$env:TEMP` in both commands. Advisory lookup
requires network access; Python markers select the current platform, so the
Ubuntu CI audit also covers Linux-only dependencies.

The seven entries (`bun /`, `bun /desktop`, `pip /server`, `uv /server`,
`pip /gateway`, `uv /gateway`, `github-actions /`) declare the intended updaters; they do not guarantee
the ecosystem chosen for alert-triggered jobs. The
[2026-10-06 Sharp update attempt](https://github.com/zeenie-ai/OpenCompany/actions/runs/37474349729)
selected `npm_and_yarn` for `/desktop`, with no ignore conditions, despite
the existing Bun entry. It failed because that updater cannot modify
`bun.lock`. Do not add a second package-manager lockfile to work around it.
`server/` retains both entries because its uv updater also needs the
manual-update policy; ignoring only pip previously allowed uv PRs.

Alerts themselves still appear in the repository's Security tab; they are
useful and cost nothing. Those for `server/` come from `uv.lock`, which
Dependabot's "uv in /server" graph job resubmits whenever a push changes
it, so they close as fixed once the lock carries the fix.
`server/requirements.txt` is no longer committed; pip users export it on
demand (`SETUP.md`). As a tracked copy of the lock's pins it received every
Python alert twice, and GitHub matched it against a snapshot that only
Dependabot's pip graph job for the repository root refreshes, so those
copies never closed (the last 18 were dismissed on 2026-10-03). GitHub keeps
that snapshot until the job runs again (it last ran on 2026-09-12, for the
v0.2.0 release commit, which changed the root `pyproject.toml`); until then,
dismiss any alert filed against `server/requirements.txt` as inaccurate.
To stop automatic security-update attempts, a repository administrator
must disable **Dependabot security updates** under **Settings > Code
security > Dependabot**. Keep **Dependabot alerts** and the dependency
graph enabled. This stops automatic patch PR attempts while retaining
vulnerability detection and the CI audit gates. The equivalent command,
run with an administrator's GitHub CLI authentication, is:

```sh
gh api --method DELETE repos/zeenie-ai/OpenCompany/automated-security-fixes
```

This endpoint does not disable alerts. A YAML ignore rule cannot replace
this setting, and updating dependencies does not change historical failed
Actions runs. Fix current alerts, push the tested lockfiles, and verify
the latest checks instead.

GitHub's dependency graph does not read `bun.lock`; it sees only the ranges
in each `package.json`, so no Dependabot alert ever covers a resolved JS
version. `bun run audit:deps` is the check: `predeploy.yml` runs it at the
root, in `desktop/` and in `server/pi/` (`bun audit` reads the lockfile).
`server/pi/` is not a root workspace, so the root audit never read its
lockfile until it got its own step on 2026-11-09; its production tree ships
inlined in the Pi host bundle. The root and `server/pi/` scripts are a plain
`bun audit`: any advisory fails them. The `desktop/` script fails on any
advisory but the three below, which are fixed only in a major that Electron
Builder's packages cannot take:

- **minimatch**:
  [GHSA-g3hv-75wg-m249](https://github.com/advisories/GHSA-g3hv-75wg-m249),
  a glob-pattern denial of service (ignored since 2026-11-02), and
  [GHSA-c859-jr93-m5j4](https://github.com/advisories/GHSA-c859-jr93-m5j4),
  `minimatch.escape()` returning a pattern that matches more or less than its
  input (since 2026-12-07). `app-builder-lib` matches the build's `files`
  patterns with minimatch, and the fixed major matches some paths
  differently, so forcing it could change what the app packs.
  `@electron/universal` uses it only for universal macOS builds, which this
  app does not make. The first advisory needs an attacker-supplied pattern;
  the second needs a caller of `escape()`, and neither package calls it.
- **glob**, since 2026-12-07:
  [GHSA-c6wh-w8c3-cv3g](https://github.com/advisories/GHSA-c6wh-w8c3-cv3g),
  an absolute `ignore` pattern that is skipped when the root or working
  directory path contains braces. `@electron/asar` lists the files it packs
  with glob's old callback API, which the fixed major removed, from patterns
  that come from the build. The other holder, `rimraf`, comes in only through
  the Squirrel.Windows target, which this app does not build.

`tar` is not ignored. `app-builder-lib` asks for tar's old major, but its
only two tar calls, `create({ file, ... }, paths)` for `tar.*` targets and
`extract({ file, cwd, strip })` for the tool archives it downloads, are the
promise API the fixed major keeps, and they behave the same under it. The
third holder, `node-gyp` under `@electron/rebuild`, uses the old stream API,
and moved to the fixed major itself in a later major whose only breaking
change is its supported Node versions; `@electron/rebuild` runs it only to
rebuild a native module, and the app has none. The `tar` and `node-gyp`
overrides in `desktop/package.json` move both to those releases. Checked on
2026-12-09 with a Windows installer build from an empty Electron Builder
cache: tar unpacked the 7-Zip and icon toolsets it downloads, and the
installer built. Drop the overrides once Electron Builder's stable releases
and `@electron/rebuild` require them.

`semver` is not ignored either
([GHSA-rfgr-cjwv-66j6](https://github.com/advisories/GHSA-rfgr-cjwv-66j6), a
slow regular expression in range parsing, fixed in 7.8.6, 6.3.2 and 5.7.3).
`app-builder-lib` and `electron-updater` ask for `~7.7.3`, a line that got no
fixed release, and no stable release of either accepts 7.8. They call only
semver's comparison and validation functions, which answer the same in 7.7.4
and 7.8.6 (compared on 2026-12-19 over 1,376 calls), so the `semver`
overrides in `desktop/package.json` move every copy to a fixed release.
Checked the same day with the desktop type check, unit tests and build; no
installer was built with it. Drop the 7.x override once both packages accept
a fixed release.

Drop an `--ignore` from the desktop script once the packages that hold the
old major accept the fixed one. `bun why minimatch` and `bun why glob` in
`desktop/` name them; check the newest releases of each, and of what requires
them in turn. The ignores name advisories, not packages, so a new advisory
against either still fails the audit until someone has looked at it.

Before an id is added to that list, check whether a fix can be installed:
`bun why <package>` names the packages that hold the old version,
`bun audit fix --dry-run` says which of them blocks the fixed one, the
registry says whether a newer release of that package takes it, and the
holding package's source says whether it can run on the fixed version. The
other two trees had ignored the two minimatch advisories as well, until
2026-12-08, although the fix had been installable for weeks:

- **Root.** eslint and typescript-eslint had released versions that take
  minimatch 11, within the client's ranges; updating them took minimatch 10
  out of the tree.
- **`server/pi/`.** The Pi SDK (`@earendil-works/pi-coding-agent`) pins its
  minimatch exactly, and later SDK releases pin minimatch 11; moving the pin
  ([Pi Coding Agent](./pi_coding_agent.md#moving-the-sdk-pin)) took minimatch
  10 out of this tree. The `minimatch` override in `server/pi/package.json`
  lifts the SDK's pinned release to one that fixes
  [GHSA-3924-r96c-gp9w](https://github.com/advisories/GHSA-3924-r96c-gp9w);
  drop it once the pinned SDK pins a fixed release itself. The SDK matches
  configured patterns with minimatch (model scopes, package filters), and its
  find tool matches the tool's pattern with it on Windows, a path the Pi host
  never takes, because it gives that tool its own glob
  (`server/pi/src/builtin-tools.ts`). The `semver` override beside it does
  the same for the SDK's exact semver pin and
  [GHSA-rfgr-cjwv-66j6](https://github.com/advisories/GHSA-rfgr-cjwv-66j6),
  which the newest SDK release on 2026-12-19 (1.10.0) still carries.

`bun audit fix --dry-run` can also call a fix blocked when the lockfile
itself records an exact version for the dependent, although the dependent's
own `package.json` accepts the fixed one. The root lockfile does for `semver`
under `@babel/core` and `make-dir`. An `overrides` entry for the advisory's
range moves it.

The desktop chain Electron Builder → app-builder-lib → @electron/get
→ got → cacheable-request uses `http-cache-semantics`. To address
[GHSA-ch52-4w7c-c8xp](https://github.com/advisories/GHSA-ch52-4w7c-c8xp),
`desktop/package.json` pins a compatible release and applies the
[security backport](../desktop/patches/http-cache-semantics@4.3.0.patch) through
Bun's standard `patchedDependencies` (the patch file is named for the release it
fits). The published release still reproduces the unsafe behavior, so a
version floor alone is insufficient. The patch
requires validation before responses barred from reuse can be served through
`max-stale`, `stale-while-revalidate` or `stale-if-error`. Error fallback must also
match the URL, host, method and Vary headers. It preserves ordinary stale reuse,
private caches and the library's explicit public/immutable cookie opt-ins.

`predeploy.yml` runs a frozen desktop install with lifecycle scripts disabled,
then `bun run test:security`, before its desktop audit. The
[security canaries](../desktop/tests/unit/http-cache-semantics.test.ts) use the
actual builder dependency chain, a fixed clock and fake credentials. They cover
unsafe reuse, serialized policies and compatible caching behavior; they fail
against the unpatched release and pass with the backport. Desktop CI also runs
them in the full unit suite. The upstream test suite at the published release's
commit passed before and after patching. A clean audit is paired with behavioral
checks because advisory version ranges cannot verify a local security patch.

The shadcn CLI was removed from `client/package.json` and the root lockfile on
2026-10-09, removing `braces` and its advisory entirely. The client used one
file from that package, its Tailwind stylesheet (`shadcn/tailwind.css`, the
Radix-state variants the generated components use), which is now a verbatim
copy at `client/src/styles/shadcn.css`. The existing
`bun x shadcn@latest add <name>` development command still works with the
checked-in generated components; it is not part of application execution.

Electron itself uses a newer `@electron/get` major built on native fetch, while
stable Electron Builder still requires the got-based line. Do not force the
newer major on it as a transitive override: its removed GotDownloader API,
changed download options and proxy handling are incompatible with that caller.
Keep the compatible security backport until a tested stable Electron Builder
fixes or removes this chain. See the
[downloader migration notes](https://github.com/electron/get/releases/tag/v5.0.0).

When an upstream release fixes the behavior, update the version floor and remove
the local patch only after the same security tests pass without it. A compatible
parent upgrade that removes the package also resolves the advisory; validate
desktop packaging before dropping its obsolete override and tests.

Re-enable updates deliberately, never by just deleting the ignore rules:
raise `open-pull-requests-limit`, add `groups` with `patterns: ["*"]` +
`update-types: [minor, patch]`, and `cooldown: {semver-major-days: 30}`.

---

## Planned (not yet implemented)

The following existed in earlier drafts of this doc but are **not present in the current repo**. Listed here so the intent is preserved without misrepresenting the shipped pipeline:

- **`predeploy.yml` change-detection + aggregator** — a `plan` job (`dorny/paths-filter`) gating downstream jobs, a `pre-commit` job, pytest sharding by domain (today the backend suite runs as two jobs on Linux and Windows, `tests/temporal` and the rest, and as one on macOS), and a `ci-passed` aggregator (`re-actors/alls-green`) as the single branch-protection target. Today every predeploy job runs unconditionally and there is no aggregator job.
- **`release.yml` hardening** — `workflow_dispatch` dry-run default, a once-per-release `build-for-publish` artifact, `actions/attest-build-provenance` SLSA attestations, and a `create-github-release` job for the registry publish (the desktop workflow's `prepare` job now drafts the GitHub Release from the tag message; `release.yml` itself still creates none). Dependency audits already run in the reusable predeploy workflow.
- **`publish-pypi.yml`** — reusable PyPI publish (OIDC trusted publishing, `uv build --no-sources`, `pypa/gh-action-pypi-publish`). No PyPI distribution is published today.
- **`test-install.yml`** — cross-platform end-user install smoke (`bun add -g`, git clone, install script) across 3 OS.
- **`rollback.yml`** — manual registry deprecate (`npm deprecate` has no bun equivalent, so this would be the one place the npm CLI reappears) + optional revert PR.
- **`check-zizmor.yml`** — workflow-security linter (SARIF to the Security tab).
- **`.pre-commit-config.yaml`** — ruff / prettier / eslint / actionlint hooks (note: the project rule is to verify with pytest + the root `typecheck` gate + eslint, not ruff). This file is **not currently present in the tree**; the entry describes intent, not a live hook.
