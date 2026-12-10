// Uso: node render.js <lock|overlay> <carpeta_frames> [fps] [duracion] [solo_tiempos_csv]
const { chromium } = require('playwright');
const path = require('path'), fs = require('fs');
(async () => {
  const [mode = 'lock', out = 'frames', fps = '30', dur = '8', only] = process.argv.slice(2);
  fs.mkdirSync(out, { recursive: true });
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1080, height: 1920 }, deviceScaleFactor: 1 });
  await page.goto('file://' + path.resolve(__dirname, 'escena.html') + '?mode=' + mode + (process.env.EXTRA ? '&' + process.env.EXTRA : ''));
  await page.evaluate(async () => { await document.fonts.ready; await window.ready; });
  const times = only ? only.split(',').map(Number) : [...Array(Math.round(+fps * +dur)).keys()].map(f => f / +fps);
  for (let i = 0; i < times.length; i++) {
    await page.evaluate(t => window.renderAt(t), times[i]);
    await page.screenshot({ path: path.join(out, `f_${String(i).padStart(4, '0')}.png`), omitBackground: mode !== 'lock' });
  }
  await browser.close();
})();
