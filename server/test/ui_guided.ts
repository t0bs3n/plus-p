// Playwright test of the guided period (solo, web/plusp_full.html, no server needed): three periods through the six
// steps with 'Vorschlag übernehmen', 'Abgleich' (with undo), the gradual start, the help texts, the preview and the
// period close; and no horizontal page scroll at phone width (400 px) on every step, light and dark.
// @ts-ignore: Playwright comes from the devDependencies (npm install)
import { chromium } from 'playwright';
import * as path from 'node:path';
import { existsSync } from 'node:fs';
import { check, summary, ROOT } from './helpers.ts';

const FILE = path.join(ROOT, 'web', 'plusp_full.html');
const T = 60000;

async function main() {
  if (!existsSync(FILE)) { check(false, 'web/plusp_full.html missing (run web/build.sh)'); summary('ui guided'); return; }
  const browser = await chromium.launch();
  const errors: string[] = [];
  try {
    for (const scheme of ['light', 'dark'] as const) {
      const ctx = await browser.newContext({ viewport: { width: 400, height: 860 }, colorScheme: scheme });
      const p = await ctx.newPage();
      p.on('pageerror', (e: Error) => errors.push(`${scheme}: ${e.message}`));
      p.on('console', (m: any) => { if (m.type() === 'error' && !/fonts\.g|net::/.test(m.text())) errors.push(`${scheme}: ${m.text()}`); });
      const noScroll = async (where: string) => {
        const ov = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
        if (ov > 1) check(false, `${scheme} ${where}: horizontal scroll of ${ov}px at 400 px`);
        return ov <= 1;
      };
      await p.goto('file://' + FILE);
      let ok = await noScroll('start page');
      await p.click('#setup button[type=submit]');
      await p.waitForSelector('nav.steps', { timeout: T });
      if (scheme === 'light') {
        check(await p.locator('.intro').count() === 1, 'a new player gets the three-step introduction');
        for (let i = 0; i < 3; i++) await p.click('#intro-next');
        check(await p.locator('.intro').count() === 0, 'introduction closed after three steps');
      } else if (await p.locator('#intro-skip').count()) await p.click('#intro-skip');
      for (let period = 1; period <= 3; period++) {
        const L = (s: string) => `${scheme} P${period}: ${s}`;
        check(/Periode|Ausgangslage/.test((await p.textContent('.result h1'))!) && await p.locator('.result .ill').count() === 1, L('step 1 shows what happened, with its illustration'));
        ok = (await noScroll(`P${period} review`)) && ok;
        await p.click('#next');                                   // -> Absatz
        await p.waitForSelector('.pcards');
        ok = (await noScroll(`P${period} sales`)) && ok;
        const before = await p.inputValue('#d-price-1');
        await p.click('#propose');
        await p.waitForSelector('.proposal', { timeout: T });
        check(await p.locator('.proposal tr').count() >= 9 && await p.locator('.proposal ul.reasons li').count() >= 3, L('proposal shows current and proposed values with reasons'));
        ok = (await noScroll(`P${period} proposal`)) && ok;
        const proposed = (await p.locator('.proposal tr').nth(1).locator('td').nth(1).textContent())!.trim();
        await p.click('#take');
        await p.waitForSelector('#undo');
        const after = await p.inputValue('#d-price-1');
        check(Math.abs(Number(after) - Number(proposed.replace(/\./g, '').replace(',', '.'))) < 0.001, L(`proposal taken over (price A ${before} -> ${after}, proposed ${proposed})`));
        if (period === 1) {
          await p.click('#undo');
          check(await p.inputValue('#d-price-1') === before, L('undo restores the price'));
          await p.click('#propose'); await p.waitForSelector('.proposal', { timeout: T }); await p.click('#take'); await p.waitForSelector('#undo');
          // help text of the original
          await p.click('button[data-help=price]');
          check(/Aus der Hilfe des Originals/.test((await p.textContent('.helpbox'))!) && /Preise und Absatz/.test((await p.textContent('.helpbox'))!), L('info symbol shows the original help text, attributed'));
          await p.click('#help-close');
          // a lever: the stepper changes the value and shows the change against last period
          const v0 = Number(await p.inputValue('#d-price-2'));
          await p.click('button[data-stp="1"][data-for="d-price-2"]');
          await p.waitForFunction((v: number) => Number((document.getElementById('d-price-2') as HTMLInputElement).value) === v + 0.5, v0, { timeout: T });
          check(/ggü\. Vorperiode|wie Vorperiode/.test((await p.textContent('#dl-d-price-2'))!), L('lever shows the change against last period'));
        }
        await p.click('#next');                                   // -> Produktion
        if (period === 1) {
          check(await p.locator('section.locked').count() === 1, L('gradual start: production is locked in period 1'));
          ok = (await noScroll(`P${period} locked`)) && ok;
          await p.click('#unlock');
        }
        await p.waitForSelector('#balance');
        await p.click('#balance');
        await p.waitForSelector('.flash.ok', { timeout: T });
        check(/Abgleich/.test((await p.textContent('.flash.ok'))!), L('Abgleich production to sales plan done'));
        ok = (await noScroll(`P${period} production`)) && ok;
        await p.click('#next');                                   // -> Personal
        if (await p.locator('#unlock').count()) await p.click('#unlock');
        await p.waitForSelector('#balance');
        await p.click('#balance'); await p.waitForSelector('.flash.ok', { timeout: T });
        ok = (await noScroll(`P${period} personnel`)) && ok;
        await p.click('#next');                                   // -> Finanzen
        if (await p.locator('#unlock').count()) await p.click('#unlock');
        await p.waitForSelector('#balance');
        await p.click('#balance'); await p.waitForSelector('.flash.ok', { timeout: T });
        if (!(await p.locator('details[data-det=finance][open]').count())) await p.click('details[data-det=finance] summary');
        check(await p.locator('#g-newMediumTermCredit').isVisible(), L('"Alle Details" shows the full fields'));
        ok = (await noScroll(`P${period} finance details`)) && ok;
        await p.click('#next');                                   // -> Vorschau und Abgabe
        await p.waitForSelector('.pv .kpis', { timeout: T });
        check(await p.locator('.pv .kpi').count() === 7, L('preview computed on entering step 6'));
        ok = (await noScroll(`P${period} submit`)) && ok;
        await p.click('#close2');
        await p.waitForFunction((n: number) => new RegExp('Periode ' + n).test(document.querySelector('header .meta')?.textContent ?? ''), period + 1, { timeout: T });
        await p.waitForSelector('.result', { timeout: T });
        check(/ist gerechnet/.test((await p.textContent('.result h1'))!), L(`period ${period} closed, result page shown`));
      }
      check(ok, `${scheme}: no horizontal scroll at 400 px on any step`);
      await ctx.close();
    }
  } catch (e) {
    check(false, 'unexpected: ' + (e as Error).message.split('\n')[0]);
  } finally {
    check(errors.length === 0, `no page errors${errors.length ? ': ' + errors.slice(0, 5).join(' | ') : ''}`);
    await browser.close();
  }
  summary('ui guided');
}
await main();
