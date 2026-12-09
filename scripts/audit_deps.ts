#!/usr/bin/env bun
/**
 * Dependency audit for one bun tree: the repository root, desktop/ or server/pi/.
 *
 * Each tree's `audit:deps` script runs this from its own folder. It runs
 * `bun audit --json` and fails on every advisory, like `bun audit`, except one
 * against a package that audit_accepted.json (next to this file) accepts for
 * the tree. Even then the advisory is accepted only while two things hold,
 * both read from the tree's bun.lock:
 *
 * - No release that fixes it can be installed: every installed copy it
 *   affects is required by packages whose ranges exclude every fixed release.
 * - The tree does not ship it: no production dependency reaches those copies.
 *
 * An acceptance names a package and the reason, never an advisory id or a
 * version. It stops covering an advisory by itself once a fix fits the ranges
 * that hold the package back, or once something the tree ships requires it.
 */

import { readFileSync } from "node:fs";
import { join, relative, resolve, sep } from "node:path";

export type Advisory = {
  id: number;
  url: string;
  title: string;
  severity: string;
  vulnerable_versions: string;
};

/** What `bun audit --json` prints: advisories by package name. */
export type AuditReport = Record<string, Advisory[]>;

type DependencyMap = Record<string, string>;

type PackageMeta = {
  dependencies?: DependencyMap;
  optionalDependencies?: DependencyMap;
  peerDependencies?: DependencyMap;
};

type Workspace = PackageMeta & { name?: string; devDependencies?: DependencyMap };

/** The parts of bun.lock this check reads. */
export type Lockfile = {
  workspaces: Record<string, Workspace>;
  packages: Record<string, [string, ...unknown[]]>;
};

/** A package that requires an installed copy, the range it asks for, and whether it is the tree itself. */
type Holder = { by: string; range: string; own: boolean };

export type Decision = {
  name: string;
  advisory: Advisory;
  accepted: boolean;
  /** Accepted: each affected copy and what holds it back. Not accepted: why. */
  detail: string[];
};

export type Review = { decisions: Decision[]; unused: string[] };

const RUNTIME_FIELDS = ["dependencies", "optionalDependencies", "peerDependencies"] as const;
const RELEASE = /^\d+\.\d+\.\d+$/;
const COMPARATOR = /^(?:[<>]=?|=|\^|~)?v?(?:\d+|[xX*])(?:\.(?:\d+|[xX*])){0,2}(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$/;
const LOWER_BOUND = /^(?:>=?v?\d+(?:\.\d+){0,2}|\*|[xX])$/;

/** A bun.lock spec's name and version: "@electron/asar@3.4.1" gives ["@electron/asar", "3.4.1"]. */
export function splitSpec(spec: string): [string, string] {
  const at = spec.lastIndexOf("@");
  return at > 0 ? [spec.slice(0, at), spec.slice(at + 1)] : [spec, ""];
}

/** The package names along a bun.lock key: "@electron/asar/minimatch" gives ["@electron/asar", "minimatch"]. */
export function keySegments(key: string): string[] {
  const parts = key.split("/");
  const segments: string[] = [];
  for (let i = 0; i < parts.length; i++) {
    segments.push(parts[i].startsWith("@") && i + 1 < parts.length ? `${parts[i]}/${parts[++i]}` : parts[i]);
  }
  return segments;
}

/**
 * The copy of `name` that the package at bun.lock key `from` gets ("" is the
 * tree's own package.json), found as Node finds it: the package's own folder
 * first, then each folder that encloses it.
 */
export function resolveCopy(packages: Lockfile["packages"], from: string, name: string): string | undefined {
  const segments = from ? keySegments(from) : [];
  for (let depth = segments.length; depth >= 0; depth--) {
    const key = [...segments.slice(0, depth), name].join("/");
    if (Object.hasOwn(packages, key)) return key;
  }
  return undefined;
}

function nextPatch(version: string): string | undefined {
  if (!RELEASE.test(version)) return undefined;
  const [major, minor, patch] = version.split(".").map(Number);
  return `${major}.${minor}.${patch + 1}`;
}

/**
 * The first release past each part of an advisory's range: "<8.0.0" gives
 * 8.0.0 and "<=14.0.5" gives 14.0.6. A part with no upper bound has no fixed
 * release. Undefined for a range written in a form this check does not read,
 * so that such an advisory is never accepted.
 */
export function fixedReleases(range: string): string[] | undefined {
  const fixes: string[] = [];
  for (const part of range.split("||")) {
    const tokens = part.replace(/([<>]=?|=)\s+/g, "$1").trim().split(/\s+/).filter(Boolean);
    if (tokens.length === 3 && tokens[1] === "-") {
      const fix = nextPatch(tokens[2].replace(/^v/, ""));
      if (fix === undefined) return undefined;
      fixes.push(fix);
      continue;
    }
    let fix: string | undefined;
    for (const token of tokens) {
      const below = /^<(=?)v?(.+)$/.exec(token);
      if (below) {
        fix = below[1] ? nextPatch(below[2]) : RELEASE.test(below[2]) ? below[2] : undefined;
        if (fix === undefined) return undefined;
      } else if (/^=?v?\d+\.\d+\.\d+$/.test(token)) {
        fix = nextPatch(token.replace(/^=?v?/, ""));
      } else if (!LOWER_BOUND.test(token)) {
        return undefined;
      }
    }
    if (fix !== undefined) fixes.push(fix);
  }
  return fixes;
}

/** Whether a requiring package's range is a semver range, not a tag, URL or alias that semver cannot compare. */
export function isPlainRange(range: string): boolean {
  const tokens = range
    .replace(/\|\|/g, " || ")
    .replace(/([<>]=?|=|\^|~)\s+/g, "$1")
    .trim()
    .split(/\s+/)
    .filter(Boolean);
  return tokens.length > 0 && tokens.every((token) => token === "||" || token === "-" || COMPARATOR.test(token));
}

function reachable(start: string[], requires: Map<string, string[]>): Set<string> {
  const seen = new Set<string>();
  const queue = [...start];
  while (queue.length > 0) {
    const key = queue.pop() as string;
    if (seen.has(key)) continue;
    seen.add(key);
    queue.push(...(requires.get(key) ?? []));
  }
  return seen;
}

/** How the log names a tree: "." is the repository root. */
export function treeName(tree: string): string {
  return tree === "." ? "root" : tree;
}

/**
 * Decides every advisory in `audit` for `tree` (its folder from the repository
 * root, "." for the root), given the packages it accepts and its bun.lock.
 */
export function review(tree: string, accepted: Record<string, string>, audit: AuditReport, lock: Lockfile): Review {
  const { packages } = lock;
  const label = treeName(tree);
  const holders = new Map<string, Holder[]>();
  const requires = new Map<string, string[]>();
  const link = (from: string, by: string, deps: DependencyMap | undefined, own: boolean, edges?: string[]) => {
    for (const [name, range] of Object.entries(deps ?? {})) {
      const copy = resolveCopy(packages, from, name);
      if (copy === undefined) continue;
      holders.set(copy, [...(holders.get(copy) ?? []), { by, range, own }]);
      edges?.push(copy);
    }
  };

  for (const [key, [spec, , meta]] of Object.entries(packages)) {
    const edges: string[] = [];
    if (meta && typeof meta === "object") {
      for (const field of RUNTIME_FIELDS) link(key, spec, (meta as PackageMeta)[field], false, edges);
    }
    requires.set(key, edges);
  }

  // What the tree ships: everything its workspaces' runtime dependencies reach.
  const production: string[] = [];
  for (const [path, workspace] of Object.entries(lock.workspaces)) {
    const from = path === "" ? "" : (workspace.name ?? path);
    const by = path === "" ? (tree === "." ? "package.json" : `${tree}/package.json`) : `${path}/package.json`;
    for (const field of RUNTIME_FIELDS) link(from, by, workspace[field], true, production);
    link(from, by, workspace.devDependencies, true);
  }
  const shipped = reachable(production, requires);

  const copiesOf = new Map<string, { key: string; version: string }[]>();
  for (const [key, [spec]] of Object.entries(packages)) {
    const [name, version] = splitSpec(spec);
    copiesOf.set(name, [...(copiesOf.get(name) ?? []), { key, version }]);
  }

  const decisions: Decision[] = [];
  for (const [name, advisories] of Object.entries(audit)) {
    for (const advisory of advisories) {
      const range = advisory.vulnerable_versions;
      let why: string | undefined;
      const detail: string[] = [];
      const fixes = fixedReleases(range);
      const hit = (copiesOf.get(name) ?? []).filter((copy) => Bun.semver.satisfies(copy.version, range));
      if (!Object.hasOwn(accepted, name)) why = `${label} does not accept ${name} in scripts/audit_accepted.json`;
      else if (fixes === undefined) why = `its range "${range}" is not one this check reads`;
      else if (hit.length === 0) why = `no copy of ${name} in bun.lock is in its range`;
      for (const copy of why === undefined ? hit : []) {
        const by = holders.get(copy.key) ?? [];
        // The tree's own ranges can move, so only other packages' ranges hold a copy back.
        const others = by.filter((holder) => !holder.own);
        const odd = others.find((holder) => !isPlainRange(holder.range));
        const fix = (fixes ?? []).find(
          (release) =>
            Bun.semver.order(release, copy.version) > 0 &&
            !Bun.semver.satisfies(release, range) &&
            others.every((holder) => Bun.semver.satisfies(release, holder.range)),
        );
        if (shipped.has(copy.key)) why = `${name} ${copy.version} ships with ${label}: a production dependency requires it`;
        else if (others.length === 0) why = `only ${label}'s own package.json requires ${name} ${copy.version}, and its range can move`;
        else if (odd) why = `${odd.by} requires ${name} as "${odd.range}", which this check cannot compare`;
        else if (fix) why = `${name} ${fix} fixes it and fits every range that requires ${name} ${copy.version}`;
        if (why !== undefined) break;
        const ranges = [...new Set(others.map((holder) => `${holder.by} (${holder.range})`))];
        detail.push(`${name} ${copy.version}, required by ${ranges.join(", ")}`);
      }
      decisions.push(
        why === undefined ? { name, advisory, accepted: true, detail } : { name, advisory, accepted: false, detail: [why] },
      );
    }
  }
  const unused = Object.keys(accepted).filter((name) => !Object.hasOwn(audit, name));
  return { decisions, unused };
}

/** The report printed to the log. */
export function render(tree: string, accepted: Record<string, string>, result: Review): string[] {
  const taken = result.decisions.filter((decision) => decision.accepted);
  const refused = result.decisions.filter((decision) => !decision.accepted);
  const line = (decision: Decision) =>
    `${decision.advisory.severity}: ${decision.name}: ${decision.advisory.title} (${decision.advisory.vulnerable_versions}) - ${decision.advisory.url}`;
  const lines = [
    `${treeName(tree)}: ${result.decisions.length} advisories, ${taken.length} accepted, ${refused.length} not accepted`,
  ];
  for (const name of [...new Set(taken.map((decision) => decision.name))].sort()) {
    const mine = taken.filter((decision) => decision.name === name);
    lines.push("", `Accepted for ${name}, no fix can be installed: ${accepted[name]}`);
    for (const copy of new Set(mine.flatMap((decision) => decision.detail))) lines.push(`  ${copy}`);
    for (const decision of mine) lines.push(`  ${line(decision)}`);
  }
  if (refused.length > 0) {
    lines.push("", "Not accepted:");
    for (const decision of refused) lines.push(`  ${line(decision)}`, `    ${decision.detail[0]}`);
  }
  for (const name of result.unused) {
    lines.push(
      "",
      `scripts/audit_accepted.json accepts ${name} for ${treeName(tree)}, but no advisory names it now. Delete the entry once ${name} has left the tree or its fix is installed.`,
    );
  }
  return lines;
}

function main(): void {
  const cwd = process.cwd();
  const tree = relative(resolve(import.meta.dir, ".."), cwd).split(sep).join("/") || ".";
  const policy = JSON.parse(readFileSync(join(import.meta.dir, "audit_accepted.json"), "utf8")) as Record<
    string,
    Record<string, string>
  >;
  const accepted = policy[tree] ?? {};
  const run = Bun.spawnSync([process.execPath, "audit", "--json"], { cwd, stdout: "pipe", stderr: "pipe" });
  let audit: unknown;
  try {
    audit = JSON.parse(run.stdout.toString());
  } catch {
    audit = undefined;
  }
  if (audit === null || typeof audit !== "object" || Array.isArray(audit)) {
    process.stderr.write(run.stdout.toString() + run.stderr.toString());
    console.error(`bun audit --json gave no report (exit code ${run.exitCode}).`);
    process.exit(1);
  }
  const lock = Bun.JSONC.parse(readFileSync(join(cwd, "bun.lock"), "utf8")) as Lockfile;
  const result = review(tree, accepted, audit as AuditReport, lock);
  console.log(render(tree, accepted, result).join("\n"));
  process.exit(result.decisions.some((decision) => !decision.accepted) ? 1 : 0);
}

if (import.meta.main) main();
