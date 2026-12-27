// Headless Chrome over its debugging protocol, so the page tests need no npm packages.
import { spawn } from "node:child_process";
import { existsSync, mkdtempSync, rmSync } from "node:fs";
import { readFile } from "node:fs/promises";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { extname, join } from "node:path";

export const CHROME = [
  process.env.CHROME_PATH,
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
  "/usr/bin/google-chrome",
  "/usr/bin/chromium",
].find((path) => path && existsSync(path));

const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css" };
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

export async function serve(folder) {
  const server = createServer(async (request, response) => {
    const { pathname } = new URL(request.url, "http://localhost");
    const file = pathname.endsWith("/") ? `${pathname}index.html` : pathname;
    try {
      const body = await readFile(join(folder, file));
      response.writeHead(200, {
        "content-type": TYPES[extname(file)] ?? "application/octet-stream",
      });
      response.end(body);
    } catch {
      response.writeHead(404).end();
    }
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  return {
    url: `http://127.0.0.1:${server.address().port}/`,
    close() {
      server.closeAllConnections();
      server.close();
    },
  };
}

export async function launch() {
  const profile = mkdtempSync(join(tmpdir(), "page-tests-"));
  const flags = ["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${profile}`];
  flags.push("--no-first-run", "--disable-extensions", "--disable-background-networking");
  flags.push("--hide-scrollbars"); // On Linux they take 15 px of the page, on a Mac nothing.
  // CI runs on a throwaway machine, and only ever opens this project's own page.
  if (process.env.CI) flags.push("--no-sandbox");
  const chrome = spawn(CHROME, [...flags, "about:blank"], { stdio: ["ignore", "ignore", "pipe"] });
  const port = await new Promise((resolve, reject) => {
    let log = "";
    chrome.stderr.on("data", (chunk) => {
      log += chunk;
      const found = log.match(/DevTools listening on ws:\/\/127\.0\.0\.1:(\d+)/);
      if (found) resolve(found[1]);
    });
    chrome.on("exit", () => reject(Error(`Chrome stopped: ${log}`)));
  });
  return {
    open: (url, options) => openPage(port, url, options),
    async close() {
      const stopped = new Promise((resolve) => chrome.on("exit", resolve));
      chrome.kill();
      await stopped;
      rmSync(profile, { recursive: true, force: true, maxRetries: 20, retryDelay: 100 });
    },
  };
}

async function openPage(port, url, { width = 1280, height = 900, touch = false, block = [] } = {}) {
  const target = await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" });
  const socket = new WebSocket((await target.json()).webSocketDebuggerUrl);
  await new Promise((resolve) => (socket.onopen = resolve));
  const waiting = new Map(),
    requests = [],
    errors = [];
  socket.onmessage = ({ data }) => {
    const { id, result, error, method, params } = JSON.parse(data);
    if (id) {
      const { resolve, reject } = waiting.get(id);
      waiting.delete(id);
      if (error) reject(Error(error.message));
      else resolve(result);
    } else if (method === "Network.requestWillBeSent") requests.push(params.request.url);
    else if (method === "Runtime.exceptionThrown")
      errors.push(params.exceptionDetails.exception?.description ?? params.exceptionDetails.text);
    else if (method === "Runtime.consoleAPICalled" && params.type === "error")
      errors.push(params.args.map((a) => a.description ?? a.value).join(" "));
  };
  let sent = 0;
  const send = (method, params = {}) =>
    new Promise((resolve, reject) => {
      waiting.set(++sent, { resolve, reject });
      socket.send(JSON.stringify({ id: sent, method, params }));
    });
  // Runs a function in the page. Its arguments and result must be plain data.
  const run = async (fn, ...args) => {
    const { result, exceptionDetails } = await send("Runtime.evaluate", {
      expression: `(${fn})(...${JSON.stringify(args)})`,
      awaitPromise: true,
      returnByValue: true,
    });
    if (exceptionDetails) throw Error(exceptionDetails.exception?.description);
    return result.value;
  };
  const until = async (fn, ...args) => {
    for (const end = Date.now() + 10_000; Date.now() < end; await sleep(25))
      if (await run(fn, ...args)) return;
    throw Error(`still false after 10 seconds: ${fn}`);
  };

  for (const domain of ["Page", "Runtime", "Network"]) await send(`${domain}.enable`);
  await send("Network.setBlockedURLs", { urls: block });
  const size = { width, height, deviceScaleFactor: 1, mobile: touch };
  await send("Emulation.setDeviceMetricsOverride", size);
  await send("Emulation.setTouchEmulationEnabled", { enabled: touch, maxTouchPoints: 5 });
  await send("Page.navigate", { url });
  await until((href) => location.href === href && document.readyState === "complete", url);

  const mouse = (type, x, y) =>
    send("Input.dispatchMouseEvent", { type, x, y, button: "left", clickCount: 1 });
  // Chrome also has ready-made gestures, but on Linux they end without the page noticing them.
  const touches = (type, ...touchPoints) => send("Input.dispatchTouchEvent", { type, touchPoints });
  return {
    run,
    until,
    requests,
    errors,
    text: (selector) => run((s) => document.querySelector(s).innerText, selector),
    async screenshot() {
      const { data } = await send("Page.captureScreenshot", { format: "jpeg", quality: 85 });
      return Buffer.from(data, "base64");
    },
    async choose(id, value) {
      await run(
        (id, value) => {
          const field = document.getElementById(id);
          field.value = value;
          field.dispatchEvent(new Event("change"));
        },
        id,
        value,
      );
    },
    async press(key) {
      const detail = { key, code: key, windowsVirtualKeyCode: { Tab: 9, Enter: 13 }[key] };
      await send("Input.dispatchKeyEvent", { type: "keyDown", ...detail });
      await send("Input.dispatchKeyEvent", { type: "keyUp", ...detail });
    },
    async click(x, y) {
      await mouse("mouseMoved", x, y);
      await mouse("mousePressed", x, y);
      await mouse("mouseReleased", x, y);
    },
    async tap(x, y) {
      await touches("touchStart", { x, y });
      await touches("touchEnd");
    },
    async swipe(x, y, yDistance) {
      await touches("touchStart", { x, y });
      for (let step = 1; step <= 10; step++)
        await touches("touchMove", { x, y: y + (yDistance * step) / 10 });
      await touches("touchEnd");
    },
  };
}
