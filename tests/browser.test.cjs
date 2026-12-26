/* Из корня проекта: node --test tests/browser.test.cjs. Нужны Chrome и Playwright. */
const assert = require("node:assert/strict");
const { execFileSync, spawn } = require("node:child_process");
const { randomUUID } = require("node:crypto");
const { once } = require("node:events");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { createInterface } = require("node:readline");
const { test } = require("node:test");
const { chromium } = require("playwright");

const python = process.env.PYTHON || "python";
const startup = `
import socket, uvicorn
from scripts.boot import prepare
prepare()
with socket.socket() as sock:
    sock.bind(("127.0.0.1", 0))
    print(sock.getsockname()[1], flush=True)
    config = uvicorn.Config("app.main:app", access_log=False, log_level="warning")
    uvicorn.Server(config).run(sockets=[sock])
`;

// Изолированный проект и случайный порт исключают обращения к рабочей базе.
const inDocker = process.env.WIKI_TEST_DOCKER === "1";
const project = "mw-test-" + randomUUID();
function compose(...args) {
  return execFileSync("docker", ["compose", "-p", project, ...args], {
    encoding: "utf8",
    env: { ...process.env, WIKI_PORT: "0", WIKI_DEMO: "1",
      ADMIN_USERNAME: "admin", ADMIN_PASSWORD: "" },
  });
}

async function start(db) {
  if (inDocker) {
    compose("up", "--build", "-d", "--wait", "--wait-timeout", "90");
    const address = compose("port", "wiki", "8000").trim();
    assert.match(address, /^127\.0\.0\.1:\d+$/);
    return { url: "http://" + address, stop: () => compose("down") };
  }
  const child = spawn(python, ["-c", startup], {
    stdio: ["ignore", "pipe", "inherit"],
    env: { ...process.env, WIKI_DB: db, WIKI_DEMO: "1", COOKIE_SECURE: "0",
      ADMIN_USERNAME: "admin", ADMIN_PASSWORD: "", WIKI_INITIAL: "0" },
  });
  const exit = once(child, "exit");
  const stop = async () => {
    if (child.exitCode === null && !child.signalCode) child.kill();
    await exit;
  };
  try {
    for await (const line of createInterface({ input: child.stdout })) {
      if (!/^\d+$/.test(line)) continue;
      const url = "http://127.0.0.1:" + line;
      for (let i = 0; i < 100; i++) {
        const response = await fetch(url + "/health").catch(() => null);
        if (response?.ok && (await response.json()).ok) return { url, stop };
        if (child.exitCode !== null) break;
        await new Promise(resolve => setTimeout(resolve, 100));
      }
      break;
    }
    throw new Error("Сервер MiniWiki не запустился");
  } catch (error) {
    await stop();
    throw error;
  }
}

test("MiniWiki в Chrome", async t => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "miniwiki-test-"));
  const db = path.join(dir, "wiki.db");
  const initial = path.join(dir, "initial-password");
  let server, browser;
  t.after(async () => {
    await browser?.close();
    if (inDocker) compose("down", "--volumes", "--rmi", "local");
    else await server?.stop();
    fs.rmSync(dir, { recursive: true, force: true });
  });
  server = await start(db);
  const passwords = { admin: inDocker
    ? compose("exec", "-T", "wiki", "cat", "/data/initial-password").trim()
    : fs.readFileSync(initial, "utf8").trim(),
    editor: randomUUID(), reader: randomUUID() };
  browser = await chromium.launch({ channel: "chrome" });
  const page = await browser.newPage({ viewport: { width: 1366, height: 900 } });
  page.setDefaultTimeout(6000);
  const errors = [];
  page.on("pageerror", e => errors.push(e.message));
  page.on("dialog", async dialog => {
    if (dialog.type() === "confirm" && dialog.message().includes("Лекция 2")) {
      await dialog.accept();
    } else {
      errors.push(dialog.type());
      await dialog.dismiss();
    }
  });
  const el = selector => page.locator(selector);
  const wait = selector => el(selector).waitFor();
  const click = selector => el(selector).click();
  const fill = (selector, value) => el(selector).fill(value);
  async function count(n) {
    await wait('#counter:text-is("СТРАНИЦ В ПОДБОРКЕ · ' + n + '")');
    assert.equal(await el("#results a").count(), n);
  }
  async function login(name, n) {
    await fill("#signin [name=username]", name);
    await fill("#signin [name=password]", passwords[name]);
    await click("#signin button");
    await count(n);
    assert.equal(await el("#name").innerText(), name);
  }
  async function logout() {
    await click("#logout");
    await wait("#signin");
  }

  const get = route => page.request.get(server.url + route);
  assert.match(await (await get("/api/docs")).text(), /SwaggerUIBundle/);
  assert.deepEqual(await (await get("/openapi.json")).json(),
    JSON.parse(fs.readFileSync("docs/openapi.json", "utf8")));
  await page.goto(server.url);
  await login("admin", 5);
  if (inDocker) compose("exec", "-T", "wiki", "test", "!", "-e", "/data/initial-password");
  else assert(!fs.existsSync(initial));
  await click("#users");
  for (const role of ["editor", "reader"]) {
    await fill("#invite [name=username]", role);
    await fill("#invite [name=password]", passwords[role]);
    await el("#invite select").selectOption(role);
    await click("#invite button");
    await wait('#people strong:text-is("' + role + '")');
  }
  t.diagnostic("Администратор создал редактора и читателя. Первичный пароль удалён.");

  await click('#tree a[href="/docs/nlp"]');
  await wait("#article");
  const query = "ПОСЛЕДОВАТЕЛЬНОСТИ";
  const tag = '#tags button:text-is("nlp")';
  await fill("#query", query);
  await count(3);
  await click(tag);
  assert.equal(await el("#query").inputValue(), query);
  await count(3);
  await click('#tags button:text-is("текст")');
  await count(1);
  await click('#tags button:text-is("текст")');
  await count(3);
  await click("#reset");
  await count(5);
  await click(tag);
  await count(4);
  await fill("#query", query);
  await count(3);
  await click("#reset");
  await count(5);
  t.diagnostic("Поиск и тег работают в обоих порядках. Снятие тега сохраняет запрос.");

  await logout();
  await login("editor", 5);
  assert(await el("#export").isHidden());
  const source = "**Пример**\n\n<script>alert(1)</script>";
  await click("#new");
  await fill("#caption", "Лекция");
  await fill("#path", "/course/lesson");
  await fill("#keywords", "nlp, public");
  await fill("#body", source);
  await wait('#preview strong:text-is("Пример")');
  assert.equal(await el("#preview script").count(), 0);
  assert.match(await el("#preview").innerText(), /<script>/);
  await click("#editor .primary");
  await wait('#title:text-is("Лекция")');
  await click("#edit");
  await fill("#caption", "Лекция 2");
  await click("#editor .primary");
  await wait('#title:text-is("Лекция 2")');
  await page.reload();
  await wait('#title:text-is("Лекция 2")');
  assert(await el("#remove").isHidden());
  assert.equal((await get("/api/export")).status(), 403);
  t.diagnostic("Редактор проверил предпросмотр, сохранение, правку и прямую ссылку. Экспорт запрещён.");

  await logout();
  await login("reader", 5);
  assert.equal((await get("/api/export")).status(), 403);
  assert.equal((await get("/api/pages/team/notes")).status(), 404);
  assert.deepEqual(await (await get("/api/pages?q=конспекты")).json(), []);
  assert.equal((await (await get("/api/pages?q=Лекция")).json()).length, 1);
  assert(await el("#new").isHidden());
  assert.doesNotMatch(await el("#tags").innerText(), /команда/);
  assert.doesNotMatch(await el("#tree").innerText(), /конспекты/);
  await click('#tree a[href="/course/lesson"]');
  await wait('#title:text-is("Лекция 2")');
  assert(await el("#edit").isHidden());
  await page.goto(server.url + "/team/notes");
  await count(5);
  assert.equal(page.url(), server.url + "/");
  await fill("#query", "конспекты");
  await count(0);
  await page.setViewportSize({ width: 390, height: 844 });
  await click("#menu");
  await click('#tree a[href="/course/lesson"]');
  await wait("#article");
  assert(await el("#sidebar").isHidden());
  await page.setViewportSize({ width: 1366, height: 900 });
  t.diagnostic("Читатель видит только public. Проверены дерево, теги, поиск и мобильное меню.");

  await logout();
  await login("admin", 6);
  const [download] = await Promise.all([page.waitForEvent("download"), click("#export")]);
  assert.equal(download.suggestedFilename(), "miniwiki.zip");
  const zip = path.join(dir, "export.zip");
  await download.saveAs(zip);
  if (inDocker) compose("cp", "wiki:/data/wiki.db", db);
  execFileSync(python, ["-c", `
import sqlite3, sys, zipfile
with sqlite3.connect(sys.argv[1]) as db, zipfile.ZipFile(sys.argv[2]) as archive:
    expected = {p[1:]+".md": b.encode() for p,b in db.execute("SELECT path,body FROM pages")}
    assert len(expected) == 6 and {"course/lesson.md", "team/notes.md"} <= expected.keys()
    assert sorted(archive.namelist()) == sorted(expected)
    assert all(archive.read(k) == v for k,v in expected.items())
`, db, zip]);
  await server.stop();
  server = await start(db);
  await page.goto(server.url + "/course/lesson");
  await wait('#title:text-is("Лекция 2")');
  assert.equal(await el("#name").innerText(), "admin");
  await click("#edit");
  assert.equal(await el("#body").inputValue(), source);
  await click("#cancel");
  await wait("#article");
  await click("#remove");
  await count(5);
  assert.equal((await get("/api/pages/course/lesson")).status(), 404);
  await logout();
  assert.deepEqual(errors, []);
  t.diagnostic("ZIP совпал с БД. Перезапуск сохранил сессию и статью. Удаление подтверждено.");
});
