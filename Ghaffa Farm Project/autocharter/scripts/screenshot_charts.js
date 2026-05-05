// Screenshot every chart in the Ghaffar Farm Autocharter using Playwright.
// Usage: node scripts/screenshot_charts.js [baseUrl]
//
// Reuses the playwright install from the original Autocharter project.

const path = require('path');
const fs = require('fs');

const PW_DIR = 'C:/Users/DELL/Downloads/Claude Repository/Projects/Autocharter/node_modules';
require('module').globalPaths.push(PW_DIR);

const { chromium } = require(path.join(PW_DIR, 'playwright'));

const baseUrl = process.argv[2] || 'http://127.0.0.1:4180/';
const outDir = path.resolve(__dirname, '..', 'screenshots');
fs.mkdirSync(outDir, { recursive: true });

(async () => {
  const browser = await chromium.launch({ headless: true });
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 1000 } });
  const page = await ctx.newPage();

  const consoleEvents = [];
  page.on('console', msg => consoleEvents.push(`[${msg.type()}] ${msg.text()}`));
  page.on('pageerror', err => consoleEvents.push(`[pageerror] ${err.message}`));

  // Force fresh state — no leftover localStorage.
  await page.goto(baseUrl, { waitUntil: 'load' });
  await page.evaluate(() => { try { localStorage.clear(); } catch (e) {} });
  await page.goto(baseUrl, { waitUntil: 'load' });
  await page.waitForSelector('.fig-btn', { timeout: 10000 });

  // dotsDefault is now baked into the seed data; nothing extra to set here.

  const figs = await page.$$('.fig-btn');
  console.log(`found ${figs.length} chart buttons`);

  const summary = [];
  for (let i = 0; i < figs.length; i++) {
    const btn = (await page.$$('.fig-btn'))[i];
    const label = (await btn.innerText()).replace(/\s+/g, ' ').trim();
    await btn.click();
    await page.waitForTimeout(800); // chart render
    // Capture relevant fig info
    const info = await page.evaluate((idx) => {
      try {
        const f = window.FIGS && window.FIGS[idx];
        if (!f) return { error: 'no fig' };
        const renderedType = window.getSelectedChartType ? window.getSelectedChartType(idx) : null;
        return {
          id: f.id,
          title: f.title,
          dataShape: f.dataShape,
          defaultType: f.defaultType,
          intendedType: f.intendedType,
          expectedType: f.expectedType,
          type: f.type,
          renderedType,
          labels: Array.isArray(f.labels) ? f.labels.length : null,
          datasets: Array.isArray(f.datasets) ? f.datasets.length : null,
          data: Array.isArray(f.data) ? f.data.length : null
        };
      } catch (err) {
        return { error: String(err) };
      }
    }, i);
    const safeName = `${String(i + 1).padStart(2, '0')}_${(info.id || label).replace(/[^a-z0-9]+/gi, '_').slice(0, 60)}.png`;
    const filePath = path.join(outDir, safeName);
    await page.screenshot({ path: filePath, fullPage: false });
    summary.push({ index: i, file: safeName, label, info });
    console.log(`  [${i + 1}/${figs.length}] ${label} -> ${safeName}  (rendered: ${info.renderedType}, shape: ${info.dataShape})`);
  }

  fs.writeFileSync(path.join(outDir, 'summary.json'), JSON.stringify(summary, null, 2));
  fs.writeFileSync(path.join(outDir, 'console.log'), consoleEvents.join('\n'));

  await browser.close();
  console.log(`\nscreenshots -> ${outDir}`);
})();
