// Vitest config: unit and spec-conformance tests; the integration test runs only when a harness environment file is given.
import { defineConfig } from "vitest/config";

export default defineConfig({ test: { testTimeout: 30000, hookTimeout: 60000 } });
