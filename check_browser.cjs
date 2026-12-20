const {chromium} = require("playwright");
const assert = require("node:assert/strict");
(async () => {
  const browser = await chromium.launch({executablePath: process.env.CHROME_PATH});
  try {
    const page = await browser.newPage({viewport:{width:375,height:800}});
    const errors = [];
    page.on("pageerror", e => errors.push(e.message));
    await page.goto("http://127.0.0.1:8766");
    await page.selectOption("#rate","10");
    await page.click("#toggle");
    await page.waitForFunction(() => Number(document.querySelector("#sample").textContent.split(" ")[1]) > 3);
    await page.click("#toggle");
    const paused = await page.textContent("#sample");
    await page.waitForTimeout(200);
    assert.equal(await page.textContent("#sample"),paused);
    await page.click("#toggle");
    await page.waitForFunction(() => document.querySelector("#toggle").disabled);
    assert.equal(await page.textContent("#sample"),"Sample 242");
    assert.equal(await page.textContent("#lap"),"2");
    await page.click("#reset");
    assert.equal(await page.textContent("#sample"),"Sample 0");
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth<=innerWidth),true);
    assert.deepEqual(errors,[]);
    console.log("Browser playback, pause, resume, finish, reset and mobile width passed.");
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
