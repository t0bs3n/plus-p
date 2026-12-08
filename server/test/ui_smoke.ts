// Headless browser smoke test of the UI flows: game master creates a game, a team joins, edits, saves and
// submits, the game master computes, the team picks up the new period; game master views a company;
// session restore after a reload; solo mode still starts. Needs web/plusp_full.html (web/build.sh).
// @ts-ignore: Playwright comes from the devDependencies (npm install)
import { chromium } from 'playwright';
import { mkdirSync } from 'node:fs';
import * as path from 'node:path';
import { loadImage } from '../../engine/node/image.ts';
import { Game } from '../../engine/src/index.ts';
import { Api } from '../../web/net.ts';
import { startServer, check, summary, ROOT } from './helpers.ts';

const SHOTS = path.join(ROOT, 'server', 'test', 'shots');
mkdirSync(SHOTS, { recursive: true });

const skipIntro = async (p: any) => { await p.waitForTimeout(50); if (await p.locator('#intro-skip').count()) await p.click('#intro-skip'); };

async function main() {
  const srv = await startServer();
  const browser = await chromium.launch();
  const errors: string[] = [];
  const watch = (p: any, who: string) => {
    p.on('pageerror', (e: Error) => errors.push(`${who}: ${e.message}`));
    p.on('console', (m: any) => { if (m.type() === 'error' && !/fonts\.g|ERR_NAME|net::/.test(m.text())) errors.push(`${who}: ${m.text()}`); });
  };
  const T = 60000;
  try {
    // ---- game master creates a game
    const mctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
    const M = await mctx.newPage(); watch(M, 'master');
    await M.goto(srv.base + '/?poll=700');
    await M.waitForSelector('.mptabs');
    check(await M.locator('[data-screen=solo]').count() === 1 && await M.locator('[data-screen=lead]').count() === 1 && await M.locator('[data-screen=join]').count() === 1, 'start screen offers solo, lead and join');
    await M.click('[data-screen=lead]');
    await M.fill('#mp-n', '2');
    await M.fill('#mp-name', 'Seminar Test');
    await M.click('#mp-create button[type=submit]');
    await M.waitForSelector('#dash-id', { timeout: T });
    const id = (await M.textContent('#dash-id'))!.trim(), mkey = (await M.textContent('#dash-mkey'))!.trim();
    const keys = await M.$$eval('code.jk', (els: Element[]) => els.map(e => e.textContent!.trim()));
    check(/^[A-Z0-9]{6}$/.test(id) && keys.length === 2, `dashboard shows game ${id} and 2 join keys`);
    await M.screenshot({ path: path.join(SHOTS, 'dashboard.png'), fullPage: true });

    // ---- a team joins
    const tctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
    const P = await tctx.newPage(); watch(P, 'team');
    await P.goto(srv.base + '/?poll=700');
    await P.click('[data-screen=join]');
    await P.fill('#mp-id', id.toLowerCase());
    await P.fill('#mp-key', keys[0]);
    await P.click('#mp-join button[type=submit]');
    await P.waitForSelector('nav.steps, .flash', { timeout: T });
    if (await P.locator('.flash').count()) throw new Error('join failed: ' + await P.textContent('.flash'));
    await skipIntro(P);
    check(await P.locator('#close').count() === 0 && await P.locator('#submit-dec').count() === 1, 'team mode: period close replaced by submit button');
    check((await P.textContent('#mp-info'))!.length > 5, `team header shows the waiting state: "${(await P.textContent('#mp-info'))!.trim()}"`);
    await P.click('button[data-view=sales]');
    await P.fill('#d-price-1', '64,5');
    await P.press('#d-price-1', 'Tab');
    check(['dirty', 'saving', 'saved'].includes((await P.getAttribute('#mp-sync', 'data-state'))!), 'change marked as not yet saved');
    await P.waitForSelector('#mp-sync[data-state=saved]', { timeout: T });
    check(/gespeichert/.test((await P.textContent('#mp-sync'))!) && !/nicht/.test((await P.textContent('#mp-sync'))!), 'debounced save: "gespeichert"');
    await P.screenshot({ path: path.join(SHOTS, 'team_sales.png') });
    await P.click('#submit-dec');
    await P.waitForFunction(() => /Abgegeben/.test(document.querySelector('#submit-dec')?.textContent ?? ''), null, { timeout: T });
    check(true, 'team submitted ("Abgegeben")');
    // the preview still works on the team blob
    await P.click('button[data-view=submit]');
    await P.waitForSelector('.pv .kpis', { timeout: T });
    check(true, 'preview computed in the team browser');

    // ---- game master sees it and computes
    await M.waitForSelector('tr[data-company="1"] .st-submitted', { timeout: T });
    check(true, 'dashboard shows team 1 as submitted');
    await M.click('#dash-compute');
    await M.waitForFunction(() => document.querySelector('#dash-period')?.textContent === '2', null, { timeout: T });
    check(true, 'game master computed period 1');
    await M.screenshot({ path: path.join(SHOTS, 'dashboard_p2.png'), fullPage: true });

    // ---- the team picks up period 2
    await P.waitForFunction(() => /Periode 2/.test(document.querySelector('header .meta')?.textContent ?? ''), null, { timeout: T });
    check(await P.locator('pre.report').count() === 1 && /Neue Periode/.test((await P.textContent('main'))!), 'team picked up period 2 and sees the report');
    await P.screenshot({ path: path.join(SHOTS, 'team_p2.png') });
    const full = Game.load(await new Api(srv.base, id, mkey).backup(), loadImage());
    check((full.company(1).get('price', 1) as number) === 64.5, 'the price entered in the browser was used in the computation');

    // ---- game master views a company, then returns
    await M.click('[data-watch="2"]');
    await M.waitForSelector('nav.steps', { timeout: T });
    check(/Spielleitung/.test((await M.textContent('#mpbar'))!), 'game master views company 2');
    await M.click('#back-dash');
    await M.waitForSelector('#dash-id', { timeout: T });
    // deadline
    await M.fill('#dl', '2030-05-06T10:00');
    await M.click('#dash-deadline button[type=submit]');
    await M.waitForFunction(() => /2030|Mai|May|6/.test(document.querySelector('section.dash')?.textContent ?? '') && !!document.querySelector('#dl[value^="2030-05-06"]'), null, { timeout: T });
    check(true, 'deadline set from the dashboard');
    await P.waitForFunction(() => /Abgabe bis/.test(document.querySelector('#mp-info')?.textContent ?? ''), null, { timeout: T });
    check(true, `team sees the deadline: "${(await P.textContent('#mp-info'))!.trim()}"`);

    // ---- session restore after a reload
    await P.reload();
    await P.waitForSelector('nav.steps', { timeout: T });
    check(/Periode 2/.test((await P.textContent('header .meta'))!) && await P.locator('#submit-dec').count() === 1, 'team session restored after reload');
    await M.reload();
    await M.waitForSelector('#dash-id', { timeout: T });
    check(true, 'game master session restored after reload');

    // ---- English UI in team mode
    await P.click('button[data-view=game]');
    await P.click('input[name=glang][value=en]');
    check(/Submit decisions|Submitted/.test((await P.textContent('#submit-dec'))!), 'English texts in team mode');

    // ---- solo mode unchanged
    const sctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
    const S = await sctx.newPage(); watch(S, 'solo');
    await S.goto(srv.base + '/');
    await S.click('button[type=submit]');
    await S.waitForSelector('nav.steps', { timeout: T }); await skipIntro(S);
    check(await S.locator('#close').count() === 1 && await S.locator('#submit-dec').count() === 0, 'solo game starts with the period close button');
    await S.click('#close');
    await S.waitForSelector('.result', { timeout: T });
    await S.waitForFunction(() => /Periode 2/.test(document.querySelector('header .meta')?.textContent ?? ''), null, { timeout: T });
    check(/Periode 2/.test((await S.textContent('header .meta'))!), 'solo period computed in the browser');

    // ---- phone width
    await P.setViewportSize({ width: 390, height: 844 });
    await P.click('button[data-view=review]');
    await P.screenshot({ path: path.join(SHOTS, 'team_mobile.png') });
    const overflow = await P.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    check(overflow <= 1, `no horizontal page scroll at phone width (${overflow}px)`);
  } catch (e) {
    check(false, 'unexpected: ' + (e as Error).message.split('\n')[0]);
  } finally {
    check(errors.length === 0, `no page errors${errors.length ? ': ' + errors.slice(0, 5).join(' | ') : ''}`);
    await browser.close();
    await srv.stop();
  }
  summary('ui');
}
await main();
