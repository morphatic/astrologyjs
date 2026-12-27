import { execFileSync, execSync } from 'node:child_process';
import { mkdtempSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';

/**
 * Loads the package the way a consumer does: packed, installed into an empty
 * project, and resolved by name.
 *
 * Everything else in this suite imports from `src/`, so nothing else goes
 * through the `exports` map. That is how `require('astrologyjs')` stayed broken
 * from 2.0.0 to 2.0.2 while the README said it worked: loading `dist/index.js`
 * by path succeeds even when resolving the package by name does not.
 *
 * It runs under whichever Node runs this file. CI uses that to check the exact
 * `engines` floor, on which the dev tools themselves can't run. Needs a build:
 * `pnpm test:package` does both.
 */
const CONSUMERS = {
  'import.mjs': `
    import assert from 'node:assert/strict';
    import { createChart, createPerson } from 'astrologyjs';
    assert.equal(typeof createChart, 'function');
    assert.equal(typeof createPerson, 'function');
  `,
  // One copy, not two: a second copy would break \`instanceof\` across a project
  // that mixes import and require (spec rationale, "Why ESM-only").
  'require.cjs': `
    const assert = require('node:assert/strict');
    const required = require('astrologyjs');
    assert.equal(typeof required.createChart, 'function');
    import('astrologyjs').then((imported) => {
      assert.equal(required.createChart, imported.createChart);
      assert.equal(required.AstrologyError, imported.AstrologyError);
    });
  `,
};

const root = path.resolve(import.meta.dirname, '../..');
const consumer = mkdtempSync(path.join(tmpdir(), 'astrologyjs-consumer-'));

try {
  execSync(`pnpm pack --pack-destination "${consumer}"`, { cwd: root, stdio: 'pipe' });
  const tarball = readdirSync(consumer).find((name) => name.endsWith('.tgz'));
  if (tarball === undefined) throw new Error('pnpm pack produced no tarball.');

  writeFileSync(path.join(consumer, 'package.json'), '{ "name": "consumer", "private": true }');
  execSync(`pnpm add --prefer-offline "./${tarball}"`, { cwd: consumer, stdio: 'pipe' });

  for (const [file, source] of Object.entries(CONSUMERS)) {
    writeFileSync(path.join(consumer, file), source);
    try {
      execFileSync(process.execPath, [file], { cwd: consumer, stdio: 'pipe' });
      process.stdout.write(`ok   ${file} on Node ${process.version}\n`);
    } catch (error) {
      process.exitCode = 1;
      const { stderr } = error as { stderr: Buffer };
      process.stdout.write(`FAIL ${file} on Node ${process.version}\n${stderr.toString()}\n`);
    }
  }
} finally {
  rmSync(consumer, { recursive: true, force: true });
}
