// Optional browser checks. Run after generating dist/harbour-{en,zh}.html.
const { chromium } = require("playwright-core");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { pathToFileURL } = require("node:url");

const destination = path.resolve(process.env.QA_OUT || "dist/browser");
const input = path.resolve(process.env.QA_INPUT || "dist");
fs.mkdirSync(destination, { recursive: true });
const file = name => path.join(destination, name);
const source = name => pathToFileURL(path.join(input, name)).href;

async function run() {
  const browser = await chromium.launch({
    executablePath: process.env.BROWSER_EXE,
    args: ["--disable-background-networking"],
  });
  const problems = [];
  const watch = page => {
    page.on("pageerror", err => problems.push(String(err)));
    page.on("console", msg => { if (msg.type() === "error") problems.push(msg.text()); });
    page.on("request", req => { if (!req.url().startsWith("file:")) problems.push(req.url()); });
    page.setDefaultTimeout(4000);
    return page;
  };
  try {
    const page = watch(await browser.newPage({ offline: true }));
    for (const lang of ["zh", "en"]) {
      await page.goto(source("harbour-" + lang + ".html"));
      for (const [width, height] of [
        [320, 640], [360, 780], [390, 844], [430, 932], [680, 850], [681, 680],
        [768, 1024], [881, 700], [960, 650], [1024, 710], [1280, 800], [1400, 900],
      ]) {
        await page.setViewportSize({width, height});
        const layout = await page.evaluate(() => {
          const selectors = ["html", "#rows", "#detail", "#proof", "#catalog", ".switch", "header"];
          const spills = selectors.filter(s => {
            const e = document.querySelector(s);
            return e.scrollWidth > e.clientWidth + 1;
          });
          const input = document.querySelector("#query");
          const canvas = document.createElement("canvas").getContext("2d");
          canvas.font = getComputedStyle(input).font;
          return {spills, clippedSearch: canvas.measureText(input.placeholder).width - input.clientWidth,
            buttonHeight: document.querySelector("#print").offsetHeight};
        });
        assert.deepEqual(layout.spills, [], lang + "/" + width);
        assert(layout.clippedSearch <= 1, "Search clipped: " + lang + "/" + width + " " + layout.clippedSearch);
        assert(layout.buttonHeight < 50, "Print wraps: " + width);
        assert.equal(await page.locator("#detail h2").textContent(), "岸听器");
        assert.equal(await page.locator("blockquote").count(), 7);
        if ([320, 390, 1024, 1400].includes(width)) {
          await page.screenshot({path: file(lang + "-" + width + ".png")});
        }
      }
      await page.locator('.folio button[value="15"]').click();
      assert.equal(await page.locator("blockquote").count(), 2);
      assert.deepEqual(await page.locator("mark").allTextContents(), ["岸听器", "shore receiver"]);
      await page.locator("#detail .related button").first().click();
      assert.equal(await page.locator("#detail h2").textContent(), "水听器");

      await page.locator("#warnings").click();
      assert.equal(await page.locator("#rows .row").count(), 2);
      assert.equal(await page.locator("#detail h2").textContent(), "bank");
      assert.equal(await page.locator("mark").count(), 2);
      await page.screenshot({path: file(lang + "-review.png")});
      await page.locator(".row").last().click();
      assert.equal(await page.locator("#detail h2").textContent(), "校准音");
      await page.locator("#detail .related button").last().click();
      assert.equal(await page.locator("#detail h2").textContent(), "水听器");
      assert.equal(await page.locator("#terms").getAttribute("aria-pressed"), "true");

      await page.keyboard.press("/");
      await page.keyboard.type("UMBRELLA");
      assert.equal(await page.locator("#rows .row").count(), 1);
      assert.equal(await page.locator("mark").textContent(), "field log");
      await page.locator("#query").fill("miss-no-results");
      assert.equal(await page.locator("#rows .row").count(), 0);
      await page.keyboard.press("Escape");
      await page.keyboard.press("ArrowDown");
      await page.keyboard.press("ArrowDown");
      assert.equal(await page.locator("#detail h2").textContent(), "岸线");
      await page.keyboard.press("End");
      assert.equal(await page.locator("#detail h2").textContent(), "纸箱");
      await page.locator("#query").fill("shore receiver");
      assert.equal(await page.locator("#detail h2").textContent(), "岸听器");
      await page.locator("#clear").click();
      await page.locator("#warnings").click();
      await page.evaluate(() => { window.print = () => { window.printCalled = true; }; });
      await page.locator("#print").click();
      assert(await page.evaluate(() => window.printCalled));
      await page.emulateMedia({media: "print"});
      assert.equal(await page.locator("#press li:visible").count(), 16);
      assert.equal(await page.locator("blockquote:visible").count(), 0);
      assert(!(await page.locator("#press").innerText()).includes("校准音"));
      await page.pdf({path: file(lang + ".pdf"), format: "A4", printBackground: true});
      await page.emulateMedia({media: "screen"});

      await page.setViewportSize({width: 390, height: 844});
      await page.locator("#terms").click();
      await page.locator(".row").nth(1).click();
      assert.equal(await page.locator("#detail h2").textContent(), "岸线");
      assert(await page.locator("#back").isVisible());
      await page.locator("#back").click();
      assert.equal(await page.evaluate(() => document.activeElement.getAttribute("aria-current")), "true");
    }
    const plain = watch(await browser.newPage({javaScriptEnabled: false, offline: true}));
    await plain.goto(source("harbour-zh.html"));
    assert.equal(await plain.locator("#press li:visible").count(), 16);
    assert.equal(await plain.locator("#query:visible").count(), 0);
    assert.deepEqual(problems, []);
    console.log("Passed: 24 locale/viewport pairs, offline search, review, links, keyboard, mobile navigation, no-JS and two A4 proofs.");
  } finally {
    await browser.close();
  }
}

run().catch(e => { console.error(e); process.exitCode = 1; });
