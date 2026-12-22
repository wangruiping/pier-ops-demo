import { chromium } from "playwright-core";
import assert from "node:assert/strict";
const base = "http://127.0.0.1:8000";
const browser = await chromium.launch({
  executablePath: "/usr/bin/chromium",
  args: [
    "--disable-dev-shm-usage",
    "--disable-background-networking",
    "--no-first-run",
  ],
});
const store = process.env.EVIDENCE || "/tmp";
try {
  console.log("Chromium", browser.version());
  for (const [width, height] of [
    [1320, 940],
    [390, 844],
  ]) {
    const page = await browser.newPage({ viewport: { width, height } });
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("requestfailed", (r) => errors.push(r.url()));
    page.setDefaultTimeout(6000);
    const click = async (name, element = "quick") => {
      await page
        .locator("#" + element)
        .getByRole("button", { name, exact: true })
        .click();
    };
    const until = async (t) =>
      page.locator("#status").getByText(t, { exact: true }).waitFor();
    const answer = async (text) => {
      await page.locator("#input").fill(text);
      await page.getByRole("button", { name: "发送" }).click();
    };
    const save = async (label) => {
      assert.ok(
        await page.evaluate(
          () => document.body.scrollWidth <= window.innerWidth,
        ),
      );
      await page.screenshot({
        path: store + "/" + label + "-" + width + ".png",
        fullPage: true,
      });
    };
    await page.goto(base);
    await click("同意开始");
    await click("小鹭");
    await answer("91 年 5 月");
    await click("北堤街道");
    await click("培训多久", "examples");
    await page.locator("#obs").getByText("澄湾服务手册 v2").waitFor();
    await save("policy");
    await click("兼职");
    await click("有电动车");
    await click("下周");
    await click("没做过");
    await until("等待复述确认");
    await save("review");
    await click("确认提交");
    await until("已确认，可查看演示站点");
    await page
      .locator("#log")
      .getByText(/北堤站/)
      .last()
      .waitFor();
    await page.selectOption("#fault", "both_down");
    await click("同意开始");
    await click("阿帆");
    await page.locator("#mode").getByText("表单模式").waitFor();
    await save("offline");
    await click("保险哪家", "examples");
    await until("已记录人工请求");
    await page.selectOption("#fault", "none");
    await click("同意开始");
    await click("我还未成年", "examples");
    await until("流程已终止");
    assert.ok(await page.getByRole("button", { name: "发送" }).isDisabled());
    assert.deepEqual(errors, []);
    console.log(
      "PASS",
      width,
      "interruption, source, review, confirmation, stations, form, handoff and minor stop",
    );
    await page.close();
  }
} finally {
  await browser.close();
}
