// Screenshots of the main screens (desktop 1280x860 and phone 400x860, light and dark) into web/shots/.
// usage: node web/shot.mjs [web/plusp_full.html]
// @ts-ignore: Playwright comes from the devDependencies (npm install)
import { chromium } from 'playwright';
import { mkdirSync } from 'node:fs';
import * as path from 'node:path';
const HERE = path.dirname(new URL(import.meta.url).pathname);
const file = path.resolve(process.argv[2] ?? path.join(HERE, 'plusp_full.html'));
const OUT = path.join(HERE, 'shots'); mkdirSync(OUT, { recursive: true });
const b = await chromium.launch();
const errs = [];
const sizes = { desk: { width: 1280, height: 860 }, phone: { width: 400, height: 860 } };
for (const scheme of ['light', 'dark']) {
  const ctx = await b.newContext({ viewport: sizes.desk, colorScheme: scheme });
  const p = await ctx.newPage();
  p.on('pageerror', e => errs.push(String(e))); p.on('console', m => { if (m.type() === 'error' && !/fonts\.g|net::/.test(m.text())) errs.push(m.text()); });
  await p.goto('file://' + file);
  const shot = async (name, full = false) => {
    for (const [k, vp] of Object.entries(sizes)) {
      await p.setViewportSize(vp); await p.waitForTimeout(120);
      const ov = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      if (ov > 1) errs.push(`${name} ${k} ${scheme}: horizontal overflow ${ov}px`);
      await p.screenshot({ path: path.join(OUT, `${name}_${k}_${scheme}.png`), fullPage: full });
    }
    await p.setViewportSize(sizes.desk);
  };
  await shot('01_start');
  if (scheme === 'light') { await p.click('[data-screen=history]'); await shot('09_history'); await p.click('[data-screen=solo]'); }
  await p.click('#setup button[type=submit]');
  await p.waitForSelector('nav.steps', { timeout: 60000 });
  if (await p.locator('.intro').count()) { await shot('02_intro'); await p.click('#intro-next'); await p.click('#intro-next'); await p.click('#intro-next'); }
  await shot('03_review', true);
  await p.click('button[data-view=sales]'); await shot('04_sales');
  await p.click('#propose'); await p.waitForSelector('.proposal', { timeout: 60000 }); await shot('04b_sales_proposal', true);
  await p.click('#take');
  await p.click('button[data-help=price]'); await shot('04c_help'); await p.click('#help-close');
  await p.click('button[data-view=production]'); await shot('05_production_locked');
  await p.click('#unlock'); await shot('05_production', true);
  await p.click('#balance'); await p.waitForSelector('.flash.ok'); await shot('05b_production_balance');
  await p.click('button[data-view=personnel]'); await p.click('#unlock'); await shot('06_personnel', true);
  await p.click('button[data-view=finance]'); await p.click('#unlock'); await shot('07_finance', true);
  await p.click('details[data-det=finance] summary'); await shot('07b_finance_details', true);
  await p.click('button[data-view=sales]'); await p.click('details[data-det=sales] summary'); await shot('04d_sales_details', true);
  await p.click('button[data-view=submit]'); await p.waitForSelector('.pv .kpis', { timeout: 60000 }); await shot('08_submit', true);
  await p.click('#close2'); await p.waitForSelector('.result', { timeout: 60000 }); await p.waitForTimeout(300); await shot('03b_review_p2', true);
  await p.click('button[data-view=game]'); await shot('10_game');
  await ctx.close();
}
console.log('errors:', errs.slice(0, 20));
await b.close();
