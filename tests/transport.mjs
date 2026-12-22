import { gunzipSync } from "node:zlib";
// Loopback-only fixture for this project's test container. No live targets.
import http from "node:http";
import assert from "node:assert/strict";
import { setTimeout as wait } from "node:timers/promises";
import { once } from "node:events";
export async function transport(base, browser) {
  assert.match(base, /^http:\/\/(mobile:8000|127\.0\.0\.1:\d+)$/);
  let missing = true;
  const attempts = [],
    rate = 250000,
    latency = 100;
  let next = 0,
    transferred = 0;
  const proxy = http.createServer(async (r, res) => {
    if (!r.url.startsWith("/") || r.url.startsWith("//")) {
      res.writeHead(400).end();
      return;
    }
    const h = { ...r.headers };
    delete h.host;
    delete h.connection;
    const q = http.request(base + r.url, { method: r.method, headers: h });
    q.on("error", () => res.destroy());
    q.on("response", async (reply) => {
      const content = [];
      for await (const b of reply) content.push(b);
      const data = Buffer.concat(content);
      if (r.method === "POST" && /\/messages$/.test(r.url)) {
        attempts.push({
          tag: h["idempotency-key"],
          progress: JSON.parse(
            (reply.headers["content-encoding"] === "gzip"
              ? gunzipSync(data)
              : data
            ).toString(),
          ).progress.done,
          status: reply.statusCode,
        });
        if (missing) {
          missing = false;
          res.destroy();
          return;
        }
      }
      // One 2 Mbit/s downlink shared across all resources, 100ms added per request.
      const start = Date.now() + latency;
      next = Math.max(start, next) + Math.ceil((1000 * data.length) / rate);
      await wait(next - Date.now());
      transferred += data.length;
      res.writeHead(reply.statusCode, reply.headers).end(data);
    });
    r.pipe(q);
  });
  proxy.listen(0, "127.0.0.1");
  await once(proxy, "listening");
  const origin = "http://127.0.0.1:" + proxy.address().port;
  const c = await browser.newContext({
    viewport: { width: 390, height: 844 },
    isMobile: true,
    deviceScaleFactor: 1,
  });
  const page = await c.newPage();
  page.setDefaultTimeout(8000);
  const btn = (name) => page.getByRole("button", { name, exact: true });
  try {
    await page.goto(origin + "/?source_channel=share");
    await btn("开始模拟报名").waitFor();
    const timing = await page.evaluate(async () => {
      await new Promise((ok) =>
        requestAnimationFrame(() => requestAnimationFrame(ok)),
      );
      return Math.round(performance.now());
    });
    console.log(
      "Cold start",
      timing,
      "ms,",
      transferred,
      "body bytes. Synthetic connection: 2 Mbit/s shared, +100 ms per fetch.",
    );
    assert(timing < 2000, "First UI took >=2 s on this simulated link");
    await page.getByRole("checkbox").check();
    await btn("开始模拟报名").click();
    await btn("2001 年 5 月").click();
    await page.getByTestId("progress").filter({ hasText: "1 / 7" }).waitFor();
    assert.deepEqual(
      attempts.map((x) => [x.progress, x.status]),
      [
        [1, 200],
        [1, 200],
      ],
    );
    assert(attempts[0].tag && attempts[0].tag === attempts[1].tag);
    await page.reload();
    await page.getByTestId("progress").filter({ hasText: "1 / 7" }).waitFor();
    assert.equal(await page.locator(".self").count(), 1);
    await btn("我的资料").click();
    await btn("撤回授权并删除").click();
    await btn("确认撤回并删除").click();
    await page.locator('main[data-screen="erased"]').waitFor();
    console.log(
      "PASS commit, dropped response, idempotent browser retry, one history row after reload",
    );
  } finally {
    await c.close();
    proxy.close();
    proxy.closeAllConnections();
  }
}
