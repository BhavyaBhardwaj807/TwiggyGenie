// Test-only Next server with a cooperative shutdown endpoint on loopback.
import http from "node:http";
import next from "next";
const port = Number(process.env.TWIGGY_E2E_PORT);
const app = next({ dev: process.env.TWIGGY_E2E_DEV === "1", hostname: "127.0.0.1", port });

app.prepare().then(() => {
  const handle = app.getRequestHandler();
  const server = http.createServer((req, res) => {
    if (req.method === "POST" && req.url === "/__twiggy_test_shutdown") {
      res.end("stopping");
      setImmediate(() => {
        server.close(async () => { await app.close(); });
        server.closeIdleConnections?.();
      });
      return;
    }
    handle(req, res);
  });
  server.listen(port, "127.0.0.1");
}).catch(() => { process.exitCode = 1; });
