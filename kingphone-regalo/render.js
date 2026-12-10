// Render anim.html frame by frame with Playwright.
// Usage:
//   node render.js frames <outDir> [fps]          -> transparent PNG frames for 10 s
//   node render.js stills <outDir> t1 t2 ...       -> PNG stills (on green) at given times
const { chromium } = require('playwright');
const path = require('path');
const fs = require('fs');

(async () => {
  const [mode, outDir, ...rest] = process.argv.slice(2);
  fs.mkdirSync(outDir, { recursive: true });
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1080, height: 1920 }, deviceScaleFactor: 1 });
  const url = 'file://' + path.resolve(__dirname, 'anim.html') + (mode === 'stills' ? '?preview' : '');
  await page.goto(url);
  await page.evaluate(() => window.ready);
  if (mode === 'stills') {
    for (const ts of rest) {
      await page.evaluate(t => window.seek(t), parseFloat(ts));
      await page.screenshot({ path: path.join(outDir, `t_${ts}.png`) });
    }
  } else {
    const fps = parseInt(rest[0] || '60', 10);
    const total = Math.round(10 * fps);
    for (let i = 0; i < total; i++) {
      await page.evaluate(t => window.seek(t), i / fps);
      await page.screenshot({ path: path.join(outDir, `f_${String(i).padStart(4, '0')}.png`), omitBackground: true });
      if (i % 60 === 0) process.stdout.write(`${i}/${total}\n`);
    }
  }
  await browser.close();
})();
