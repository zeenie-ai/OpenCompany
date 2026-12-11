"""Config-file assertions for the release-build pipeline.

These tests guard contracts that ``test_build_compile_pipeline.py``
can't cover from Python — the configuration of sibling tools (Vite,
TypeScript, esbuild, GitHub Actions, ``scripts/install.js``).

Reused infrastructure (no path strings duplicated across tests):

  ``conftest.workspace_members``     → name → Path map from root ``workspaces``
  ``conftest.root``                  → project_root() for top-level files
  ``cli.commands.build.COMPILEALL_SOURCE_DIRS``
                                     → SSOT for the bytecode-compile path
                                       list shared with ``scripts/install.js``
  ``yaml`` (PyYAML, server dep)      → structured workflow parsing
  ``json`` (stdlib)                  → plain JSON files

tsconfig.json is JSONC (allows ``/* */`` comments and trailing commas).
The project has no JSONC parser; we use targeted ``re.search`` against
the raw text rather than reach for a fresh dependency. The TypeScript
team itself uses regex-on-source for tsconfig conformance tests.

Refer to ``docs-internal/release_build_pipeline.md`` for the rationale
behind each compile-pipeline knob.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from urllib.parse import urlparse

import pytest
import yaml

from cli.commands import build


# ---------------------------------------------------------------------------
# Workspace-keyed fixtures (no path strings)
# ---------------------------------------------------------------------------

# Workspace package names. These are the stable IDs declared in each
# `package.json` — paths are resolved via the `workspace_members`
# fixture so tests don't care where the workspace lives on disk.
SIDECAR_PKG_NAME = "opencompany-nodejs-executor"
CLIENT_PKG_NAME = "react-flow-client"


def _load_pkg_json(workspace_path: Path) -> dict:
    return json.loads((workspace_path / "package.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def sidecar_dir(workspace_members: dict[str, Path]) -> Path:
    return workspace_members[SIDECAR_PKG_NAME]


@pytest.fixture(scope="module")
def client_dir(workspace_members: dict[str, Path]) -> Path:
    return workspace_members[CLIENT_PKG_NAME]


@pytest.fixture(scope="module")
def sidecar_pkg(sidecar_dir: Path) -> dict:
    return _load_pkg_json(sidecar_dir)


@pytest.fixture(scope="module")
def client_pkg(client_dir: Path) -> dict:
    return _load_pkg_json(client_dir)


@pytest.fixture(scope="module")
def predeploy_yml(root: Path) -> dict:
    """``.github/workflows/predeploy.yml`` parsed via PyYAML so tests
    walk ``jobs[*].steps[*]`` structurally rather than regex on raw YAML.
    """
    path = root / ".github" / "workflows" / "predeploy.yml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def install_js_src(root: Path) -> str:
    return (root / "scripts" / "install.js").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def root_pkg(root: Path) -> dict:
    return _load_pkg_json(root)


@pytest.fixture(scope="module")
def release_yml(root: Path) -> dict:
    path = root / ".github" / "workflows" / "release.yml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def preinstall_js_src(root: Path) -> str:
    return (root / "scripts" / "preinstall.js").read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# JS executor sidecar (runs on bun) — package.json & .gitignore
# ---------------------------------------------------------------------------


def test_sidecar_start_runs_compiled_bundle_on_bun(sidecar_pkg: dict):
    """``start`` runs the ``bun build`` output on bun, not interpreted
    TypeScript. The bundle is what ``nodes/code/_runtime.py`` spawns
    (``[bun, dist/index.js]``); the runtime is bun, never node.
    """
    start = sidecar_pkg["scripts"]["start"]
    assert start == "bun dist/index.js", f"sidecar start must be `bun dist/index.js`, got {start!r}"
    assert "node " not in start and "tsx" not in start


def test_sidecar_dev_uses_bun_watch(sidecar_pkg: dict):
    """``dev`` runs the TS source directly under ``bun --watch`` — bun
    executes TypeScript natively, so no loader (tsx) is needed."""
    dev = sidecar_pkg["scripts"]["dev"]
    assert dev.startswith("bun --watch") and "src/index.ts" in dev
    assert "tsx" not in dev


@pytest.mark.parametrize(
    "flag",
    [
        "bun build",
        "src/index.ts",
        "--target=bun",
        "--outfile=dist/index.js",
    ],
)
def test_sidecar_build_script_carries_required_bun_build_flag(sidecar_pkg: dict, flag: str):
    """Each part of the sidecar build script is load-bearing.

    - ``bun build`` — bun's bundler; no esbuild dependency.
    - ``--target=bun`` — self-contained bundle with express INLINED, so
      the desktop stage copies one file and no ``node_modules`` (bun's
      isolated linker would otherwise ship a dangling express symlink).
    - ``--outfile=dist/index.js`` — ``start`` and ``main`` read this
      exact path; mismatch breaks the runtime.
    """
    cmd = sidecar_pkg["scripts"]["build"]
    assert flag in cmd, f"sidecar build script missing {flag!r}: {cmd}"
    assert "esbuild" not in cmd and "--packages=external" not in cmd


def test_sidecar_engines_declare_bun_not_node(sidecar_pkg: dict):
    """The sidecar's runtime is bun; ``engines`` must say so and must not
    reintroduce a Node floor."""
    engines = sidecar_pkg.get("engines", {})
    assert "bun" in engines, f"engines must declare bun, got {engines!r}"
    assert "node" not in engines


def test_sidecar_main_field_points_at_compiled_output(sidecar_pkg: dict):
    """``main`` is what ``import 'opencompany-nodejs-executor'`` resolves
    to — the compiled bundle, not the TS source.
    """
    assert sidecar_pkg.get("main") == "dist/index.js"


def test_sidecar_has_no_node_toolchain_dependencies(sidecar_pkg: dict):
    """bun bundles and runs the sidecar; esbuild and tsx are gone."""
    deps = {**sidecar_pkg.get("dependencies", {}), **sidecar_pkg.get("devDependencies", {})}
    assert "esbuild" not in deps
    assert "tsx" not in deps


def test_sidecar_dist_is_untracked_but_packed(root: Path, sidecar_dir: Path):
    """``dist/`` is build output and must not be tracked: the root
    ``.gitignore``'s ``dist`` rule keeps it out of git. The sidecar's own
    ``.gitignore`` must not list it, because ``bun pm pack`` honours nested
    ignore files, and without ``dist/index.js`` in the npm tarball the
    JavaScript and TypeScript code nodes cannot start (errors.md #26).
    """
    def rules(path: Path) -> set:
        return {line.strip() for line in path.read_text(encoding="utf-8").splitlines()}

    assert {"dist/", "dist"} & rules(root / ".gitignore"), "the root .gitignore must keep dist out of git"
    assert not {"dist/", "dist"} & rules(sidecar_dir / ".gitignore"), (
        "server/nodejs/.gitignore must not list dist: bun pm pack would drop the sidecar bundle"
    )


# ---------------------------------------------------------------------------
# Client TypeScript / Vite
# ---------------------------------------------------------------------------


def test_client_typecheck_delegates_to_the_root_gate(
    client_pkg: dict, root_pkg: dict
):
    """The type-check gate runs TypeScript 7 (the native Go compiler),
    which lives at the ROOT rather than in the client.

    Placement is forced, not stylistic: ``client`` already depends on
    TypeScript 5 (typescript-eslint needs the JS API), and one
    manifest cannot declare the same package twice. Worse, ``typescript``
    7 and 5 both ship a ``tsc`` bin, so co-locating them would leave the
    package manager's bin-link conflict resolution deciding which
    compiler gates CI. (Under bun's isolated linker each package resolves
    its own ``.bin/tsc`` — root gets 7, client gets 5 — verified during
    the pnpm→bun migration.)

    The client script therefore delegates upward, which keeps the CI
    command (``bun run --filter react-flow-client typecheck``) and its
    guard below unchanged. Note bun 1.4 requires the ``--cwd=..`` form —
    the space-separated ``--cwd ..`` is rejected by ``bun run``.
    """
    assert client_pkg["scripts"].get("typecheck") == "bun --cwd=.. run typecheck", (
        "client typecheck must delegate to the root gate, got "
        f"{client_pkg['scripts'].get('typecheck')!r}"
    )
    assert (
        root_pkg["scripts"].get("typecheck") == "tsc --noEmit -p client/tsconfig.json"
    ), f"root typecheck must run TS7 against the client project, got {root_pkg['scripts'].get('typecheck')!r}"
    assert client_pkg["scripts"].get("typecheck:tsc") == "tsc --noEmit", (
        "typecheck:tsc must remain available as a TypeScript 5 SECOND OPINION for "
        "triaging a red gate (is this my code, or a known typescript-go bug?). "
        "It is NOT an equivalent check and NOT a revert path: the two "
        "compilers check different programs under different default rules, "
        "and no CI lane proves this script still passes."
    )


def test_typescript_is_pinned_exactly_at_the_root(root_pkg: dict):
    """The compiler that gates CI must never move on an unrelated install.

    An exact pin makes a compiler change an explicit, reviewable commit.
    """
    version = root_pkg.get("devDependencies", {}).get("typescript")
    assert version is not None, "typescript must be in ROOT devDependencies"
    assert not version.startswith(
        ("^", "~", ">=", ">", "<")
    ), f"the gate compiler must be pinned exactly (no range prefix), got {version!r}"
    assert version.startswith("7."), (
        f"the gate must run TypeScript 7 (the native Go compiler), got {version!r}"
    )


def test_dead_native_preview_channel_does_not_creep_back(client_pkg: dict):
    """``@typescript/native-preview`` shipped the Go compiler before it
    landed in mainline ``typescript``. That channel stopped publishing at
    the 7.0 GA (last build 2026-07-07) and its bin is ``tsgo``, not
    ``tsc`` — so a reinstall of it would silently fork the gate.
    """
    assert "@typescript/native-preview" not in client_pkg.get("devDependencies", {}), (
        "@typescript/native-preview is a dead channel superseded by "
        "typescript@7 — the native compiler now ships in the mainline package"
    )


def test_client_keeps_typescript_5_for_typescript_eslint(client_pkg: dict):
    """Do NOT 'clean this up' by unifying on one TypeScript.

    ``typescript-eslint`` loads the TypeScript API at module scope and
    declares a peer range that excludes 6.x and 7.x. Under pnpm,
    ``strict-peer-dependencies=true`` made a bad bump a hard install
    failure; bun has no strict-peer mode and never errors on peer
    conflicts (oven-sh/bun#9135), so THIS TEST is now the only guard
    keeping the client on a TypeScript major that typescript-eslint's
    peer range accepts.
    """
    version = client_pkg.get("dependencies", {}).get("typescript")
    assert version is not None and version.startswith("^5."), (
        "client must keep typescript ^5.x for typescript-eslint's peer range; "
        f"got {version!r}"
    )


@pytest.mark.parametrize(
    "chunk_name",
    [
        "vendor-react",
        "vendor-flow",
        "vendor-radix",
        "vendor-icons",
        "vendor-query",
        "vendor-markdown",
    ],
)
def test_vite_config_declares_required_vendor_chunk(client_dir: Path, chunk_name: str):
    """Vite must split the heavy npm libs into named vendor chunks so
    the main bundle stays lean and dep churn doesn't bust the user's
    HTTP cache.
    """
    src = (client_dir / "vite.config.js").read_text(encoding="utf-8")
    assert "manualChunks" in src
    assert chunk_name in src, f"vite.config.js missing chunk {chunk_name!r}"


def test_vite_config_splits_reactflow(client_dir: Path):
    """reactflow specifically must be split out of the main bundle —
    it's the largest legitimate library and only canvas pages need it.
    """
    src = (client_dir / "vite.config.js").read_text(encoding="utf-8")
    assert "reactflow" in src


def test_vite_config_targets_es2022(client_dir: Path):
    """ES2022 unlocks native ``findLast``, optional-chaining
    assignment, class-fields without polyfills (Chrome 94+, FF 93+,
    Safari 15.4+ — within React 19 / Tailwind 4's baseline).
    """
    src = (client_dir / "vite.config.js").read_text(encoding="utf-8")
    assert re.search(
        r"target:\s*['\"]es2022['\"]", src
    ), "vite.config.js must declare `target: 'es2022'` in build options"


def test_vite_config_chunk_warning_below_one_megabyte(client_dir: Path):
    """The chunk-size warning must be tighter than the original 1500 KB
    so future regressions surface at build time.
    """
    src = (client_dir / "vite.config.js").read_text(encoding="utf-8")
    match = re.search(r"chunkSizeWarningLimit:\s*(\d+)", src)
    assert match is not None, "chunkSizeWarningLimit must be set in vite.config.js"
    assert int(match.group(1)) <= 1000, (
        f"chunkSizeWarningLimit={match.group(1)} is too lax — must be ≤1000 "
        "to catch chunk-size regressions"
    )


def test_tsconfig_drops_baseurl_and_sets_typeroots(client_dir: Path):
    """TS 7 / tsgo removed the deprecated ``baseUrl`` option.
    ``typeRoots`` is the explicit replacement for telling the compiler
    where to find ``@types/*`` packages — needed because the symlinked
    ``node_modules`` layout (pnpm before, bun's isolated linker now)
    can confuse auto-discovery.
    """
    src = (client_dir / "tsconfig.json").read_text(encoding="utf-8")
    assert not re.search(r'^\s*"baseUrl"', src, re.MULTILINE), (
        "TS 7 removed baseUrl — remove it; paths still resolve relative "
        "to tsconfig.json without it"
    )
    assert re.search(
        r'"typeRoots":\s*\[\s*"\./node_modules/@types"\s*\]',
        src,
    ), "typeRoots must point at ./node_modules/@types for tsgo + symlinked node_modules"
    # The path alias must survive the baseUrl removal.
    assert re.search(
        r'"@/\*":\s*\["\./src/\*"\]', src
    ), "the `@/*` -> `./src/*` alias must remain configured"


def test_vite_env_dts_references_google_maps(client_dir: Path):
    """``@types/google.maps`` exposes a global ``google.maps`` namespace
    (no module export). tsgo's auto-discovery doesn't pick it up
    reliably through symlinked node_modules (pnpm before, bun's isolated
    linker now), so the canonical Google-recommended
    pattern (a triple-slash reference) is applied once in the
    Vite-injected ambient declarations file.

    Ref: https://developers.google.com/maps/documentation/javascript/using-typescript
    """
    src = (client_dir / "src" / "vite-env.d.ts").read_text(encoding="utf-8")
    assert re.search(
        r"///\s*<reference\s+types=[\"']google\.maps[\"']\s*/>", src
    ), "vite-env.d.ts must triple-slash-reference google.maps"


def test_test_setup_intersection_observer_has_scroll_margin(client_dir: Path):
    """TS 7's lib.dom.d.ts (and Chromium 120+) requires
    ``scrollMargin: string`` on IntersectionObserver. The vitest stub
    must declare it or type-checks fail.
    """
    src = (client_dir / "src" / "test" / "setup.ts").read_text(encoding="utf-8")
    assert "IntersectionObserverStub" in src
    assert re.search(
        r"scrollMargin\s*=\s*['\"]['\"]", src
    ), "IntersectionObserverStub must set scrollMargin to satisfy TS 7"


# ---------------------------------------------------------------------------
# CI gate — predeploy.yml
# ---------------------------------------------------------------------------


def _step_by_name(job: dict, step_name: str) -> dict | None:
    for step in job.get("steps", []):
        if step.get("name") == step_name:
            return step
    return None


def test_predeploy_typecheck_step_routes_through_workspace_filter(predeploy_yml: dict):
    """The CI typecheck step must invoke the npm script (which delegates
    up to the root TypeScript 7 gate) rather than calling ``tsc``
    directly. Keeps the compiler choice in one place — the ROOT
    ``package.json`` — so it can change without editing the workflow.

    Bun's flag placement matters: ``--filter`` must come AFTER the
    ``run`` subcommand, and the script name goes last (no ``run`` between
    the filter pattern and the script, unlike pnpm).
    """
    job = predeploy_yml["jobs"]["build-and-lint"]
    step = _step_by_name(job, "TypeScript check")
    assert step is not None, "predeploy.yml must define a `TypeScript check` step"
    cmd = step.get("run", "")
    assert cmd.startswith("bun run --filter"), (
        f"predeploy.yml typecheck step must call `bun run --filter ... typecheck`, got {cmd!r}"
    )
    assert (
        CLIENT_PKG_NAME in cmd
    ), f"predeploy.yml typecheck step must filter to {CLIENT_PKG_NAME}, got {cmd!r}"
    assert cmd.rstrip().endswith("typecheck"), (
        f"predeploy.yml typecheck step must end with the script name, got {cmd!r}"
    )
    assert "tsc --noEmit" not in cmd, (
        "predeploy.yml still calls `tsc --noEmit` directly — switch to "
        "the typecheck script so the root TypeScript 7 gate is used"
    )


def test_predeploy_checks_executor_types(predeploy_yml: dict, sidecar_pkg: dict):
    """Bundling transpiles TypeScript without detecting executor type errors."""
    assert sidecar_pkg["scripts"]["typecheck"] == "tsc --noEmit -p tsconfig.json"
    commands = [
        step.get("run", "")
        for step in predeploy_yml["jobs"]["build-and-lint"]["steps"]
    ]
    assert f"bun run --filter {SIDECAR_PKG_NAME} typecheck" in commands


def test_pi_contracts_install_search_dependency_before_running(predeploy_yml: dict):
    """The real SDK search tests run offline and cannot download ripgrep."""
    job = predeploy_yml["jobs"]["build-and-lint"]
    steps = job["steps"]
    contracts = next(i for i, step in enumerate(steps) if "bun run test:pi" in step.get("run", ""))
    setup = next((i for i, step in enumerate(steps)
                  if re.search(r"apt-get\s+install\b[^\n]*\bripgrep\b", step.get("run", ""))), None)
    assert setup is not None, "Install ripgrep explicitly; hosted runners need not include rg"
    assert job["runs-on"] == "ubuntu-latest", "Update dependency provisioning when changing the Pi test runner"
    assert setup < contracts
    assert "rg --version" in steps[setup]["run"]
    assert "if" not in steps[setup] and not steps[setup].get("continue-on-error", False)
    assert not steps[contracts].get("continue-on-error", False)


def test_backend_tests_run_on_every_os_with_the_pinned_temporal_cli(predeploy_yml: dict):
    """RFC-0005 Phase 1: the whole server suite runs on Linux, Windows and
    macOS, and its real-server tests get the CLI the app pins, installed by
    the app's own installer, as ``TEMPORAL_TEST_CLI``. Without it every one
    of them skips. Two replay tests run workflow code from older commits
    with ``git show``, so the checkout carries full history.

    Linux and Windows run the suite as two jobs side by side:
    ``tests/temporal`` and the rest. The rest is the suite with that folder
    left out, so every test is in one of the two jobs. Both install the CLI,
    so a real-server test added outside ``tests/temporal`` still runs.

    macOS runs the whole suite as one job, because a third macOS job waiting
    at the same time (with Build + start's) was cancelled when GitHub's
    macOS arm64 runners were short of capacity. Every job that runs
    ``tests/temporal`` runs the replay gate and builds the Pi host.
    """
    job = predeploy_yml["jobs"]["backend-tests"]
    assert job["runs-on"] == "${{ matrix.os }}"
    assert job["strategy"]["fail-fast"] is False
    matrix = job["strategy"]["matrix"]
    assert set(matrix["os"]) == {"ubuntu-latest", "windows-latest"}
    assert set(matrix["shard"]) == {"temporal", "rest"}
    targets = {leg["shard"]: leg["tests"] for leg in matrix["include"] if "os" not in leg}
    assert targets == {"temporal": "tests/temporal", "rest": "tests --ignore=tests/temporal"}
    macos = [leg for leg in matrix["include"] if "os" in leg]
    assert macos == [{"os": "macos-latest", "shard": "all", "tests": "tests"}]
    for name in ("N-1 Temporal replay and identity gate", "Pi host bundle"):
        step = _step_by_name(job, name)
        assert step is not None and step["if"] == "matrix.shard != 'rest'", name
    checkout = job["steps"][0]
    assert checkout["uses"].startswith("actions/checkout@")
    assert checkout["with"]["fetch-depth"] == 0
    names = [step.get("name") for step in job["steps"]]
    cli = _step_by_name(job, "Pinned Temporal CLI")
    assert cli is not None, "backend-tests must install the pinned Temporal CLI"
    assert "if" not in cli, "both jobs of an OS install the pinned Temporal CLI"
    assert "ensure_temporal_binaries" in cli["run"]
    assert "TEMPORAL_TEST_CLI=" in cli["run"] and "GITHUB_ENV" in cli["run"]
    assert names.index("Pinned Temporal CLI") < names.index("pytest")
    tests = _step_by_name(job, "pytest")
    assert "if" not in tests, "both jobs of an OS run their tests"
    assert "uv run pytest ${{ matrix.tests }} " in tests["run"]


def test_the_current_version_has_its_replay_histories(root: Path, root_pkg: dict):
    """RFC-0005 Phase 1: every release records the Temporal histories that the
    next release's replay gate replays (RFC-0004 AG6). The recorder
    (``server/tests/temporal/record_fixtures.py``) runs when a release is cut,
    from the ``chore(release)`` commit, and its set goes into the commit after
    it (``docs-internal/ci_cd.md`` -> Cutting a release). A version without
    ``fixtures/<version>/`` fails here, and so does a set recorded on another
    CLI than the one pinned when it was recorded: installs run the pinned
    server, so its histories are the ones open runs have.
    """
    version = root_pkg["version"]
    fixtures = root / "server" / "tests" / "temporal" / "fixtures" / version
    manifest = fixtures / "manifest.json"
    assert manifest.is_file(), (
        f"No replay histories for {version}: run tests.temporal.record_fixtures (see ci_cd.md, Cutting a release) "
        f"from the version bump commit and commit {fixtures.relative_to(root).as_posix()}/ after it"
    )
    recorded = json.loads(manifest.read_text(encoding="utf-8"))
    assert recorded["release"] == version
    assert recorded["temporal_cli"] == recorded["release_cli_pin"], (
        f"{version}'s histories were recorded on CLI {recorded['temporal_cli']}, not the pinned {recorded['release_cli_pin']}"
    )


# ---------------------------------------------------------------------------
# Release publication — package.json, release.yml, preinstall.js
# ---------------------------------------------------------------------------


def _run_steps(job: dict) -> list[dict]:
    return [step for step in job.get("steps", []) if "run" in step]


def test_root_package_uses_public_zeenie_scope(root_pkg: dict):
    assert root_pkg["name"] == "@zeenie-ai/opencompany"
    assert root_pkg["publishConfig"] == {
        "access": "public",
        "registry": "https://registry.npmjs.org",
    }
    assert root_pkg["bin"] == {
        "company": "./bin/cli.js",
        "machina": "./bin/machina.js",
    }


def test_root_package_uses_canonical_github_urls(root_pkg: dict):
    canonical = "https://github.com/zeenie-ai/OpenCompany"
    assert root_pkg["homepage"] == f"{canonical}#readme"
    assert root_pkg["repository"] == {
        "type": "git",
        "url": f"git+{canonical}.git",
    }
    assert root_pkg["bugs"] == {"url": f"{canonical}/issues"}


def test_npm_release_authenticates_before_publish(
    release_yml: dict,
):
    """``bun pm whoami`` proves the token before ``bun publish`` runs, both
    reading the same ``~/.npmrc`` the auth step wrote from NPM_TOKEN."""
    steps = _run_steps(release_yml["jobs"]["publish-npm"])
    auth_index = next(i for i, step in enumerate(steps) if "_authToken" in step["run"])
    preflight_index = next(i for i, step in enumerate(steps) if "bun pm whoami" in step["run"])
    publish_index = next(i for i, step in enumerate(steps) if "bun publish" in step["run"])

    assert steps[auth_index]["env"]["NPM_TOKEN"] == "${{ secrets.NPM_TOKEN }}"
    assert steps[auth_index]["run"] == "printf '//registry.npmjs.org/:_authToken=%s\\n' \"$NPM_TOKEN\" > ~/.npmrc"
    assert steps[preflight_index]["run"] == "bun pm whoami"
    assert auth_index < preflight_index < publish_index


def test_npm_release_publishes_public_package_with_bun(release_yml: dict):
    """The registry tarball is published by bun; no npm CLI anywhere in the
    release path (npm's provenance attestation went with it)."""
    steps = _run_steps(release_yml["jobs"]["publish-npm"])
    publish = next(step for step in steps if "bun publish" in step["run"])

    assert publish["run"] == "bun publish --access public"
    assert not any(step["run"].startswith("npm ") for step in steps)
    assert not any("setup-node" in str(step.get("uses", "")) for step in release_yml["jobs"]["publish-npm"]["steps"])


def test_github_packages_release_routes_the_scope_through_npmrc(release_yml: dict):
    """bun 1.4 ignores package.json ``publishConfig.registry``, and it keeps
    an .npmrc token only for the registry that same file points at (the
    default or a scoped one) -- ``--registry`` on the command line comes too
    late. So the scope route and the token must sit together in ~/.npmrc.
    Locked after the v0.2.0 mirror publish went to npmjs carrying the GitHub
    token and died with "missing authentication" (docs-internal/errors.md
    #24)."""
    steps = _run_steps(release_yml["jobs"]["publish-github-packages"])
    auth = next(step for step in steps if "_authToken" in step["run"])
    assert "@zeenie-ai:registry=https://npm.pkg.github.com/" in auth["run"]
    assert "//npm.pkg.github.com/:_authToken=" in auth["run"]
    assert auth["env"]["NPM_TOKEN"] == "${{ secrets.GITHUB_TOKEN }}"
    assert any(step["run"] == "bun publish" for step in steps)
    assert not any("publishConfig" in step["run"] for step in steps)


def test_release_dispatch_republishes_an_existing_tag(release_yml: dict):
    """Manual dispatch exists to redo the publish of a tag that already
    exists (a lapsed token, a failed mirror). It must check out that tag --
    a shallow checkout of main has no tags for ``company version sync`` and
    would otherwise pack untagged code -- and let one registry be chosen so
    a registry that already holds the version is not published to again."""
    triggers = release_yml.get("on") or release_yml[True]
    inputs = triggers["workflow_dispatch"]["inputs"]
    assert inputs["tag"]["required"] is True
    assert set(inputs["registries"]["options"]) == {"both", "npmjs", "github-packages"}
    assert inputs["registries"]["default"] == "both"

    for job_name, skipped_for in (
        ("publish-npm", "github-packages"),
        ("publish-github-packages", "npmjs"),
    ):
        job = release_yml["jobs"][job_name]
        assert job["if"] == (
            f"github.event_name == 'push' || inputs.registries != '{skipped_for}'"
        )
        checkout = next(
            step for step in job["steps"] if "actions/checkout" in str(step.get("uses", ""))
        )
        assert checkout["with"]["ref"] == "${{ inputs.tag || github.ref }}"


@pytest.mark.parametrize("scope", ["@zeenie", "@zeenie-ai"])
def test_preinstall_cleans_scoped_npm_temp_directories(
    preinstall_js_src: str, scope: str
):
    assert repr(scope) in preinstall_js_src
    assert (
        "cleanupTempDirectories(resolve(nodeModules, scope), scopedTempPrefixes)"
        in preinstall_js_src
    )
    assert "prefixes.some((prefix) => name.startsWith(prefix))" in preinstall_js_src


def test_preinstall_does_not_touch_unrelated_unscoped_opencompany_temps(
    preinstall_js_src: str,
):
    assert "const legacyTempPrefixes = ['.machina-']" in preinstall_js_src
    assert (
        "cleanupTempDirectories(nodeModules, legacyTempPrefixes)"
        in preinstall_js_src
    )
    assert "cleanupTempDirectories(nodeModules, scopedTempPrefixes)" not in preinstall_js_src


def test_preinstall_never_removes_current_package_directory(preinstall_js_src: str):
    assert "const currentPackageDir = resolve(__dirname, '..')" in preinstall_js_src
    assert "if (fullPath === currentPackageDir) continue" in preinstall_js_src


def test_preinstall_gates_source_checkouts_to_bun(preinstall_js_src: str):
    """The dev-PM gate keys on ``bunfig.toml`` (committed, excluded from
    the published tarball by the ``files`` allowlist) and on the user agent
    starting with ``bun``. Bun's UA contains the literal ``npm/?``
    substring, so a substring match on ``npm`` would misfire — the gate
    must use a prefix check. A published tarball (no bunfig.toml) never
    trips the gate, whatever installed it.
    """
    assert "bunfig.toml" in preinstall_js_src
    assert "agent.startsWith('bun')" in preinstall_js_src
    assert "pnpm-workspace" not in preinstall_js_src


def test_files_allowlist_excludes_terraform_state(root_pkg: dict):
    """``cli/`` ships whole, so a local ``terraform apply`` against a module in
    ``cli/terraform/`` leaves state files that ``bun pm pack`` would bundle into
    the tarball ``company deploy up --source local`` uploads. The state records
    instance ids, IPs and URLs; it must never leave the machine."""
    files = root_pkg.get("files", [])
    assert "!**/*.tfstate" in files
    assert "!**/*.tfstate.*" in files


def test_root_manifest_declares_bun_as_the_dev_package_manager(root_pkg: dict):
    """The ``packageManager`` pin is read by ``oven-sh/setup-bun`` in CI
    and doubles as the read-floor for ``bun.lock`` (the ranged overrides
    force lockfileVersion 3, which older bun cannot parse). The security
    pins that lived in ``pnpm.overrides`` must survive at the top level.
    """
    assert root_pkg.get("packageManager", "").startswith("bun@")
    assert "pnpm" not in root_pkg, (
        "the pnpm config block must not resurface — its overrides moved to "
        "the top-level 'overrides' key and peerDependencyRules has no bun "
        "equivalent"
    )
    overrides = root_pkg.get("overrides", {})
    assert overrides, "top-level overrides (security pins) must exist"
    assert any("@<" in key or "@>=" in key for key in overrides), (
        "the version-ranged override keys (e.g. 'esbuild@<0.28.1') must be "
        "preserved verbatim"
    )
    assert root_pkg.get("workspaces") == ["client", "server/nodejs"], (
        "workspaces must list both member PATHS — pnpm-workspace.yaml is gone "
        "and bun reads only this array"
    )


def test_root_scripts_never_hop_through_npm_or_node(root_pkg: dict):
    """Every root script that reaches another package's script does so via
    ``bun --cwd=<dir> run`` (the ``=`` form — bun 1.4 rejects the
    space-separated spelling), and the lifecycle hooks run their scripts
    under bun: there is no Node on the machine of a ``bun add -g`` user.
    """
    for name, cmd in root_pkg["scripts"].items():
        assert "npm run" not in cmd and "npx " not in cmd, (
            f"root script {name!r} hops through npm: {cmd!r}"
        )
        assert not cmd.startswith("node ") and " node " not in f" {cmd} ", (
            f"root script {name!r} invokes node directly: {cmd!r}"
        )
    for hook in ("preinstall", "postinstall", "preuninstall"):
        assert root_pkg["scripts"][hook].startswith("bun scripts/"), hook
    assert root_pkg["scripts"]["client:start"] == "bun --cwd=client run start"
    assert root_pkg["scripts"]["test:frontend"] == "bun --cwd=client run test"


def test_root_package_declares_bun_engine_and_no_express(root_pkg: dict):
    """``engines`` names bun, the runtime of the launcher and the sidecar;
    the root ``express`` dependency (once a hack so the npm-tarball install
    could run the sidecar's external express) is gone — the sidecar bundle
    inlines it."""
    engines = root_pkg.get("engines", {})
    assert "bun" in engines and "node" not in engines
    assert "express" not in root_pkg.get("dependencies", {})


def test_installers_provision_through_the_shim_not_a_guessed_package_root(root: Path):
    """``bun add -g`` runs no dependency lifecycle scripts, so the installers
    provision explicitly. They must do it through ``company provision``
    (the shim knows its own package root) and never by spelling bun's global
    package directory, which differs by platform and configuration (on
    Windows 1.4 it landed in the user profile, not under BUN_INSTALL)."""
    for rel in ("install.sh", "install.ps1", "cli/terraform/gcp/startup.sh.tftpl"):
        src = (root / rel).read_text(encoding="utf-8")
        assert "provision" in src, rel
        assert "install/global/node_modules" not in src, rel
        assert "scripts/install.js" not in src, rel
        # bun walks up from its (initially empty) global dir to the first
        # package.json; a stray one in $HOME hijacks the install (errors.md
        # 23). Every installer seeds the global dir's own manifest first.
        assert "install/global" in src.replace("\\", "/") and "private" in src, rel
    launcher = (root / "bin" / "cli.js").read_text(encoding="utf-8")
    assert "function provision(" in launcher
    assert "function ensureProvisioned(" in launcher
    assert "cmd === 'provision'" in launcher


def test_launcher_and_install_scripts_run_under_bun(root: Path):
    """The ``company`` bin and the lifecycle scripts carry a bun shebang, so
    a global install runs them on bun (npm's cmd-shim on Windows and the
    symlinked bin on POSIX both honour it)."""
    for rel in ("bin/cli.js", "bin/machina.js", "scripts/install.js", "scripts/preinstall.js", "scripts/postinstall.js"):
        first = (root / rel).read_text(encoding="utf-8").splitlines()[0]
        assert first == "#!/usr/bin/env bun", f"{rel}: {first!r}"


def test_launcher_never_falls_back_to_npm(root: Path):
    """bun is required everywhere, so the launcher stops with a pointer to
    bun when it is missing instead of spawning npm or npx. ``doctor`` no
    longer lists packages that are not root dependencies (edgymeow lives in
    the shared packages tree; agent-browser is retired)."""
    launcher = (root / "bin" / "cli.js").read_text(encoding="utf-8")
    for needle in ("npm.cmd", "'npm'", "npx", "--npmPackages"):
        assert needle not in launcher, f"bin/cli.js still contains {needle!r}"
    # Compare parsed hosts, not a substring: "https://bun.sh.example" would
    # pass a substring check (CodeQL py/incomplete-url-substring-sanitization).
    hosts = [urlparse(url).hostname for url in re.findall(r"https?://[^\s'\"`)]+", launcher)]
    assert any(host == "bun.sh" for host in hosts), "bin/cli.js no longer points at bun.sh"


def test_bunfig_pins_the_isolated_linker(root: Path):
    """``linker = "isolated"`` preserves pnpm's phantom-dependency guard
    (symlinked layout); the tsgo typeRoots / vite-env.d.ts workarounds
    asserted above depend on it. bun.lock's configVersion=1 implies the
    same default, but the explicit bunfig makes the choice reviewable.
    """
    src = (root / "bunfig.toml").read_text(encoding="utf-8")
    assert re.search(r'^linker\s*=\s*"isolated"', src, re.MULTILINE), (
        'bunfig.toml must pin linker = "isolated"'
    )


# ---------------------------------------------------------------------------
# postinstall — scripts/install.js
# ---------------------------------------------------------------------------

# Single source of truth for parsing install.js's compileall command line.
# Must match the shape that build.py emits exactly:
#     uv run python -m compileall -q -j 0 <dirs...>
# No -O: runtimes launch python without -O and per PEP 488 only load
# plain .pyc — .opt-1.pyc output would never be used.
_INSTALL_JS_COMPILEALL_RE = re.compile(
    r"""['"]uv\s+run\s+python\s+-m\s+compileall\s+-q\s+-j\s+0\s+([^'"]+)['"]"""
)


def test_install_js_compileall_command_shape(install_js_src: str):
    """End-user ``npm install opencompany`` runs install.js. The
    compileall step must use the same shape as ``company build`` —
    ``uv run python -m compileall -q -j 0`` (plain .pyc, no -O) — so
    cold-start gains apply to the npm-tarball path too.
    """
    assert (
        _INSTALL_JS_COMPILEALL_RE.search(install_js_src) is not None
    ), "install.js must run `uv run python -m compileall -q -j 0 ...`"


def test_server_pyproject_enables_uv_compile_bytecode(root: Path):
    """``[tool.uv] compile-bytecode = true`` must stay set in
    server/pyproject.toml — uv's default is false, which leaves all
    site-package ``.py`` files to compile lazily on the FIRST import
    after a fresh ``uv sync`` (tens of seconds on a post-clean cold
    boot). The compileall step above only covers project source; this
    setting covers ``.venv/``.
    """
    import tomllib

    pyproject = tomllib.loads(
        (root / "server" / "pyproject.toml").read_text(encoding="utf-8")
    )
    assert pyproject.get("tool", {}).get("uv", {}).get("compile-bytecode") is True, (
        "server/pyproject.toml must set [tool.uv] compile-bytecode = true "
        "(cold-boot bytecode precompilation for site-packages)"
    )


def test_install_js_compileall_paths_match_source_dirs_constant(install_js_src: str):
    """install.js's path list and ``build.COMPILEALL_SOURCE_DIRS`` must
    match exactly. Drift means the npm-tarball install would compile a
    different set of files than ``company build``.
    """
    match = _INSTALL_JS_COMPILEALL_RE.search(install_js_src)
    assert match is not None, "compileall invocation not found in install.js"
    install_paths = tuple(match.group(1).split())
    assert install_paths == build.COMPILEALL_SOURCE_DIRS, (
        "install.js compileall paths drift from COMPILEALL_SOURCE_DIRS:\n"
        f"  install.js: {install_paths!r}\n"
        f"  constant  : {build.COMPILEALL_SOURCE_DIRS!r}"
    )


def test_install_js_compileall_is_non_fatal(install_js_src: str):
    """install.js's compileall call must be wrapped in try/catch with a
    non-fatal warning. A malformed source file in a future commit
    would otherwise fail every user's install — the runtime
    regenerates pyc on first import anyway.
    """
    pattern = re.compile(
        r"try\s*\{[^}]*compileall[^}]*\}\s*catch\s*\([^)]*\)\s*\{[^}]*[Ww]arning[^}]*\}",
        re.DOTALL,
    )
    assert pattern.search(install_js_src) is not None, (
        "compileall call in install.js must be wrapped in a try/catch "
        "with a Warning log so it stays non-fatal"
    )


# ---------------------------------------------------------------------------
# Desktop release workflow — one draft per tag, drafted from the tag message
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def desktop_release_yml(root: Path) -> dict:
    path = root / ".github" / "workflows" / "desktop-release.yml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def test_desktop_release_drafts_from_the_tag_before_the_matrix_builds(
    desktop_release_yml: dict,
):
    """``prepare`` creates the one draft the three legs upload into, titled
    and annotated from the tag message; ``finalize`` only undrafts it."""
    jobs = desktop_release_yml["jobs"]
    assert jobs["build"]["needs"] == "prepare"
    assert "build" in jobs["finalize"]["needs"]

    draft = next(
        step for step in jobs["prepare"]["steps"] if "gh release create" in step.get("run", "")
    )
    assert draft["if"] == "github.event_name == 'push'"
    for flag in ("--draft", "--verify-tag", "--notes-file"):
        assert flag in draft["run"]
    assert "git/tags/" in draft["run"]  # the notes are the tag object's message
    assert "gh release view" in draft["run"]  # idempotent on a workflow re-run

    undraft = next(
        step for step in jobs["finalize"]["steps"] if "gh release edit" in step.get("run", "")
    )
    assert "--draft=false" in undraft["run"]


def test_desktop_release_publishes_only_after_the_predeploy_checks(
    desktop_release_yml: dict,
):
    """The legs build while the checks run, but ``finalize`` publishes the
    draft only after the same predeploy gate ``release.yml`` uses has passed
    on the tag: Windows and Linux installs update themselves as soon as the
    release is public, so a red test suite must never reach them."""
    jobs = desktop_release_yml["jobs"]
    assert jobs["predeploy"]["uses"] == "./.github/workflows/predeploy.yml"
    assert jobs["predeploy"]["if"] == "github.event_name == 'push'"
    assert sorted(jobs["finalize"]["needs"]) == ["build", "predeploy"]


def test_desktop_release_refuses_a_version_that_does_not_match_the_tag(
    desktop_release_yml: dict,
):
    """The tag-triggered desktop build ships the committed desktop version
    (``bun run sync-version`` copies the root package.json; nothing there
    reads the tag), so a forgotten release bump must fail before any upload."""
    steps = desktop_release_yml["jobs"]["build"]["steps"]
    names = [step.get("name", "") for step in steps]
    sync_index = names.index("Sync version")
    guard_index = names.index("Version must match the tag")
    dist_index = next(i for i, step in enumerate(steps) if "bun run dist" in step.get("run", ""))
    assert sync_index < guard_index < dist_index

    guard = steps[guard_index]
    assert guard["if"] == "github.event_name == 'push'"
    assert guard["shell"] == "bash"
    assert "exit 1" in guard["run"]


def test_desktop_release_checks_the_mac_signature_users_download(
    root: Path, desktop_release_yml: dict
):
    """An app whose signature does not seal the bundle is "damaged" to macOS
    once downloaded, with no way to open it (issue #154: v0.3.1 shipped with
    ``mac.identity: null``). electron-builder.yml must sign, and after the
    build the macOS leg must run ``codesign --verify --deep --strict`` on the
    app inside the DMG and the zip, which is what users install."""
    builder_yml = root / "desktop" / "electron-builder.yml"
    builder = yaml.safe_load(builder_yml.read_text(encoding="utf-8"))
    assert builder["mac"]["identity"] == "-", (
        "macOS signs ad-hoc until a Developer ID certificate exists; "
        "identity null skips signing and ships a 'damaged' app"
    )

    steps = desktop_release_yml["jobs"]["build"]["steps"]
    dist_index = next(i for i, step in enumerate(steps) if "bun run dist" in step.get("run", ""))
    verify_index = next(
        i for i, step in enumerate(steps) if "codesign --verify" in step.get("run", "")
    )
    assert dist_index < verify_index

    verify = steps[verify_index]
    assert verify["if"] == "runner.os == 'macOS'"
    for needle in ("--deep", "--strict", "OpenCompany-macos-arm64.dmg", "OpenCompany-macos-arm64.zip"):
        assert needle in verify["run"]


# ---------------------------------------------------------------------------
# Runner retry — a job no runner picked up goes back in the queue
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def runner_retry_yml(root: Path) -> dict:
    path = root / ".github" / "workflows" / "runner-retry.yml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _triggers(workflow: dict) -> dict:
    """A workflow's ``on`` block, keyed by event. PyYAML reads the bare key
    ``on`` as YAML 1.1's boolean ``True``."""
    triggers = workflow[True] if True in workflow else workflow["on"]
    if isinstance(triggers, str):
        return {triggers: None}
    return triggers if isinstance(triggers, dict) else dict.fromkeys(triggers)


def test_runner_retry_follows_every_workflow_that_has_its_own_trigger(
    root: Path, runner_retry_yml: dict
):
    """GitHub cancels a job that got no runner within 15 minutes, and its run
    fails although no step ran (its hosted macOS arm64 runners have been
    short of capacity since November 2026). ``runner-retry.yml`` re-runs such
    a job, but only in the workflows its ``workflow_run`` trigger names, and
    that trigger takes names, not a pattern: a workflow added without being
    listed there would fail for good on a missing runner.

    Listed is every workflow with a trigger of its own. ``predeploy.yml`` is
    only called, so its jobs are part of the calling run, and the retry
    workflow does not follow itself.
    """
    own_trigger = set()
    for path in (root / ".github" / "workflows").glob("*.yml"):
        workflow = yaml.safe_load(path.read_text(encoding="utf-8"))
        if set(_triggers(workflow)) - {"workflow_call", "workflow_run"}:
            own_trigger.add(workflow["name"])
    followed = _triggers(runner_retry_yml)["workflow_run"]
    assert followed["types"] == ["completed"]
    assert sorted(followed["workflows"]) == sorted(own_trigger)


def test_runner_retry_holds_only_the_right_to_rerun(runner_retry_yml: dict):
    """A ``workflow_run`` workflow runs with this repository's token even when
    the run it follows came from a fork's pull request. So the job has one
    permission, checks out nothing, uses no action, and reads the run id and
    attempt from its environment instead of having them pasted into the
    script. It runs only for a failed run: a run someone cancelled concludes
    ``cancelled``, which is how cancelling a run stops the re-runs."""
    assert runner_retry_yml["permissions"] == {}
    job = runner_retry_yml["jobs"]["rerun"]
    assert job["if"] == "github.event.workflow_run.conclusion == 'failure'"
    assert job["permissions"] == {"actions": "write"}
    (step,) = job["steps"]
    assert "uses" not in step
    assert "${{" not in step["run"]
    assert job["env"]["RUN_ID"] == "${{ github.event.workflow_run.id }}"
    assert job["env"]["ATTEMPT"] == "${{ github.event.workflow_run.run_attempt }}"


_RETRY_REPO = "example/repo"
_RETRY_RUN = "101"
_RERUN_FAILED_JOBS = [["gh", "run", "rerun", _RETRY_RUN, "--repo", _RETRY_REPO, "--failed"]]


def _job(name: str, conclusion: str | None, runner_id: int | None = 0, steps: int = 0) -> dict:
    """A job as GitHub's REST API lists it, cut to the fields the step reads."""
    return {
        "name": name,
        "conclusion": conclusion,
        "runner_id": runner_id,
        "steps": [{"number": number} for number in range(1, steps + 1)],
    }


# What run 47835742562 listed for the job no macOS runner picked up:
# cancelled, runner_id 0, no steps.
_NEVER_STARTED = _job("predeploy / Build + start (macos-latest)", "cancelled")
_PASSED = _job("predeploy / CLI tests", "success", runner_id=1000005109, steps=7)
_SKIPPED = _job("Publish to npm", "skipped", runner_id=None)
_FAILED = _job("predeploy / Backend tests (ubuntu-latest, rest)", "failure", runner_id=1000005116, steps=12)
_STOPPED = _job("predeploy / Backend tests (macos-latest, all)", "cancelled", runner_id=1000005100, steps=5)
_STOPPED_EARLY = _job("predeploy / Build + start (windows-latest)", "cancelled", runner_id=1000005111)
_STOPPED_UNLISTED = _job("predeploy / Build + start (ubuntu-latest)", "cancelled", steps=3)
_FAILED_UNSTARTED = _job("predeploy / Build + lint", "failure")
_TIMED_OUT_UNSTARTED = _job("predeploy / Build + start (macos-latest)", "timed_out")
_UNFINISHED = _job("predeploy / Build + start (macos-latest)", None)


def _run_retry_step(
    workflow: dict,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    pages: list[dict],
    attempt: int,
    run_attempt: int | None = None,
    rerun_exit_code: int = 0,
) -> list[list[str]]:
    """Run the step's script as the runner does, with ``gh`` replaced. The run
    answers that it is at ``run_attempt`` (the event's own attempt unless
    given), the job listing answers ``pages``, and the re-run call exits with
    ``rerun_exit_code``. Returns the ``gh`` calls made after the two reads."""
    job = workflow["jobs"]["rerun"]
    the_run = f"repos/{_RETRY_REPO}/actions/runs/{_RETRY_RUN}"
    jobs_of_the_attempt = f"{the_run}/attempts/{attempt}/jobs?per_page=100"
    answers = {
        the_run: {"run_attempt": attempt if run_attempt is None else run_attempt},
        jobs_of_the_attempt: pages,
    }
    calls: list[list[str]] = []

    def gh(argv: list[str], check: bool = False, **_kwargs: object) -> subprocess.CompletedProcess:
        calls.append(argv)
        if argv[:2] == ["gh", "api"]:
            return subprocess.CompletedProcess(argv, 0, json.dumps(answers[argv[-1]]), "")
        finished = subprocess.CompletedProcess(argv, rerun_exit_code, "", "")
        if check:
            finished.check_returncode()
        return finished

    monkeypatch.setattr(subprocess, "run", gh)
    monkeypatch.setenv("REPO", _RETRY_REPO)
    monkeypatch.setenv("RUN_ID", _RETRY_RUN)
    monkeypatch.setenv("ATTEMPT", str(attempt))
    monkeypatch.setenv("MAX_ATTEMPTS", job["env"]["MAX_ATTEMPTS"])
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "summary.md"))
    exec(compile(job["steps"][0]["run"], "runner-retry.yml", "exec"), {})

    read_run, listing, *later = calls
    assert read_run == ["gh", "api", the_run]
    assert listing == ["gh", "api", "--paginate", "--slurp", jobs_of_the_attempt]
    return later


@pytest.mark.parametrize(
    ("pages", "calls"),
    [
        pytest.param([{"jobs": [_PASSED, _NEVER_STARTED, _SKIPPED]}], _RERUN_FAILED_JOBS, id="a job got no runner"),
        pytest.param([{"jobs": [_PASSED]}, {"jobs": [_NEVER_STARTED]}], _RERUN_FAILED_JOBS, id="that job is on a later page"),
        pytest.param([{"jobs": [_NEVER_STARTED, _FAILED]}], [], id="another job failed after starting"),
        pytest.param([{"jobs": [_NEVER_STARTED]}, {"jobs": [_FAILED]}], [], id="the failed job is on a later page"),
        pytest.param([{"jobs": [_STOPPED]}], [], id="a job was cancelled after starting"),
        pytest.param([{"jobs": [_STOPPED_EARLY]}], [], id="a job was cancelled on a runner before its first step"),
        pytest.param([{"jobs": [_STOPPED_UNLISTED]}], [], id="a cancelled job ran steps but lists no runner"),
        pytest.param([{"jobs": [_FAILED_UNSTARTED]}], [], id="a job failed, not cancelled, before it started"),
        pytest.param([{"jobs": [_TIMED_OUT_UNSTARTED]}], [], id="a job timed out, not cancelled, before it started"),
        pytest.param([{"jobs": [_NEVER_STARTED, _UNFINISHED]}], [], id="another job has no conclusion"),
        pytest.param([{"jobs": [_PASSED, _SKIPPED]}], [], id="no job failed"),
    ],
)
def test_runner_retry_reruns_only_jobs_that_never_started(
    runner_retry_yml: dict,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    pages: list[dict],
    calls: list[list[str]],
):
    """The step runs here as written in the workflow, on job listings shaped
    like the API's. A job that never started ran nothing, so putting it back
    in the queue repeats nothing. ``gh run rerun --failed`` re-runs every
    failed job of the run, though, so one job that failed after starting (a
    test failure, a timeout, a runner that died) leaves the whole run alone:
    that failure is for a person to read. A skipped job is not a failed one
    (the publish jobs behind a failed gate), and a job list longer than one
    page is read to its end.
    """
    assert _run_retry_step(runner_retry_yml, monkeypatch, tmp_path, pages, attempt=1) == calls


def test_runner_retry_stops_at_its_attempt_limit(
    runner_retry_yml: dict, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    """Each attempt that ends without a runner starts the workflow again, so
    ``MAX_ATTEMPTS`` is what ends the loop when capacity does not come back."""
    limit = int(runner_retry_yml["jobs"]["rerun"]["env"]["MAX_ATTEMPTS"])
    pages = [{"jobs": [_NEVER_STARTED]}]
    assert _run_retry_step(runner_retry_yml, monkeypatch, tmp_path, pages, limit - 1) == _RERUN_FAILED_JOBS
    assert _run_retry_step(runner_retry_yml, monkeypatch, tmp_path, pages, limit) == []


def test_runner_retry_leaves_a_run_that_has_moved_on(
    runner_retry_yml: dict, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    """The re-run call names a run, not an attempt: it re-runs the failed jobs
    of whichever attempt the run is at. The step decides from the jobs of the
    attempt its event is about, so it acts only while the run is still at that
    attempt. A person who re-ran the run meanwhile, or who re-runs this
    workflow for an old attempt, must not get the newer attempt's real
    failures run again."""
    pages = [{"jobs": [_NEVER_STARTED]}]
    assert _run_retry_step(runner_retry_yml, monkeypatch, tmp_path, pages, attempt=1, run_attempt=2) == []


def test_runner_retry_fails_when_github_refuses_the_rerun(
    runner_retry_yml: dict, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    """A refused re-run fails the step, so the run shows red and nothing
    reports a re-run that did not happen."""
    pages = [{"jobs": [_NEVER_STARTED]}]
    with pytest.raises(subprocess.CalledProcessError):
        _run_retry_step(runner_retry_yml, monkeypatch, tmp_path, pages, attempt=1, rerun_exit_code=1)
    assert not (tmp_path / "summary.md").exists()


def test_runner_retry_reports_job_names_as_plain_text(
    runner_retry_yml: dict,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
):
    """A job's name comes from the workflow files of the run that is read, and
    a pull request from a fork can change those. The runner acts on a command
    such as ``##[error]text`` anywhere in a line a step prints, and the step
    summary is Markdown. So a name is put on one line, that line is printed
    between GitHub's ``stop-commands`` pair with a token made for it, and the
    summary holds it as code. The warning annotation, which is a command of
    the step's own, carries no name."""
    hostile = _job("build\n::error::fake ##[error]fake\n```\n[link](https://example.invalid)", "cancelled")
    pages = [{"jobs": [hostile]}]
    name_on_one_line = "build ::error::fake ##[error]fake ``` [link](https://example.invalid)"

    assert _run_retry_step(runner_retry_yml, monkeypatch, tmp_path, pages, attempt=1) == _RERUN_FAILED_JOBS
    stop, line, resume = capsys.readouterr().out.splitlines()
    token = stop.removeprefix("::stop-commands::")
    assert len(token) == 32
    assert stop == f"::stop-commands::{token}"
    assert line.startswith(f"Run {_RETRY_RUN}, attempt 1: no runner picked up {name_on_one_line}.")
    assert resume == f"::{token}::"
    assert (tmp_path / "summary.md").read_text(encoding="utf-8") == f"```\n{line}\n```\n"

    limit = int(runner_retry_yml["jobs"]["rerun"]["env"]["MAX_ATTEMPTS"])
    assert _run_retry_step(runner_retry_yml, monkeypatch, tmp_path, pages, attempt=limit) == []
    warning, stop, line, resume = capsys.readouterr().out.splitlines()
    assert warning.startswith("::warning::")
    assert "fake" not in warning
    assert stop.startswith("::stop-commands::")
    assert name_on_one_line in line
    assert resume != f"::{token}::"


# ---------------------------------------------------------------------------
# Docker image — toolchain pins shared with CI and the desktop bundle
# ---------------------------------------------------------------------------


def test_docker_image_pins_match_the_bun_and_uv_pins(root: Path, root_pkg: dict):
    """``docker/Dockerfile`` copies bun and uv out of their official images.
    Those tags repeat pins that live elsewhere: bun in the root
    ``packageManager`` (what CI's setup-bun reads) and in
    ``desktop/runtimes.json`` (the desktop bundle), and uv in
    ``desktop/runtimes.json``. A bump in one place must move the others, or
    the image builds with a different toolchain than CI and the desktop app.
    """
    dockerfile = (root / "docker" / "Dockerfile").read_text(encoding="utf-8")
    bun = re.search(r"^FROM oven/bun:(\d+\.\d+\.\d+)\S* AS bun$", dockerfile, re.MULTILINE)
    uv = re.search(r"^FROM ghcr\.io/astral-sh/uv:(\d+\.\d+\.\d+) AS uv$", dockerfile, re.MULTILINE)
    assert bun and uv, "docker/Dockerfile must copy bun and uv from pinned official images"

    assert f"bun@{bun.group(1)}" == root_pkg["packageManager"]
    runtimes = json.loads((root / "desktop" / "runtimes.json").read_text(encoding="utf-8"))
    assert uv.group(1) == runtimes["uv"]["version"]
    assert runtimes["bun"]["version"] == bun.group(1)


def test_docker_port_matches_the_template_port(root: Path):
    """``EXPOSE`` and the compose mapping repeat ``PORT`` from
    ``.env.template`` (the image resolves the real bind at start). A template
    change that left them behind would publish a port nothing listens on.
    """
    from cli.config import _load_env_file

    port = _load_env_file(root / ".env.template")["PORT"]
    dockerfile = (root / "docker" / "Dockerfile").read_text(encoding="utf-8")
    assert re.findall(r"^EXPOSE (\d+)$", dockerfile, re.MULTILINE) == [port]

    compose = yaml.safe_load((root / "docker-compose.yml").read_text(encoding="utf-8"))
    ports = compose["services"]["opencompany"]["ports"]
    assert [mapping.rsplit(":", 1)[1] for mapping in ports] == [port]
