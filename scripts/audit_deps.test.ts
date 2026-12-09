import { describe, expect, test } from "bun:test";
import { existsSync, readFileSync } from "node:fs";
import { join, resolve } from "node:path";
import {
  type Advisory,
  type Lockfile,
  fixedReleases,
  isPlainRange,
  keySegments,
  resolveCopy,
  review,
  splitSpec,
} from "./audit_deps";

const ROOT = resolve(import.meta.dir, "..");

const advisory = (vulnerable_versions: string, id = 1): Advisory => ({
  id,
  url: `https://github.com/advisories/GHSA-test-${id}`,
  title: `test advisory ${id}`,
  severity: "high",
  vulnerable_versions,
});

/**
 * A tree shaped like desktop/: it ships electron-updater, and its build tools
 * hold tar 7 and minimatch 10, with an older minimatch nested under @electron/asar.
 */
function lockfile(): Lockfile {
  return {
    workspaces: {
      "": {
        name: "app",
        dependencies: { "electron-updater": "6.8.9" },
        devDependencies: { "app-builder-lib": "26.15.3", "@electron/asar": "3.4.1" },
      },
    },
    packages: {
      "electron-updater": ["electron-updater@6.8.9", "", { dependencies: { "lazy-val": "^1.0.5" } }, "sha512-a"],
      "lazy-val": ["lazy-val@1.0.5", "", {}, "sha512-b"],
      "app-builder-lib": [
        "app-builder-lib@26.15.3",
        "",
        { dependencies: { tar: "^7.5.7", minimatch: "^10.2.5" } },
        "sha512-c",
      ],
      tar: ["tar@7.5.24", "", {}, "sha512-d"],
      minimatch: ["minimatch@10.2.6", "", {}, "sha512-e"],
      "@electron/asar": ["@electron/asar@3.4.1", "", { dependencies: { minimatch: "^3.0.4" } }, "sha512-f"],
      "@electron/asar/minimatch": ["minimatch@3.1.5", "", {}, "sha512-g"],
    },
  };
}

const ACCEPT = { tar: "build machine only", minimatch: "build machine only" };

function only(result: ReturnType<typeof review>) {
  expect(result.decisions).toHaveLength(1);
  return result.decisions[0];
}

describe("bun.lock reading", () => {
  test("splits a spec at the version, scoped names included", () => {
    expect(splitSpec("@electron/asar@3.4.1")).toEqual(["@electron/asar", "3.4.1"]);
    expect(splitSpec("tar@7.5.24")).toEqual(["tar", "7.5.24"]);
  });

  test("splits a key into package names", () => {
    expect(keySegments("@electron/asar/minimatch")).toEqual(["@electron/asar", "minimatch"]);
    expect(keySegments("glob/@scope/name")).toEqual(["glob", "@scope/name"]);
  });

  test("resolves the nested copy first, then the enclosing ones", () => {
    const { packages } = lockfile();
    expect(resolveCopy(packages, "@electron/asar", "minimatch")).toBe("@electron/asar/minimatch");
    expect(resolveCopy(packages, "app-builder-lib", "minimatch")).toBe("minimatch");
    expect(resolveCopy(packages, "", "tar")).toBe("tar");
    expect(resolveCopy(packages, "", "missing")).toBeUndefined();
  });
});

describe("advisory ranges", () => {
  test("reads the first release past each part", () => {
    expect(fixedReleases("<8.0.0")).toEqual(["8.0.0"]);
    expect(fixedReleases("<8.0.2")).toEqual(["8.0.2"]);
    expect(fixedReleases(">=7.5.22 <8.0.0")).toEqual(["8.0.0"]);
    expect(fixedReleases("<=14.0.5")).toEqual(["14.0.6"]);
    expect(fixedReleases(">=7.4.0 <=11.0.7")).toEqual(["11.0.8"]);
    expect(fixedReleases("<4.4.19 || >=7.0.0 <8.0.0")).toEqual(["4.4.19", "8.0.0"]);
    expect(fixedReleases("1.0.0 - 1.2.3")).toEqual(["1.2.4"]);
    expect(fixedReleases("= 1.2.3")).toEqual(["1.2.4"]);
  });

  test("an unbounded part has no fixed release", () => {
    expect(fixedReleases(">=7.0.0")).toEqual([]);
    expect(fixedReleases("*")).toEqual([]);
  });

  test("a form it does not read gives undefined", () => {
    expect(fixedReleases("^7.0.0")).toBeUndefined();
    expect(fixedReleases("<8")).toBeUndefined();
    expect(fixedReleases("<=8.0.0-rc.1")).toBeUndefined();
  });

  test("tells a semver range from a tag, URL or alias", () => {
    for (const range of ["^7.5.7", ">=1.0.0 <2", ">= 1.0.0", "1.x || 2.x", "~1.2", "*", "1.2.3 - 2.0.0"]) {
      expect(isPlainRange(range)).toBe(true);
    }
    for (const range of ["latest", "npm:tar@^7", "github:user/repo", "file:../tar", "workspace:*", ""]) {
      expect(isPlainRange(range)).toBe(false);
    }
  });
});

describe("review", () => {
  test("accepts an advisory whose fixes no requiring range allows", () => {
    const decision = only(review("desktop", ACCEPT, { tar: [advisory("<8.0.0")] }, lockfile()));
    expect(decision.accepted).toBe(true);
    expect(decision.detail).toEqual(["tar 7.5.24, required by app-builder-lib@26.15.3 (^7.5.7)"]);
  });

  test("accepts a fix in the blocked major even past its first release", () => {
    expect(only(review("desktop", ACCEPT, { tar: [advisory("<8.0.2")] }, lockfile())).accepted).toBe(true);
  });

  test("an advisory with no fix at all is accepted while the package stays a build tool", () => {
    expect(only(review("desktop", ACCEPT, { tar: [advisory(">=7.0.0")] }, lockfile())).accepted).toBe(true);
  });

  test("refuses an advisory a release inside the requiring ranges fixes", () => {
    const decision = only(review("desktop", ACCEPT, { tar: [advisory("<7.5.25")] }, lockfile()));
    expect(decision.accepted).toBe(false);
    expect(decision.detail[0]).toContain("tar 7.5.25 fixes it");
  });

  test("a release inside another part of the range is no fix", () => {
    expect(only(review("desktop", ACCEPT, { tar: [advisory("<7.5.25 || >=7.5.25 <8.0.0")] }, lockfile())).accepted).toBe(
      true,
    );
  });

  test("an old major's fix does not count as installable", () => {
    expect(only(review("desktop", ACCEPT, { tar: [advisory("<4.4.19 || >=7.0.0 <8.0.0")] }, lockfile())).accepted).toBe(
      true,
    );
  });

  test("an older release the ranges allow is no fix", () => {
    const lock = lockfile();
    lock.packages["app-builder-lib"][2] = { dependencies: { tar: "^7.0.0", minimatch: "^10.2.5" } };
    const range = ">=7.0.0 <7.3.0 || >=7.5.22 <8.0.0";
    expect(only(review("desktop", ACCEPT, { tar: [advisory(range)] }, lock)).accepted).toBe(true);
  });

  test("refuses a package the tree does not accept", () => {
    const decision = only(review("desktop", { minimatch: "x" }, { tar: [advisory("<8.0.0")] }, lockfile()));
    expect(decision.accepted).toBe(false);
    expect(decision.detail[0]).toContain("does not accept tar");
  });

  test("refuses a package the tree ships", () => {
    const lock = lockfile();
    lock.packages["lazy-val"] = ["lazy-val@1.0.5", "", { dependencies: { tar: "^7.0.0" } }, "sha512-b"];
    const decision = only(review("desktop", ACCEPT, { tar: [advisory("<8.0.0")] }, lock));
    expect(decision.accepted).toBe(false);
    expect(decision.detail[0]).toContain("ships with desktop");
  });

  test("refuses a copy only the tree itself requires", () => {
    const lock = lockfile();
    lock.packages["app-builder-lib"] = ["app-builder-lib@26.15.3", "", { dependencies: { minimatch: "^10.2.5" } }, "sha512-c"];
    lock.workspaces[""].devDependencies = { ...lock.workspaces[""].devDependencies, tar: "^7.0.0" };
    const decision = only(review("desktop", ACCEPT, { tar: [advisory("<8.0.0")] }, lock));
    expect(decision.accepted).toBe(false);
    expect(decision.detail[0]).toContain("only desktop's own package.json");
  });

  test("the tree's own range does not hold a copy back, a build tool's does", () => {
    const lock = lockfile();
    lock.workspaces[""].devDependencies = { ...lock.workspaces[""].devDependencies, tar: "^7.0.0" };
    expect(only(review("desktop", ACCEPT, { tar: [advisory("<8.0.0")] }, lock)).accepted).toBe(true);
  });

  test("refuses when a requiring range is not semver", () => {
    const lock = lockfile();
    lock.packages["app-builder-lib"][2] = { dependencies: { tar: "latest", minimatch: "^10.2.5" } };
    const decision = only(review("desktop", ACCEPT, { tar: [advisory("<8.0.0")] }, lock));
    expect(decision.accepted).toBe(false);
    expect(decision.detail[0]).toContain('"latest"');
  });

  test("refuses an advisory range it does not read", () => {
    const decision = only(review("desktop", ACCEPT, { tar: [advisory("^7.0.0")] }, lockfile()));
    expect(decision.accepted).toBe(false);
    expect(decision.detail[0]).toContain("not one this check reads");
  });

  test("refuses an advisory no copy in bun.lock is in range of", () => {
    const decision = only(review("desktop", ACCEPT, { tar: [advisory(">=9.0.0 <9.1.0")] }, lockfile()));
    expect(decision.accepted).toBe(false);
    expect(decision.detail[0]).toContain("no copy of tar in bun.lock");
  });

  test("looks only at the copies an advisory affects", () => {
    const decision = only(review("desktop", ACCEPT, { minimatch: [advisory(">=7.0.0 <11.0.1")] }, lockfile()));
    expect(decision.accepted).toBe(true);
    expect(decision.detail).toEqual(["minimatch 10.2.6, required by app-builder-lib@26.15.3 (^10.2.5)"]);
  });

  test("lists acceptances no advisory names, and not one whose advisory is refused", () => {
    expect(review("desktop", ACCEPT, { tar: [advisory("<8.0.0")] }, lockfile()).unused).toEqual(["minimatch"]);
    expect(review("desktop", ACCEPT, { tar: [advisory("<7.5.25")] }, lockfile()).unused).toEqual(["minimatch"]);
  });

  test("names the repository root as root", () => {
    const decision = only(review(".", {}, { tar: [advisory("<8.0.0")] }, lockfile()));
    expect(decision.detail[0]).toBe("root does not accept tar in scripts/audit_accepted.json");
  });

  test("a clean audit decides nothing", () => {
    expect(review(".", {}, {}, lockfile())).toEqual({ decisions: [], unused: [] });
  });
});

describe("repository wiring", () => {
  const policy = JSON.parse(readFileSync(join(import.meta.dir, "audit_accepted.json"), "utf8")) as Record<
    string,
    Record<string, string>
  >;

  test("every audited tree runs this check", () => {
    for (const tree of [".", "desktop", "server/pi"]) {
      const manifest = JSON.parse(readFileSync(join(ROOT, tree, "package.json"), "utf8")) as {
        scripts: Record<string, string>;
      };
      expect(manifest.scripts["audit:deps"]).toMatch(/^bun (?:\.\.\/)*scripts\/audit_deps\.ts$/);
    }
  });

  test("every acceptance names a package in that tree's bun.lock, with a reason", () => {
    for (const [tree, packages] of Object.entries(policy)) {
      const lockPath = join(ROOT, tree, "bun.lock");
      expect(existsSync(lockPath)).toBe(true);
      const lock = Bun.JSONC.parse(readFileSync(lockPath, "utf8")) as Lockfile;
      const names = new Set(Object.values(lock.packages).map(([spec]) => splitSpec(spec)[0]));
      for (const [name, reason] of Object.entries(packages)) {
        expect(names.has(name)).toBe(true);
        expect(reason.trim().length).toBeGreaterThan(0);
      }
    }
  });
});
