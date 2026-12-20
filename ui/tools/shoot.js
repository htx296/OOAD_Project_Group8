// Usage: node tools/shoot.js shots.json
// shots.json: [{"url":"/menu/", "out":"screenshots/c1_menu.png", "device":"phone"|"tablet"|"desktop",
//               "fullPage":false, "click":"#selector"(optional), "wait":300(optional ms)}]
// Set BASE=http://127.0.0.1:800X for your own server. Requires the dev server (python manage.py runserver).
const { chromium } = require('playwright');
const fs = require('fs');
const VIEW = { phone: { width: 390, height: 844 }, tablet: { width: 1024, height: 768 }, desktop: { width: 1366, height: 820 } };
(async () => {
  const shots = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
  const browser = await chromium.launch();
  for (const s of shots) {
    const ctx = await browser.newContext({ viewport: VIEW[s.device || 'phone'], deviceScaleFactor: 2,
      isMobile: (s.device || 'phone') === 'phone', hasTouch: (s.device || 'phone') === 'phone' });
    const page = await ctx.newPage();
    await page.goto((process.env.BASE || 'http://127.0.0.1:8000') + s.url, { waitUntil: 'networkidle' });
    if (s.click) { await page.click(s.click); }
    await page.waitForTimeout(s.wait ?? 400);
    await page.screenshot({ path: s.out, fullPage: !!s.fullPage });
    console.log('saved', s.out);
    await ctx.close();
  }
  await browser.close();
})();
