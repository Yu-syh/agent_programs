import { chromium } from "playwright-core";
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";

const chromePath =
  process.env.CHROME_PATH ||
  "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const baseUrl = process.env.APP_URL || "http://127.0.0.1:5173";
const artifactDir = resolve("artifacts");
mkdirSync(artifactDir, { recursive: true });

const browser = await chromium.launch({
  executablePath: chromePath,
  headless: true,
});
const context = await browser.newContext({
  viewport: { width: 1440, height: 1000 },
  locale: "zh-CN",
});
const page = await context.newPage();
const errors = [];

page.on("pageerror", (error) => errors.push(`pageerror: ${error.message}`));
page.on("response", (response) => {
  if (response.status() >= 400) {
    errors.push(`response ${response.status()}: ${response.url()}`);
  }
});
page.on("console", (message) => {
  if (message.type() === "error") errors.push(`console: ${message.text()}`);
});

await page.goto(baseUrl, { waitUntil: "networkidle" });
await page.screenshot({
  path: resolve(artifactDir, "login-page.png"),
  fullPage: true,
});
await page.getByLabel("登录账号").fill("admin");
await page.getByLabel("登录密码").fill("Demo@123456");
await page.getByRole("button", { name: "进入平台" }).click();
await page.waitForURL("**/app/home");
await page.getByRole("link", { name: "管理系统" }).click();
await page.getByText("系统健康监控", { exact: true }).waitFor();
await page.screenshot({
  path: resolve(artifactDir, "admin-dashboard.png"),
  fullPage: true,
});

await page.getByRole("link", { name: "课堂平台" }).click();
await page.getByRole("heading", { name: "课堂平台" }).waitFor();
await page.getByRole("button", { name: /大模型应用开发/ }).click();
await page.getByRole("heading", { name: "大模型应用开发" }).waitFor();
await page.screenshot({
  path: resolve(artifactDir, "course-detail.png"),
  fullPage: true,
});

await page.getByRole("link", { name: "竞赛报名系统" }).click();
await page.getByRole("heading", { name: "竞赛报名系统" }).waitFor();
await page.screenshot({
  path: resolve(artifactDir, "competitions.png"),
  fullPage: true,
});
await page.getByRole("button", { name: /进入赛事/ }).click();
await page
  .getByRole("heading", { name: "2026 校园大模型创新挑战赛", level: 1 })
  .waitFor();
await page.screenshot({
  path: resolve(artifactDir, "competition-detail.png"),
  fullPage: true,
});

await page.getByRole("button", { name: "退出" }).click();
await page.waitForURL("**/login");
await page.getByRole("button", { name: "学生" }).click();
await page.getByRole("button", { name: "进入平台" }).click();
await page.waitForURL("**/app/home");
await page.getByText("继续课程学习，或关注你正在参与的竞赛。").waitFor();
await page.setViewportSize({ width: 390, height: 844 });
await page.screenshot({
  path: resolve(artifactDir, "student-mobile.png"),
  fullPage: true,
});

await browser.close();
if (errors.length) {
  console.error(errors.join("\n"));
  process.exit(1);
}
console.log("Browser smoke test passed.");
