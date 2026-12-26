import { defineConfig } from 'vitest/config';

export default defineConfig({
  test: {
    environment: 'node',
    include: ['src/**/*.test.ts', 'test/**/*.test.ts'],
    setupFiles: ['test/setup/load-env.ts'],
    // Live tests self-gate on MORPHEMERIS_API_KEY via `describe.runIf(...)`
    // rather than a skip marker — see plinth/specs/astrologyjs.nlspec.md §13.1.
    // They no-op in PR CI, where no key is exposed, and run weekly in
    // .github/workflows/live.yml, which supplies one.
    coverage: {
      provider: 'v8',
      include: ['src/**/*.ts'],
      exclude: ['src/**/*.test.ts'],
      // Coverage floor (standards v1): set from the measured figure on
      // 2026-12-26 without an API key, as in PR CI. Only ever raise it.
      thresholds: { statements: 97, branches: 92, functions: 98, lines: 98 },
    },
  },
});
