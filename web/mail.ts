// Post (SPIELER.md 3.8): messages between the teams and the game master in the modes Moderiert and Automatisch.
// The server keeps the messages; a team reads what it sent and what was sent to it, the game master reads all
// (as in the original, where every team message went to the game master as a copy). Read markers stay in this
// browser (localStorage), like the original's 'new mail' flag.
import type * as net from './net.ts';

export interface MailCtx {
  L: (de: string, en: string) => string; esc: (s: string) => string; when: (iso: string) => string;
  me: number; companies: number; name: (u: number) => string;
}
/** base: the read marker before the last load (messages above it are shown as new while the page stays open) */
export interface MailState { gameId: string; me: number; list: net.MailMsg[] | null; last: number; base: number; error: string; sending: boolean; draft: string; to: Set<number>; }

const KEY = (s: { gameId: string; me: number }) => `plusp.mailseen.${s.gameId}.${s.me}`;
export function seen(s: { gameId: string; me: number }): number { try { return Number(localStorage.getItem(KEY(s)) || 0); } catch { return 0; } }
export function markSeen(s: { gameId: string; me: number }, n: number) { try { if (n > seen(s)) localStorage.setItem(KEY(s), String(n)); } catch { /* storage unavailable */ } }
export function unread(st: net.Status | null, s: { gameId: string; me: number } | null): boolean {
  return !!st?.mail && !!s && st.mail.lastIn > seen(s);
}
export function newState(gameId: string, me: number): MailState { return { gameId, me, list: null, last: -1, base: 0, error: '', sending: false, draft: '', to: new Set() }; }

/** load the list when the status reports a newer message than the loaded one */
export async function refresh(api: net.Api, s: MailState, st: net.Status | null, force = false): Promise<boolean> {
  const last = st?.mail?.last ?? 0;
  if (!force && s.list && s.last === last) return false;
  try {
    s.list = await api.mail(); s.last = s.list.length ? s.list[s.list.length - 1].n : 0; s.error = '';
    s.base = seen(s); markSeen(s, s.last);
  }
  catch (e) { s.error = String((e as Error).message ?? e); }
  return true;
}

export async function send(api: net.Api, s: MailState): Promise<void> {
  const text = s.draft.trim();
  if (!text || !s.to.size || s.sending) return;
  s.sending = true; s.error = '';
  try {
    const r = await api.sendMail([...s.to], text);
    s.list = [...(s.list ?? []), r.message]; s.last = r.message.n; s.draft = '';
    markSeen(s, r.message.n);
  } catch (e) { s.error = String((e as Error).message ?? e); }
  s.sending = false;
}

export function view(c: MailCtx, s: MailState): string {
  const { L, esc } = c;
  const who = (u: number) => u === 0 ? L('Spielleitung', 'Game master') : c.name(u);
  const others = [0, ...Array.from({ length: c.companies }, (_, i) => i + 1)].filter(u => u !== c.me);
  const box = (u: number) => `<label class="rcpt"><input type="checkbox" data-mailto="${u}" ${s.to.has(u) ? 'checked' : ''}> ${esc(who(u))}</label>`;
  const all = others.every(u => s.to.has(u));
  const form = `<form id="mail-form" class="mailform">
      <fieldset><legend>${L('An', 'To')}</legend><div class="rcpts">${others.map(box).join('')}
        <label class="rcpt all"><input type="checkbox" data-mailto="all" ${all ? 'checked' : ''}> ${L('alle', 'everyone')}</label></div></fieldset>
      <label class="single"><span>${L('Nachricht', 'Message')}</span><textarea id="mail-text" rows="4" maxlength="1000">${esc(s.draft)}</textarea></label>
      <div class="actions"><button class="primary" type="submit" ${s.sending ? 'disabled' : ''}>${s.sending ? L('Wird gesendet', 'Sending') : L('Senden', 'Send')}</button>
        <span class="hint">${c.me === 0 ? '' : L('Die Spielleitung erhält von jeder Nachricht eine Kopie.', 'The game master receives a copy of every message.')}</span></div></form>`;
  const sn = s.base;
  const items = (s.list ?? []).slice().reverse().map(m => {
    const mine = m.from === c.me, fresh = !mine && m.n > sn;
    return `<li class="msg ${mine ? 'out' : ''} ${fresh ? 'new' : ''}"><div class="mh"><b>${esc(who(m.from))}</b> ${L('an', 'to')} ${m.to.map(u => esc(who(u))).join(', ')}
      <span class="hint">${esc(c.when(m.t))} · ${L('Periode', 'period')} ${m.period}</span>${fresh ? ` <span class="badge">${L('neu', 'new')}</span>` : ''}</div>
      <p>${esc(m.text).replace(/\n/g, '<br>')}</p></li>`;
  }).join('');
  const list = s.list === null ? `<p class="hint">${L('Wird geladen', 'Loading')}</p>`
    : items ? `<ul class="mails">${items}</ul>` : `<p class="hint">${L('Noch keine Nachrichten.', 'No messages yet.')}</p>`;
  return `${s.error ? `<div class="flash">${esc(s.error)}</div>` : ''}${form}<h3 class="mt">${L('Nachrichten', 'Messages')}</h3>${list}`;
}

/** checkbox handling, returns true if the event was a recipient box */
export function toggle(s: MailState, el: HTMLInputElement, c: { me: number; companies: number }): boolean {
  const v = el.dataset.mailto; if (v === undefined) return false;
  const others = [0, ...Array.from({ length: c.companies }, (_, i) => i + 1)].filter(u => u !== c.me);
  if (v === 'all') { if (el.checked) others.forEach(u => s.to.add(u)); else s.to.clear(); }
  else if (el.checked) s.to.add(Number(v)); else s.to.delete(Number(v));
  return true;
}
