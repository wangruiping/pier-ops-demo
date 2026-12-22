import { chromium } from "playwright-core";
import { transport } from "./transport.mjs";
import assert from "node:assert/strict";
import { mkdir, writeFile, readFile } from "node:fs/promises";
import { setTimeout as pause } from "node:timers/promises";
const base = process.env.BASE || "http://mobile:8000";
assert.match(base, /^http:\/\/(mobile:8000|127\.0\.0\.1:\d+)$/);
const artifacts = process.env.EVIDENCE || "/tmp/seaglass";
await mkdir(artifacts, { recursive: true });
const browser = await chromium.launch({
  executablePath: process.env.CHROME || "/usr/bin/chromium",
  args: [
    "--disable-dev-shm-usage",
    "--disable-background-networking",
    "--no-first-run",
  ],
});
console.log("Bundled test environment, Chromium", browser.version());
const uiErrors = [];
function setup(page) {
  page.setDefaultTimeout(5500);
  const byName = (name) => page.getByRole("button", { name, exact: true });
  const click = (name) => byName(name).click();
  const screen = (name) =>
    page.locator('main[data-screen="' + name + '"]').waitFor();
  const see = (text) => page.getByText(text, { exact: true }).first().waitFor();
  const progress = (n) =>
    page
      .getByTestId("progress")
      .getByText(n + " / 7", { exact: true })
      .or(page.getByTestId("progress").filter({ hasText: n + " / 7" }))
      .first()
      .waitFor();
  page.on("pageerror", (e) => uiErrors.push(e.message));
  return { byName, click, screen, see, progress };
}
const sizes = [375, 390, 414];
const answers = [
  "2001 年 5 月",
  "灯塔街道",
  "全职",
  "待确认",
  "下周",
  "第一次尝试",
  "已持有",
];
async function scenario(width, ratio, full) {
  const ctx = await browser.newContext({
    viewport: { width, height: 844 },
    isMobile: true,
    hasTouch: true,
    deviceScaleFactor: 1,
    locale: "zh-CN",
    timezoneId: "Asia/Shanghai",
    acceptDownloads: true,
  });
  const p = await ctx.newPage();
  const { byName, click, screen, see, progress } = setup(p);
  const postBodies = [];
  p.on("request", (req) => {
    assert.equal(new URL(req.url()).origin, base);
    if (
      req.method() === "POST" &&
      req.url() === base + "/api/v1/agent/sessions"
    )
      postBodies.push(req.postDataJSON());
  });
  await p.goto(base + "/?source_channel=poster");
  await screen("entry");
  const clean = () =>
    p.evaluate(
      (r) => (document.documentElement.style.fontSize = r + "%"),
      ratio,
    );
  await clean();
  const first = await p.locator("main").innerText();
  assert.match(first, /24 小时/);
  async function snapshot(name) {
    await p.evaluate(() => window.scrollTo(0, 0));
    await p.evaluate(() => document.fonts.ready);
    const info = await p.evaluate(() => {
      const items = [
        ...document.querySelectorAll(
          "button,.sheet,.hero,.bot,.inputrow,.row,.fields,.stub,.consent,.line,.notice,.hint,.chips",
        ),
      ];
      const bad = items.filter(
        (el) =>
          el.scrollWidth > el.clientWidth + 1 ||
          el.getBoundingClientRect().left < -0.5 ||
          el.getBoundingClientRect().right > window.innerWidth + 0.5,
      );
      const flag = document.querySelector(".notice").getBoundingClientRect();
      return {
        canvas: document.documentElement.scrollWidth,
        w: window.innerWidth,
        overflow: bad.map((x) => x.className + " " + x.innerText.slice(0, 9)),
        size: parseFloat(getComputedStyle(document.documentElement).fontSize),
        visible: flag.top >= 0 && flag.bottom < innerHeight,
      };
    });
    assert.equal(info.size, (16 * ratio) / 100);
    assert.deepEqual(info.overflow, [], name + " overflow " + info.overflow);
    assert.equal(info.canvas, info.w);
    assert.equal(info.w, width);
    assert(info.visible);
    await see("本服务由 AI 提供 · 可随时转人工");
    if (
      process.env.EVIDENCE &&
      (width === 390 || ratio === 150 || name === "entry")
    ) {
      await p.screenshot({
        path: artifacts + "/" + width + "-" + ratio + "-" + name + ".png",
        fullPage: true,
        animations: "disabled",
      });
    }
  }
  await snapshot("entry");
  assert(await byName("开始模拟报名").isDisabled());
  await click("不同意，改用电话咨询");
  await screen("decline");
  await click("查看电话演示");
  await screen("line");
  await click("返回");
  await screen("entry");
  assert.equal(postBodies.length, 0);
  await p.getByRole("checkbox").check();
  await click("开始模拟报名");
  await screen("talk");
  await progress(0);
  assert.equal(postBodies.length, 1);
  assert.equal(postBodies[0].accepted, true);
  assert.equal(postBodies[0].source_channel, "poster");
  assert.equal(postBodies[0].consent_version, "SG-1.0");
  assert(Math.abs(Date.now() - Date.parse(postBodies[0].consent_at)) < 15000);
  await click("语音输入");
  await p.getByText(/未开启麦克风/).waitFor();
  await p.getByRole("textbox").fill("示范不在词表");
  await click("发送");
  await p
    .getByText(/请勿输入任何个人|不要输入个人/)
    .first()
    .waitFor();
  await click("试填模拟转写");
  await see("已填入模拟转写，请核对后点发送。");
  assert.equal(await p.getByRole("textbox").inputValue(), answers[0]);
  await progress(0);
  await click("发送");
  await progress(1);
  for (const [j, name] of answers.entries()) {
    if (!j) continue;
    if (full && j === 2) {
      await ctx.setOffline(true);
      const stamp = Date.now();
      await p
        .getByText(/网络已断开/)
        .first()
        .waitFor();
      await click(name);
      await progress(2);
      await p.getByText(/已保留这次选择/).waitFor();
      await snapshot("offline");
      await pause(10050);
      await progress(2);
      await ctx.setOffline(false);
      await progress(3);
      console.log(
        "Offline",
        Date.now() - stamp,
        "ms including observation. Progress 2 → queued → 3.",
      );
      await p.reload();
      await clean();
      await screen("talk");
      await progress(3);
      assert.equal(await p.getByText("全职", { exact: true }).count(), 1);
      continue;
    }
    await click(name);
    await progress(j + 1);
    if (j === 3) await snapshot("talk");
  }
  await click("面试带什么");
  await see("演示须知 · 到站 01");
  await snapshot("policy");
  await click("选择站点和时段");
  await screen("stations");
  await p.locator(".place").first().locator("button").first().click();
  await snapshot("stations");
  await click("确认预约");
  await screen("ticket");
  await see("灯塔北站");
  await snapshot("ticket");
  await click("站点导航");
  await screen("route");
  await click("返回");
  await click("拨打站长虚拟号");
  await screen("call");
  await click("返回");
  await click("更改时段或站点");
  await screen("stations");
  assert(
    await p.locator(".place").first().locator("button").first().isDisabled(),
  );
  await p.locator(".place").nth(1).locator("button").nth(1).click();
  await click("确认改约");
  await screen("ticket");
  await see("杉湾东站");
  await click("我的资料");
  await screen("profile");
  await click("更正工作方式");
  await click("兼职");
  await see("已更正模拟资料。");
  await see("兼职");
  await snapshot("profile");
  const event = p.waitForEvent("download");
  await click("下载资料副本");
  const file = await event;
  const data = JSON.parse(await readFile(await file.path(), "utf8"));
  assert.equal(data.profile.job_type, "parttime");
  assert.equal(data.profile.has_ebike, null);
  assert.equal(data.booking.station_id, "s2");
  assert(!JSON.stringify(data).includes("token"));
  await click("联系人工");
  await screen("help");
  await click("发起模拟转接");
  await screen("handed");
  await click("返回");
  await screen("profile");
  await click("返回上一页");
  await screen("ticket");
  await click("取消预约");
  await screen("cancel");
  await click("确认取消预约");
  await screen("talk");
  await progress(7);
  await click("我的资料");
  await click("撤回授权并删除");
  await screen("erase");
  await click("确认撤回并删除");
  await screen("erased");
  const stale = await p.evaluate(() => [
    sessionStorage.length,
    localStorage.length,
  ]);
  assert.deepEqual(stale, [0, 0]);
  await p.reload();
  await screen("entry");
  assert.equal(postBodies.length, 1);
  console.log(
    "PASS",
    width,
    ratio + "%",
    "decline / register / 7 fields / policy / booking / edit / handoff / cancel / withdraw",
  );
  await ctx.close();
}
try {
  await transport(base, browser);
  for (let ratio of [100, 150])
    for (let width of sizes)
      await scenario(width, ratio, width === 390 && ratio === 100);
  assert.deepEqual(uiErrors, []);
  console.log(
    "PASS 6 viewport / text combinations; no external requests or page errors",
  );
} finally {
  await browser.close();
}
