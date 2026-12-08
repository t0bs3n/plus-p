// PLUS-P web front end: solo (everything in the browser), team mode and the game master's dashboard (net.ts).
// A guided period in six steps (what happened, four decision areas, preview and submit). Each area has three
// levels: the situation (key figures, assessment, warnings), the levers (the most important decisions as large
// controls) and all details (the full decision tables). Helpers: balance at the push of a button, the computer's
// proposal (ai.ts on a copy of the game), warnings while entering, the help texts of the original.
import * as rt from '../engine/rt/rt.ts';
import {
  Game, advancePeriod, buyMarketResearch, preview, staff, hiring, field, decisionRange, settings,
  type Image, type Record as Rec,
} from '../engine/src/index.ts';
import { ASSETS } from './assets.ts';
/** build flag: the artifact build (no server reachable) offers solo mode only */
declare const __SOLO_ONLY__: boolean;
const SOLO_ONLY = typeof __SOLO_ONLY__ !== 'undefined' && __SOLO_ONLY__;
import { decide, PERSONALITIES, type Personality } from '../engine/src/ai.ts';
import { setSettings } from '../engine/src/game.ts';
import * as net from './net.ts';
import * as X from './assist.ts';
import * as M from './mail.ts';
import { statsView, hover as statsHover, type StatsTab, type Fmt } from './stats.ts';
import type { Area } from './assist.ts';
import { logo, faviconHref, ill, donut, ICON } from './art.ts';
import { HELP } from './help.ts';

// ------------------------------------------------------------------ assets
const b64 = (s: string) => Uint8Array.from(atob(s), c => c.charCodeAt(0));
const IMG: Image = {
  ds: b64(ASSETS.ds), dsSeg: ASSETS.dsSeg, heapNext: ASSETS.heapNext,
  codeSegs: new Map(Object.entries(ASSETS.codeSegs).map(([k, v]) => [parseInt(k, 16), b64(v as string)])),
};
function template(): rt.VFS {
  const fs = new rt.VFS();
  for (const d of ASSETS.templateDirs) fs.mkdir(d);
  for (const [p, data] of Object.entries(ASSETS.templateFiles)) fs.writeFile(p, b64(data as string));
  return fs;
}

// ------------------------------------------------------------------ text
type Lang = 'de' | 'en';
const T: { [k: string]: [string, string] } = {
  newGame: ['Neues Spiel', 'New game'], start: ['Spiel starten', 'Start game'], resume: ['Spielstand fortsetzen', 'Continue saved game'],
  companies: ['Unternehmen im Markt', 'Companies in the market'], size: ['Größe der Unternehmen', 'Company size'],
  small: ['klein', 'small'], medium: ['mittel', 'medium'], large: ['groß', 'large'],
  labour: ['Arbeitsmarkt (Bewerber)', 'Labour market (applicants)'], cycle: ['Konjunktur am Arbeitsmarkt', 'Labour market cycle'],
  bad: ['schlecht', 'weak'], mid: ['mittelmäßig', 'average'], good: ['gut', 'strong'],
  rules: ['Regelwerk', 'Rule set'], rules2026: ['2026 (korrigiert)', '2026 (corrected)'], rules1997: ['1997 (wie das Original)', '1997 (as the original)'],
  period: ['Periode', 'Period'], alternative: ['Alternative', 'Alternative'], chosen: ['wird gerechnet', 'will be used'],
  useThis: ['Diese Alternative verwenden', 'Use this alternative'],
  close: ['Periode abschließen', 'Close period'], computing: ['Periode wird gerechnet …', 'Computing the period …'],
  review: ['Was ist passiert', 'What happened'], sales: ['Absatz', 'Sales'], production: ['Produktion', 'Production'], finance: ['Finanzen', 'Finance'],
  personnel: ['Personal', 'Personnel'], submit: ['Vorschau und Abgabe', 'Preview and submit'], preview: ['Vorschau', 'Preview'],
  report: ['Ergebnisbericht', 'Results report'], game: ['Spiel', 'Game'], history: ['Geschichte von PLUS-P', 'The story of PLUS-P'],
  cash: ['Kasse', 'Cash'], netIncome: ['Jahresergebnis', 'Net result'], netProfit: ['Jahresüberschuss', 'Net profit'], netLoss: ['Jahresfehlbetrag', 'Net loss'], revenue: ['Umsatz', 'Revenue'], staff: ['Mitarbeiter', 'Employees'],
  share: ['Marktanteil', 'Market share'], image: ['Image', 'Image'], headroom: ['Kreditspielraum', 'Credit headroom'],
  product: ['Produkt', 'Product'], raw: ['Rohstoff', 'Raw material'], quality: ['Betriebsstoff', 'Operating supplies'], machineType: ['Maschinentyp', 'Machine type'],
  periodShort: ['P', 'P'],
  communication: ['Kommunikationspolitik', 'Communication'], distribution: ['Distributionspolitik', 'Distribution'], productPolicy: ['Produktpolitik', 'Product policy'],
  pricing: ['Preis und Menge', 'Price and quantity'], marketResearch: ['Marktforschung', 'Market research'],
  buyMafo: ['Marktforschungsbericht kaufen', 'Buy market research report'], confirmMafo: ['Kaufen für', 'Buy for'], cancel: ['Abbrechen', 'Cancel'],
  mafoBought: ['Bericht gekauft. Die Kosten werden in dieser Periode gebucht.', 'Report bought. The cost is booked this period.'],
  mafoWhat: ['Der Bericht zeigt Preise und Marktanteile aller Unternehmen.', 'The report shows the prices and market shares of all companies.'],
  rawMaterials: ['Rohstoffe', 'Raw materials'], operating: ['Betriebsstoffe', 'Operating supplies'], plan: ['Produktionsplan', 'Production plan'],
  merchandise: ['Handelsware', 'Goods for resale'], machines: ['Maschinen', 'Machines'], inUse: ['im Einsatz', 'in use'],
  stock: ['Lager', 'Stock'], soldLast: ['Absatz letzte Periode', 'Sold last period'],
  credits: ['Kredite', 'Loans'], investments: ['Finanzanlagen', 'Investments'], payment: ['Zahlungsverhalten', 'Payment terms'],
  saved: ['gespeichert', 'saved'], invalid: ['ungültig', 'invalid'],
  previewRun: ['Vorschau neu rechnen', 'Compute preview again'], previewNote: ['Die Vorschau rechnet die kommende Periode mit dieser Alternative auf einer Kopie des Spiels. Für die Konkurrenz nimmt sie die Entscheidungen der letzten Periode an.', 'The preview computes the coming period with this alternative on a copy of the game. It assumes the competitors repeat their last decisions.'],
  now: ['jetzt', 'now'], projected: ['Vorschau', 'projected'],
  staffList: ['Belegschaft', 'Staff'], requests: ['Personalanforderungen', 'Recruitment requests'], applicants: ['Bewerber', 'Applicants'],
  qualify: ['Qualifizieren', 'Upskill'], train: ['Fortbildung', 'In-house training'], dismiss: ['Entlassen', 'Dismiss'], retire: ['Frühpensionierung', 'Early retirement'],
  reduce: ['Mindereinsatz', 'Deploy below qualification'], wagePct: ['Lohn ändern (%)', 'Change wage (%)'], apply: ['Ausführen', 'Apply'],
  marked: ['markiert', 'selected'], all: ['alle', 'all'], none: ['keine', 'none'],
  name: ['Name', 'Name'], qual: ['Qual.', 'Qual.'], wage: ['Lohn', 'Wage'], lg: ['Leistungsgrad', 'Performance level'], dept: ['Einsatz', 'Deployment'], age: ['Alter', 'Age'], measures: ['Maßnahmen', 'Measures'],
  addRequest: ['Anforderung hinzufügen', 'Add request'], count: ['Anzahl', 'Number'], channel: ['Beschaffungsweg', 'Channel'],
  consultant: ['Personalberatung', 'Recruitment consultancy'], advert: ['Anzeige', 'Job advertisement'], office: ['Arbeitsamt', 'Employment office'],
  hire: ['einstellen', 'hire'], hireMarked: ['Markierte einstellen', 'Hire selected'], noApplicants: ['Keine Bewerber in dieser Periode.', 'No applicants this period.'],
  noRequests: ['Keine Anforderungen.', 'No requests.'], delete: ['löschen', 'delete'], cost: ['Kosten', 'Cost'],
  opponents: ['Die Konkurrenz steuert der Computer, mit fünf verschiedenen Managementstilen.', 'The competitors are run by the computer, with five different management styles.'],
  guarded: ['Hinweis: Im Regelwerk 1997 hätte ein Fehler des Originals die Rechnung abgebrochen; die Periode wurde mit der Korrektur für diesen einen Fehler gerechnet.', 'Note: under rule set 1997 a bug of the original would have stopped the computation; the period was computed with the fix for that one bug.'],
  p_balanced: ['ausgewogen', 'balanced'], p_priceFighter: ['Preiskämpfer', 'price fighter'], p_quality: ['Qualitätsanbieter', 'quality'],
  p_cautious: ['vorsichtig', 'cautious'], p_expansive: ['expansiv', 'expansive'],
  savedLocal: ['Der Spielstand wird in diesem Browser gespeichert.', 'The game is saved in this browser.'],
  restart: ['Neues Spiel beginnen', 'Start a new game'], language: ['Sprache', 'Language'],
  intro: ['Unternehmens- und Personalplanspiel von Prof. Dr. Christian Scholz und Maria Scholz, Universität des Saarlandes, 1990er Jahre. Wieder spielbar, mit dem Rechenmodell des Originals.', 'Business and HR management simulation by Prof. Christian Scholz and Maria Scholz, Saarland University, 1990s. Playable again, with the original model.'],
  you: ['Ihr Unternehmen', 'Your company'], periodDone: ['Periode gerechnet', 'Period computed'],
  points: ['Punkte', 'points'], result: ['Ergebnis', 'Result'], blocked: ['nicht möglich', 'not possible'],
  // guided period
  next: ['Weiter', 'Next'], back: ['Zurück', 'Back'], stepOf: ['Schritt {0} von 6', 'Step {0} of 6'],
  levers: ['Die wichtigsten Entscheidungen', 'The main decisions'], details: ['Alle Details', 'All details'],
  bal_sales: ['Absatz an verfügbare Menge anpassen', 'Match sales to what is available'], bal_production: ['Produktion an Absatzplan anpassen', 'Match production to the sales plan'],
  bal_personnel: ['Personal für diesen Plan', 'Staff for this plan'], bal_finance: ['Kasse absichern', 'Secure cash'],
  balanceDone: ['Abgleich', 'Balance'], nothingToChange: ['Nichts zu ändern.', 'Nothing to change.'],
  proposal: ['Vorschlag des Computers', 'Computer proposal'], takeProposal: ['Vorschlag übernehmen', 'Take over proposal'], discard: ['Verwerfen', 'Discard'], undo: ['Rückgängig', 'Undo'],
  proposalNote: ['Gerechnet vom Computergegner mit dem Stil ausgewogen, auf einer Kopie des Spiels. Übernommen wird nur dieser Bereich.', 'Computed by the computer opponent with the balanced style, on a copy of the game. Only this area is taken over.'],
  proposalTaken: ['Vorschlag übernommen.', 'Proposal taken over.'], undone: ['Rückgängig gemacht.', 'Undone.'],
  current: ['Aktuell', 'Current'], proposed: ['Vorschlag', 'Proposal'], why: ['Begründung', 'Reasons'],
  vsLast: ['ggü. Vorperiode', 'vs last period'], sameAsLast: ['wie Vorperiode', 'same as last period'],
  fromHelp: ['Aus der Hilfe des Originals', 'From the original\'s help (German)'], helpFor: ['Hilfe', 'Help'], closeX: ['Schließen', 'Close'],
  noWarnings: ['Keine Auffälligkeiten.', 'Nothing unusual.'], warningsAll: ['Hinweise zu Ihren Entscheidungen', 'Notes on your decisions'],
  marketingTotal: ['Marketingbudget', 'Marketing budget'], mixNote: ['Kommunikation, Distribution, Produktpolitik', 'Communication, distribution, product policy'],
  plannedSalesL: ['Geplanter Absatz', 'Planned sales'], priceL: ['Preis', 'Price'], available: ['verfügbar', 'available'],
  sold: ['verkauft', 'sold'], lastPeriod: ['Vorperiode', 'last period'], stockNow: ['Lager', 'stock'],
  capacityUse: ['Auslastung je Maschinentyp', 'Utilisation per machine type'], need: ['Bedarf', 'need'], usable: ['nutzbar', 'usable'], staffLimit: ['Personal reicht für', 'staff covers'],
  maintenance: ['Instandhaltungssatz', 'Maintenance rate'], ordersRaw: ['Rohstoffe bestellen', 'Order raw materials'], ordersMach: ['Maschinen bestellen', 'Order machines'],
  rawHint: ['Lieferung in der nächsten Periode, Verbrauch in der übernächsten.', 'Delivered next period, used in the period after.'],
  machHint: ['Neue Maschinen produzieren ab der übernächsten Periode.', 'New machines produce from the period after next.'],
  onHand: ['vorhanden', 'on hand'], ending: ['laufen bald aus', 'end soon'],
  park: ['Maschinenpark und Verschrottung', 'Machine park and scrapping'], scrap: ['verschrotten', 'scrap'], scrapN: ['zum Verschrotten markiert', 'marked for scrapping'],
  purchase: ['Kaufpreis', 'Purchase price'], bookValue: ['Buchwert', 'Book value'], remLife: ['Restlaufzeit', 'Remaining life'], capacity: ['Kapazität', 'Capacity'],
  leaves: ['scheidet aus', 'leaves'], notYet: ['noch nicht produktiv', 'not yet productive'],
  scrapHint: ['Eine verschrottete Maschine scheidet am Ende der Periode aus. Ihr Buchwert wird abgeschrieben, dazu kommen die Verschrottungskosten. Dafür wird der Platz für eine neue Maschine frei.', 'A scrapped machine leaves at the end of the period. Its book value is written off and the scrapping cost is added. In return its slot is free for a new machine.'],
  coverage: ['Deckung des Personalbedarfs', 'Staffing of the plan'], adminCov: ['Verwaltung und Vertrieb', 'Administration and sales'],
  reqProd: ['Produktionspersonal anfordern', 'Request production staff'], reqAdmin: ['Verwaltungspersonal anfordern', 'Request administrative staff'],
  reqHint: ['Angeforderte Personen bewerben sich in der nächsten Periode.', 'Requested persons apply next period.'],
  appsL: ['Bewerber dieser Periode', 'Applicants this period'], hireAll: ['Alle einstellen', 'Hire all'], hiredN: ['eingestellt', 'hired'],
  trainL: ['Inhouse-Training (Personen)', 'In-house training (persons)'], trainHint: ['Die Personen mit dem niedrigsten Leistungsgrad, je 10 Punkte.', 'The persons with the lowest performance level, 10 points each.'],
  culture: ['Kulturindex', 'Culture index'], avgLg: ['Ø Leistungsgrad', 'Avg. performance level'],
  cashEnd: ['Kasse am Periodenende (Schätzung)', 'Cash at the end of the period (estimate)'], buffer: ['Puffer', 'buffer'],
  newMedium: ['Neuer mittelfristiger Kredit', 'New medium-term loan'], newLong: ['Neuer langfristiger Kredit', 'New long-term loan'], callDep: ['Tagesgeld anlegen', 'Call deposit'],
  supplierDisc: ['Lieferanten sofort bezahlen (Skonto)', 'Pay suppliers at once (discount)'], customerDisc: ['Skonto für Kunden', 'Cash discount for customers'],
  resultOf: ['Periode {0} ist gerechnet', 'Period {0} has been computed'], start0: ['Ihre Ausgangslage', 'Your starting position'],
  startSentence: ['Sie übernehmen ein Unternehmen mit drei Produkten A, B und C. Die Zahlen unten sind der Stand nach der Eröffnungsperiode.', 'You take over a company with three products A, B and C. The figures below are the state after the opening period.'],
  whatChanged: ['Was sich geändert hat', 'What changed'], market: ['Markt', 'Market'], original: ['Originalbericht', 'Original report'],
  bankrupt: ['Ihr Unternehmen ist in Konkurs.', 'Your company is bankrupt.'],
  bankruptHint: ['Das Spiel ist für Ihr Unternehmen zu Ende. Sie können ein neues Spiel beginnen.', 'The game is over for your company. You can start a new game.'],
  yourDecisions: ['Ihre Entscheidungen', 'Your decisions'], closeHint: ['Danach rechnet der Computer die Periode für alle Unternehmen. Entscheidungen, die Sie nicht geändert haben, gelten wie in der Vorperiode.', 'Then the computer computes the period for all companies. Decisions you did not change stay as in the last period.'],
  submitHint: ['Abgegeben wird die gewählte Alternative. Bis zur Deadline können Sie noch ändern und erneut abgeben.', 'The chosen alternative is submitted. You can still change and submit again until the deadline.'],
  previewStale: ['Die Vorschau wird gerechnet …', 'Computing the preview …'],
  // gradual start, roles, settings
  einstieg: ['Einstieg', 'Gradual start'], einstiegHint: ['Zuerst nur der Absatz, dann kommen Produktion, Personal und Finanzen in den ersten Perioden dazu.', 'Sales first; production, personnel and finance join over the first periods.'],
  on: ['an', 'on'], off: ['aus', 'off'],
  lockedT: ['Dieser Bereich kommt in Periode {0} dazu', 'This area joins in period {0}'],
  lockedP: ['Im Einstieg entscheiden Sie zuerst über den Absatz. Bis der Bereich freigeschaltet ist, gelten hier die Entscheidungen der Vorperiode weiter.', 'In the gradual start you decide on sales first. Until this area is unlocked, its decisions of the last period stay in force.'],
  unlockNow: ['Jetzt freischalten', 'Unlock now'], einstiegOff: ['Einstieg ausschalten', 'Switch the gradual start off'],
  role: ['Meine Rolle im Team', 'My role in the team'], roleAll: ['alle Bereiche', 'all areas'], roleHint: ['Nur eine Ansicht: Jedes Teammitglied kann einen Bereich wählen. Die anderen Bereiche sind weiter erreichbar.', 'Only a view: each team member can pick an area. The other areas stay reachable.'],
  showAll: ['alle Bereiche', 'all areas'],
  theme: ['Darstellung', 'Appearance'], themeAuto: ['automatisch', 'automatic'], themeLight: ['hell', 'light'], themeDark: ['dunkel', 'dark'],
  showIntro: ['Einführung zeigen', 'Show introduction'], settings: ['Einstellungen', 'Settings'],
  introSkip: ['Überspringen', 'Skip'], introGo: ['Los geht\'s', 'Let\'s go'],
  intro1h: ['Sie führen ein Unternehmen', 'You run a company'],
  intro1p: ['Drei Produkte, A, B und C, im Wettbewerb mit anderen Unternehmen. Jede Periode ist ein Quartal. Sie entscheiden über Absatz, Produktion, Personal und Finanzen.', 'Three products, A, B and C, competing with other companies. Each period is a quarter. You decide on sales, production, personnel and finance.'],
  intro2h: ['Entscheiden und abgeben', 'Decide and submit'],
  intro2p: ['Eine Periode führt in sechs Schritten durch die Bereiche. Was Sie nicht ändern, bleibt wie in der Vorperiode. Abgleich, Vorschlag und Hinweise helfen, die Vorschau zeigt die Wirkung.', 'A period leads through the areas in six steps. What you do not change stays as in the last period. Balance, proposal and notes help; the preview shows the effect.'],
  intro3h: ['Ergebnis ansehen', 'See the result'],
  intro3p: ['Nach der Rechnung zeigt Schritt 1, was passiert ist und warum. Im Einstieg beginnen Sie nur mit dem Absatz; die anderen Bereiche kommen in den ersten Perioden dazu.', 'After the computation, step 1 shows what happened and why. In the gradual start you begin with sales only; the other areas join over the first periods.'],
  opponentsT: ['Konkurrenz', 'Competitors'], styleL: ['Stil', 'Style'],
};
// multiplayer (modes Moderiert and Automatisch, server/SERVER.md)
Object.assign(T, {
  playSolo: ['Solo spielen', 'Play solo'], lead: ['Spiel leiten', 'Run a game'], join: ['Einem Spiel beitreten', 'Join a game'],
  createGame: ['Spiel anlegen', 'Create game'], gameName: ['Name des Spiels', 'Name of the game'], mode: ['Modus', 'Mode'],
  moderated: ['Moderiert', 'Moderated'], automatic: ['Automatisch', 'Automatic'],
  moderatedHint: ['Die Spielleitung startet jede Periodenrechnung.', 'The game master starts each period computation.'],
  automaticHint: ['Die Perioden werden zu festen Terminen gerechnet.', 'Periods are computed at fixed deadlines.'],
  weekday: ['Wochentag', 'Weekday'], time: ['Uhrzeit', 'Time'], timeZone: ['Zeitzone', 'Time zone'], firstDeadline: ['Erste Deadline', 'First deadline'],
  days: ['Mo,Di,Mi,Do,Fr,Sa,So', 'Mon,Tue,Wed,Thu,Fri,Sat,Sun'],
  server: ['Server', 'Server'], gameId: ['Spiel-ID', 'Game ID'], joinKey: ['Beitrittsschlüssel', 'Join key'], joinBtn: ['Beitreten', 'Join'],
  masterKey: ['Schlüssel der Spielleitung', 'Game master key'], noteKey: ['Bitte notieren: Mit diesem Schlüssel öffnen Sie das Spiel wieder.', 'Please note it down: this key opens the game again.'],
  status: ['Status', 'Status'], lastChange: ['letzte Änderung', 'last change'], none_: ['noch nichts', 'nothing yet'], draft: ['in Arbeit', 'in progress'],
  submittedState: ['abgegeben', 'submitted'], view: ['ansehen', 'view'], computeNow: ['Periode rechnen', 'Compute period'],
  lockIn: ['Eingabe sperren', 'Lock input'], unlockIn: ['Eingabe freigeben', 'Unlock input'], backup: ['Sicherung herunterladen', 'Download backup'],
  refresh: ['Aktualisieren', 'Refresh'], leave: ['Spiel verlassen', 'Leave game'], deadline: ['Deadline', 'Deadline'],
  setDeadline: ['Deadline setzen', 'Set deadline'], clearDeadline: ['Deadline entfernen', 'Remove deadline'], specialPayment: ['Sonderzahlung', 'Special payment'],
  book: ['Buchen', 'Book'], log: ['Protokoll', 'Log'], dashboard: ['Übersicht', 'Overview'], backDash: ['Zur Übersicht', 'Back to overview'],
  watching: ['Ansicht der Spielleitung, Änderungen werden nicht gespeichert.', 'Game master view, changes are not saved.'],
  submitDec: ['Entscheidungen abgeben', 'Submit decisions'], submittedBtn: ['Abgegeben ✓', 'Submitted ✓'],
  s_saved: ['gespeichert', 'saved'], s_dirty: ['nicht gespeichert', 'not saved'], s_saving: ['wird gespeichert …', 'saving …'],
  s_error: ['nicht gespeichert (Verbindung)', 'not saved (connection)'], s_closed: ['Eingabe geschlossen', 'Input closed'],
  s_conflict: ['auf einem anderen Gerät geändert', 'changed on another device'], s_stale: ['Periode ist vorbei', 'Period is over'],
  reload: ['Neu laden', 'Reload'], until: ['Abgabe bis', 'Due by'], waitMaster: ['Die Spielleitung rechnet die nächste Periode.', 'The game master computes the next period.'],
  deadlinePassed: ['Deadline vorbei, die Periode wird gerechnet.', 'Deadline passed, the period is being computed.'],
  locked: ['Eingabe gesperrt', 'Input locked'], newPeriod: ['Neue Periode', 'New period'], companyName: ['Name Ihres Unternehmens', 'Name of your company'],
  rename: ['Umbenennen', 'Rename'], teamOf: ['Team', 'Team'], periodWas: ['Ihre ungespeicherten Änderungen gehörten zur alten Periode.', 'Your unsaved changes belonged to the old period.'],
  connecting: ['Verbindung …', 'Connecting …'], mpIntro: ['Mehrere Teams spielen gegeneinander, jedes auf seinem eigenen Gerät. Die Spielleitung erhält einen Schlüssel für sich und einen Beitrittsschlüssel je Unternehmen.', 'Several teams play against each other, each on its own device. The game master gets a key for the game and one join key per company.'],
  joinIntro: ['Spiel-ID und Beitrittsschlüssel erhalten Sie von der Spielleitung.', 'You get the game ID and the join key from the game master.'],
  noDeadline: ['keine', 'none'], schedule: ['Zeitplan', 'Schedule'], every: ['jeden', 'every'],
  // PHP hosting: the game master's browser computes (php/PHP.md)
  createKey: ['Schlüssel zum Anlegen (falls der Server einen verlangt)', 'Creation key (if the server requires one)'],
  p_begin: ['Abgaben werden geschlossen …', 'Closing submissions …'], p_load: ['Spielstand und Abgaben werden geladen …', 'Loading game and submissions …'],
  p_check: ['Abgaben werden geprüft …', 'Checking submissions …'], p_compute: ['Periode wird gerechnet …', 'Computing the period …'],
  p_pack: ['Team-Daten werden erzeugt …', 'Building team data …'], p_upload: ['Hochladen', 'Uploading'], p_commit: ['Wird gespeichert …', 'Saving …'],
  rejectedSub: ['Abgabe abgelehnt', 'Submission rejected'],
  teamRejected: ['Ihre Abgabe für die letzte Periode wurde abgelehnt und nicht gerechnet:', 'Your submission for the last period was rejected and not used:'],
  computeHere: ['Die Periode wird in diesem Browser gerechnet. Bitte die Seite offen lassen, bis sie fertig ist.', 'The period is computed in this browser. Please keep the page open until it has finished.'],
  autoHere: ['Automatisch: Ist diese Seite zur Deadline offen, rechnet sie die Periode selbst. Sonst rechnet sie, sobald die Spielleitung sie wieder öffnet.', 'Automatic: if this page is open at the deadline, it computes the period itself. Otherwise it computes as soon as the game master opens it again.'],
  autoNow: ['Deadline vorbei: Die Periode wird jetzt in diesem Browser gerechnet.', 'Deadline passed: the period is now computed in this browser.'],
  gameReady: ['Spiel bereit', 'Game ready'], aborted: ['Rechnung abgebrochen', 'Computation stopped'],
  computeFailed: ['Die Periode wurde nicht gerechnet:', 'The period was not computed:'],
});
let lang: Lang = 'de';
let statsTab: StatsTab = 'own';
const t = (k: string, ...a: (string | number)[]) => { let s = T[k] ? T[k][lang === 'de' ? 0 : 1] : k; a.forEach((v, i) => { s = s.replace(`{${i}}`, String(v)); }); return s; };
const L = (de: string, en: string) => (lang === 'de' ? de : en);
const label = (rec: string, id: string) => { const f = field(rec, id); return lang === 'de' ? f.de : f.en; };
const nf = (d = 0) => new Intl.NumberFormat(lang === 'de' ? 'de-DE' : 'en-GB', { minimumFractionDigits: d, maximumFractionDigits: d });
const fmt = (v: number, d = 0) => nf(d).format(v);
const money = (v: number) => (Math.abs(v) >= 1e6 ? fmt(v / 1e6, 2) + (lang === 'de' ? ' Mio. DM' : ' m DM') : fmt(v / 1000, 0) + ' TDM');
const esc = (s: string) => s.replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]!));
const signed = (v: number, d = 0) => (v > 0 ? '+' : v < 0 ? '-' : '') + fmt(Math.abs(v), d);
const signedMoney = (v: number) => (v > 0 ? '+' : v < 0 ? '-' : '') + money(Math.abs(v));
function parseAmount(v: string) {
  const raw = v.replace(/\s/g, '');
  return raw.includes(',') ? Number(raw.replace(/\./g, '').replace(',', '.')) : /^\d{1,3}(\.\d{3})+$/.test(raw) ? Number(raw.replace(/\./g, '')) : Number(raw);
}
const n = X.num;

// ------------------------------------------------------------------ state
let game: Game | null = null;
let U = 1;                          // the player's company (solo: 1; team mode: from the join key)
type View = 'review' | Area | 'submit' | 'game' | 'history' | 'stats' | 'mail';
const STEPS: View[] = ['review', 'sales', 'production', 'personnel', 'finance', 'submit'];
let view: View = 'review';
let alt = 1;                        // alternative being edited
let busy = '';
let flash = '';
let mafoAsk = false;
let selected = new Set<number>();
let staffFilter = -1;
/** revision of the decisions: every change counts up (the preview is computed for one revision) */
let rev = 0;
let previewResult: { period: number; now: Rec; then: Rec; report: string; rev: number; alt: number } | null = null;
let proposal: { pr: X.Proposal; area: Area; rev: number } | null = null;
let undoSnap: { area: Area; fs: rt.VFS; what: string } | null = null;
let changes: { area: Area; list: X.Change[]; title: string } | null = null;
const openDetails = new Set<string>();
let helpOpen: string | null = null;
let introStep = 0;
let resultJust = false;             // a period was just computed in this browser (result state image)
interface Prefs { lang?: Lang; alt?: number; theme?: 'auto' | 'light' | 'dark'; einstieg?: { on: boolean; start: number; unlocked: Area[] }; introSeen?: boolean; }
let prefs: Prefs = {};
// multiplayer: mode 'team' works on the team blob and saves to the server, 'watch' is the game master looking at a company
let mode: 'solo' | 'team' | 'watch' = 'solo';
let screen: 'solo' | 'lead' | 'join' | 'dash' | 'history' = 'solo';
let sync: net.TeamSync | null = null;
let teamSt: net.Status | null = null;
let master: { api: net.Api; st: net.Status | null; created?: net.Created } | null = null;
let mailSt: M.MailState | null = null;
/** the mail state of the current viewer (team u, or the game master as 0) */
function mailOf(): { api: net.Api; s: M.MailState; st: net.Status | null; companies: number; names: (u: number) => string } | null {
  const api = mode === 'team' && sync ? sync.api : !game && master ? master.api : null;
  if (!api) return null;
  const me = mode === 'team' ? U : 0;
  if (!mailSt || mailSt.gameId !== api.id || mailSt.me !== me) mailSt = M.newState(api.id, me);
  const st = mode === 'team' ? teamSt : master?.st ?? null;
  const companies = st?.companies ?? game?.companies ?? 0;
  return { api, s: mailSt, st, companies, names: v => (game ? game.companyName(v) : st?.names?.[v - 1]) || `${L('Unternehmen', 'Company')} ${v}` };
}
function mailCtx(o: NonNullable<ReturnType<typeof mailOf>>): M.MailCtx { return { L, esc, when: x => when(x), me: o.s.me, companies: o.companies, name: o.names }; }
async function mailLoad(force = false) {
  const o = mailOf(); if (!o) return;
  const changed = await M.refresh(o.api, o.s, o.st, force);
  if (changed && !typing()) render();
}
function mailPage() {
  const o = mailOf(); if (!o) return '';
  return `<section class="card mailpage"><h1>${L('Post', 'Mail')}</h1>${M.view(mailCtx(o), o.s)}</section>`;
}

const KEY = 'plusp.solo.v1';
function savePrefs() { try { localStorage.setItem(KEY + '.ui', JSON.stringify({ ...prefs, lang, alt })); } catch { /* storage unavailable */ } }
function save() {
  savePrefs();
  if (!game) return;
  if (mode === 'team') { sync?.touch(); return; }
  if (mode === 'watch') return;
  try {
    const blob = game.serialize(); let s = '';
    for (let i = 0; i < blob.length; i += 0x8000) s += String.fromCharCode(...blob.subarray(i, i + 0x8000));
    localStorage.setItem(KEY, btoa(s));
  } catch { /* storage unavailable: the game simply is not kept */ }
}
function load(): boolean {
  try {
    const s = localStorage.getItem(KEY); if (!s) return false;
    game = Game.load(b64(s), IMG);
    alt = prefs.alt || 1;
    return true;
  } catch { return false; }
}
function hasSave() { try { return !!localStorage.getItem(KEY); } catch { return false; } }
function rules(): number { return game ? settings(game.fs).rules ?? 1997 : 2026; }
function applyTheme() {
  const th = prefs.theme ?? 'auto', r = document.documentElement;
  if (th === 'auto') delete r.dataset.theme; else r.dataset.theme = th;
}
/** team mode: the role (area) a member picked, stored per game in this browser */
function roleKey() { return sync ? `plusp.role.${sync.api.id}.${U}` : ''; }
function role(): 'all' | Area { try { return (roleKey() && (localStorage.getItem(roleKey()) as any)) || 'all'; } catch { return 'all'; } }
function setRole(r: string) { try { localStorage.setItem(roleKey(), r); } catch { /* ignore */ } }

// ------------------------------------------------------------------ gradual start
const UNLOCK_AT: { [a in Area]: number } = { sales: 0, production: 1, personnel: 2, finance: 3 };
function isLocked(a: Area): boolean {
  const e = prefs.einstieg;
  if (mode !== 'solo' || !game || !e?.on) return false;
  if (e.unlocked?.includes(a)) return false;
  return game.period - e.start < UNLOCK_AT[a];
}
function unlockPeriod(a: Area) { return (prefs.einstieg?.start ?? 1) + UNLOCK_AT[a]; }

// ------------------------------------------------------------------ render
const $ = (sel: string) => document.querySelector(sel) as HTMLElement;
let renderQueued = false;
function renderSoon() { if (renderQueued) return; renderQueued = true; setTimeout(() => { renderQueued = false; render(); }, 0); }
function render() {
  const app = $('#app');
  // keep the focus (and the caret) on the element with the same id across the redraw
  const a = document.activeElement as HTMLInputElement | null;
  const focusId = a && a.id && app.contains(a) ? a.id : '';
  let sel: [number | null, number | null] = [null, null];
  try { if (a && 'selectionStart' in a) sel = [a.selectionStart, a.selectionEnd]; } catch { /* not a text input */ }
  app.innerHTML = renderApp();
  if (focusId) {
    const el = document.getElementById(focusId) as HTMLInputElement | null;
    if (el) { el.focus({ preventScroll: true }); try { if (sel[0] !== null && el.setSelectionRange) el.setSelectionRange(sel[0], sel[1]); } catch { /* ignore */ } }
  }
}
function renderApp(): string {
  if (!game) return (screen === 'dash' && master ? dashView() : screen === 'history' ? `<section class="setup">${historyView(true)}</section>` : setupView()) + overlays();
  const g = game;
  const ws = X.warnings(X.ctx(g, U, alt));
  const steps = visibleSteps();
  const idx = STEPS.indexOf(view);
  const head = `<div class="chrome"><header class="top">
      <button class="brand" data-view="review" aria-label="PLUS-P">${logo(32)}<span>PLUS-P</span></button>
      <div class="meta"><span class="pill">${t('period')} ${g.period}</span><span class="who">${esc(g.companyName(U))}</span>
        <span class="pill soft hide-s">${t('rules')} ${rules()}</span></div>
      <div class="hact">${mode === 'solo' ? `<button class="primary" id="close" ${busy ? 'disabled' : ''}>${busy ? esc(busy) : t('close')}</button>` : `<div class="mpbar" id="mpbar">${mpBar()}</div>`}
        ${mode === 'team' ? `<button class="iconbtn ${view === 'mail' ? 'on' : ''}" data-view="mail" title="${L('Post', 'Mail')}" aria-label="${L('Post', 'Mail')}${M.unread(teamSt, mailOf()?.s ?? null) ? ', ' + L('neue Nachrichten', 'new messages') : ''}">${ICON.mail}${M.unread(teamSt, mailOf()?.s ?? null) ? '<span class="ndot"></span>' : ''}</button>` : ''}
        <button class="iconbtn ${view === 'stats' ? 'on' : ''}" data-view="stats" title="${L('Statistik', 'Statistics')}" aria-label="${L('Statistik', 'Statistics')}">${ICON.chart}</button>
        <button class="iconbtn ${view === 'game' ? 'on' : ''}" data-view="game" title="${t('settings')}" aria-label="${t('settings')}">${ICON.gear}</button></div>
    </header>
    <nav class="steps" aria-label="${t('period')}"><ol>${steps.map(v => {
      const i = STEPS.indexOf(v), area = (['sales', 'production', 'personnel', 'finance'] as View[]).includes(v) ? v as Area : null;
      const lk = area && isLocked(area);
      const lt = area && !lk ? X.light(ws, area) : '';
      return `<li><button data-view="${v}" class="${v === view ? 'on' : ''} ${idx >= 0 && i < idx ? 'done' : ''} ${lk ? 'locked' : ''}" ${v === view ? 'aria-current="step"' : ''}>
        <span class="n">${lk ? ICON.lock : i + 1}</span><span class="l">${t(v)}</span>${lt && lt !== 'ok' ? `<span class="dot ${lt}" title="${lt}"></span>` : ''}</button></li>`;
    }).join('')}${steps.length < STEPS.length ? `<li class="more"><button data-role="all">${t('showAll')}</button></li>` : ''}</ol>
    ${idx >= 0 ? `<div class="stepcap">${t('stepOf', idx + 1)}: <b>${t(view)}</b></div>` : ''}</nav></div>`;
  const body = view === 'review' ? reviewView() : view === 'submit' ? submitView(ws) : view === 'game' ? gameView() : view === 'history' ? historyView(false) : view === 'mail' ? mailPage() : view === 'stats' ? statsView(g, U, statsTab, statsFmt(), v => X.bankrupt(g, v))
    : areaView(view as Area, ws);
  return `${head}<main>${flash ? `<div class="flash" role="status">${flash}</div>` : ''}${body}</main>${overlays()}`;
}
function statsFmt(): Fmt { return { lang, L, fmt, money, esc, name: v => game!.companyName(v) }; }
function visibleSteps(): View[] {
  const r = mode === 'team' ? role() : 'all';
  return r === 'all' ? STEPS : STEPS.filter(v => v === 'review' || v === 'submit' || v === r);
}
function stepNav() {
  const steps = visibleSteps(), i = steps.indexOf(view);
  if (i < 0) return '';
  const prev = steps[i - 1], next = steps[i + 1];
  return `<div class="stepnav">${prev ? `<button data-view="${prev}">${ICON.arrowL} ${t(prev)}</button>` : '<span></span>'}
    ${next ? `<button class="primary" data-view="${next}" id="next">${t('next')}: ${t(next)} ${ICON.arrowR}</button>` : ''}</div>`;
}
function altBar() {
  const chosen = game!.haupt.get('chosenAlternative', U) as number;
  return `<div class="alts"><span class="lbl">${t('alternative')} ${info('alternatives')}</span>${[1, 2, 3, 4].map(k =>
    `<button data-alt="${k}" class="${k === alt ? 'on' : ''}" aria-pressed="${k === alt}">${k}${k === chosen ? ' ★' : ''}</button>`).join('')}
    ${alt !== chosen ? `<button class="link" id="choose">${t('useThis')}</button>` : `<span class="hint">★ ${t('chosen')}</span>`}</div>`;
}
function info(key: string) {
  return HELP[key] ? `<button type="button" class="info" data-help="${key}" title="${t('helpFor')}: ${esc(HELP[key].title)}" aria-label="${t('helpFor')}: ${esc(HELP[key].title)}">${ICON.info}</button>` : '';
}
function overlays() {
  let out = '';
  if (helpOpen && HELP[helpOpen]) {
    const h = HELP[helpOpen];
    out += `<aside class="helpbox" role="dialog" aria-label="${t('helpFor')}: ${esc(h.title)}"><div class="hb-top"><b>${esc(h.title)}</b><button class="iconbtn" id="help-close" aria-label="${t('closeX')}">×</button></div>
      <blockquote lang="de">${h.text.map(p => `<p>${esc(p)}</p>`).join('')}</blockquote><p class="cite">${t('fromHelp')}</p></aside>`;
  }
  if (introStep > 0) {
    const k = introStep;
    out += `<div class="overlay"><section class="intro card" role="dialog" aria-modal="true" aria-labelledby="intro-h">
      ${ill('einstieg_' + k, 'introimg')}
      <div class="dots">${[1, 2, 3].map(i => `<span class="${i === k ? 'on' : ''}"></span>`).join('')}</div>
      <h2 id="intro-h" class="h">${t('intro' + k + 'h')}</h2><p>${t('intro' + k + 'p')}</p>
      <div class="actions"><button id="intro-skip">${t('introSkip')}</button><button class="primary" id="intro-next">${k < 3 ? t('next') : t('introGo')}</button></div>
    </section></div>`;
  }
  return out;
}

// ------------------------------------------------------------------ small building blocks
const PN = ['A', 'B', 'C'];
const PIMG = ['produkt_a', 'produkt_b', 'produkt_c'];
function kpi(labelText: string, value: string, sub = '', tone = '') {
  return `<div class="kpi ${tone}"><span class="k">${labelText}</span><span class="v">${value}</span>${sub ? `<span class="s">${sub}</span>` : ''}</div>`;
}
function spark(values: number[], w = 260, h = 70) {
  if (values.length < 2) return `<p class="hint">${L('Der Verlauf erscheint ab der zweiten Periode.', 'The history appears from the second period on.')}</p>`;
  const min = Math.min(0, ...values), max = Math.max(0, ...values), span = max - min || 1;
  const x = (i: number) => 8 + (i * (w - 16)) / (values.length - 1), y = (v: number) => h - 14 - ((v - min) / span) * (h - 24);
  const pts = values.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(' ');
  const zero = y(0);
  return `<svg viewBox="0 0 ${w} ${h}" class="spark" role="img"><line x1="8" x2="${w - 8}" y1="${zero}" y2="${zero}" class="zero"/>
    <polyline points="${pts}" class="line"/>${values.map((v, i) => `<circle cx="${x(i)}" cy="${y(v)}" r="${i === values.length - 1 ? 3.5 : 2}" class="dot"/>`).join('')}
    ${values.map((_, i) => `<text x="${x(i)}" y="${h - 2}" text-anchor="middle">${i}</text>`).join('')}</svg>`;
}
function personality(v: number): string | undefined { return mode === 'solo' && game ? settings(game.fs).opponents?.[v] : undefined; }
function emblem(v: number, cls = 'emb') { const p = personality(v); return p ? ill('gegner_' + p, cls, t('p_' + p)) : ''; }
function deltaText(v: number, last: number, d = 0, scale = 1) {
  const dv = (v - last) * scale;
  if (Math.abs(dv) < Math.pow(10, -d) / 2) return t('sameAsLast');
  return `${signed(dv, d)} ${t('vsLast')}`;
}
interface LeverOpt {
  id: string; label: string; value: number; last: number; min: number; max: number; step: number; digits?: number; unit?: string;
  attrs: string; help?: string; note?: string; scale?: number; hardMin?: number; hardMax?: number; compact?: boolean; warn?: string; noDelta?: boolean; title?: string;
}
/** a lever: slider with steppers and the number editable, plus the change against last period */
function lever(o: LeverOpt) {
  const d = o.digits ?? 0, sc = o.scale ?? 1;
  const v = o.value * sc, lastV = o.last * sc;
  const min = Math.min(o.min * sc, v), max = Math.max(o.max * sc, v, min + o.step * sc);
  const dv = v - lastV, cls = Math.abs(dv) < 1e-9 ? '' : dv > 0 ? 'up' : 'down';
  const st = +(o.step * sc).toFixed(6);
  const shown = String(+v.toFixed(d));
  const hmin = (o.hardMin ?? o.min) * sc, hmax = (o.hardMax ?? Infinity) * sc;
  const minus = `<button type="button" class="stp" data-stp="-1" data-for="${o.id}" aria-label="${L('weniger', 'less')}">-</button>`;
  const plus = `<button type="button" class="stp" data-stp="1" data-for="${o.id}" aria-label="${L('mehr', 'more')}">+</button>`;
  const num = `<input class="num" id="${o.id}" ${o.attrs} inputmode="decimal" autocomplete="off" value="${shown}" data-last="${lastV}" data-step="${st}" data-min="${hmin}" data-max="${hmax === Infinity ? '' : hmax}" data-digits="${d}" data-scale="${sc}">`;
  return `<div class="lever ${o.compact ? 'compact' : ''} ${o.warn ? 'haswarn' : ''}">
    <div class="lv-top"><label for="${o.id}" ${o.title ? `title="${esc(o.title)}"` : ''}>${o.label}</label>${o.help ? info(o.help) : ''}
      <span class="numwrap">${o.compact ? minus : ''}${num}${o.compact ? plus : ''}${o.unit ? `<span class="unit">${o.unit}</span>` : ''}</span></div>
    ${o.compact ? '' : `<div class="lv-ctl">${minus}<input type="range" id="rg-${o.id}" data-rng="${o.id}" min="${min}" max="${max}" step="${st}" value="${v}" aria-label="${esc(o.label)}" tabindex="-1">${plus}</div>`}
    ${o.noDelta && !o.note ? '' : `<div class="lv-sub">${o.noDelta ? '' : `<span class="delta ${cls}" id="dl-${o.id}">${deltaText(o.value, o.last, d, sc)}</span>`}${o.note ? `<span class="lv-note">${o.note}</span>` : ''}</div>`}
    ${o.warn ? `<div class="lv-warn">${o.warn}</div>` : ''}
  </div>`;
}
/** lever on a decision field of the alternative */
function decLever(id: string, idx: number | null, o: Partial<LeverOpt> & { label?: string }) {
  const A = game!.alternative(U, alt), C = game!.company(U);
  const ix = idx === null ? [] : [idx];
  const f = field('company', id), r = decisionRange(f, rules());
  const v = n(A, id, ...ix), last = n(C, id, ...ix);
  const base = Math.max(Math.abs(last), Math.abs(v));
  return lever({
    id: `d-${id}${idx === null ? '' : '-' + idx}`, label: o.label ?? label('company', id), value: v, last,
    min: o.min ?? Math.max(r ? r[0] : 0, 0), max: o.max ?? Math.min(r ? r[1] : Infinity, base > 0 ? base * 2 : 100000),
    step: o.step ?? 1, digits: o.digits, unit: o.unit ?? (f.unit && f.unit !== 'Anteil' ? f.unit.replace('Stück', L('Stück', 'units')) : ''),
    attrs: `data-dec="${id}" ${idx === null ? '' : `data-idx="${idx}"`}`, hardMin: r ? r[0] : 0, hardMax: r ? r[1] : undefined,
    help: o.help, note: o.note, scale: o.scale, compact: o.compact, warn: o.warn,
  });
}
function lights(ws: X.Warning[], area?: Area) {
  const list = area ? ws.filter(w => w.area === area) : ws;
  if (!list.length) return `<ul class="lights"><li class="ok">${t('noWarnings')}</li></ul>`;
  return `<ul class="lights">${list.map(w => `<li class="${w.level}"><span>${area ? '' : `<button class="link" data-view="${w.area}">${t(w.area)}</button>: `}${esc(lang === 'de' ? w.de : w.en)}</span></li>`).join('')}</ul>`;
}
function grid(ids: string[], cols: number[], colName: (i: number) => string, opts: { context?: [string, (i: number) => string][] } = {}) {
  const A = game!.alternative(U, alt);
  const head = `<tr><th></th>${cols.map(c => `<th>${colName(c)}</th>`).join('')}</tr>`;
  const ctxRows = (opts.context ?? []).map(([lab, fn]) => `<tr class="ctx"><th>${lab}</th>${cols.map(c => `<td>${fn(c)}</td>`).join('')}</tr>`).join('');
  const rows = ids.map(id => {
    const f = field('company', id); const r = decisionRange(f, rules());
    return `<tr><th>${label('company', id)}${f.unit ? ` <small>${esc(f.unit)}</small>` : ''}</th>${cols.map(c => {
      const v = A.get(id, c) as number;
      return `<td><input id="g-${id}-${c}" data-dec="${id}" data-idx="${c}" inputmode="decimal" value="${typeof v === 'number' ? +v.toFixed(2) : esc(String(v))}" ${r ? `title="${r[0]} … ${r[1]}"` : ''} aria-label="${esc(label('company', id))} ${c}"></td>`;
    }).join('')}</tr>`;
  }).join('');
  return `<div class="tablewrap"><table class="grid">${head}${ctxRows}${rows}</table></div>`;
}
function single(id: string) {
  const A = game!.alternative(U, alt); const f = field('company', id); const v = A.get(id) as number;
  return `<label class="single"><span>${label('company', id)}${f.unit ? ` <small>${esc(f.unit)}</small>` : ''}</span>
    <input id="g-${id}" data-dec="${id}" inputmode="decimal" value="${+(+v).toFixed(4)}"></label>`;
}
const pcol = (p: number) => `${ill(PIMG[p - 1], 'thimg')}${t('product')} ${PN[p - 1]}`;
function details(key: string, inner: string) {
  return `<details class="more" data-det="${key}" ${openDetails.has(key) ? 'open' : ''}><summary>${t('details')}</summary><div class="more-in">${inner}</div></details>`;
}

// ------------------------------------------------------------------ setup, intro, history
function setupView() {
  const opt = (name: string, vals: [string, string][], def: string) => `<div class="seg" role="radiogroup">${vals.map(([v, l]) =>
    `<label><input type="radio" name="${name}" value="${v}" ${v === def ? 'checked' : ''}><span>${l}</span></label>`).join('')}</div>`;
  return `<section class="setup">
    <div class="herowrap">${ill('hero', 'heroimg')}
      <div class="hero">${logo(76)}<div><h1>PLUS-P</h1><p>${t('intro')}</p>
        <p class="links"><button type="button" class="link" data-screen="history">${ICON.book} ${t('history')}</button></p></div></div></div>
    <div class="seg mptabs" role="tablist">${(SOLO_ONLY ? ['solo'] as const : ['solo', 'lead', 'join'] as const).map(s => `<button type="button" data-screen="${s}" class="${screen === s ? 'on' : ''}">${t(s === 'solo' ? 'playSolo' : s)}</button>`).join('')}</div>
    ${flash && !game ? `<div class="flash">${flash}</div>` : ''}
    ${screen === 'lead' ? leadForm(opt) : screen === 'join' ? joinForm() : ''}
    <form id="setup" class="card" ${screen === 'solo' ? '' : 'hidden'}>
      <h2>${t('newGame')}</h2>
      <div class="field"><span>${t('companies')}</span>${opt('n', [['2', '2'], ['3', '3'], ['4', '4'], ['6', '6']], '4')}</div>
      <div class="field"><span>${t('size')}</span>${opt('size', [['0', t('small')], ['1', t('medium')], ['2', t('large')]], '1')}</div>
      <div class="field"><span>${t('labour')}</span>${opt('am', [['0', '110'], ['1', '220'], ['2', '350']], '1')}</div>
      <div class="field"><span>${t('cycle')}</span>${opt('konj', [['0', t('bad')], ['1', t('mid')], ['2', t('good')]], '1')}</div>
      <div class="field"><span>${t('rules')}</span>${opt('rules', [['2026', t('rules2026')], ['1997', t('rules1997')]], '2026')}<button type="button" class="link" data-screen="history" data-anchor="regeln">${L('Was ist anders?', 'What is different?')}</button></div>
      <div class="field"><span>${t('einstieg')}</span><div>${opt('einstieg', [['1', t('on')], ['0', t('off')]], '1')}<p class="hint">${t('einstiegHint')}</p></div></div>
      <div class="field"><span>${t('language')}</span>${opt('lang', [['de', 'Deutsch'], ['en', 'English']], lang)}</div>
      <div class="actions"><button class="primary" type="submit" ${busy ? 'disabled' : ''}>${busy ? esc(busy) : t('start')}</button>
        ${hasSave() ? `<button type="button" id="resume">${t('resume')}</button>` : ''}</div>
      <p class="hint">${t('opponents')} ${t('savedLocal')}</p>
    </form></section>`;
}

function historyView(standalone: boolean) {
  const de = lang === 'de';
  const P = (s: string) => `<p>${s}</p>`;
  const A = (href: string, s: string) => `<a href="${href}" target="_blank" rel="noopener">${s}</a>`;
  const li = (y: string, s: string) => `<li><b>${y}</b> · ${s}</li>`;
  const body = de ? [
    P('PLUS-P ist ein Unternehmens- und Personalplanspiel, entwickelt von <b>Prof. Dr. Christian Scholz</b> und <b>Maria Scholz</b> an der Universität des Saarlandes in Saarbrücken.'),
    P('In Veröffentlichungen und Hinweisen auf das Spiel steht meist nur der Name von Christian Scholz. Der Anteil von Maria Scholz wurde fast immer weggelassen, dabei hat sie PLUS-P mitentwickelt. Die beiden haben auch fachlich zusammengearbeitet, etwa an der Studie „Personalmarketing im Mittelstand“ (1992, mit Daniela Schlegel) und am Aufsatz „Mitarbeiterbefragungen: Mehr als nur einfach Meinungsumfragen“ (Personalführung, 1995).'),
    `<h2 class="mt">Das Spiel</h2>`,
    P('Teams führen Industrieunternehmen mit drei Produkten Quartal um Quartal: Preise und Marketing, Produktion und Maschinen, Personal von der Anforderung bis zur Unternehmenskultur, Kredite und Anlagen. Eine Spielleitung rechnet die Perioden.'),
    P('Der Gedanke dahinter: Wer ein Unternehmen führt, soll zuerst lernen, alle Bereiche aufeinander abzustimmen, statt einzelne Zahlen zu optimieren. Personal ist dabei kein Anhängsel, sondern ein eigener, gleichwertiger Teil des Modells. Damit war PLUS-P anders als die meisten Planspiele seiner Zeit.'),
    `<h2 class="mt">Stationen</h2><ul class="story-list">`
      + li('1986', 'Christian Scholz übernimmt den Lehrstuhl für Organisation, Personal- und Informationsmanagement an der Universität des Saarlandes.')
      + li('1990', 'Gründung der PRISMA Prof. Scholz GmbH, die PLUS-P später herausgibt.')
      + li('1991', 'Hans Oberschulte vom Saarbrücker Lehrstuhl stellt PLUS-P auf der Tagung der Gesellschaft für Operations Research vor: „PLUS-P: Ein dynamisches Planspiel zur Unternehmenssimulation“, ein PC-Planspiel mit Schwerpunkt Personalmanagement.')
      + li('1993 bis 1997', 'Die Fassung für Windows 3.x entsteht, mit Spielerprogramm, Spielleiterprogramm und Windows-Hilfe. Im Info-Fenster steht „Copyright (C) 1993 1996, PRISMA Prof. Scholz GmbH“.')
      + li('1995', 'Christian Scholz schreibt über „Planspielerfahrungen im Umgang mit PLUS-P“ im Sammelband „Planspiele im Personal- und Organisationsmanagement“.')
      + li('1997', '„Unternehmensplanspiele in der universitären Personalmanagement-Ausbildung“ von Christian Scholz und Volker Stein beschreibt den Einsatz von Planspielen in der Lehre.')
      + li('2019', 'Christian Scholz stirbt am 4. Oktober, ein Jahr nach seiner Emeritierung.')
      + li('2026', 'Tobias Scholz rekonstruiert PLUS-P mit Claude aus dem erhaltenen Programm und bringt es ins Netz.')
      + `</ul>`,
    `<h2 class="mt">Die Rekonstruktion</h2>`,
    P('Der Quelltext von PLUS-P war verloren, erhalten war nur das fertige Programm. 2026 hat Tobias Scholz das Spiel zusammen mit Claude, einer KI von Anthropic, rekonstruiert: Claude hat das Rechenmodell aus dem Maschinencode zurückgewonnen, Schritt für Schritt gegen das laufende Original geprüft und die neue Oberfläche gebaut. Im Regelwerk 1997 rechnet es genau wie das Original, Byte für Byte. Das Regelwerk 2026 korrigiert Fehler, die bei der Rekonstruktion sichtbar wurden.'),
    P('Die Rechte liegen bei der Familie Scholz, denn die PRISMA GmbH gibt es nicht mehr. Das Spiel ist frei spielbar, für alle, in Erinnerung an Christian Scholz.'),
    `<h2 class="mt" id="regeln">Was 2026 anders ist</h2>`,
    P('PLUS-P hat zwei Regelwerke. <b>1997</b> rechnet genau wie das Original, mit allen seinen Fehlern, und ist als historischer Modus spielbar. <b>2026</b> ist die Voreinstellung und korrigiert Fehler, die bei der Rekonstruktion im Programm sichtbar wurden. Maßstab war die Hilfe des Originals: Wo Programm und Hilfe auseinandergehen, gilt die Hilfe. Das Modell selbst bleibt gleich; in Testspielen verschieben sich Umsatz und Gewinn im Mittel um weniger als zwei Prozent.'),
    `<h3>In der Periodenrechnung</h3>` + `<ul><li>Werbung wirkt über mehrere Perioden nach. Im Original wurden dabei alle älteren Werbeausgaben durch die jüngste ersetzt.</li><li>Wer einmal einen Preis gegen die Konjunktur bewegt hatte, bekam danach in jeder Periode einen Imagebonus. Jetzt zählt das nur in der Periode, in der es passiert.</li><li>Preisänderungen ab 30 % kosteten kein Image und löschten die Imagebeiträge der anderen Produkte. Jetzt zählen sie wie eine Änderung um 30 %.</li><li>Beim Pensionieren konnte eine Person doppelt gezählt werden, und dabei verschwand eine andere aus der Belegschaft.</li><li>Mindereinsatz zählte als Beförderung.</li><li>Neue Bewerber trugen oft alle denselben Namen und hatten dieselben Werte.</li><li>Im Ergebnisbericht stimmen jetzt der Steuerposten, die Vorjahresspalte des Eigenkapitals und die Zahl der Frühpensionierungen.</li></ul>`,
    `<h3>Bei den Entscheidungen</h3>` + `<ul><li>Marketingbudgets bis 2.000 TDM je Produkt statt 300 TDM.</li><li>Für das Personal gilt die gewählte Alternative. Im Original wurde das Personal der zuletzt bearbeiteten Alternative gerechnet.</li><li>Abfindungen werden einmal berechnet und verzinsen sich nicht mehr immer weiter auf.</li><li>Überstunden lassen sich wieder eingeben, 0 bis 90 Stunden, nicht bei Kurzarbeit.</li><li>Eine Gehaltsobergrenze für das ganze Spiel: 900.000 DM je Periode.</li><li>Entlassungen lassen sich bis zur Periodenrechnung zurücknehmen.</li><li>Wer Maschinen verschrottet, kann entsprechend mehr neue bestellen.</li></ul>`,
    `<h3>Neu, in beiden Regelwerken</h3>` + `<ul><li>Eine Vorschau rechnet die kommende Periode mit der echten Periodenrechnung, statt der vereinfachten Modellrechnung des Originals.</li><li>Eine Periode in sechs geführten Schritten, mit Hilfen und Vorschlägen des Computers.</li><li>Statistik mit Vergleich aller Unternehmen und einer Trendlinie für den Absatz.</li><li>Computergegner mit fünf Managementstilen im Modus Solo.</li><li>Mehrspieler über das Netz mit Abgabefristen und Post zwischen den Teams.</li></ul>`,
  ] : [
    P('PLUS-P is a business and HR management simulation developed by <b>Prof. Christian Scholz</b> and <b>Maria Scholz</b> at Saarland University (Universität des Saarlandes) in Saarbrücken.'),
    P('Publications and references to the game usually name only Christian Scholz. The part of Maria Scholz was almost always left out, although she co-developed PLUS-P. The two also worked together on other research, for example the study “Personalmarketing im Mittelstand” (1992, with Daniela Schlegel) and the article “Mitarbeiterbefragungen: Mehr als nur einfach Meinungsumfragen” (Personalführung, 1995).'),
    `<h2 class="mt">The game</h2>`,
    P('Teams run manufacturing companies with three products quarter by quarter: prices and marketing, production and machines, personnel from recruitment to corporate culture, loans and investments. A game master computes the periods.'),
    P('The idea behind it: anyone running a company should first learn to align all functions with each other rather than optimise single figures. Personnel is not an add-on but a full part of the model in its own right. That set PLUS-P apart from most business games of its time.'),
    `<h2 class="mt">Milestones</h2><ul class="story-list">`
      + li('1986', 'Christian Scholz takes the Chair of Organisation, Personnel and Information Management at Saarland University.')
      + li('1990', 'PRISMA Prof. Scholz GmbH is founded; it later publishes PLUS-P.')
      + li('1991', 'Hans Oberschulte of the Saarbrücken chair presents PLUS-P at the conference of the German Operations Research society: “PLUS-P: Ein dynamisches Planspiel zur Unternehmenssimulation”, a PC business game with a focus on personnel management.')
      + li('1993 to 1997', 'The Windows 3.x version is built, with a player program, a game master program and a Windows help file. Its about box reads “Copyright (C) 1993 1996, PRISMA Prof. Scholz GmbH”.')
      + li('1995', 'Christian Scholz writes about “Planspielerfahrungen im Umgang mit PLUS-P” (experience with PLUS-P) in the volume “Planspiele im Personal- und Organisationsmanagement”.')
      + li('1997', '“Unternehmensplanspiele in der universitären Personalmanagement-Ausbildung” by Christian Scholz and Volker Stein describes business games in university teaching.')
      + li('2019', 'Christian Scholz dies on 4 October, a year after his retirement.')
      + li('2026', 'Tobias Scholz reconstructs PLUS-P with Claude from the surviving program and puts it online.')
      + `</ul>`,
    `<h2 class="mt">The reconstruction</h2>`,
    P('The source code of PLUS-P was lost; only the finished program survived. In 2026 Tobias Scholz reconstructed the game together with Claude, an AI by Anthropic: Claude recovered the model from the machine code, checked it step by step against the running original and built the new interface. Under rule set 1997 it computes exactly like the original, byte for byte. Rule set 2026 corrects errors that the reconstruction brought to light.'),
    P('The rights remain with the Scholz family, as PRISMA GmbH no longer exists. The game is free for everyone to play, in memory of Christian Scholz.'),
    `<h2 class="mt" id="regeln">What is different in 2026</h2>`,
    P('PLUS-P has two rule sets. <b>1997</b> computes exactly like the original, with all its errors, and can be played as a historical mode. <b>2026</b> is the default and corrects errors that came to light during the reconstruction. The yardstick was the help of the original: where program and help disagree, the help counts. The model itself stays the same; in test games revenue and profit shift by less than two per cent on average.'),
    `<h3>In the period computation</h3>` + `<ul><li>Advertising works over several periods. In the original every older advertising outlay was replaced by the newest one.</li><li>Anyone who had once moved a price against the business cycle received an image bonus in every later period. Now it counts only in the period in which it happens.</li><li>Price changes of 30 % or more cost no image and wiped out the image contributions of the other products. Now they count like a change of 30 %.</li><li>On retirement a person could be counted twice, and another person disappeared from the staff.</li><li>Deployment below qualification counted as a promotion.</li><li>New applicants often all had the same name and the same values.</li><li>In the results report the tax item, the previous-year column of equity and the number of early retirements are now right.</li></ul>`,
    `<h3>In the decisions</h3>` + `<ul><li>Marketing budgets of up to 2,000 TDM per product instead of 300 TDM.</li><li>The chosen alternative also applies to the staff. In the original the staff of the alternative last edited was computed.</li><li>Severance pay is computed once and no longer keeps compounding.</li><li>Overtime can be entered again, 0 to 90 hours, not during short-time work.</li><li>One salary cap for the whole game: 900,000 DM per period.</li><li>Dismissals can be withdrawn until the period is computed.</li><li>Scrapping machines frees slots for new ones.</li></ul>`,
    `<h3>New, in both rule sets</h3>` + `<ul><li>A preview computes the coming period with the real period computation instead of the simplified projection of the original.</li><li>A period in six guided steps, with help texts and suggestions by the computer.</li><li>Statistics with a comparison of all companies and a trend line for sales.</li><li>Computer opponents with five management styles in solo mode.</li><li>Multiplayer over the internet with deadlines and mail between the teams.</li></ul>`,
  ];
  const src = [
    `H. Oberschulte: ${A('https://link.springer.com/chapter/10.1007/978-3-642-46773-8_117', 'PLUS-P: Ein dynamisches Planspiel zur Unternehmenssimulation')}. Operations Research Proceedings 1991, Springer, Berlin 1992, S. 471.`,
    `C. Scholz: Planspielerfahrungen im Umgang mit PLUS-P. In: T. Geilhardt, T. Mühlbradt (Hg.): Planspiele im Personal- und Organisationsmanagement. Verlag für Angewandte Psychologie, Göttingen 1995, S. 345 bis 357.`,
    `C. Scholz, V. Stein: Unternehmensplanspiele in der universitären Personalmanagement-Ausbildung. In: M. Auer, S. Laske (Hg.): Personalwirtschaftliche Ausbildung an Universitäten. Sonderband 1997 der Zeitschrift für Personalforschung, Hampp, München und Mering 1997, S. 257 bis 281.`,
    `C. Scholz, D. Schlegel, M. Scholz: Personalmarketing im Mittelstand. Schäffer-Poeschel, Stuttgart 1992. C. Scholz, M. Scholz: Mitarbeiterbefragungen. Personalführung 28 (1995), S. 728 bis 740. Beide nach dem ${A('https://de.readkong.com/page/schriftenverzeichnis-1v-com-formerly-known-as-7903296', 'Schriftenverzeichnis von Christian Scholz')} (Stand 2018).`,
    `${A('https://de.wikipedia.org/wiki/Christian_Scholz_(Wirtschaftswissenschaftler)', 'Wikipedia: Christian Scholz (Wirtschaftswissenschaftler)')}; ${A('https://www.personalwirtschaft.de/news/allgemein/nachruf-professor-christian-scholz-99214/', 'Personalwirtschaft: Trauer um Professor Christian Scholz')} (2019).`,
    de ? 'Das Programm PLUS-P selbst (Info-Fenster und Windows-Hilfe). Die Mitarbeit von Maria Scholz: Familie Scholz.' : 'The PLUS-P program itself (about box and Windows help). Maria Scholz\'s part: the Scholz family.',
  ];
  return `<article class="story card">
    ${ill('geschichte', 'storyimg', t('history'))}
    <h1>${t('history')}</h1>
    ${body.join('')}
    <h2 class="mt">${L('Quellen', 'Sources')}</h2>
    <ol class="sources">${src.map(s => `<li>${s}</li>`).join('')}</ol>
    <p>${standalone ? `<button data-screen="solo">${ICON.arrowL} ${t('back')}</button>` : `<button data-view="game">${ICON.arrowL} ${t('settings')}</button>`}</p>
  </article>`;
}

// ------------------------------------------------------------------ step 1: what happened
function reviewView() {
  const g = game!, C = g.company(U), F = g.fin(U);
  let P: Rec | null = null; try { P = g.company(U, 'previous'); } catch { P = null; }
  let FP: Rec | null = null; try { FP = g.fin(U, 'previous'); } catch { FP = null; }
  const first = g.period <= 1;
  const bk = X.bankrupt(g, U);
  const ni = n(C, 'netIncome'), cash = n(C, 'cash'), rev_ = n(F, 'revenue'), hc = n(C, 'headCountTotal');
  const d = (a: number, b: number | null, m = true) => (b === null || first ? '' : `${m ? signedMoney(a - b) : signed(a - b)} ${t('vsLast')}`);
  const hist = g.history(U);
  const sent = bk ? t('bankruptHint') : first ? t('startSentence')
    : L(`${ni >= 0 ? 'Ein Gewinn' : 'Ein Verlust'} von ${money(Math.abs(ni))} bei ${money(rev_)} Umsatz. Die Kasse steht bei ${money(cash)}.`,
      `A ${ni >= 0 ? 'profit' : 'loss'} of ${money(Math.abs(ni))} on revenue of ${money(rev_)}. Cash stands at ${money(cash)}.`);
  const imgName = bk ? 'insolvenz' : first ? 'einstieg_3' : 'periode_fertig';
  const others: string[] = [];
  for (let v = 1; v <= g.companies; v++) {
    const f = g.fin(v), c = g.company(v);
    const p = personality(v);
    others.push(`<tr class="${v === U ? 'me' : ''}"><th><span class="co">${emblem(v)}<span>${esc(g.companyName(v))}${p ? `<small>${t('p_' + p)}</small>` : v === U ? `<small>${t('you')}</small>` : ''}</span></span></th>
      ${[1, 2, 3].map(pp => `<td class="n">${fmt(n(f, 'marketShare', pp), 1)} %</td>`).join('')}<td class="n">${money(n(f, 'revenue'))}</td><td class="n">${money(n(c, 'netIncome'))}</td></tr>`);
  }
  const fair = 100 / Math.max(1, g.companies);
  const shares = [1, 2, 3].map(p => {
    const s = n(F, 'marketShare', p), s0 = FP ? n(FP, 'marketShare', p) : s;
    return `<div class="sbar">${ill(PIMG[p - 1], 'sbimg')}<span>${t('product')} ${PN[p - 1]}</span>
      <div class="track"><div class="fill" style="width:${Math.max(0, Math.min(100, s))}%"></div><div class="fair" style="left:${fair}%" title="${L('gleicher Anteil', 'equal share')}"></div></div>
      <b>${fmt(s, 1)} %</b><small>${first || !FP ? '' : signed(s - s0, 1)}</small></div>`;
  }).join('');
  const st = X.story(g, U);
  return `<section class="result card ${bk ? 'bad' : ''}">
      <div class="rtext"><p class="kicker">${t('review')}</p><h1>${bk ? t('bankrupt') : first ? t('start0') : t('resultOf', g.period - 1)}</h1><p>${sent}</p>
</div>
      ${ill(imgName, 'rimg')}
    </section>
    <div class="kpis">
      ${kpi(t(ni < 0 ? 'netLoss' : 'netProfit'), money(ni), d(ni, P ? n(P, 'netIncome') : null), ni < 0 ? 'bad' : 'good')}
      ${kpi(t('revenue'), money(rev_), FP ? d(rev_, n(FP, 'revenue')) : '')}
      ${kpi(t('cash'), money(cash), d(cash, P ? n(P, 'cash') : null), cash < 0 ? 'bad' : '')}
      ${kpi(t('staff'), fmt(hc), d(hc, P ? n(P, 'headCountTotal') : null, false))}
    </div>
    <div class="two">
      <section class="card"><h2>${t('whatChanged')}</h2>${first ? `<p class="hint">${L('Nach Ihrer ersten Periode steht hier, was sich geändert hat und warum.', 'After your first period, this shows what changed and why.')}</p>` : ''}
        <ul class="story-list">${(first ? st.slice(0, 3) : st).map(s => `<li class="${s.tone}">${esc(lang === 'de' ? s.de : s.en)}</li>`).join('')}</ul></section>
      <section class="card"><h2>${t('share')}</h2><div class="sbars">${shares}</div>
        <h2 class="mt">${t('netIncome')} · ${L('Verlauf', 'history')}</h2>${spark(hist.slice(1).map(r => n(r, 'netIncome')))}</section>
    </div>
    <section class="card"><h2>${t('market')}</h2>
      <div class="tablewrap"><table class="list mkt"><tr><th></th>${PN.map(p => `<th class="n">${t('share')} ${p}</th>`).join('')}<th class="n">${t('revenue')}</th><th class="n">${t('netIncome')}</th></tr>${others.join('')}</table></div></section>
    <details class="more orig" data-det="orig" ${openDetails.has('orig') ? 'open' : ''}><summary>${t('original')} (${t('period')} ${g.period - 1})</summary>${reportHtml(g.report(U))}</details>
    ${stepNav()}`;
}

// ------------------------------------------------------------------ area pages
const AREA_IMG: { [a in Area]: string } = { sales: 'absatz', production: 'produktion', personnel: 'personal', finance: 'finanzen' };
function areaHead(a: Area, ws: X.Warning[]) {
  const g = game!, c = X.ctx(g, U, alt), C = c.C, F = c.fin;
  let figs = '', assess = '';
  if (a === 'sales') {
    const shares = [1, 2, 3].map(p => n(F, 'marketShare', p));
    const soldOut = [1, 2, 3].filter(p => n(C, 'realisedSales', p) > 0 && n(C, 'productStock', p) <= Math.max(0.03 * n(C, 'realisedSales', p), 150));
    const slow = [1, 2, 3].filter(p => { const s = n(C, 'realisedSales', p), st = n(C, 'productStock', p); return s + st > 0 && s / (s + st) < 0.6; });
    figs = kpi(t('revenue'), money(n(F, 'revenue'))) + kpi(L('Ø Marktanteil', 'Avg. market share'), fmt((shares[0] + shares[1] + shares[2]) / 3, 1) + ' %') + kpi(t('image'), fmt(n(C, 'image')), '-100 … 100');
    assess = soldOut.length ? L(`Produkt ${soldOut.map(p => PN[p - 1]).join(', ')} war ausverkauft: Dort ist Spielraum bei Preis oder Menge.`, `Product ${soldOut.map(p => PN[p - 1]).join(', ')} sold out: there is room in price or quantity.`)
      : slow.length ? L(`Bei Produkt ${slow.map(p => PN[p - 1]).join(', ')} bleibt Ware liegen: Preis, Menge oder Marketing prüfen.`, `Product ${slow.map(p => PN[p - 1]).join(', ')} is left on the shelf: check price, quantity or marketing.`)
      : L('Der Absatz ist im Gleichgewicht.', 'Sales are in balance.');
  } else if (a === 'production') {
    const f = X.productionFacts(c);
    const util = Math.max(0, ...f.need.map((x, i) => (f.cap[i] > 0 ? x / f.cap[i] : 0)));
    const mach = [1, 2, 3, 4].reduce((s, tt) => s + n(C, 'machineCount', tt), 0);
    figs = kpi(t('machines'), fmt(mach)) + kpi(L('Auslastung (Plan)', 'Utilisation (plan)'), fmt(util * 100) + ' %') + kpi(L('Produktion (Plan)', 'Production (plan)'), fmt(f.plan.reduce((s, x) => s + x, 0)), L('Stück', 'units'));
    const lim = f.feasible.some((x, i) => x < f.plan[i] - 0.5);
    assess = lim ? L('Der Plan ist so nicht ganz herstellbar: Engpass bei Maschinen, Personal oder Rohstoffen.', 'The plan cannot be made in full: bottleneck in machines, staff or raw materials.')
      : L(`Die Maschinen sind mit diesem Plan zu ${fmt(util * 100)} % ausgelastet.`, `The machines are ${fmt(util * 100)} % utilised with this plan.`);
  } else if (a === 'personnel') {
    const pf = X.personnelFacts(c);
    figs = kpi(t('staff'), fmt(pf.list.length)) + kpi(t('coverage'), fmt(Math.min(100, pf.coverage * 100)) + ' %') + kpi(t('culture'), fmt(pf.culture, 2), `${t('avgLg')} ${fmt(pf.lg)} %`);
    assess = pf.coverage < 0.98 ? L(`Der Produktionsplan ist zu ${fmt(pf.coverage * 100)} % mit Personal gedeckt.`, `The production plan is ${fmt(pf.coverage * 100)} % staffed.`)
      : L('Das Personal reicht für den Produktionsplan.', 'The staff is enough for the production plan.');
  } else {
    const cp = X.cashPlan(c);
    figs = kpi(t('cash'), money(n(C, 'cash'))) + kpi(t('headroom'), money(cp.headroom)) + kpi(t('cashEnd'), money(cp.end), '', cp.end < 0 ? 'bad' : cp.end < cp.buffer ? 'warn' : 'good');
    assess = cp.end < 0 ? L('Die Kasse reicht voraussichtlich nicht: Kredit aufnehmen oder Ausgaben senken.', 'Cash is likely to run short: take a loan or spend less.')
      : cp.end > cp.buffer * 2.5 ? L('Es bleibt voraussichtlich viel Geld in der Kasse: Eine Anlage bringt Zinsen.', 'A lot of cash is likely to be left: a deposit earns interest.')
      : L('Die Kasse reicht voraussichtlich.', 'Cash is likely to be enough.');
  }
  return `<section class="ahead card">
      <div class="atext"><p class="kicker">${t('stepOf', STEPS.indexOf(a) + 1)}</p><h1>${t(a)}</h1><p class="assess">${assess}</p></div>
      ${ill(AREA_IMG[a], 'aimg')}
      <div class="kpis mini">${figs}</div>
    </section>
    <section class="card lightcard" aria-label="${L('Hinweise', 'Notes')}">${lights(ws, a)}</section>`;
}
function helpersBar(a: Area) {
  return `<div class="helpers">
    <button id="balance" data-area="${a}" ${mode === 'watch' ? 'disabled' : ''}>${ICON.scale}<span>${t('bal_' + a)}</span></button>
    <button id="propose" data-area="${a}" ${mode === 'watch' ? 'disabled' : ''}>${ICON.spark}<span>${t('proposal')}</span></button>
    ${undoSnap && undoSnap.area === a ? `<button id="undo">${ICON.undo}<span>${t('undo')}: ${esc(undoSnap.what)}</span></button>` : ''}
  </div>
  ${changes && changes.area === a ? `<div class="flash ok" role="status"><b>${esc(changes.title)}</b>${changes.list.length ? `<ul>${changes.list.map(x => `<li>${esc(lang === 'de' ? x.de : x.en)}</li>`).join('')}</ul>` : ` ${t('nothingToChange')}`}</div>` : ''}
  ${proposalPanel(a)}`;
}
function proposalPanel(a: Area) {
  if (!proposal || proposal.area !== a || proposal.pr.period !== game!.period || proposal.pr.alt !== alt) return '';
  const pr = proposal.pr, A = game!.alternative(U, alt), B = pr.rec;
  const rows: [string, string, string][] = [];
  const add = (lab: string, a1: number, b1: number, d = 0, f = (v: number) => fmt(v, d)) => rows.push([lab, f(a1), f(b1)]);
  if (a === 'sales') {
    for (const p of [1, 2, 3]) {
      add(`${PN[p - 1]}: ${t('priceL')}`, n(A, 'price', p), n(B, 'price', p), 2);
      add(`${PN[p - 1]}: ${t('plannedSalesL')}`, n(A, 'plannedSales', p), n(B, 'plannedSales', p));
      const mk = (r: Rec) => n(r, 'advertisingBudget', p) + n(r, 'distributionBudget', p) + n(r, 'productPolicyBudget', p);
      add(`${PN[p - 1]}: ${t('marketingTotal')}`, mk(A), mk(B), 0, money);
    }
    if (pr.mafo) rows.push([t('marketResearch'), L('nein', 'no'), L('kaufen', 'buy')]);
  } else if (a === 'production') {
    for (const p of [1, 2, 3]) add(`${PN[p - 1]}: ${label('company', 'plannedProduction')}`, n(A, 'plannedProduction', p), n(B, 'plannedProduction', p));
    add(t('maintenance'), n(A, 'maintenanceRate'), n(B, 'maintenanceRate'), 0, v => fmt(v) + ' %');
    for (const k of [1, 2, 3, 4]) add(`${t('raw')} ${k}`, n(A, 'rawMaterialOrder', k), n(B, 'rawMaterialOrder', k));
    for (const tt of [1, 2, 3, 4]) add(`${t('machineType')} ${tt}`, n(A, 'machinesOrdered', tt), n(B, 'machinesOrdered', tt));
    for (const q of [1, 2, 3]) add(`${t('quality')} ${q}`, n(A, 'bsPurchase', q), n(B, 'bsPurchase', q));
    for (const p of [1, 2, 3]) add(`${PN[p - 1]}: ${t('merchandise')}`, n(A, 'merchandisePurchase', p), n(B, 'merchandisePurchase', p));
  } else if (a === 'finance') {
    for (const id of ['newMediumTermCredit', 'newLongTermCredit', 'newOvernightDeposit', 'newLongTermDeposit']) add(label('company', id), n(A, id), n(B, id), 0, money);
    add(label('company', 'immediatePaymentShare'), n(A, 'immediatePaymentShare'), n(B, 'immediatePaymentShare'), 0, v => fmt(v * 100) + ' %');
    add(label('company', 'debtorDiscountRate'), n(A, 'debtorDiscountRate'), n(B, 'debtorDiscountRate'), 0, v => fmt(v * 100) + ' %');
  } else {
    const names: { [k: string]: [string, string] } = { staff: ['Mitarbeiter', 'Employees'], requests: ['angeforderte Personen', 'persons requested'], training: ['im Inhouse-Training', 'in in-house training'],
      qualification: ['in Qualifizierung', 'in an upskilling course'], dismissal: ['Entlassungen', 'dismissals'], overtime: ['mit Überstunden', 'with overtime'] };
    for (const r of X.personnelSummary(game!, U, alt, pr)) add(L(...names[r.key]), r.now, r.then);
  }
  const why = X.reasons(pr, a).map(s => (lang === 'de' ? X.logDe(s) : s));
  return `<section class="card proposal" aria-live="polite"><h2>${t('proposal')}</h2><p class="hint">${t('proposalNote')}</p>
    <div class="tablewrap"><table class="list cmp"><tr><th></th><th class="n">${t('current')}</th><th class="n">${t('proposed')}</th></tr>
      ${rows.map(([l, x, y]) => `<tr class="${x !== y ? 'chg' : ''}"><th>${esc(l)}</th><td class="n">${x}</td><td class="n"><b>${y}</b></td></tr>`).join('')}</table></div>
    ${why.length ? `<h3>${t('why')}</h3><ul class="reasons">${why.map(s => `<li>${esc(s)}</li>`).join('')}</ul>` : ''}
    <div class="actions"><button class="primary" id="take" data-area="${a}">${t('takeProposal')}</button><button id="drop">${t('discard')}</button></div></section>`;
}
function lockedView(a: Area, ws: X.Warning[]) {
  return `${areaHead(a, ws)}<section class="card locked">${ICON.lock}<div><h2 class="h">${t('lockedT', unlockPeriod(a))}</h2><p>${t('lockedP')}</p>
    <div class="actions"><button class="primary" id="unlock" data-area="${a}">${t('unlockNow')}</button><button id="einstieg-off">${t('einstiegOff')}</button></div></div></section>${stepNav()}`;
}
function areaView(a: Area, ws: X.Warning[]) {
  if (isLocked(a)) return lockedView(a, ws);
  const inner = a === 'sales' ? salesLevers(ws) : a === 'production' ? productionLevers(ws) : a === 'personnel' ? personnelLevers() : financeLevers();
  const det = a === 'sales' ? salesDetails() : a === 'production' ? productionDetails() : a === 'personnel' ? personnelDetails() : financeDetails();
  return `${areaHead(a, ws)}${altBar()}${helpersBar(a)}
    <h2 class="sect">${t('levers')}</h2>${inner}${details(a, det)}${stepNav()}`;
}
const wf = (ws: X.Warning[], key: string) => ws.filter(w => w.field === key).map(w => esc(lang === 'de' ? w.de : w.en)).join(' ');

// ---- Absatz
function salesLevers(ws: X.Warning[]) {
  const g = game!, A = g.alternative(U, alt), C = g.company(U), env = g.environment();
  const r26 = rules() >= 2026;
  const cards = [1, 2, 3].map(p => {
    const stock = n(C, 'productStock', p), sold = n(C, 'realisedSales', p);
    const avail = stock + n(A, 'plannedProduction', p) + n(A, 'merchandisePurchase', p);
    const budgets = [n(A, 'advertisingBudget', p), n(A, 'distributionBudget', p), n(A, 'productPolicyBudget', p)];
    const lastB = [n(C, 'advertisingBudget', p), n(C, 'distributionBudget', p), n(C, 'productPolicyBudget', p)];
    const total = budgets[0] + budgets[1] + budgets[2], lastT = lastB[0] + lastB[1] + lastB[2];
    const maxT = r26 ? 6000000 : 900000;
    const pr0 = n(C, 'price', p), proh = n(env, 'prohibitivePrice', p);
    return `<section class="card pcard">
      <header class="ph">${ill(PIMG[p - 1], 'pimg')}<div><h3>${t('product')} ${PN[p - 1]}</h3>
        <small>${t('soldLast')}: ${fmt(sold)} · ${t('stock')}: ${fmt(stock)}</small></div>
        ${donut(budgets, { size: 64, label: t('mixNote') })}</header>
      ${decLever('price', p, { label: t('priceL'), min: Math.max(1, Math.floor(pr0 * 0.6)), max: Math.max(pr0 * 1.5, 10), step: 0.5, digits: 2, unit: 'DM', help: 'price',
        note: proh > 0 ? L(`Höchstpreis des Marktes ${fmt(proh, 2)} DM`, `Market maximum price ${fmt(proh, 2)} DM`) : '' })}
      ${decLever('plannedSales', p, { label: t('plannedSalesL'), min: 0, max: Math.max(avail * 1.2, sold * 1.5, 1000), step: 100, help: 'price',
        note: `${fmt(avail)} ${t('available')} (${L('Lager, Produktion, Handelsware', 'stock, production, merchandise')})`, warn: wf(ws, `plannedSales-${p}`) || wf(ws, `price-${p}`) })}
      ${lever({ id: `mk-${p}`, label: t('marketingTotal'), value: total, last: lastT, min: 0, max: Math.min(maxT, Math.max(lastT * 2, 300000)), step: 5000, unit: 'DM',
        attrs: `data-lv="mkt" data-idx="${p}"`, help: 'communication', hardMax: maxT,
        note: `<span class="legend">${[t('communication'), t('distribution'), t('productPolicy')].map((x, i) => `<i class="sw s${i + 1}"></i>${x} ${fmt(budgets[i] / 1000)}`).join(' ')} TDM</span>` })}
    </section>`;
  }).join('');
  return `<div class="pcards">${cards}</div>${mafoCard()}`;
}
function mafoCard() {
  const A = game!.alternative(U, alt);
  const bought = n(A, 'marketResearchBought') !== 0;
  const price = n(game!.environment(), 'marketResearchPrice');
  return `<section class="card mafo">${ill('marktforschung', 'mfimg')}<div class="mfin"><h2>${t('marketResearch')} ${info('marketResearch')}</h2>
    ${bought ? `<p>${t('mafoBought')}</p>${mafoTable()}` : `<p class="hint">${t('mafoWhat')}</p>${mafoAsk
      ? `<div class="confirm"><button class="primary" id="mafo-yes">${t('confirmMafo')} ${money(price)}</button><button id="mafo-no">${t('cancel')}</button></div>`
      : `<button id="mafo" ${mode === 'watch' ? 'disabled' : ''}>${t('buyMafo')} (${money(price)})</button>`}`}</div></section>`;
}
function mafoTable() {
  const g = game!; const rows = [];
  for (let v = 1; v <= g.companies; v++) {
    const c = g.company(v), f = g.fin(v);
    rows.push(`<tr class="${v === U ? 'me' : ''}"><th><span class="co">${emblem(v)}<span>${esc(g.companyName(v))}</span></span></th>${[1, 2, 3].map(p => `<td class="n">${fmt(n(c, 'price', p), 2)}</td><td class="n">${fmt(n(f, 'marketShare', p), 1)} %</td>`).join('')}
      <td class="n">${money([1, 2, 3].reduce((a, p) => a + n(c, 'advertisingBudget', p), 0))}</td></tr>`);
  }
  return `<div class="tablewrap"><table class="list"><tr><th></th>${PN.map(p => `<th class="n">${label('company', 'price')} ${p}</th><th class="n">${t('share')} ${p}</th>`).join('')}<th class="n">${label('company', 'advertisingBudget')}</th></tr>${rows.join('')}</table></div>`;
}
function policyBlock(titleKey: string, helpKey: string, budget: string, shares: string[]) {
  const A = game!.alternative(U, alt);
  const maxB = Math.max(1, ...[1, 2, 3].map(p => n(A, budget, p)));
  const pies = [1, 2, 3].map(p => `<figure class="pie">${donut(shares.map(s => n(A, s, p)), { size: 84, scale: Math.sqrt(n(A, budget, p) / maxB), label: `${PN[p - 1]}` })}
    <figcaption>${PN[p - 1]} · ${fmt(n(A, budget, p) / 1000)} TDM</figcaption></figure>`).join('');
  const legend = shares.map((s, i) => `<i class="sw s${i + 1}"></i>${esc(label('company', s).replace(/^Anteil /, ''))}`).join(' ');
  return `<section class="card"><h2>${t(titleKey)} ${info(helpKey)}</h2><div class="polgrid">${grid([budget, ...shares], [1, 2, 3], pcol)}
    <div class="pies">${pies}<p class="legend">${legend}</p></div></div></section>`;
}
function salesDetails() {
  const C = game!.company(U);
  return `<section class="card"><h2>${t('pricing')} ${info('price')}</h2>${grid(['price', 'plannedSales'], [1, 2, 3], pcol, {
      context: [[t('soldLast'), p => fmt(n(C, 'realisedSales', p))], [t('stock'), p => fmt(n(C, 'productStock', p))]] })}</section>
    ${policyBlock('communication', 'communication', 'advertisingBudget', ['advertisingShare', 'salesPromotionShare', 'directMailShare'])}
    ${policyBlock('distribution', 'distribution', 'distributionBudget', ['logisticsShare', 'warehouseShare', 'travellingSalesShare'])}
    ${policyBlock('productPolicy', 'productPolicy', 'productPolicyBudget', ['innovationShare', 'variationShare', 'serviceShare'])}`;
}

// ---- Produktion
function productionLevers(ws: X.Warning[]) {
  const g = game!, c = X.ctx(g, U, alt), C = c.C, A = c.A, f = X.productionFacts(c);
  const bars = [1, 2, 3, 4].map(tt => {
    const cap = f.cap[tt - 1] || 1, need = f.need[tt - 1], use = f.usable[tt - 1], sl = f.staffLimit[tt - 1];
    const over = need > use + 0.5 || need > sl * 1.005;
    const pct = (x: number) => Math.max(0, Math.min(100, (x / Math.max(cap, need, 1)) * 100));
    return `<div class="cbar ${over ? 'over' : ''}"><span>${t('machineType')} ${tt}</span>
      <div class="track"><div class="fill" style="width:${pct(need)}%"></div><div class="mark m1" style="left:${pct(use)}%" title="${t('usable')}"></div><div class="mark m2" style="left:${pct(Math.min(sl, cap * 1.5))}%" title="${t('staffLimit')}"></div></div>
      <b>${fmt(cap > 1 ? need / cap * 100 : 0)} %</b></div>`;
  }).join('');
  const prodCards = [1, 2, 3].map(p => `<div class="prow">${ill(PIMG[p - 1], 'pimg sm')}${decLever('plannedProduction', p, {
    label: `${t('product')} ${PN[p - 1]}`, min: 0, max: Math.max(n(A, 'plannedProduction', p) * 1.6, n(C, 'realisedSales', p) * 1.5, 5000), step: 500, help: 'production',
    note: `${t('soldLast')} ${fmt(n(C, 'realisedSales', p))} · ${t('stock')} ${fmt(n(C, 'productStock', p))} · ${L('Absatzplan', 'sales plan')} ${fmt(n(A, 'plannedSales', p))}`,
    warn: f.feasible[p - 1] < f.plan[p - 1] - 0.5 ? L(`Herstellbar sind nur etwa ${fmt(f.feasible[p - 1])}.`, `Only about ${fmt(f.feasible[p - 1])} can be made.`) : '' })}</div>`).join('');
  const rawW = (k: number) => wf(ws, `rawMaterialOrder-${k}`);
  const ending = (tt: number) => X.machines(C, tt).filter(m => m.rem <= 1).length;
  const flagged = (tt: number) => X.machines(C, tt).filter(m => n(A, 'machineScrapFlag', tt, m.slot) === 1 && n(A, 'machineRemainingLife', tt, m.slot) !== 0).length;
  const free = (tt: number) => X.freeSlots(C, A, tt);
  return `<div class="two">
    <section class="card"><h2>${t('plan')} ${info('production')}</h2>${prodCards}
      ${decLever('maintenanceRate', null, { label: t('maintenance'), min: 50, max: 100, step: 1, unit: '%', help: 'production',
        note: L('Begrenzt die nutzbare Kapazität. Etwas über der höchsten Auslastung wählen.', 'Limits the usable capacity. Choose a little above the highest utilisation.') })}
      <h3>${t('capacityUse')}</h3><div class="cbars">${bars}</div>
      <p class="legend"><i class="sw fillc"></i>${t('need')} <i class="mk m1"></i>${t('usable')} <i class="mk m2"></i>${t('staffLimit')}</p></section>
    <div class="stack">
    <section class="card"><h2>${t('ordersRaw')} ${info('rawMaterials')}</h2><p class="hint">${t('rawHint')}</p>
      ${[1, 2, 3, 4].map(k => decLever('rawMaterialOrder', k, { label: `${t('raw')} ${k}`, min: 0, max: Math.max(n(A, 'rawMaterialOrder', k) * 2, 20000), step: 500, compact: false,
        note: `${t('onHand')} ${fmt(f.rawAvail[k - 1])} · ${t('need')} ${fmt(Math.round(f.rawNeed[k - 1]))}`, warn: rawW(k) })).join('')}</section>
    <section class="card"><h2>${t('ordersMach')} ${info('machines')}</h2><p class="hint">${t('machHint')}</p>
      ${[1, 2, 3, 4].map(tt => decLever('machinesOrdered', tt, { label: `${t('machineType')} ${tt}`, min: 0, max: free(tt), step: 1, compact: true,
        note: `${t('inUse')} ${fmt(n(C, 'machineCount', tt))}${ending(tt) ? ` · ${ending(tt)} ${t('ending')}` : ''}${flagged(tt) ? ` · ${flagged(tt)} ${t('scrapN')}` : ''} · ${money(n(game!.environment(), 'newMachinePrice', tt))}` })).join('')}
      ${machinePark(C, A)}</section>
    </div></div>`;
}
/** Maschinen-Verschrottung (menu 803): one row per machine of the state after the last period, the flag of the
 *  edited alternative; a machine whose remaining life in the alternative is 0 leaves anyway (no toggle) */
function machinePark(C: Rec, A: Rec) {
  const env = game!.environment();
  const rows = [1, 2, 3, 4].flatMap(tt => X.machines(C, tt).map(m => {
    const gone = n(A, 'machineRemainingLife', tt, m.slot) === 0, on = !gone && n(A, 'machineScrapFlag', tt, m.slot) === 1;
    const cap = m.rem === m.total ? `<span class="hint">${t('notYet')}</span>` : fmt(n(C, 'machineCapacity', tt, m.slot));
    const box = gone ? `<span class="hint">${t('leaves')}</span>` : `<input type="checkbox" data-scrap="${tt},${m.slot}" ${on ? 'checked' : ''} aria-label="${t('scrap')} ${tt}.${m.slot}">`;
    return `<tr${on ? ' class="chg"' : ''}><td>${box}</td><th>${tt}.${m.slot}</th><td class="n">${money(n(C, 'machineBookValue', tt, m.slot))}</td>
      <td class="n">${fmt(m.rem)} (${fmt(m.total)})</td><td class="n">${cap}</td><td class="n">${money(n(C, 'machinePurchasePrice', tt, m.slot))}</td></tr>`;
  })).join('');
  const costs = [1, 2, 3, 4].map(tt => `${t('machineType')} ${tt}: ${money(n(env, 'scrapCostPerMachine', tt))}`).join(' · ');
  return `<details class="more" data-det="park" ${openDetails.has('park') ? 'open' : ''}><summary>${t('park')}</summary><div class="more-in">
    <p class="hint">${t('scrapHint')} ${label('environment', 'scrapCostPerMachine')}: ${costs}.</p>
    <div class="tablewrap"><table class="list cmp"><tr><th>${t('scrap')}</th><th>${L('Maschine', 'Machine')}</th><th class="n">${t('bookValue')}</th><th class="n">${t('remLife')}</th><th class="n">${t('capacity')}</th><th class="n">${t('purchase')}</th></tr>${rows}</table></div></div></details>`;
}
function productionDetails() {
  const C = game!.company(U);
  return `<section class="card"><h2>${t('rawMaterials')} ${info('rawMaterials')}</h2>${grid(['rawMaterialOrder', 'rawMaterialPriceOffer'], [1, 2, 3, 4], k => `${t('raw')} ${k}`, {
      context: [[t('stock'), k => fmt(n(C, 'rawMaterialStock', k))]] })}</section>
    <section class="card"><h2>${t('plan')} ${info('production')}</h2>${grid(['plannedProduction'], [1, 2, 3], pcol, {
      context: [[t('stock'), p => fmt(n(C, 'productStock', p))], [t('soldLast'), p => fmt(n(C, 'realisedSales', p))]] })}
      <div class="singles">${single('maintenanceRate')}
        <label class="single"><span>${label('company', 'productionPreference')}</span><input id="d-pref" data-pref="1" maxlength="3" value="${[1, 2, 3].map(r => game!.alternative(U, alt).get('productionPreference', r)).join('')}"></label></div></section>
    <section class="card"><h2>${t('operating')} ${info('operating')}</h2>${grid(['bsPurchase'], [1, 2, 3], q => `${t('quality')} ${q}`, {
      context: [[t('stock'), q => fmt(n(C, 'bsStock', q))]] })}</section>
    <section class="card"><h2>${t('merchandise')} ${info('merchandise')}</h2>${grid(['merchandisePurchase'], [1, 2, 3], pcol)}</section>
    <section class="card"><h2>${t('machines')} ${info('machines')}</h2>${grid(['machinesOrdered'], [1, 2, 3, 4], tt => `${t('machineType')} ${tt}`, {
      context: [[t('inUse'), tt => fmt(n(C, 'machineCount', tt))]] })}</section>`;
}

// ---- Personal
function personnelLevers() {
  const g = game!, c = X.ctx(g, U, alt), pf = X.personnelFacts(c);
  const counts = X.requestCounts(g, U);
  const covBars = pf.cov.map((x, i) => {
    const pc = x.req > 0 ? Math.min(1, x.have / x.req) : 1;
    return `<div class="cbar ${pc < 0.98 ? 'over' : ''}"><span>${staff.QUAL_CODES[i]}</span><div class="track"><div class="fill teal" style="width:${pc * 100}%"></div></div><b>${fmt(pc * 100)} %</b></div>`;
  }).join('') + `<div class="cbar ${pf.adminCoverage < 0.9 ? 'over' : ''}"><span>b0-b4</span><div class="track"><div class="fill teal" style="width:${Math.min(1, pf.adminCoverage) * 100}%"></div></div><b>${fmt(Math.min(1, pf.adminCoverage) * 100)} %</b></div>`;
  const QN = L('Hilfsarbeiter,Facharbeiter,Facharbeiter,Facharbeiter,Facharbeiter,Lehrling,Schreibkraft,Sachbearbeiter,Trainee,Abteilungsleiter,Geschäftsführer',
    'labourer,skilled worker,skilled worker,skilled worker,skilled worker,apprentice,typist,clerk,trainee,head of department,managing director').split(',');
  const reqLever = (q: number) => lever({ id: `rq-${q}`, label: `${staff.QUAL_CODES[q]} <small>${QN[q]}</small>`, value: counts[q], last: 0, min: 0, max: 30, step: 1, compact: true,
    attrs: `data-lv="req" data-q="${q}"`, hardMax: 99, noDelta: true, title: QN[q] });
  const reqCost = pf.reqs.reduce((a, r) => a + r.cost.cost, 0);
  const apps = pf.apps, hired = apps.filter(a => a.hire || a.hired).length, open = apps.filter(a => !a.hire && !a.hired && !a.blocked).length;
  return `<div class="two">
    <section class="card"><h2>${t('coverage')} ${info('qualifications')}</h2><div class="cbars">${covBars}</div>
      <p class="hint">${L('Verfügbare Personalminuten gegen den Bedarf des Produktionsplans, je Qualifikationsstufe; dazu Verwaltung und Vertrieb.', 'Available staff minutes against what the production plan needs, per qualification level; plus administration and sales.')}</p>
      <h3>${t('appsL')} ${info('requests')}</h3>
      ${apps.length ? `<p>${fmt(apps.length)} ${t('applicants')} · ${fmt(hired)} ${t('hiredN')}</p>
        <div class="actions"><button id="hire-all" ${open && mode !== 'watch' ? '' : 'disabled'}>${t('hireAll')} (${fmt(open)})</button><button class="link" data-open="personnel">${L('einzeln auswählen', 'choose one by one')}</button></div>`
        : `<p class="hint">${t('noApplicants')}</p>`}
      ${lever({ id: 'tr', label: t('trainL'), value: pf.training.length, last: 0, min: 0, max: Math.max(10, Math.ceil(pf.list.length * 0.06)), step: 1, compact: true, attrs: 'data-lv="train"', help: 'training', note: t('trainHint'), noDelta: true })}
    </section>
    <section class="card"><h2>${t('reqProd')} ${info('requests')}</h2><p class="hint">${t('reqHint')}</p>
      <div class="minis">${[0, 1, 2, 3, 4].map(reqLever).join('')}</div>
      <h2 class="mt">${t('reqAdmin')}</h2><div class="minis">${[5, 6, 7, 8, 9, 10].map(reqLever).join('')}</div>
      <p class="hint">${L('Kosten der Anforderungen', 'Cost of the requests')}: <b>${money(reqCost)}</b> ${L('(fallen auch an, wenn sich niemand findet)', '(also due when nobody is found)')}</p></section>
  </div>`;
}
function personnelDetails() {
  const g = game!;
  const list = staff.staffList(g, { u: U, alt });
  const shown = list.filter(p => staffFilter < 0 || p.q === staffFilter);
  const quals = hiring.QUALIFICATION_CODES;
  const reqs = hiring.listRequests(g, U);
  const apps = hiring.listApplicants(g, U).applicants;
  const KIND: { [k: string]: [string, string] } = { qualification: ['Qualifizierung', 'upskilling'], training: ['Fortbildung', 'training'], dismissal: ['Kündigung', 'notice given'],
    earlyRetirement: ['Frühpensionierung', 'early retirement'], retirement: ['Pensionierung', 'retirement'], reducedDeployment: ['Mindereinsatz', 'below-qualification deployment'], shortTime: ['Kurzarbeit', 'short-time work'] };
  const pend = (p: staff.PersonView) => p.pending.map(m => `<span class="tag">${KIND[m.kind] ? L(...KIND[m.kind]) : m.kind}${m.kind === 'dismissal' && m.leavePeriod ? ` ${L('bis', 'until')} ${t('period')} ${m.leavePeriod}` : ''}</span>`).join(' ');
  return `<section class="card"><h2>${t('staffList')} <small>${fmt(list.length)}</small> ${info('release')}</h2>
      <div class="toolbar">
        <select id="qf" aria-label="${t('qual')}"><option value="-1">${t('all')}</option>${quals.map((q, i) => `<option value="${i}" ${i === staffFilter ? 'selected' : ''}>${q}</option>`).join('')}</select>
        <span class="hint" id="selcount">${selected.size} ${t('marked')}</span>
        <button data-act="qualify">${t('qualify')}</button><button data-act="train">${t('train')}</button>
        <button data-act="dismiss">${t('dismiss')}</button><button data-act="retire">${t('retire')}</button><button data-act="reduce">${t('reduce')}</button>
        <button data-act="undo" title="${L('Maßnahmen dieser Periode bei den markierten Personen zurücknehmen', 'Withdraw this period\'s measures for the marked persons')}">${ICON.undo} ${L('Zurücknehmen', 'Withdraw')}</button>
        <span class="inline"><input id="pct" value="3" size="3" inputmode="decimal" aria-label="%"><button data-act="wage">${t('wagePct')}</button></span>
      </div>
      <div class="tablewrap tall"><table class="list staff"><tr><th><input type="checkbox" id="selall" aria-label="${t('all')}"></th><th>${t('name')}</th><th>${t('qual')}</th><th>${t('wage')}</th><th>${t('lg')}</th><th>${t('dept')}</th><th>${t('age')}</th><th>${t('measures')}</th></tr>
      ${shown.slice(0, 400).map(p => `<tr><td><input type="checkbox" data-sel="${p.idx}" ${selected.has(p.idx) ? 'checked' : ''} aria-label="${esc(p.name)}"></td><td>${esc(p.name)}</td><td>${p.qual}</td>
        <td class="n">${fmt(p.wage, p.salaried ? 0 : 2)} <small>${p.wageUnit}</small></td><td class="n">${fmt(p.lg, 1)}</td><td>${esc(p.positionLabel)}</td><td class="n">${p.age}</td><td>${pend(p)}</td></tr>`).join('')}</table></div>
    </section>
    <div class="two">
    <section class="card"><h2>${t('requests')} ${info('requests')}</h2>
      ${reqs.length ? `<div class="tablewrap"><table class="list"><tr><th>${t('qual')}</th><th>${t('count')}</th><th>${t('wage')}</th><th>${t('channel')}</th><th>${t('cost')}</th><th></th></tr>
        ${reqs.map(r => `<tr><td>${r.qcode}</td><td class="n">${r.count}</td><td class="n">${fmt(r.wage, 2)}</td><td>${[t('consultant'), t('advert'), t('office')][r.channel]}</td><td class="n">${money(r.cost.cost)}</td><td><button class="link" data-delreq="${r.index}">${t('delete')}</button></td></tr>`).join('')}</table></div>` : `<p class="hint">${t('noRequests')}</p>`}
      <form id="addreq" class="rowform">
        <select id="rq" aria-label="${t('qual')}">${quals.map((q, i) => `<option value="${i}">${q}</option>`).join('')}</select>
        <input id="rn" value="5" size="3" inputmode="numeric" aria-label="${t('count')}">
        <select id="rc" aria-label="${t('channel')}"><option value="0">${t('consultant')}</option><option value="1" selected>${t('advert')}</option><option value="2">${t('office')}</option></select>
        <button type="submit">${t('addRequest')}</button></form>
    </section>
    <section class="card"><h2>${t('applicants')}</h2>
      ${apps.length ? `<div class="tablewrap"><table class="list"><tr><th></th><th>${t('name')}</th><th>${t('qual')}</th><th>${t('wage')}</th><th>${t('lg')}</th><th>${t('age')}</th></tr>
        ${apps.map(a => `<tr><td><input type="checkbox" data-hire="${a.index}" ${a.hire || a.hired ? 'checked' : ''} ${a.blocked ? 'disabled' : ''} aria-label="${esc(a.name)}"></td><td>${esc(a.name)}</td><td>${a.qcode}</td><td class="n">${fmt(a.wage, 2)}</td><td class="n">${fmt(a.performanceLevel, 1)}</td><td class="n">${a.age}</td></tr>`).join('')}</table></div>
        <button id="hire">${t('hireMarked')}</button>` : `<p class="hint">${t('noApplicants')}</p>`}
    </section></div>`;
}

// ---- Finanzen
function financeLevers() {
  const g = game!, c = X.ctx(g, U, alt), cp = X.cashPlan(c), env = c.env;
  const range = Math.max(cp.buffer * 4, Math.abs(cp.end) * 1.5, 1);
  const pos = (v: number) => Math.max(0, Math.min(100, ((v + range * 0.25) / (range * 1.25)) * 100));
  const credMax = Math.min(9000000, Math.max(1000000, Math.ceil(cp.headroom * 0.8 / 100000) * 100000));
  const maxDisc = n(env, 'maxCashDiscount') || 0.04;
  return `<div class="two">
    <section class="card"><h2>${t('cashEnd')}</h2>
      <div class="cashbar"><div class="zero" style="left:${pos(0)}%"></div><div class="buf" style="left:${pos(cp.buffer)}%" title="${t('buffer')}"></div>
        <div class="val ${cp.end < 0 ? 'bad' : cp.end < cp.buffer ? 'warn' : 'good'}" style="left:${pos(cp.end)}%"></div></div>
      <p class="legend"><i class="mk m1"></i>0 DM <i class="mk mb"></i>${t('buffer')} ${money(cp.buffer)}</p>
      <p class="big ${cp.end < 0 ? 'bad' : ''}">${money(cp.end)}</p>
      <p class="hint">${L(`Grobe Schätzung aus Kasse, Forderungen, erwartetem Umsatz (${money(cp.revenue)}), Personal, Marketing, Einkäufen, Zinsen und Tilgungen. ${t('buffer')} ${money(cp.buffer)}.`, `Rough estimate from cash, receivables, expected revenue (${money(cp.revenue)}), personnel, marketing, purchases, interest and repayments. ${t('buffer')} ${money(cp.buffer)}.`)}</p>
      ${decLever('immediatePaymentShare', null, { label: t('supplierDisc'), min: 0, max: 1, step: 0.05, scale: 100, unit: '%', help: 'payment' })}
      ${decLever('debtorDiscountRate', null, { label: t('customerDisc'), min: 0, max: maxDisc, step: 0.01, scale: 100, unit: '%', help: 'payment' })}
    </section>
    <section class="card"><h2>${t('credits')} ${info('credits')}</h2>
      ${decLever('newMediumTermCredit', null, { label: t('newMedium'), min: 0, max: credMax, step: 100000, unit: 'DM', help: 'credits', note: `${t('headroom')} ${money(cp.headroom)}` })}
      ${decLever('newLongTermCredit', null, { label: t('newLong'), min: 0, max: credMax, step: 100000, unit: 'DM', help: 'credits' })}
      <h2 class="mt">${t('investments')} ${info('deposits')}</h2>
      ${decLever('newOvernightDeposit', null, { label: t('callDep'), min: 0, max: Math.min(9000000, Math.max(1000000, Math.ceil(Math.max(cp.end, 0) / 100000) * 100000)), step: 100000, unit: 'DM', help: 'deposits' })}
    </section></div>`;
}
function financeDetails() {
  const C = game!.company(U);
  return `<div class="kpis">${kpi(t('cash'), money(n(C, 'cash')))}${kpi(t('headroom'), money(n(C, 'creditHeadroom')))}
      ${kpi(label('company', 'longTermCredits'), money(n(C, 'longTermCredits')))}${kpi(label('company', 'mediumTermCredits'), money(n(C, 'mediumTermCredits')))}</div>
    <section class="card"><h2>${t('credits')} ${info('credits')}</h2><div class="singles">${single('newMediumTermCredit')}${single('newLongTermCredit')}</div></section>
    <section class="card"><h2>${t('investments')} ${info('deposits')}</h2><div class="singles">${single('newOvernightDeposit')}${single('newMediumTermDeposit')}${single('newLongTermDeposit')}${single('newSecurities')}</div></section>
    <section class="card"><h2>${t('payment')} ${info('payment')}</h2><div class="singles">${single('debtorDiscountRate')}${single('immediatePaymentShare')}</div></section>`;
}

// ------------------------------------------------------------------ step 6: preview and submit
function submitView(ws: X.Warning[]) {
  const g = game!, A = g.alternative(U, alt), C = g.company(U);
  const row = (l: string, a: number, b: number, f: (v: number) => string) => `<tr class="${Math.abs(a - b) > 1e-6 ? 'chg' : ''}"><th>${esc(l)}</th><td class="n">${f(b)}</td><td class="n"><b>${f(a)}</b></td></tr>`;
  const mk = (r: Rec, p: number) => n(r, 'advertisingBudget', p) + n(r, 'distributionBudget', p) + n(r, 'productPolicyBudget', p);
  const dec = [
    ...[1, 2, 3].map(p => row(`${PN[p - 1]}: ${t('priceL')}`, n(A, 'price', p), n(C, 'price', p), v => fmt(v, 2))),
    ...[1, 2, 3].map(p => row(`${PN[p - 1]}: ${t('marketingTotal')}`, mk(A, p), mk(C, p), money)),
    ...[1, 2, 3].map(p => row(`${PN[p - 1]}: ${label('company', 'plannedProduction')}`, n(A, 'plannedProduction', p), n(C, 'plannedProduction', p), v => fmt(v))),
    row(t('ordersMach'), [1, 2, 3, 4].reduce((s, tt) => s + n(A, 'machinesOrdered', tt), 0), [1, 2, 3, 4].reduce((s, tt) => s + n(C, 'machinesOrdered', tt), 0), v => fmt(v)),
    row(t('credits'), n(A, 'newMediumTermCredit') + n(A, 'newLongTermCredit'), n(C, 'newMediumTermCredit') + n(C, 'newLongTermCredit'), money),
  ].join('');
  const fresh = previewResult && previewResult.rev === rev && previewResult.alt === alt && previewResult.period === g.period;
  const keys: [string, (r: Rec) => number, (v: number) => string][] = [
    [t('netIncome'), r => n(r, 'netIncome'), money], [t('cash'), r => n(r, 'cash'), money],
    ...[1, 2, 3].map(p => [`${t('sales')} ${PN[p - 1]}`, (r: Rec) => n(r, 'realisedSales', p), (v: number) => fmt(v)] as [string, (r: Rec) => number, (v: number) => string]),
    [t('staff'), r => n(r, 'headCountTotal'), v => fmt(v)], [t('image'), r => n(r, 'image'), v => fmt(v)],
  ];
  const pv = previewResult;
  const tiles = fresh && pv ? `<div class="kpis">${keys.map(([l, f, fm]) => {
    const a = f(pv.now), b = f(pv.then), up = b > a;
    return kpi(l, fm(b), `${t('now')} ${fm(a)}`, Math.abs(b - a) < 1e-9 ? '' : up ? 'good' : 'bad').replace('class="kpi good"', 'class="kpi up"').replace('class="kpi bad"', 'class="kpi down"');
  }).join('')}</div>
    <details class="more" data-det="pvrep" ${openDetails.has('pvrep') ? 'open' : ''}><summary>${t('report')} (${t('preview')})</summary>${reportHtml(pv.report)}</details>` : `<p class="hint">${busy ? esc(busy) : t('previewStale')}</p>`;
  const chosen = g.haupt.get('chosenAlternative', U) as number;
  const finish = mode === 'solo'
    ? `<button class="primary big" id="close2" ${busy ? 'disabled' : ''}>${t('close')} ${ICON.arrowR}</button><p class="hint">${t('closeHint')}</p>`
    : mode === 'team' ? `<button class="primary big" id="submit2" ${sync && (sync.state === 'saving' || sync.state === 'conflict' || sync.state === 'stale' || sync.state === 'closed') ? 'disabled' : ''}>${sync?.submitted && sync.state === 'saved' ? t('submittedBtn') : t('submitDec')}</button><p class="hint">${t('submitHint')}</p>`
    : `<p class="hint">${t('watching')}</p>`;
  return `<section class="ahead card"><div class="atext"><p class="kicker">${t('stepOf', 6)}</p><h1>${t('submit')}</h1><p class="assess">${t('previewNote')} ${info('preview')}</p></div></section>
    ${altBar()}
    <div class="two">
      <section class="card"><h2>${t('yourDecisions')} <small>${t('alternative')} ${alt}</small></h2>
        <div class="tablewrap"><table class="list cmp"><tr><th></th><th class="n">${t('lastPeriod')}</th><th class="n">${t('alternative')} ${alt}</th></tr>${dec}</table></div></section>
      <section class="card"><h2>${t('warningsAll')}</h2>${lights(ws)}</section>
    </div>
    <section class="card pv"><h2>${t('preview')}: ${t('period')} ${g.period} <small>${t('alternative')} ${alt}</small></h2>${tiles}
      <p><button id="runprev" ${busy ? 'disabled' : ''}>${t('previewRun')}</button></p></section>
    <section class="card final">${alt !== chosen ? `<p class="flash">${L(`Gerechnet wird Alternative ${chosen}.`, `Alternative ${chosen} will be used.`)} <button class="link" id="choose">${t('useThis')}</button></p>` : ''}${finish}</section>
    ${stepNav()}`;
}
function reportHtml(text: string) {
  // the original's markup: ¥ toggles bold, Φ toggles emphasis
  let bold = false, em = false, out = '';
  for (const ch of text) {
    if (ch === '¥') { out += bold ? '</b>' : '<b>'; bold = !bold; continue; }
    if (ch === 'Φ') { out += em ? '</em>' : '<em>'; em = !em; continue; }
    if (ch === '\r') continue;
    out += esc(ch);
  }
  return `<div class="tablewrap"><pre class="report">${out}${bold ? '</b>' : ''}${em ? '</em>' : ''}</pre></div>`;
}

// ------------------------------------------------------------------ settings
function gameView() {
  const seg = (name: string, vals: [string, string][], cur: string) => `<div class="seg">${vals.map(([v, l]) => `<label><input type="radio" name="${name}" value="${v}" ${v === cur ? 'checked' : ''}><span>${l}</span></label>`).join('')}</div>`;
  const common = `<div class="field"><span>${t('language')}</span>${seg('glang', [['de', 'Deutsch'], ['en', 'English']], lang)}</div>
    <div class="field"><span>${t('theme')}</span>${seg('theme', [['auto', t('themeAuto')], ['light', t('themeLight')], ['dark', t('themeDark')]], prefs.theme ?? 'auto')}</div>`;
  const links = `<p class="actions"><button id="intro-show">${t('showIntro')}</button><button data-view="history">${ICON.book} ${t('history')}</button></p>`;
  if (mode !== 'solo') {
    const id = mode === 'team' ? sync!.api.id : master?.api.id ?? '';
    const md = teamSt?.mode ?? master?.st?.mode ?? 'moderated';
    return `<h1>${t('game')}</h1><section class="card">
      <p>${t('gameId')}: <b>${esc(id)}</b> · ${t('mode')}: <b>${t(md)}</b> · ${t('rules')}: <b>${rules()}</b> · ${t('teamOf')} ${U}</p>
      ${mode === 'team' ? `<form id="mp-rename" class="rowform"><label>${t('companyName')} <input id="mp-cname" maxlength="20" value="${esc(game!.companyName(U))}"></label><button type="submit">${t('rename')}</button></form>` : ''}
      ${common}
      ${mode === 'team' ? `<div class="field"><span>${t('role')}</span><div>${seg('role', [['all', t('roleAll')], ['sales', t('sales')], ['production', t('production')], ['personnel', t('personnel')], ['finance', t('finance')]], role())}<p class="hint">${t('roleHint')}</p></div></div>` : ''}
      ${links}
      <p>${mode === 'team' ? `<button id="mp-leave">${t('leave')}</button>` : `<button id="back-dash">${t('backDash')}</button>`}</p></section>`;
  }
  return `<h1>${t('game')}</h1><section class="card">
    <p>${t('rules')}: <b>${rules() === 2026 ? t('rules2026') : t('rules1997')}</b> <button class="link" data-view="history" data-anchor="regeln">${L('Was ist anders?', 'What is different?')}</button></p>
    <p class="hint">${t('opponents')} ${t('savedLocal')}</p>
    ${common}
    <div class="field"><span>${t('einstieg')}</span><div>${seg('einstieg', [['1', t('on')], ['0', t('off')]], prefs.einstieg?.on ? '1' : '0')}<p class="hint">${t('einstiegHint')}</p></div></div>
    ${links}
    <p><button id="restart">${t('restart')}</button></p></section>
    <section class="card"><h2>${t('opponentsT')}</h2><div class="opps">${[...Array(game!.companies).keys()].map(i => i + 1).filter(v => personality(v)).map(v =>
      `<div class="opp">${emblem(v, 'oppimg')}<b>${esc(game!.companyName(v))}</b><small>${t('styleL')}: ${t('p_' + personality(v))}</small></div>`).join('')}</div></section>`;
}

// ------------------------------------------------------------------ actions
function later(msg: string, fn: () => void) {
  busy = msg; render();
  setTimeout(() => { try { fn(); } catch (e) { flash = esc(String((e as Error).message ?? e)); } busy = ''; save(); render(); }, 30);
}
/** a decision changed: count the revision up, the undo of a helper no longer applies */
function changed() { rev++; undoSnap = null; changes = null; }
function setDecision(id: string, idx: number | null, raw: string, el: HTMLInputElement, scale = 1) {
  const valueRaw = parseAmount(raw) / scale;
  try {
    if (!Number.isFinite(valueRaw)) throw new Error(t('invalid'));
    if (idx === null) game!.setDecision(U, alt, id, valueRaw); else game!.setDecision(U, alt, id, valueRaw, idx);
    el.classList.remove('err'); el.title = t('saved'); changed(); save();
    return true;
  } catch (e) { el.classList.add('err'); el.title = (e as Error).message; flash = esc(`${label('company', id)}: ${(e as Error).message}`); return false; }
}
/** commit one lever or detail input */
function commit(el: HTMLInputElement) {
  const d = el.dataset, sc = Number(d.scale || 1);
  if (d.dec) { flash = ''; if (setDecision(d.dec, d.idx ? Number(d.idx) : null, el.value.trim(), el, sc)) renderSoon(); else render(); return; }
  const v = parseAmount(el.value.trim());
  if (!Number.isFinite(v)) { el.classList.add('err'); return; }
  try {
    if (d.lv === 'mkt') {
      const p = Number(d.idx), A = game!.alternative(U, alt), ids = ['advertisingBudget', 'distributionBudget', 'productPolicyBudget'];
      const cur = ids.map(id => n(A, id, p)), tot = cur.reduce((a, b) => a + b, 0);
      const env = game!.environment();
      const w = tot > 0 ? cur.map(x => x / tot) : (() => { const r = [n(env, 'advertisingWeight', p) + 20, n(env, 'distributionWeight', p) + 20, n(env, 'researchWeight', p) + 20]; const s = r[0] + r[1] + r[2]; return r.map(x => x / s); })();
      const maxEach = (decisionRange(field('company', 'advertisingBudget'), rules()) ?? [0, 2000000])[1];
      ids.forEach((id, i) => A.set(id, Math.min(maxEach, Math.max(0, Math.round(Math.max(0, v) * w[i] / 100) * 100)), p));
      game!.saveAlternative(U, alt, A);
    } else if (d.lv === 'req') X.setRequestCount(game!, U, Number(d.q), v);
    else if (d.lv === 'train') { const r = X.setTrainingCount(game!, U, alt, Math.max(0, Math.round(v))); if (r.blocked) flash = L(`${r.blocked} Personen konnten nicht geändert werden.`, `${r.blocked} persons could not be changed.`); }
    changed(); save(); renderSoon();
  } catch (e) { flash = esc(String((e as Error).message ?? e)); render(); }
}
function staffAct(act: string) {
  const g = game!, o = { u: U, alt }; const idxs = [...selected];
  if (!idxs.length) return;
  let r: staff.ActionResult;
  if (act === 'qualify') r = staff.qualify(g, o, idxs);
  else if (act === 'train') r = staff.train(g, o, idxs, 5);
  else if (act === 'dismiss') r = staff.dismiss(g, o, idxs);
  else if (act === 'retire') r = staff.earlyRetire(g, o, idxs);
  else if (act === 'reduce') r = staff.reduceDeployment(g, o, idxs);
  else if (act === 'undo') {
    // every measure of this period that can be withdrawn; resignations and measures of earlier periods stay
    const list = staff.staffList(g, o), UNDO = ['qualification', 'training', 'dismissal', 'earlyRetirement', 'reducedDeployment'] as const;
    let done = 0, kept = 0, msg = '';
    for (const i of idxs) for (const m of list.find(x => x.idx === i)?.pending ?? []) {
      const k = UNDO.find(x => x === m.kind); if (!k) continue;
      const res = staff.undoMeasure(g, o, [i], k).persons[0];
      if (res?.blocked) { kept++; msg ||= res.message ?? ''; } else if (res?.changed) done++;
    }
    flash = `${L('Zurückgenommen', 'Withdrawn')}: ${done}${kept ? `, ${kept} ${t('blocked')}${msg ? ' · ' + esc(msg) : ''}` : ''}`;
    selected.clear(); changed(); save(); render(); return;
  }
  else r = staff.changeWagesPercent(g, o, idxs, parseAmount(($('#pct') as HTMLInputElement).value) || 0);
  const blocked = r.persons.filter(p => p.blocked).length;
  flash = `${t(act === 'wage' ? 'wagePct' : act)}: ${r.persons.filter(p => p.changed).length} ✓${blocked ? `, ${blocked} ${t('blocked')}` : ''}${r.persons.find(p => p.message) ? ' · ' + esc(r.persons.find(p => p.message)!.message!) : ''}`;
  selected.clear(); changed(); save(); render();
}
function scrollToAnchor(id?: string) { if (id) try { document.getElementById(id)?.scrollIntoView({ block: 'start' }); } catch { /* ignore */ } }
function go(v: View) {
  view = v; flash = ''; mafoAsk = false; helpOpen = null; changes = null;
  if (v !== 'review') resultJust = false;
  render(); try { window.scrollTo({ top: 0 }); } catch { /* ignore */ }
  if (v === 'submit') ensurePreview();
  if (v === 'mail') void mailLoad(true);
}
/** step 6 computes the preview once per revision of the decisions */
function ensurePreview() {
  if (!game || busy) return;
  if (previewResult && previewResult.rev === rev && previewResult.alt === alt && previewResult.period === game.period) return;
  runPreview();
}
function runPreview() {
  const r0 = rev, a0 = alt;
  later(t('previewStale'), () => {
    const p = preview(game!, IMG, U, a0);
    previewResult = { period: p.period - 1, now: game!.company(U), then: p.company, report: p.report, rev: r0, alt: a0 };
  });
}
function closePeriod() {
  later(t('computing'), () => {
    hiring.switchAlternative(game!, U, alt, game!.haupt.get('chosenAlternative', U) as number);
    alt = game!.haupt.get('chosenAlternative', U) as number;
    const opp = settings(game!.fs).opponents ?? {};
    for (const [v, p] of Object.entries(opp)) decide(game!, Number(v), { personality: p as Personality, seed: game!.period * 101 + Number(v) * 7 });
    advancePeriod(game!); alt = 1; previewResult = null; proposal = null; undoSnap = null; changes = null; selected.clear(); rev++;
    flash = game!.lastGuarded ? t('guarded') : ''; view = 'review'; resultJust = true;
    try { window.scrollTo({ top: 0 }); } catch { /* ignore */ }
  });
}
function snapshot(area: Area, what: string) { undoSnap = { area, fs: cloneFSLocal(game!.fs), what }; }
function cloneFSLocal(fs: rt.VFS): rt.VFS { const out = new rt.VFS(); for (const d of fs.dirs.values()) if (d) out.mkdir(d); for (const [p, data] of fs.list()) out.writeFile(p, Uint8Array.from(data)); return out; }

document.addEventListener('click', ev => {
  const el = (ev.target as HTMLElement).closest('button, input[type=checkbox], summary') as HTMLElement | null;
  if (!el) return;
  if (el.tagName === 'SUMMARY') return;
  const d = el.dataset;
  if (mpClick(el)) return;
  if (d.help) { helpOpen = helpOpen === d.help ? null : d.help; render(); return; }
  if (el.id === 'help-close') { helpOpen = null; render(); return; }
  if (el.id === 'intro-next') { introStep = introStep >= 3 ? 0 : introStep + 1; if (!introStep) { prefs.introSeen = true; savePrefs(); } render(); return; }
  if (el.id === 'intro-skip') { introStep = 0; prefs.introSeen = true; savePrefs(); render(); return; }
  if (el.id === 'intro-show') { introStep = 1; render(); return; }
  if (d.view) { go(d.view as View); scrollToAnchor(d.anchor); return; }
  if (d.stab) { statsTab = d.stab as StatsTab; render(); return; }
  if (d.role) { setRole(d.role); render(); return; }
  if (d.open) { openDetails.add(d.open); render(); document.querySelector(`details[data-det="${d.open}"]`)?.scrollIntoView({ behavior: 'smooth', block: 'start' }); return; }
  if (d.alt) {
    const to = Number(d.alt);
    if (to !== alt) { hiring.switchAlternative(game!, U, alt, to); alt = to; selected.clear(); previewResult = null; proposal = null; undoSnap = null; changes = null; save(); render(); if (view === 'submit') ensurePreview(); }
    return;
  }
  if (d.stp) {
    const inp = document.getElementById(d.for!) as HTMLInputElement | null;
    if (!inp) return;
    const step = Number(inp.dataset.step || 1), cur = parseAmount(inp.value) || 0, dg = Number(inp.dataset.digits || 0);
    let v = cur + Number(d.stp) * step;
    const mn = inp.dataset.min !== '' ? Number(inp.dataset.min) : -Infinity, mx = inp.dataset.max ? Number(inp.dataset.max) : Infinity;
    v = Math.min(mx, Math.max(mn, v));
    inp.value = String(+v.toFixed(dg));
    commit(inp);
    return;
  }
  if (el.id === 'choose') { game!.chooseAlternative(U, alt); changed(); save(); render(); if (view === 'submit') ensurePreview(); return; }
  if (el.id === 'resume') { if (load()) { view = 'review'; render(); } return; }
  if (el.id === 'close' || el.id === 'close2') { closePeriod(); return; }
  if (el.id === 'submit2') { (document.getElementById('submit-dec') as HTMLElement | null)?.click(); return; }
  if (el.id === 'mafo') { mafoAsk = true; render(); return; }
  if (el.id === 'mafo-no') { mafoAsk = false; render(); return; }
  if (el.id === 'mafo-yes') { buyMarketResearch(game!, U); mafoAsk = false; changed(); save(); render(); return; }
  if (el.id === 'runprev') { runPreview(); return; }
  if (el.id === 'restart') { try { localStorage.removeItem(KEY); } catch { /* ignore */ } game = null; view = 'review'; render(); return; }
  if (el.id === 'unlock') { const e = prefs.einstieg; if (e) { e.unlocked = [...(e.unlocked ?? []), d.area as Area]; savePrefs(); } render(); return; }
  if (el.id === 'einstieg-off') { if (prefs.einstieg) prefs.einstieg.on = false; savePrefs(); render(); return; }
  if (el.id === 'balance') {
    const a = d.area as Area;
    const what = t('bal_' + a);
    later(t('balanceDone') + ' …', () => {
      snapshot(a, what);
      const c = X.ctx(game!, U, alt);
      const list = a === 'sales' ? X.balanceSales(c) : a === 'production' ? X.balanceProduction(c) : a === 'personnel' ? X.balancePersonnel(c) : X.balanceFinance(c);
      rev++; const keep = undoSnap; changes = { area: a, list, title: `${t('balanceDone')}: ${what}` }; undoSnap = keep;
    });
    return;
  }
  if (el.id === 'propose') {
    const a = d.area as Area;
    later(L('Vorschlag wird gerechnet …', 'Computing the proposal …'), () => { proposal = { pr: X.propose(game!, U, alt), area: a, rev }; changes = null; });
    return;
  }
  if (el.id === 'take' && proposal) {
    const a = d.area as Area, pr = proposal.pr;
    snapshot(a, t('proposal'));
    const keep = undoSnap;
    try { X.applyProposal(game!, U, alt, pr, a); rev++; changes = { area: a, list: [], title: t('proposalTaken') }; changes.list = []; }
    catch (e) { flash = esc(String((e as Error).message ?? e)); }
    undoSnap = keep; proposal = null; save(); render();
    return;
  }
  if (el.id === 'drop') { proposal = null; render(); return; }
  if (el.id === 'undo' && undoSnap) { game!.fs = undoSnap.fs; undoSnap = null; rev++; changes = null; flash = t('undone'); save(); render(); return; }
  if (el.id === 'hire-all') {
    const r = hiring.markAllApplicants(game!, U, true); hiring.hireMarked(game!, U);
    if (rules() < 2026) staff.updateStaffMinutes(game!, { u: U, alt });
    flash = `${r.changed} ${t('hire')} ✓`; changed(); save(); render(); return;
  }
  if (d.act) { staffAct(d.act); return; }
  if (d.sel !== undefined) { const i = Number(d.sel); (el as HTMLInputElement).checked ? selected.add(i) : selected.delete(i); const h = document.getElementById('selcount'); if (h) h.textContent = `${selected.size} ${t('marked')}`; return; }
  if (el.id === 'selall') {
    const on = (el as HTMLInputElement).checked;
    document.querySelectorAll<HTMLInputElement>('input[data-sel]').forEach(c => { c.checked = on; on ? selected.add(Number(c.dataset.sel)) : selected.delete(Number(c.dataset.sel)); });
    const h = document.getElementById('selcount'); if (h) h.textContent = `${selected.size} ${t('marked')}`; return;
  }
  if (d.hire !== undefined) { hiring.markApplicant(game!, U, Number(d.hire), (el as HTMLInputElement).checked); changed(); save(); return; }
  if (el.id === 'hire') { const r = hiring.hireMarked(game!, U); flash = `${r.length} ${t('hire')} ✓`; changed(); save(); render(); return; }
  if (d.delreq !== undefined) { hiring.deleteRequest(game!, U, Number(d.delreq)); changed(); save(); render(); return; }
});
document.addEventListener('input', ev => {
  const el = ev.target as HTMLInputElement;
  if (el.id === 'mail-text' && mailSt) { mailSt.draft = el.value; return; }
  if (el.dataset.rng) {
    const inp = document.getElementById(el.dataset.rng) as HTMLInputElement | null;
    if (!inp) return;
    const dg = Number(inp.dataset.digits || 0);
    inp.value = String(+Number(el.value).toFixed(dg));
    const dl = document.getElementById('dl-' + inp.id);
    if (dl) dl.textContent = deltaText(Number(el.value), Number(inp.dataset.last || 0), dg);
  }
});
document.addEventListener('change', ev => {
  const el = ev.target as HTMLInputElement;
  if (el.dataset.rng) { const inp = document.getElementById(el.dataset.rng) as HTMLInputElement | null; if (inp) commit(inp); return; }
  if (el.dataset.dec || el.dataset.lv) { commit(el); return; }
  if (el.dataset.mailto !== undefined) { const o = mailOf(); if (o && M.toggle(o.s, el, { me: o.s.me, companies: o.companies })) render(); return; }
  if (el.dataset.scrap) {
    const [tt, slot] = el.dataset.scrap.split(',').map(Number), A = game!.alternative(U, alt);
    if (n(A, 'machineRemainingLife', tt, slot) !== 0) {
      A.set('machineScrapFlag', el.checked ? 1 : 0, tt, slot);
      // an order above the free slots is lowered when a mark is taken back (2026: the order range counts the marks)
      const fs = X.freeSlots(game!.company(U), A, tt);
      if (n(A, 'machinesOrdered', tt) > fs) A.set('machinesOrdered', fs, tt);
      game!.saveAlternative(U, alt, A); changed(); save();
    }
    renderSoon(); return;
  }
  if (el.dataset.pref) {
    const s = el.value.toUpperCase();
    if (/^[ABC]{3}$/.test(s) && new Set(s).size === 3) {
      const A = game!.alternative(U, alt); [1, 2, 3].forEach(r => A.set('productionPreference', s[r - 1], r)); game!.saveAlternative(U, alt, A);
      el.classList.remove('err'); changed(); save();
    } else el.classList.add('err');
    return;
  }
  if (el.id === 'qf') { staffFilter = Number(el.value); render(); return; }
  if (el.name === 'glang' || el.name === 'lang') { lang = el.value as Lang; document.documentElement.lang = lang; save(); render(); return; }
  if (el.name === 'theme') { prefs.theme = el.value as Prefs['theme']; applyTheme(); savePrefs(); return; }
  if (el.name === 'einstieg' && game) { prefs.einstieg = { on: el.value === '1', start: prefs.einstieg?.start ?? game.period, unlocked: prefs.einstieg?.unlocked ?? [] }; savePrefs(); render(); return; }
  if (el.name === 'role') { setRole(el.value); render(); return; }
});
document.addEventListener('pointermove', ev => { if (view === 'stats') statsHover(ev, statsFmt()); });
document.addEventListener('pointerdown', ev => { if (view === 'stats') statsHover(ev, statsFmt()); });
document.addEventListener('toggle', ev => {
  const el = ev.target as HTMLDetailsElement;
  if (el.tagName === 'DETAILS' && el.dataset.det) { if (el.open) openDetails.add(el.dataset.det); else openDetails.delete(el.dataset.det); }
}, true);
document.addEventListener('keydown', ev => {
  if (ev.key === 'Escape' && (helpOpen || introStep)) { helpOpen = null; if (introStep) { introStep = 0; prefs.introSeen = true; savePrefs(); } render(); }
});
document.addEventListener('submit', ev => {
  ev.preventDefault();
  const f = ev.target as HTMLFormElement;
  if (f.id === 'mail-form') { const o = mailOf(); if (o) { o.s.draft = (document.getElementById('mail-text') as HTMLTextAreaElement | null)?.value ?? o.s.draft; render(); void M.send(o.api, o.s).then(() => render()); } return; }
  if (mpSubmit(f)) return;
  if (f.id === 'setup') {
    const v = (nm: string) => (f.querySelector(`input[name=${nm}]:checked`) as HTMLInputElement).value;
    const ein = v('einstieg') === '1';
    later(t('computing'), () => {
      game = Game.create(template(), IMG, { companies: Number(v('n')), size: Number(v('size')), labourMarket: Number(v('am')), cycle: Number(v('konj')), rules: Number(v('rules')) as 1997 | 2026 });
      // computer opponents: companies 2..n, management styles in a random order
      const ord = [...PERSONALITIES].sort(() => Math.random() - 0.5), opponents: { [u: string]: string } = {};
      for (let k = 2; k <= game.companies; k++) opponents[k] = ord[(k - 2) % ord.length];
      setSettings(game.fs, { ...settings(game.fs), opponents });
      prefs.einstieg = { on: ein, start: game.period, unlocked: [] };
      alt = 1; view = 'review'; rev++; previewResult = null; proposal = null; undoSnap = null; changes = null; resultJust = false;
      if (!prefs.introSeen) introStep = 1;
    });
  }
  if (f.id === 'addreq') {
    try {
      hiring.addRequest(game!, U, { qualification: Number(($('#rq') as HTMLSelectElement).value), count: Number(($('#rn') as HTMLInputElement).value), channel: Number(($('#rc') as HTMLSelectElement).value) as 0 | 1 | 2 });
      flash = '';
    } catch (e) { flash = esc((e as Error).message); }
    changed(); save(); render();
  }
});

// ------------------------------------------------------------------ multiplayer (net.ts, server/SERVER.md)
const MP_KEY = 'plusp.mp.v1';
const POLL_MS = (() => { try { const v = Number(new URLSearchParams(location.search).get('poll')); return v >= 200 ? v : 5000; } catch { return 5000; } })();
interface MpSession { role: 'team' | 'master'; base: string; id: string; key: string; alt?: number; period?: number; }
/** the folder the app was loaded from (the server, or the PHP installation next to index.html) */
function defaultServer() { try { return /^https?:$/.test(location.protocol) ? new URL('.', location.href).href.replace(/\/$/, '') : ''; } catch { return ''; } }
function mpLoad(): MpSession | null { try { return JSON.parse(localStorage.getItem(MP_KEY) || 'null'); } catch { return null; } }
function mpStore(v: MpSession | null) { try { if (v) localStorage.setItem(MP_KEY, JSON.stringify(v)); else localStorage.removeItem(MP_KEY); } catch { /* storage unavailable */ } }
function mpRemember() { const s = mpLoad(); if (s && sync) mpStore({ ...s, alt, period: sync.period }); }
const errText = (e: unknown) => esc(String((e as Error).message ?? e));
/** progress of a computation in the game master's browser (PHP backend), shown in the busy button */
const progress: net.Progress = (step, i, nn) => { busy = t('p_' + step) + (nn ? ` ${i} / ${nn}` : ''); const b = document.getElementById('dash-compute'); if (b) b.textContent = busy; else render(); };
function when(iso: string | null) {
  if (!iso) return t('noDeadline');
  return new Intl.DateTimeFormat(lang === 'de' ? 'de-DE' : 'en-GB', { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }).format(new Date(iso));
}

/** the values of the 'Spiel anlegen' form, kept when it is drawn again (e.g. after a wrong creation key) */
let leadVals: { [id: string]: string } = {};
function leadForm(opt0: (name: string, vals: [string, string][], def: string) => string) {
  const days = t('days').split(',');
  let tz = 'Europe/Berlin'; try { tz = Intl.DateTimeFormat().resolvedOptions().timeZone || tz; } catch { /* default */ }
  const v = (id: string, def: string) => esc(leadVals[id] ?? def);
  const opt = (name: string, vals: [string, string][], def: string) => opt0(name, vals, leadVals[name] ?? def);
  return `<form id="mp-create" class="card">
    <h2>${t('lead')}</h2><p class="hint">${t('mpIntro')}</p>
    <div class="singles"><label class="single"><span>${t('gameName')}</span><input id="mp-name" maxlength="60" value="${v('mp-name', 'PLUS-P')}"></label>
      <label class="single"><span>${t('companies')} (2 … 20)</span><input id="mp-n" type="number" min="2" max="20" value="${v('mp-n', '4')}" inputmode="numeric"></label></div>
    <div class="field"><span>${t('size')}</span>${opt('mp-size', [['0', t('small')], ['1', t('medium')], ['2', t('large')]], '1')}</div>
    <div class="field"><span>${t('labour')}</span>${opt('mp-am', [['0', '110'], ['1', '220'], ['2', '350']], '1')}</div>
    <div class="field"><span>${t('cycle')}</span>${opt('mp-konj', [['0', t('bad')], ['1', t('mid')], ['2', t('good')]], '1')}</div>
    <div class="field"><span>${t('rules')}</span>${opt('mp-rules', [['2026', t('rules2026')], ['1997', t('rules1997')]], '2026')}</div>
    <div class="field"><span>${t('mode')}</span>${opt('mp-mode', [['moderated', t('moderated')], ['automatic', t('automatic')]], 'moderated')}</div>
    <p class="hint">${t('moderatedHint')} ${t('automaticHint')}</p>
    <div class="singles">
      <label class="single"><span>${t('schedule')} (${t('automatic')}): ${t('weekday')}</span><select id="mp-day">${days.map((d, i) => `<option value="${i + 1}" ${leadVals['mp-day'] === String(i + 1) ? 'selected' : ''}>${d}</option>`).join('')}</select></label>
      <label class="single"><span>${t('time')}</span><input id="mp-time" type="time" value="${v('mp-time', '10:00')}"></label>
      <label class="single"><span>${t('timeZone')}</span><input id="mp-tz" value="${v('mp-tz', tz)}"></label>
    </div>
    <div class="singles">
      <label class="single"><span>${t('createKey')}</span><input id="mp-ckey" type="password" autocomplete="off" value="${v('mp-ckey', '')}"></label>
    </div>
    <label class="single"><span>${t('server')}</span><input id="mp-server" value="${v('mp-server', defaultServer())}" placeholder="https://"></label>
    <div class="actions"><button class="primary" type="submit" ${busy ? 'disabled' : ''}>${busy ? esc(busy) : t('createGame')}</button></div>
  </form>`;
}
function joinForm() {
  return `<form id="mp-join" class="card"><h2>${t('join')}</h2><p class="hint">${t('joinIntro')}</p>
    <div class="singles"><label class="single"><span>${t('gameId')}</span><input id="mp-id" autocapitalize="characters" autocomplete="off" spellcheck="false" maxlength="16" value="${esc(hashGame() ?? '')}"></label>
      <label class="single"><span>${t('joinKey')}</span><input id="mp-key" autocapitalize="characters" autocomplete="off" spellcheck="false" maxlength="24"></label></div>
    <label class="single"><span>${t('server')}</span><input id="mp-server" value="${esc(defaultServer())}" placeholder="https://"></label>
    <div class="actions"><button class="primary" type="submit" ${busy ? 'disabled' : ''}>${busy ? esc(busy) : t('joinBtn')}</button></div></form>`;
}

/** header of team mode (deadline or waiting state, save state, submit) and of the game master's company view */
function mpBar() {
  if (mode === 'watch') return `<span class="pill soft">${t('watching')}</span><button id="back-dash">${t('backDash')}</button>`;
  if (!sync) return '';
  const s = sync, st = teamSt;
  let inf = '';
  if (st) {
    if (st.computing || (st.closedReason === 'deadline' && st.mode === 'automatic')) inf = t('deadlinePassed');
    else if (st.locked) inf = t('locked');
    else if (st.deadline) inf = `${t('until')} ${when(st.deadline)}`;
    else inf = t('waitMaster');
  }
  const cls = s.state === 'saved' ? 'ok' : s.state === 'saving' || s.state === 'dirty' ? 'warn' : 'bad';
  const at = s.lastSaved && s.state === 'saved' ? ' ' + new Date(s.lastSaved).toLocaleTimeString(lang === 'de' ? 'de-DE' : 'en-GB', { hour: '2-digit', minute: '2-digit' }) : '';
  const closed = s.state === 'closed' || (!!st && !st.open);
  return `<span class="pill soft" id="mp-info">${esc(inf)}</span><span class="pill sync ${cls}" id="mp-sync" data-state="${s.state}" title="${esc(s.message)}">${t('s_' + s.state)}${at}</span>
    ${s.state === 'conflict' || s.state === 'stale' ? `<button id="mp-reload">${t('reload')}</button>` : ''}
    <button class="primary" id="submit-dec" ${closed || s.state === 'saving' || s.state === 'conflict' || s.state === 'stale' ? 'disabled' : ''}>${s.submitted && s.state === 'saved' ? t('submittedBtn') : t('submitDec')}</button>`;
}
function updateBar() {
  const b = document.getElementById('mpbar'); if (b) b.innerHTML = mpBar();
  const s2 = document.getElementById('submit2'); if (s2 && sync) s2.textContent = sync.submitted && sync.state === 'saved' ? t('submittedBtn') : t('submitDec');
}

function logLine(e: any): string {
  switch (e.type) {
    case 'create': return `${t('createGame')}: ${e.companies} ${t('companies')}`;
    case 'submit': return `${t('teamOf')} ${e.company}: ${e.final ? t('submittedState') : t('s_saved')}`;
    case 'compute': return `${t('period')} ${e.from} → ${e.to} (${e.by === 'scheduler' || e.by === 'auto' ? t('automatic') : t('lead')})`
      + (e.rejected?.length ? `, ${t('rejectedSub')}: ${e.rejected.map((r: any) => r.company).join(', ')}` : '');
    case 'ready': return `${t('gameReady')}: ${t('period')} ${e.period}`;
    case 'abort': return t('aborted') + (e.message ? ': ' + e.message : '');
    case 'lock': return t('lockIn');
    case 'unlock': return t('unlockIn');
    case 'schedule': return `${t('deadline')}: ${when(e.deadline)}`;
    case 'payment': return `${t('specialPayment')} ${e.company}: ${money(e.amount)}`;
    case 'name': return `${t('teamOf')} ${e.company}: ${e.name}`;
    default: return String(e.type) + (e.message ? ': ' + e.message : '');
  }
}
function localInput(iso: string | null) {
  if (!iso) return '';
  const d = new Date(iso), z = (v: number) => String(v).padStart(2, '0');
  return `${d.getFullYear()}-${z(d.getMonth() + 1)}-${z(d.getDate())}T${z(d.getHours())}:${z(d.getMinutes())}`;
}
function dashView() {
  const m = master!, st = m.st;
  const head = `<div class="dhead card"><div class="hero">${logo(56)}<div><h1>${t('lead')}</h1><p>${st ? `${esc(st.name)} · ${t('gameId')} <b id="dash-id">${esc(st.id)}</b> · ${t('period')} <b id="dash-period">${st.period}</b> · ${t(st.mode)}` : t('connecting')}</p></div></div>${ill('spielleitung', 'dimg')}</div>`;
  if (!st) return `<section class="setup">${head}${flash ? `<div class="flash">${flash}</div>` : ''}<button id="mp-leave">${t('leave')}</button></section>`;
  const stateTxt = (s: string) => t(s === 'submitted' ? 'submittedState' : s === 'draft' ? 'draft' : 'none_');
  const teams = st.teams ?? [];
  const rows = teams.map(x => `<tr data-company="${x.company}"><th>${x.company}</th><td>${esc(x.name)}</td><td><code class="jk">${esc(x.joinKey)}</code></td>
    <td><span class="tag st-${x.state}">${stateTxt(x.state)}</span>${(x as any).rejected?.period === st.period - 1 ? ` <span class="tag st-rejected" title="${esc((x as any).rejected.reason)}">${t('rejectedSub')}</span>` : ''}</td><td>${x.lastChange ? when(x.lastChange) : ''}</td>
    <td class="n">${x.specialPayment ? money(x.specialPayment) : ''}</td><td><button class="link" data-watch="${x.company}">${t('view')}</button></td></tr>`).join('');
  const done = teams.filter(x => x.state === 'submitted').length;
  const log = (st.log ?? []).slice(-8).reverse().map((e: any) => `<li>${when(e.t)}: ${esc(logLine(e))}</li>`).join('');
  const days = t('days').split(',');
  return `<section class="setup dash">${head}
    ${m.created ? `<div class="card keybox"><b>${t('masterKey')}:</b> <code id="dash-mkey">${esc(m.created.masterKey)}</code><p class="hint">${t('noteKey')}</p></div>` : ''}
    ${flash ? `<div class="flash">${flash}</div>` : ''}
    <section class="card wide"><h2>${t('status')} <small>${done} / ${st.companies} ${t('submittedState')}</small></h2>
      <div class="progress" aria-hidden="true"><div style="width:${st.companies ? done / st.companies * 100 : 0}%"></div></div>
      <div class="tablewrap"><table class="list"><tr><th></th><th>${t('name')}</th><th>${t('joinKey')}</th><th>${t('status')}</th><th>${t('lastChange')}</th><th>${t('specialPayment')}</th><th></th></tr>${rows}</table></div>
      <div class="actions">
        <button class="primary" id="dash-compute" ${busy || st.computing ? 'disabled' : ''}>${busy ? esc(busy) : `${t('computeNow')} (${t('period')} ${st.period})`}</button>
        <button id="${st.locked ? 'dash-unlock' : 'dash-lock'}">${t(st.locked ? 'unlockIn' : 'lockIn')}</button>
        <button id="dash-refresh">${t('refresh')}</button><button id="dash-backup">${t('backup')}</button><button id="mp-leave">${t('leave')}</button>
      </div>${st.backend === 'php' ? `<p class="hint">${t('computeHere')}${st.mode === 'automatic' ? ' ' + t('autoHere') : ''}</p>` : ''}</section>
    <section class="card wide"><h2>${t('deadline')}</h2>
      <p>${st.deadline ? `${t('until')} <b>${when(st.deadline)}</b>` : t('noDeadline')}${st.schedule?.kind === 'weekly' ? ` · ${t('schedule')}: ${t('every')} ${st.schedule.days.map((d: number) => days[d - 1]).join(', ')} ${esc(st.schedule.time)} (${esc(st.schedule.tz)})` : ''}</p>
      <form id="dash-deadline" class="rowform"><input id="dl" type="datetime-local" value="${localInput(st.deadline)}" aria-label="${t('deadline')}"><button type="submit">${t('setDeadline')}</button><button type="button" id="dash-nodl">${t('clearDeadline')}</button></form></section>
    <section class="card wide"><h2>${t('specialPayment')}</h2>
      <form id="dash-pay" class="rowform"><select id="pay-u" aria-label="${t('teamOf')}">${teams.map(x => `<option value="${x.company}">${x.company} ${esc(x.name)}</option>`).join('')}</select>
        <input id="pay-amt" inputmode="decimal" value="0" size="10" aria-label="${t('specialPayment')}"> <small>DM</small><button type="submit">${t('book')}</button></form></section>
    <section class="card wide mailpage" id="dash-mail"><h2>${L('Post', 'Mail')}</h2>${(() => { const o = mailOf(); return o ? M.view(mailCtx(o), o.s) : ''; })()}</section>
    <section class="card wide"><h2>${t('log')}</h2><ul class="log">${log}</ul></section>
  </section>`;
}

/** apply the company names of the status to the local copy (haupt.dta is never sent to the server) */
function applyNames(names: string[]) {
  if (!game) return;
  let chg = false; const h = game.haupt;
  names.forEach((nm, i) => { if (i + 1 <= game!.companies && (h.get('companyName', i + 1) as string) !== nm) { h.set('companyName', nm, i + 1); chg = true; } });
  if (chg) game.fs.writeFile(game.fs.resolve(['HAUPT', 'haupt.dta']), h.buf);
  return chg;
}
/** PHP backend: the game master's browser rejected the team's last submission (invalid data) */
function rejectedNote(st: net.Status | null) {
  const r = st?.team?.rejected;
  return r && st && r.period === st.period - 1 ? `<br>${t('teamRejected')} ${esc(r.reason)}` : '';
}
function typing() { const a = document.activeElement as HTMLElement | null; return !!a && /^(INPUT|SELECT|TEXTAREA)$/.test(a.tagName) && (a as HTMLInputElement).type !== 'range'; }

/** 'Periode rechnen' (Node: on the server; PHP: in this browser, with progress); by 'auto' = deadline passed */
let autoTried = '';
async function dashCompute(by: 'master' | 'auto') {
  if (!master || busy) return;
  const m = master, p = m.st?.period;
  busy = t('computing'); flash = by === 'auto' ? t('autoNow') : ''; render();
  try {
    const r = await m.api.compute(p, progress, by);
    flash = `${t('periodDone')}: ${t('period')} ${r.period - 1}` + (r.rejected?.length ? `<br>${r.rejected.map(x => `${t('teamOf')} ${x.company}: ${t('rejectedSub')} (${esc(x.reason)})`).join('<br>')}` : '');
  } catch (e) { flash = `${t('computeFailed')} ${errText(e)}`; }
  busy = ''; await dashRefresh();
}
async function dashRefresh() {
  if (!master) return;
  try { master.st = await master.api.status(); } catch (e) { flash = errText(e); }
  if (screen === 'dash' && !game) render();
}
function resetGameUi() { previewResult = null; proposal = null; undoSnap = null; changes = null; selected.clear(); mafoAsk = false; rev++; }
function wireSync(s: net.TeamSync) {
  s.onChange = () => { updateBar(); mpRemember(); };
  s.onNewPeriod = (_from, to) => {
    game = s.game; alt = s.alt ?? 1; resetGameUi();
    flash = `${t('newPeriod')}: ${t('period')} ${to}`; view = 'review'; resultJust = true; mpRemember();
    void s.api.status().then(st => { teamSt = st; applyNames(st.names); flash += rejectedNote(st); render(); }, () => render());
  };
}
async function mpConnect(base: string, id: string, key: string, remembered?: MpSession) {
  try {
    const api = new net.Api(base, id, key);
    const st = await api.status();
    if (st.role === 'master') {
      master = { api, st }; mpStore({ role: 'master', base, id: api.id, key }); screen = 'dash'; game = null; mode = 'solo'; flash = '';
      void mailLoad();
      return;
    }
    const s = await net.TeamSync.join(api, IMG);
    sync = s; teamSt = st; U = s.u; mode = 'team'; game = s.game; view = 'review'; resetGameUi(); flash = '';
    alt = s.alt ?? (remembered?.period === s.period ? remembered?.alt ?? 1 : 1);
    applyNames(st.names);
    flash = rejectedNote(st).replace(/^<br>/, '');
    wireSync(s);
    mpStore({ role: 'team', base, id: api.id, key, alt, period: s.period });
    if (!prefs.introSeen) introStep = 1;
  } catch (e) { flash = errText(e); }
}
function leave() {
  if (sync) void sync.flush();
  mpStore(null); sync = null; master = null; teamSt = null; game = null; mode = 'solo'; screen = 'solo'; U = 1; alt = 1; view = 'review'; flash = '';
  resetGameUi(); render();
}

function mpClick(el: HTMLElement): boolean {
  const d = el.dataset;
  if (d.screen) { screen = d.screen as typeof screen; flash = ''; render(); try { window.scrollTo({ top: 0 }); } catch { /* ignore */ } scrollToAnchor(d.anchor); return true; }
  if (el.id === 'submit-dec' && sync) { const p = sync.flush(true); updateBar(); void p.then(() => { teamSt && (teamSt.team = { ...(teamSt.team ?? { saves: 0, lastChange: null, rev: 0 }), state: sync!.submitted ? 'submitted' : 'draft' }); updateBar(); }); return true; }
  if (el.id === 'mp-reload' && sync) {
    const s = sync;
    void s.poll().then(() => s.state !== 'saved' ? s.reload() : undefined).then(() => { game = s.game; alt = s.alt ?? 1; resetGameUi(); flash = ''; render(); }, e => { flash = errText(e); render(); });
    return true;
  }
  if (el.id === 'mp-leave') { leave(); return true; }
  if (el.id === 'back-dash') { game = null; mode = 'solo'; U = 1; alt = 1; screen = 'dash'; view = 'review'; flash = ''; resetGameUi(); render(); void dashRefresh(); return true; }
  if (!master) return false;
  if (d.watch) {
    const u = Number(d.watch);
    busy = t('connecting'); render();
    master.api.state(u).then(r => { game = Game.load(r.blob, IMG); net.applyPending(game, u, r.pending); applyNames(master?.st?.names ?? []); U = u; mode = 'watch'; alt = 1; view = 'review'; resetGameUi(); flash = ''; },
      e => { flash = errText(e); }).finally(() => { busy = ''; render(); });
    return true;
  }
  if (el.id === 'dash-refresh') { void dashRefresh(); return true; }
  if (el.id === 'dash-compute') { void dashCompute('master'); return true; }
  if (el.id === 'dash-lock' || el.id === 'dash-unlock') { master.api.lock(el.id === 'dash-lock').then(() => dashRefresh(), e => { flash = errText(e); render(); }); return true; }
  if (el.id === 'dash-nodl') { master.api.schedule({ deadline: null }).then(() => dashRefresh(), e => { flash = errText(e); render(); }); return true; }
  if (el.id === 'dash-backup') {
    const m = master;
    m.api.backup().then(b => {
      const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([b as BlobPart])); a.download = `plusp-${m.api.id}-p${m.st?.period ?? ''}.ppg`;
      document.body.appendChild(a); a.click(); a.remove();
    }, e => { flash = errText(e); render(); });
    return true;
  }
  return false;
}
function mpSubmit(f: HTMLFormElement): boolean {
  const val = (id: string) => ((document.getElementById(id) as HTMLInputElement | null)?.value ?? '').trim();
  const radio = (nm: string) => (f.querySelector(`input[name=${nm}]:checked`) as HTMLInputElement).value;
  if (f.id === 'mp-create') {
    const base = val('mp-server').replace(/\/$/, ''), md = radio('mp-mode') as 'moderated' | 'automatic';
    const inp: net.CreateGame = {
      name: val('mp-name'), companies: Number(val('mp-n')), size: Number(radio('mp-size')), labourMarket: Number(radio('mp-am')), cycle: Number(radio('mp-konj')),
      rules: Number(radio('mp-rules')), mode: md,
      schedule: md === 'automatic' ? { kind: 'weekly', days: [Number(val('mp-day'))], time: val('mp-time'), tz: val('mp-tz') } : undefined,
    };
    const ckey = val('mp-ckey') || undefined;
    leadVals = Object.fromEntries([...['mp-name', 'mp-n', 'mp-day', 'mp-time', 'mp-tz', 'mp-ckey', 'mp-server'].map(id => [id, val(id)]),
      ...['mp-size', 'mp-am', 'mp-konj', 'mp-rules', 'mp-mode'].map(nm => [nm, radio(nm)])]);
    busy = t('computing'); flash = ''; render();
    net.Api.create(base, inp, ckey, (step, i, nn) => { busy = t('p_' + step) + (nn ? ` ${i} / ${nn}` : ''); render(); }).then(c => {
      master = { api: new net.Api(base, c.id, c.masterKey), st: null, created: c };
      mpStore({ role: 'master', base, id: c.id, key: c.masterKey }); screen = 'dash';
    }, e => { flash = errText(e); }).finally(() => { busy = ''; if (master) void dashRefresh(); else render(); });
    return true;
  }
  if (f.id === 'mp-join') {
    const base = val('mp-server').replace(/\/$/, ''), id = val('mp-id'), key = val('mp-key');
    busy = t('connecting'); flash = ''; render();
    void mpConnect(base, id, key).finally(() => { busy = ''; render(); });
    return true;
  }
  if (f.id === 'mp-rename' && sync) {
    sync.api.setName(val('mp-cname')).then(r => { const names = (teamSt?.names ?? []).slice(); names[U - 1] = r.name; applyNames(names); flash = ''; render(); }, e => { flash = errText(e); render(); });
    return true;
  }
  if (f.id === 'dash-deadline' && master) {
    const v = val('dl'); if (!v) return true;
    master.api.schedule({ deadline: new Date(v).toISOString() }).then(() => dashRefresh(), e => { flash = errText(e); render(); });
    return true;
  }
  if (f.id === 'dash-pay' && master) {
    master.api.payment(Number(val('pay-u')), parseAmount(val('pay-amt'))).then(() => dashRefresh(), e => { flash = errText(e); render(); });
    return true;
  }
  return false;
}

let polling = false;
async function mpPoll() {
  if (polling) return; polling = true;
  try {
    if (mode === 'team' && sync) {
      const before = sync.period;
      teamSt = await sync.poll();
      if (sync.period === before) {
        if (applyNames(teamSt.names) && !typing() && !busy) render(); else updateBar();
        if (view === 'mail') await mailLoad();
        else if (M.unread(teamSt, mailOf()?.s ?? null) && !document.querySelector('[data-view=mail] .ndot') && !typing() && !busy) render();
      }
    } else if (screen === 'dash' && master && !game && !busy && !typing()) {
      await dashRefresh();
      await mailLoad();
      const st = master.st;
      // mode Automatisch on PHP hosting: the open dashboard computes once the deadline has passed (one try per deadline and minute)
      if (st && net.computeDue(st)) { const k = `${st.id}:${st.period}:${st.deadline}:${Math.floor(Date.now() / 60000)}`; if (autoTried !== k) { autoTried = k; await dashCompute('auto'); } }
    }
  } catch { /* offline: keep the current state, try again */ }
  finally { polling = false; }
}
/** a link with #game=ID opens that game (the session of this browser, or the join form) */
function hashGame(): string | null { try { const m = /[#&]game=([A-Za-z0-9]{4,16})/.exec(location.hash); return m ? m[1].toUpperCase() : null; } catch { return null; } }
function mpBoot() {
  net.useEngine(IMG, template);
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden' && sync) void sync.flush(); });
  setInterval(() => { void mpPoll(); }, POLL_MS);
  let s = mpLoad();
  const hg = hashGame();
  if (hg && s && s.id !== hg) s = null;
  if (hg && !s && !game) { screen = 'join'; render(); }
  if (s && !game) {
    flash = ''; busy = t('connecting');
    if (s.role === 'master') { screen = 'dash'; master = { api: new net.Api(s.base, s.id, s.key), st: null }; }
    render();
    void mpConnect(s.base, s.id, s.key, s).finally(() => { busy = ''; if (!sync && !master?.st) { master = null; screen = 'join'; } render(); });
  }
}

// ------------------------------------------------------------------ boot
try { prefs = JSON.parse(localStorage.getItem(KEY + '.ui') || '{}') || {}; if (prefs.lang) lang = prefs.lang; } catch { prefs = {}; }
document.documentElement.lang = lang;
applyTheme();
try { const ic = document.createElement('link'); ic.rel = 'icon'; ic.href = faviconHref(); document.head.appendChild(ic); } catch { /* no head */ }
render();
mpBoot();
