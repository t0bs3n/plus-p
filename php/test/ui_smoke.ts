// Playwright smoke test of the UI against the PHP upload folder under php -S: the game master creates a game in
// the browser (with the creation key), a team joins, edits, saves, submits; the game master computes the period
// in the browser ('Periode rechnen' with progress); the team picks up the new period; a forged submission is
// rejected with a visible reason; mode Automatisch: the open dashboard computes at the deadline; the
// link #game=ID; session restore; backup download; solo mode; phone width. Screenshots in php/test/shots/.
// @ts-ignore: Playwright comes from the devDependencies (npm install)
import { chromium } from 'playwright';
import { mkdirSync } from 'node:fs';
import * as path from 'node:path';
import { Game, Record } from '../../engine/src/index.ts';
import { Api, TeamSync, b64encode } from '../../web/net.ts';
import { startPhp, check, summary, ROOT, img, CREATE_KEY } from './helpers.ts';

const SHOTS = path.join(ROOT, 'php', 'test', 'shots');
mkdirSync(SHOTS, { recursive: true });

const skipIntro = async (p: any) => { await p.waitForTimeout(50); if (await p.locator('#intro-skip').count()) await p.click('#intro-skip'); };

async function main() {
  const srv = await startPhp();
  const browser = await chromium.launch();
  const errors: string[] = [];
  const watch = (p: any, who: string) => {
    p.on('pageerror', (e: Error) => errors.push(`${who}: ${e.message}`));
    p.on('console', (m: any) => { if (m.type() === 'error' && !/fonts\.g|ERR_NAME|net::|status of 4\d\d/.test(m.text())) errors.push(`${who}: ${m.text()}`); });
  };
  const T = 60000;
  const url = srv.base + '/index.html?poll=700';
  try {
    // ---- game master creates a game (the game is made in the browser and stored by PHP)
    const mctx = await browser.newContext({ viewport: { width: 1280, height: 900 }, acceptDownloads: true });
    const M = await mctx.newPage(); watch(M, 'master');
    await M.goto(url);
    await M.click('[data-screen=lead]');
    await M.fill('#mp-n', '2');
    await M.fill('#mp-name', 'Seminar PHP');
    check(await M.inputValue('#mp-server') === srv.base, `server field defaults to the folder of the page (${await M.inputValue('#mp-server')})`);
    await M.click('#mp-create button[type=submit]');
    await M.waitForSelector('#mp-create .flash, section.setup .flash', { timeout: T });
    check(/Schlüssel|key/i.test((await M.textContent('.flash'))!), `without the creation key: clear error ("${(await M.textContent('.flash'))!.trim()}")`);
    await M.fill('#mp-ckey', CREATE_KEY);
    await M.click('#mp-create button[type=submit]');
    await M.waitForSelector('#dash-id', { timeout: T });
    const id = (await M.textContent('#dash-id'))!.trim(), mkey = (await M.textContent('#dash-mkey'))!.trim();
    const keys = await M.$$eval('code.jk', (els: Element[]) => els.map(e => e.textContent!.trim()));
    check(/^[A-Z0-9]{6}$/.test(id) && keys.length === 2 && keys.every(k => /^[A-Z0-9]{4}-[A-Z0-9]{4}$/.test(k)), `dashboard shows game ${id} and 2 join keys`);
    check(/in diesem Browser gerechnet/.test((await M.textContent('section.dash'))!), 'dashboard explains that the period is computed in this browser');
    await M.screenshot({ path: path.join(SHOTS, 'php_dashboard.png'), fullPage: true });

    // ---- a team joins
    const tctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
    const P = await tctx.newPage(); watch(P, 'team');
    await P.goto(url);
    await P.click('[data-screen=join]');
    await P.fill('#mp-id', id.toLowerCase());
    await P.fill('#mp-key', keys[0]);
    await P.click('#mp-join button[type=submit]');
    await P.waitForSelector('nav.steps, .flash', { timeout: T });
    if (await P.locator('.flash').count()) throw new Error('join failed: ' + await P.textContent('.flash'));
    await skipIntro(P);
    check(await P.locator('#submit-dec').count() === 1, 'team mode with the submit button');
    await P.click('button[data-view=sales]');
    await P.fill('#d-price-1', '64,5');
    await P.press('#d-price-1', 'Tab');
    await P.waitForSelector('#mp-sync[data-state=saved]', { timeout: T });
    check(/gespeichert/.test((await P.textContent('#mp-sync'))!) && !/nicht/.test((await P.textContent('#mp-sync'))!), 'debounced save to PHP: "gespeichert"');
    // reload: team blob + pending submission
    await P.reload();
    await P.waitForSelector('nav.steps', { timeout: T });
    await P.click('button[data-view=sales]');
    check(await P.inputValue('#d-price-1') === '64.5', 'after a reload the team sees its saved price (team blob + pending submission)');
    await P.click('#submit-dec');
    await P.waitForFunction(() => /Abgegeben/.test(document.querySelector('#submit-dec')?.textContent ?? ''), null, { timeout: T });
    check(true, 'team submitted ("Abgegeben")');

    // team 2 forges a value through the API (bypassing the client): the game master's browser rejects it
    const t2 = await TeamSync.join(new Api(srv.base, id, keys[1]), img);
    { const d = Uint8Array.from(t2.game.fs.readFile('ARBDAT/u_2_temp.dat')!); new Record('company', d, 0).set('price', 99999, 1); await t2.api.submit({ period: 1, rev: t2.rev, files: { 'ARBDAT/u_2_temp.dat': b64encode(d) }, final: true }); }

    // ---- the game master computes in the browser
    await M.waitForSelector('tr[data-company="1"] .st-submitted', { timeout: T });
    const seen: string[] = [];
    const poll = setInterval(async () => { try { const s = (await M.textContent('#dash-compute'))?.trim(); if (s && !seen.includes(s)) seen.push(s); } catch { /* page busy */ } }, 30);
    await M.click('#dash-compute');
    await M.waitForFunction(() => document.querySelector('#dash-period')?.textContent === '2', null, { timeout: T });
    clearInterval(poll);
    check(seen.length >= 2, `progress shown while computing: ${seen.slice(0, 6).join(' | ')}`);
    const fl = (await M.textContent('.flash'))!;
    check(/Periode gerechnet/.test(fl) && /Team 2: Abgabe abgelehnt/.test(fl) && /price/.test(fl), `dashboard: computed, team 2 rejected with reason ("${fl.trim().slice(0, 140)}")`);
    check(await M.locator('tr[data-company="2"] .st-rejected').count() === 1, 'status table marks team 2 as rejected');
    await M.screenshot({ path: path.join(SHOTS, 'php_dashboard_p2.png'), fullPage: true });

    await P.waitForFunction(() => /Periode 2/.test(document.querySelector('header .meta')?.textContent ?? ''), null, { timeout: T });
    check(await P.locator('pre.report').count() === 1, 'team picked up period 2 and sees the report');
    const full = Game.load(await new Api(srv.base, id, mkey).backup(), img);
    check((full.company(1).get('price', 1) as number) === 64.5 && (full.company(2).get('price', 1) as number) !== 99999, 'browser price used; forged price not');
    // team 2 in the browser sees the rejection
    const Q = await (await browser.newContext({ viewport: { width: 1280, height: 900 } })).newPage(); watch(Q, 'team2');
    await Q.goto(url); await Q.click('[data-screen=join]'); await Q.fill('#mp-id', id); await Q.fill('#mp-key', keys[1]); await Q.click('#mp-join button[type=submit]');
    await Q.waitForSelector('nav.steps', { timeout: T }); await skipIntro(Q);
    check(/abgelehnt/.test((await Q.textContent('main'))!), `team 2 sees that its submission was rejected ("${((await Q.textContent('.flash')) ?? '').trim().slice(0, 120)}")`);

    // ---- game master views a company, deadline, backup
    await M.click('[data-watch="1"]');
    await M.waitForSelector('nav.steps', { timeout: T });
    check(/Spielleitung/.test((await M.textContent('#mpbar'))!), 'game master views company 1');
    await M.click('#back-dash');
    await M.waitForSelector('#dash-id', { timeout: T });
    await M.fill('#dl', '2030-05-06T10:00');
    await M.click('#dash-deadline button[type=submit]');
    await P.waitForFunction(() => /Abgabe bis/.test(document.querySelector('#mp-info')?.textContent ?? ''), null, { timeout: T });
    check(true, `team sees the deadline: "${(await P.textContent('#mp-info'))!.trim()}"`);
    const [dl] = await Promise.all([M.waitForEvent('download', { timeout: T }), M.click('#dash-backup')]);
    check(/plusp-[A-Z0-9]{6}-p2\.ppg/.test(dl.suggestedFilename()), `backup download ${dl.suggestedFilename()}`);

    // ---- mail: team 1 writes to the game master and team 2; the game master answers; team 2 sees the new-mail dot
    await P.click('button[data-view=mail]');
    await P.waitForSelector('#mail-form', { timeout: T });
    await P.check('input[data-mailto="0"]'); await P.check('input[data-mailto="2"]');
    await P.fill('#mail-text', 'Gruß von Team 1 <script>x</script>');
    await P.click('#mail-form button[type=submit]');
    await P.waitForSelector('ul.mails li.msg.out', { timeout: T });
    check(/Gruß von Team 1 <script>x<\/script>/.test((await P.textContent('ul.mails'))!), 'team 1 sent a message (shown as text, not markup)');
    await M.waitForFunction(() => /Gruß von Team 1/.test(document.querySelector('#dash-mail')?.textContent ?? ''), null, { timeout: T });
    check(await M.locator('#dash-mail li.msg.new').count() === 1, 'the dashboard shows the message as new');
    await M.check('#dash-mail input[data-mailto="1"]');
    await M.fill('#mail-text', 'Danke, angekommen.');
    await M.click('#mail-form button[type=submit]');
    await P.waitForFunction(() => /Danke, angekommen/.test(document.querySelector('ul.mails')?.textContent ?? ''), null, { timeout: T });
    check(true, 'team 1 receives the answer on its open mail page');
    await Q.waitForSelector('[data-view=mail] .ndot', { timeout: T });
    check(true, 'team 2 sees the new-mail dot in the header');
    await Q.click('button[data-view=mail]');
    await Q.waitForSelector('ul.mails li.msg.new', { timeout: T });
    await Q.click('button[data-view=review]');
    await Q.waitForTimeout(300);
    check(await Q.locator('[data-view=mail] .ndot').count() === 0, 'after reading, the dot is gone');

    // ---- session restore
    await M.reload();
    await M.waitForSelector('#dash-id', { timeout: T });
    check((await M.textContent('#dash-period')) === '2', 'game master session restored after reload');

    // ---- mode Automatisch: the open dashboard computes when the deadline passes
    const deadline = new Date(Date.now() + 9000).toISOString();
    const auto = await Api.create(srv.base, { name: 'Auto UI', companies: 2, size: 0, labourMarket: 0, cycle: 1, rules: 2026, mode: 'automatic', schedule: { kind: 'list', deadlines: [deadline] } }, CREATE_KEY);
    const A = await (await browser.newContext({ viewport: { width: 1280, height: 900 } })).newPage(); watch(A, 'auto-master');
    await A.goto(srv.base + `/index.html?poll=700#game=${auto.id}`);
    await A.waitForSelector('#mp-join', { timeout: T });
    check(await A.inputValue('#mp-id') === auto.id, 'link #game=ID opens the join form with the game id');
    await A.fill('#mp-key', auto.masterKey);
    await A.click('#mp-join button[type=submit]');
    await A.waitForSelector('#dash-id', { timeout: T });
    check(/Automatisch: Ist diese Seite zur Deadline offen/.test((await A.textContent('section.dash'))!), 'automatic mode: dashboard explains that it computes at the deadline');
    await A.waitForFunction(() => document.querySelector('#dash-period')?.textContent === '2', null, { timeout: 40000 });
    check(/Periode gerechnet/.test((await A.textContent('section.dash'))!) && /automatisch|Automatisch/.test((await A.textContent('ul.log'))!), 'the open dashboard computed the period after the deadline (log: automatic)');
    await A.screenshot({ path: path.join(SHOTS, 'php_auto.png'), fullPage: true });

    // ---- English, solo, phone width
    await P.click('button[data-view=game]');
    await P.click('input[name=glang][value=en]');
    check(/Submit decisions|Submitted/.test((await P.textContent('#submit-dec'))!), 'English texts in team mode');
    const S = await (await browser.newContext({ viewport: { width: 1280, height: 900 } })).newPage(); watch(S, 'solo');
    await S.goto(srv.base + '/');
    await S.click('button[type=submit]');
    await S.waitForSelector('nav.steps', { timeout: T }); await skipIntro(S);
    await S.click('#close');
    await S.waitForSelector('.result', { timeout: T });
    await S.waitForFunction(() => /Periode 2/.test(document.querySelector('header .meta')?.textContent ?? ''), null, { timeout: T });
    check(/Periode 2/.test((await S.textContent('header .meta'))!), 'solo mode unchanged (period computed in the browser)');
    await M.setViewportSize({ width: 390, height: 844 });
    await M.screenshot({ path: path.join(SHOTS, 'php_dashboard_mobile.png'), fullPage: true });
    const overflow = await M.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    check(overflow <= 1, `dashboard: no horizontal page scroll at phone width (${overflow}px)`);
  } catch (e) {
    check(false, 'unexpected: ' + (e as Error).message.split('\n')[0]);
  } finally {
    check(errors.length === 0, `no page errors${errors.length ? ': ' + errors.slice(0, 5).join(' | ') : ''}`);
    await browser.close();
    await srv.stop();
  }
  summary('php ui');
}
await main();
