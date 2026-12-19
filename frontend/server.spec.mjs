import assert from 'node:assert/strict';
import { once } from 'node:events';
import { mkdtemp, mkdir, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterEach, test } from 'node:test';

import { createServer as createFrontendServer } from './server.mjs';

const activeServers = [];
const temporaryDirectories = [];

afterEach(async () => {
  await Promise.all(
    activeServers.splice(0).map(async (server) => {
      server.close();
      await once(server, 'close');
    }),
  );
  await Promise.all(
    temporaryDirectories
      .splice(0)
      .map((directory) => rm(directory, { recursive: true, force: true })),
  );
});

async function startServer() {
  const buildDirectory = await mkdtemp(join(tmpdir(), 'hotel-saas-frontend-'));
  temporaryDirectories.push(buildDirectory);
  await mkdir(join(buildDirectory, 'assets'));
  await writeFile(join(buildDirectory, 'index.html'), '<app-root></app-root>');
  await writeFile(join(buildDirectory, 'assets', 'app.js'), 'console.log("app");');

  const server = createFrontendServer({
    apiBaseUrl: 'https://api.example.com',
    buildDirectory,
  });
  activeServers.push(server);
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');

  const address = server.address();
  assert(address && typeof address === 'object');
  return `http://127.0.0.1:${address.port}`;
}

test('serves the Angular shell for a deep link', async () => {
  const baseUrl = await startServer();

  const response = await fetch(`${baseUrl}/company/properties`, {
    headers: { Accept: 'text/html' },
  });

  assert.equal(response.status, 200);
  assert.match(await response.text(), /<app-root>/);
});

test('serves runtime API configuration from the App Service environment', async () => {
  const baseUrl = await startServer();

  const response = await fetch(`${baseUrl}/runtime-config.js`);

  assert.equal(response.status, 200);
  assert.match(await response.text(), /https:\/\/api\.example\.com/);
});

test('does not return the SPA shell for missing static assets', async () => {
  const baseUrl = await startServer();

  const response = await fetch(`${baseUrl}/assets/missing.js`);

  assert.equal(response.status, 404);
});

test('requires a valid runtime API URL', () => {
  assert.throws(() => createFrontendServer({ apiBaseUrl: '' }), /API_BASE_URL must be configured/);
  assert.throws(
    () => createFrontendServer({ apiBaseUrl: 'https://user:password@api.example.com' }),
    /must not contain credentials/,
  );
});
