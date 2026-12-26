import { spawn, type ChildProcess } from "node:child_process";
import { createServer } from "node:net";
import path from "node:path";

const live = !process.env.CHAT_BENCH &&
  (process.env.VOICE_LIVE === "1" || process.env.LIVE_SMOKE === "1");
const webPort = live ? 3125 : 3126;
const apiPort = live ? 8125 : 8126;
const web = `http://127.0.0.1:${webPort}`;
const api = `http://127.0.0.1:${apiPort}`;

async function assertPortFree(port: number) {
  await new Promise<void>((resolve, reject) => {
    const server = createServer();
    server.once("error", () => reject(Error(`Test port ${port} is already in use`)));
    server.listen(port, "127.0.0.1", () => server.close(() => resolve()));
  });
}

function launch(command: string, args: string[], cwd: string, env: NodeJS.ProcessEnv) {
  const child = spawn(command, args, { cwd, env, stdio: "ignore", windowsHide: true });
  const exited = new Promise<void>((resolve, reject) => {
    child.once("error", reject);
    child.once("exit", (code) => code === 0 ? resolve() : reject(Error(`Server exited with code ${code}`)));
  });
  // Observe early failures while the readiness loop is running.
  void exited.catch(() => {});
  return { child, exited };
}

async function ready(url: string, child: ChildProcess) {
  const deadline = Date.now() + 150000;
  while (Date.now() < deadline) {
    if (child.exitCode !== null) throw Error("Test server exited during startup");
    try {
      if ((await fetch(url, { signal: AbortSignal.timeout(1500) })).ok) return;
    } catch {}
    await new Promise(resolve => setTimeout(resolve, 200));
  }
  throw Error("Test server readiness timed out");
}

async function stop(url: string, exited: Promise<void>) {
  const response = await fetch(url + "/__twiggy_test_shutdown", {
    method: "POST", signal: AbortSignal.timeout(15000),
  });
  if (!response.ok) throw Error("Test server refused shutdown");
  let timer: NodeJS.Timeout;
  try {
    await Promise.race([exited, new Promise<never>((_, reject) => {
      timer = setTimeout(() => reject(Error(`Test server did not exit: ${url}`)), 20000);
    })]);
  } finally {
    clearTimeout(timer!);
  }
}

export default async function setup() {
  await assertPortFree(apiPort);
  await assertPortFree(webPort);
  const frontend = path.resolve(__dirname, "..");
  const backend = path.resolve(frontend, "../backend");
  const python = process.platform === "win32"
    ? path.resolve(frontend, "../.venv311/Scripts/python.exe") : "python";
  const backendServer = launch(python,
    ["-m", "tests.web_fixture", "--managed", ...(live ? ["--live"] : [])],
    backend, process.env);
  await ready(api + "/ready", backendServer.child);
  const frontendServer = launch(process.execPath, ["scripts/e2e-next-server.mjs"], frontend, {
    ...process.env, TWIGGY_API_URL: api, APP_ORIGIN: web,
    TWIGGY_E2E_PORT: String(webPort), TWIGGY_E2E_DEV: process.env.CHAT_BENCH === "dev" ? "1" : "0",
  });
  await ready(web, frontendServer.child);
  return async () => {
    try {
      await stop(web, frontendServer.exited);
    } finally {
      await stop(api, backendServer.exited);
    }
  };
}
