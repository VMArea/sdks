// The version in the User-Agent matches package.json, and the package metadata a registry needs is present.
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { VERSION } from "../src/version.js";

const pkg = JSON.parse(readFileSync(new URL("../package.json", import.meta.url), "utf8")) as Record<string, unknown>;

describe("package", () => {
  it("keeps src/version.ts in step with package.json", () => {
    expect(VERSION).toBe(pkg["version"]);
  });
  it("names the licence, repository and files to publish", () => {
    expect(pkg["license"]).toBe("Apache-2.0");
    expect(pkg["name"]).toBe("@vmarea/sdk");
    expect(pkg["files"]).toEqual(["dist", "README.md", "LICENSE", "NOTICE", "CHANGELOG.md"]);
    expect((pkg["repository"] as { url: string }).url).toBe("git+https://github.com/VMArea/sdks.git");
  });
});
