import { createServer as createHttpServer } from 'node:http';
import { readFile, stat } from 'node:fs/promises';
import { extname, join, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';

const defaultBuildDirectory = join(
  fileURLToPath(new URL('.', import.meta.url)),
  'dist',
  'hotel-management-frontend',
  'browser',
);

const contentTypes = new Map([
  ['.css', 'text/css; charset=utf-8'],
  ['.html', 'text/html; charset=utf-8'],
  ['.ico', 'image/x-icon'],
  ['.jpeg', 'image/jpeg'],
  ['.jpg', 'image/jpeg'],
  ['.js', 'text/javascript; charset=utf-8'],
  ['.json', 'application/json; charset=utf-8'],
  ['.png', 'image/png'],
  ['.svg', 'image/svg+xml'],
  ['.ttf', 'font/ttf'],
  ['.webp', 'image/webp'],
  ['.woff', 'font/woff'],
  ['.woff2', 'font/woff2'],
]);

function resolveApiBaseUrl(apiBaseUrl) {
  if (!apiBaseUrl) {
    throw new Error('API_BASE_URL must be configured for the frontend App Service.');
  }

  const parsedUrl = new URL(apiBaseUrl);
  if (!['http:', 'https:'].includes(parsedUrl.protocol)) {
    throw new Error('API_BASE_URL must use HTTP or HTTPS.');
  }
  if (parsedUrl.username || parsedUrl.password || parsedUrl.search || parsedUrl.hash) {
    throw new Error('API_BASE_URL must not contain credentials, a query, or a fragment.');
  }

  return parsedUrl.toString().replace(/\/+$/, '');
}

function send(response, statusCode, contentType, body, headOnly = false) {
  response.writeHead(statusCode, {
    'Cache-Control': 'no-store',
    'Content-Type': contentType,
    'X-Content-Type-Options': 'nosniff',
  });
  response.end(headOnly ? undefined : body);
}

export function createServer({ apiBaseUrl, buildDirectory = defaultBuildDirectory }) {
  const configuredApiBaseUrl = resolveApiBaseUrl(apiBaseUrl);
  const resolvedBuildDirectory = resolve(buildDirectory);

  return createHttpServer(async (request, response) => {
    const method = request.method ?? 'GET';
    const headOnly = method === 'HEAD';
    if (method !== 'GET' && !headOnly) {
      send(response, 405, 'text/plain; charset=utf-8', 'Method not allowed.', headOnly);
      return;
    }

    let requestUrl;
    try {
      requestUrl = new URL(request.url ?? '/', 'http://localhost');
    } catch {
      send(response, 400, 'text/plain; charset=utf-8', 'Invalid request URL.', headOnly);
      return;
    }
    if (requestUrl.pathname === '/runtime-config.js') {
      const config = JSON.stringify({ apiBaseUrl: configuredApiBaseUrl }).replace(/</g, '\\u003c');
      send(
        response,
        200,
        'text/javascript; charset=utf-8',
        `window.__HOTEL_SAAS_CONFIG__=${config};`,
        headOnly,
      );
      return;
    }

    let requestPath;
    try {
      requestPath = decodeURIComponent(requestUrl.pathname);
    } catch {
      send(response, 400, 'text/plain; charset=utf-8', 'Invalid request path.', headOnly);
      return;
    }

    const filePath = resolve(resolvedBuildDirectory, `.${requestPath}`);
    if (
      filePath !== resolvedBuildDirectory &&
      !filePath.startsWith(`${resolvedBuildDirectory}${sep}`)
    ) {
      send(response, 404, 'text/plain; charset=utf-8', 'Not found.', headOnly);
      return;
    }

    let responsePath = filePath;
    try {
      const fileStat = await stat(responsePath);
      if (!fileStat.isFile()) {
        responsePath = join(resolvedBuildDirectory, 'index.html');
      }
    } catch (error) {
      if (error.code !== 'ENOENT' && error.code !== 'ENOTDIR') {
        console.error('Failed to inspect requested frontend file.', error);
        send(response, 500, 'text/plain; charset=utf-8', 'Internal server error.', headOnly);
        return;
      }

      if (!request.headers.accept?.includes('text/html')) {
        send(response, 404, 'text/plain; charset=utf-8', 'Not found.', headOnly);
        return;
      }

      responsePath = join(resolvedBuildDirectory, 'index.html');
    }

    try {
      const body = await readFile(responsePath);
      const contentType = contentTypes.get(extname(responsePath)) ?? 'application/octet-stream';
      send(response, 200, contentType, body, headOnly);
    } catch (error) {
      if (error.code !== 'ENOENT' && error.code !== 'ENOTDIR') {
        console.error('Failed to read requested frontend file.', error);
        send(response, 500, 'text/plain; charset=utf-8', 'Internal server error.', headOnly);
        return;
      }

      send(response, 404, 'text/plain; charset=utf-8', 'Not found.', headOnly);
    }
  });
}

if (process.argv[1] && fileURLToPath(import.meta.url) === resolve(process.argv[1])) {
  const server = createServer({ apiBaseUrl: process.env.API_BASE_URL });
  const port = Number(process.env.PORT ?? 8080);
  if (!Number.isInteger(port) || port < 1 || port > 65535) {
    throw new Error('PORT must be a valid TCP port.');
  }

  server.listen(port, '0.0.0.0', () => {
    console.log(`Angular frontend listening on port ${port}.`);
  });
}
