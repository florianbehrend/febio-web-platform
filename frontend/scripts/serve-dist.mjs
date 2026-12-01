// Minimal static server for e2e tests. Mirrors nginx.conf: serve files from the
// production build, 404 for missing static assets, and fall back to index.html
// for app routes (REQ-FE-010).
import { createServer } from 'node:http';
import { readFile, stat } from 'node:fs/promises';
import { extname, join, normalize, resolve, sep } from 'node:path';

const root = resolve('dist/frontend/browser');
const port = Number(process.env.PORT ?? 4300);
const types = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript',
  '.css': 'text/css',
  '.ico': 'image/x-icon',
  '.woff2': 'font/woff2',
  '.woff': 'font/woff',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.webp': 'image/webp',
  '.json': 'application/json',
};
// Same extensions nginx.conf treats as assets (try_files $uri =404).
const assetExt = /\.(?:js|css|woff2?|svg|png|jpg|webp|ico)$/i;

async function isFile(path) {
  try {
    return (await stat(path)).isFile();
  } catch {
    return false;
  }
}

function send(res, status, body, type = 'text/plain; charset=utf-8') {
  res.writeHead(status, { 'Content-Type': type });
  res.end(body);
}

createServer(async (req, res) => {
  let urlPath;
  try {
    urlPath = decodeURIComponent(new URL(req.url ?? '/', 'http://x').pathname);
  } catch {
    return send(res, 400, 'Bad Request');
  }

  const candidate = normalize(join(root, urlPath));
  // Trailing separator so a sibling like "browser-evil" cannot pass the check.
  const insideRoot = candidate === root || candidate.startsWith(root + sep);
  if (!insideRoot) {
    return send(res, 404, 'Not Found');
  }

  if (await isFile(candidate)) {
    return send(
      res,
      200,
      await readFile(candidate),
      types[extname(candidate)] ?? 'application/octet-stream',
    );
  }
  if (assetExt.test(urlPath)) {
    return send(res, 404, 'Not Found');
  }
  return send(res, 200, await readFile(join(root, 'index.html')), types['.html']);
}).listen(port, () => console.log(`serving ${root} on http://localhost:${port}`));
