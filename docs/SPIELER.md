# PLUS-P: Das Spielerprogramm (SP2.EXE)

Stand: 13. Oktober 2026. Rekonstruiert aus dem Maschinencode von `SP2.EXE` (Spielerprogramm) und, für die Funktionen außerhalb der Periodenrechnung, aus `LE1.EXE` (Spielleiterprogramm). Grundlage sind die englischen Bereichsspezifikationen `spec/absatz.md`, `spec/produktion_finanzen.md`, `spec/personal_1.md`, `spec/personal_2.md`, `spec/modellrechnung.md` und `spec/rahmen_und_leiter.md`. Dort stehen auch alle Feldpositionen im Datensatz, die Nummern der Dialogelemente, die Prozedurnamen und die Einzelheiten der Tests. Dieses Dokument wiederholt sie nur, wo sie zum Verständnis nötig sind.

Dieses Dokument beschreibt, was die Spielerinnen und Spieler entscheiden und sehen können, mit welchen Grenzen und Nebenwirkungen. Es ist die Vorlage für die Entscheidungsbildschirme der neuen Web-Fassung. Was mit den Entscheidungen in der Periodenrechnung geschieht, steht in `MODELL.md`; Verweise lauten zum Beispiel „siehe MODELL.md, Abschnitt 5.3“.

Schreibweise wie in MODELL.md: p = Produkt 1 bis 3 (A, B, C), k = Rohstoff 1 bis 4, t = Maschinentyp 1 bis 4, q = Qualifikation (a0 bis a4 in der Produktion, b0 bis b5 in Verwaltung und Vertrieb). „Alternative“ ist die gerade bearbeitete Entscheidungsalternative. „Vorperiodenstand“ ist der fünfte, unveränderte Datensatz in `u_<u>_temp.dat`, also der Stand nach der letzten gerechneten Periode. TDM = 1.000 DM. Eine Periode ist ein Quartal.

## 1. Kurzüberblick: eine Spielperiode aus Spielersicht

### 1.1 Anmeldung

Beim Start liest SP2 die Spielsteuerdatei `haupt\haupt.dta` (Spielleitung, Zahl der Unternehmen, Periode, Deadline). Der Anmeldedialog „Willkommen zu PLUS-P“ fragt zwei Dinge ab:

| Eingabe | Prüfung |
|---|---|
| Unternehmen Nr. | ganze Zahl 1 bis n (n = Zahl der Unternehmen), sonst lässt sich OK nicht bestätigen |
| Passwort | bis 11 Zeichen, Groß- und Kleinschreibung zählt |

Nach OK prüft das Programm den Status des Unternehmens in `working.dat`:

- „gesperrt“: Meldung „Die Spieleroberfläche wurde noch nicht freigegeben.“, das Programm endet.
- „working“ (schon angemeldet) oder „pleite“: Meldung, das Programm endet.
- „frei“: weiter.

Das Passwort gilt, wenn es dem Passwort des Unternehmens oder dem der Spielleitung entspricht. Das Spielleiterpasswort öffnet also jedes Unternehmen. Bei falschem Passwort endet das Programm sofort, ohne zweiten Versuch. Danach setzt SP2 den Status auf „working“, lädt die vier Alternativen und den Vorperiodenstand aus `u_<u>_temp.dat` sowie die Umweltdaten der laufenden und der vorigen Periode.

Die Statusleiste zeigt Periode, Unternehmen (von n), aktuelle Alternative, Name der Spielleitung, Lizenznummer und die Deadline mit Wochentag, Datum und Uhrzeit. Ein Briefsymbol leuchtet, wenn neue Post da ist.

Prüfung und Statuswechsel sind nicht atomar: Zwei gleichzeitige Anmeldungen am selben Unternehmen können beide gelingen.

### 1.2 Vier Entscheidungsalternativen

Jedes Team bearbeitet vier vollständige Unternehmensdatensätze, die Alternativen 1 bis 4. Alle Entscheidungsfenster lesen und schreiben die aktuelle Alternative. Nach jeder Periode kopiert die Spielleitung den Endstand in alle vier Alternativen. Die Vorbelegung jeder Eingabe ist daher die Entscheidung der Vorperiode.

Zu jeder Alternative gehören außerdem ein eigener Satz Personaldateien (Belegschaft, Anforderungen, Bewerber) und ein Zähler der Umsetzungen im Personaleinsatz. Wie das technisch funktioniert und wo es hakt, steht in 2.4.16 und 3.3.

### 1.3 Speichern, Abgabe, Abmelden

| Menü | Wirkung |
|---|---|
| Datei sichern | schreibt die vier Alternativen und den Vorperiodenstand nach `u_<u>_temp.dat` |
| Datei laden | liest alle fünf Datensätze neu; ungesicherte Änderungen aller vier Alternativen gehen verloren. Die Personaldateien bleiben unberührt, weil sie direkt auf der Platte bearbeitet werden. |
| Autospeichern | Schalter „Fenster beim Schließen speichern“; ist er an, speichert jedes OK eines Entscheidungsfensters. Voreinstellung: an. |

Eine ausdrückliche „Abgabe“ gibt es nicht. Abgegeben ist, was zuletzt gespeichert wurde, und zwar in der Alternative, die beim letzten regulären Abmelden aktiv war. Der Abmeldedialog „PLUS-P verlassen“ fragt „Alternative <n> benutzen ?“. Mit OK wird diese Alternative als gewählte Alternative in `haupt.dta` eingetragen; mit den anderen Knöpfen kehrt man ins Programm zurück, um vorher die Alternative zu wechseln. Bei ausgeschaltetem Autospeichern fragt das Programm noch, ob gespeichert werden soll. Danach wird der Status wieder „frei“.

Meldet sich ein Team in einer Periode nie regulär ab, bleibt die gewählte Alternative auf 1 (Rücksetzwert jeder neuen Periode). Die Personaldaten sind dann die der Alternative, die zuletzt aktiv war (siehe 2.4.16).

Vor jedem Speichern prüft SP2 zwei Dinge:

- Freier Plattenplatz unter 17.000 Bytes: Meldung, nichts wird gespeichert.
- Status „gesperrt“: Meldung „Lieber Spieler, Bang, you re dead ! Sie haben die Deadline überschritten ...“, Programmende ohne Speichern. Das kann nur passieren, wenn die Spielleitung ein angemeldetes Unternehmen erst per „rescue“ auf „frei“ gesetzt und dann gesperrt hat, denn ein Unternehmen im Status „working“ lässt sich nicht sperren.

### 1.4 Deadline

Die Deadline wird nur angezeigt. Weder SP2 noch LE1 vergleichen die Uhrzeit mit ihr. Wirksam wird sie erst dadurch, dass die Spielleitung „alle sperren“ oder „Neue Periode“ wählt. Beides setzt jedes freie Unternehmen auf „gesperrt“; ein Unternehmen, das gerade arbeitet, verhindert das Sperren.

### 1.5 Rolle der Spielleitung im Periodentakt

1. „freigeben“: alle gesperrten Unternehmen werden frei, die Teams können sich anmelden.
2. Die Teams entscheiden, speichern und melden sich ab.
3. Optional: Umweltdaten ändern, Sonderzahlungen festlegen.
4. „Neue Periode“: sperrt alle (wird verweigert, solange jemand arbeitet), prüft den Plattenplatz (mindestens 2 MB) und rechnet die Periode (MODELL.md, Abschnitt 1).
5. Die neue Periode beginnt mit vier gleichen Alternativen, frischen Berichten und neuer Marktstatistik.

### 1.6 Neues Spiel und Startsituation

Die Startsituation legt die Spielleitung bei „Neues Spiel“ fest (Einzelheiten in 4.1): Zahl der Unternehmen (2 bis 20), Unternehmensgröße klein, mittel oder groß, Größe des Bewerberpools (110, 220 oder 350) und die Lage am Arbeitsmarkt (schlecht, mittelmäßig, gut). Alle Unternehmen beginnen gleich. Die Größe bestimmt unter anderem:

| | klein | mittel | groß |
|---|---|---|---|
| Belegschaft | 100 | 200 | 360 |
| Kasse | 10.000 DM | 20.000 DM | 30.000 DM |
| Preise A/B/C | 60/90/130 DM | 60/90/130 DM | 60/90/120 DM |
| geplante Mengen A/B/C | 40.000/15.000/4.000 | 90.000/35.000/11.000 | 150.000/50.000/30.000 |
| Faktor Rohstoffangebot | 1 | 2,5 | 4,5 |

Werbe-, Vertriebs- und F&E-Mix stehen zu Beginn auf 34/33/33 %. Danach rechnet die Spielleitung die Periode 0; das Team sieht beim ersten Anmelden also bereits einen Ergebnisbericht.

### 1.7 Gemeinsames Verhalten der Eingabefelder

Die meisten Zahlenfelder (Produktion, Preispolitik, Zahlungsverhalten) prüfen erst beim Schließen:

- Der Text wird als Zahl gelesen. Leerer Text ist ungültig.
- Außerhalb der Grenzen: Meldung „Die Zahl soll zwischen <min> und <max> sein.“; bei Ganzzahlfeldern mit Nachkommastellen: „Die Zahl soll ganzzahlig sein“. Das Feld bekommt den Fokus, das Fenster bleibt offen.
- Es gibt keinen Tastaturfilter, nur eine Längenbegrenzung.

Wichtig für den Nachbau: In den Fenstern Preispolitik, Rohstoffe, Maschinen-Bestellung, Betriebsstoffe, Produktionsmengen und Handelsware wird der Inhalt der Felder beim Schließen geschrieben, auch bei Abbrechen. Ein einfaches Abbrechen schreibt die unveränderten Anfangswerte zurück und ändert also nichts. Ist aber vorher ein OK an der Prüfung gescheitert, speichert ein anschließendes Abbrechen die geprüften, ungültigen Werte. Weil Abbrechen ebenfalls die Prüfung durchläuft, blockiert ungültiger Text in diesen Fenstern auch das Abbrechen (Ausnahme: Preispolitik, siehe 2.1.3).

Mehrere Entscheidungsfenster können gleichzeitig offen sein. Sie bearbeiten dieselbe Alternative. Ein Menüpunkt, dessen Fenster schon offen ist, holt es nur nach vorn.

## 2. Entscheidungskatalog

### 2.1 Absatz

Das Menü Absatz enthält Übersicht, Kommunikationspolitik, Distributionspolitik, Produktpolitik, Preispolitik und Marktforschung.

Die Spielleitung kann die Absatzeingabe sperren (LE1, „Absatzeingabe“, Schalter „Eingabe der Preise ermöglichen“, Voreinstellung an). Gesperrt bedeutet: Die drei Tortenfenster reagieren nicht auf die Maus (OK schreibt trotzdem zurück, siehe 2.1.2), und in der Preispolitik sind die Preise nur Anzeige. Der geplante Absatz bleibt auch dann eingebbar.

#### 2.1.1 Übersicht

Nur Anzeige. Drei Zeilen mit je drei Balkendiagrammen (Produkte A, B, C) zeigen die prozentuale Aufteilung der drei Budgets:

- Kommunikationspolitik: Werbung, Verkaufsförderung, Direct Mail
- Distributionspolitik: Logistik, Lager, Reisende
- Produktpolitik: Produktinnovation, Produktvariation, Service

Ein Klick in eine Zeile öffnet das zugehörige Budgetfenster. Es wird nichts geschrieben.

#### 2.1.2 Kommunikations-, Distributions- und Produktpolitik (Tortenfenster)

Alle drei Fenster sind dieselbe Fensterklasse. Für jedes Produkt zeigt ein Kreis das Budget: Die Fläche ist proportional zum Budget, die drei Sektoren zeigen die Aufteilung in Prozent, darunter steht das Budget in TDM. Der Kreis mit dem größten Budget wird mit etwa 122 Pixel Durchmesser gezeichnet.

Eingabe nur mit der Maus, ohne Tastatur und ohne Zahlenfeld:

- Ziehen am Pfeil (Ende des dritten Sektors, „3 Uhr“) ändert die Größe und damit das Budget.
- Ziehen an den Griffen 1 und 2 verschiebt die Sektorgrenzen in ganzen Prozentschritten.

| Eingabe | Einheit | Bereich / Prüfung | Vorbelegung | Wirkung |
|---|---|---|---|---|
| Budget je Produkt | DM, Anzeige in TDM | 0 bis 300 TDM per Ziehen; größere Werte bleiben nur erhalten, wenn sie schon im Datensatz stehen. Der Wert ist immer auf die Pixelgröße gerundet. | Wert der Alternative (Vorperiode) | Kommunikation: Werbung (MODELL.md, 5.3) und Cannes-Rolle (5.5); Distribution: Vertrieb (5.4); Produktpolitik: F&E (5.4, wirkt mit dem Budget der Vorperiode) und Image (Qualitäts- und Umweltindex, 5.5). Alle drei sind Ausgaben (6, Punkt 7) und bestimmen die Soll-Besetzung der Abteilungen (3.3). |
| Anteil Sektor 1 | % (ganzzahlig) | 0 bis Sektor 1 + Sektor 2 | wie oben | Mediamix (Werbung), Vertriebswegemix, F&E-Mix |
| Anteil Sektor 2 | % | folgt den Griffen | wie oben | wie oben |
| Anteil Sektor 3 | % | wird beim OK als 100 − s1 − s2 gesetzt; kann durch einen Fehler negativ werden (bis −4) | wie oben | wie oben |

Größenänderung im Einzelnen: Liegt die Maus mehr als 165 Pixel rechts von der linken Kreiskante, wird der Kreis auf Normalgröße gesetzt. Zwischen 150 und 165 Pixel wächst das Budget mit jeder Mausbewegung um den Faktor (Breite/150)², bis 300 TDM; die anderen Kreise schrumpfen in der Darstellung. Wachsen ist also nur in einem 15-Pixel-Streifen rechts neben einem vollen Kreis möglich. Darunter ergibt sich das Budget direkt aus der Breite und kann 0 werden.

Nebenwirkungen und Fehler:

- Liegt die Maus links von der Kreiskante, wird die Breite negativ, das Budget aber positiv und wächst mit dem Abstand; der Kreis wird gespiegelt gezeichnet.
- Griff 2 setzt die Grenze 5 % hinter die Mausposition. So kann Sektor 3 auf −4 % fallen.
- Jedes Zeichnen rechnet das Budget aus der Pixelgröße zurück. Wer das Fenster nur öffnet und OK drückt, senkt deshalb die Budgets (siehe Abschnitt 5, Punkt 1).
- OK funktioniert auch bei gesperrter Absatzeingabe und schreibt dann die pixelgerundeten Werte.
- Abbrechen schreibt nichts.

Es gibt im Programm noch klassische Dialoge mit Zahlenfeldern (Budget 0 bis 9.999 TDM, Prozentfelder mit Summenprüfung 100 %). Sie sind im ausgelieferten Programm nicht erreichbar, weil ein Schalter beim Programmstart fest auf die Tortenfenster gesetzt wird.

#### 2.1.3 Preispolitik

Je Produkt eine Zeile:

| Spalte | Art | Inhalt |
|---|---|---|
| Vorperiode: Absatz | Anzeige | realisierter Absatz der Vorperiode (Stück) |
| Vorperiode: Lager | Anzeige | Fertigwarenlager nach der Vorperiode (Stück) |
| Vorperiode: Preis | Anzeige | Preis der Vorperiode (DM) |
| Planung: Produktion | Anzeige | geplante Produktion dieser Alternative (aus Produktionsmengen) |
| Planung: Absatz | Eingabe | geplanter Absatz |
| Planung: Preis | Eingabe | Verkaufspreis |

| Eingabe | Einheit | Bereich / Prüfung | Vorbelegung | Wirkung |
|---|---|---|---|---|
| geplanter Absatz | Stück, ganzzahlig, 6 Zeichen | 0 bis Lager der Vorperiode + geplante Produktion; Grenze wird beim Öffnen festgelegt | Plan der Vorperiode | Obergrenze des Absatzes (MODELL.md, 5.6: Absatzwunsch und Kürzung auf Plan) |
| Preis | DM, 2 Nachkommastellen, 8 Zeichen | 0 bis 9.999 | Preis der Vorperiode | Nachfragekurve und Marktpreis (5.1), Preisränge (5.6), Werbe- und Vertriebsabsatz (5.3, 5.4), Image: Änderung ab 30 % zählt negativ (5.5) |

Hinweise:

- Die Handelsware zählt bei der Obergrenze nicht mit, obwohl die Periodenrechnung sie zur verfügbaren Menge rechnet. Wird die Produktion bei offenem Fenster geändert, ist die Grenze veraltet.
- Bei gesperrter Absatzeingabe sind die Preise Anzeige, der geplante Absatz bleibt eingebbar und wird gespeichert.
- Der Fensterinhalt wird bei jedem Schließen geschrieben, auch bei Abbrechen. Abbrechen nach einem gescheiterten OK speichert den ungültigen Wert.
- Das Autospeichern läuft beim OK, bevor die neuen Werte in die Alternative geschrieben werden. Die gespeicherte Datei enthält also bis zum nächsten Speichern die alten Preise.

#### 2.1.4 Marktforschung

Der Kauf des Marktforschungsberichts ist eine Entscheidung mit Kosten. Jedes Öffnen des Menüpunkts setzt in allen vier Alternativen die Kosten auf den Preis, den die Spielleitung festgelegt hat (Voreinstellung 100 TDM, einstellbar 0 bis 1.000 TDM), und das Kennzeichen „Marktforschung gekauft“. Es gibt keine Rückfrage. Wiederholtes Öffnen in derselben Periode kostet nichts zusätzlich. Gebucht wird in der Periodenrechnung: Kassenposten „Mafokosten“, GuV „sonstiger Aufwand“, Berichtszeile „Marktforschungskosten“ (MODELL.md, 6, Punkt 7). Am Periodenende setzt die Spielleitung Kosten und Kennzeichen zurück. Was der Bericht zeigt, steht in 3.1.

### 2.2 Produktion

Das Menü Produktion enthält Rohstoffe, Maschinen (Bestellung und Verschrottung), Betriebsstoffe, Produktionsmengen und Handelsware. Die in der Hilfe beschriebene „Planungsfunktion“ (Menüpunkt 807) hat im ausgelieferten Programm keinen Menüeintrag; ihre Rechnung steckt im Personaleinsatz (2.4.11).

#### 2.2.1 Rohstoffe

Je Rohstoff k = 1 bis 4 eine Zeile:

| Spalte | Art | Inhalt |
|---|---|---|
| Marktvol. [Mio STK] | Anzeige | Marktvolumen laut Umwelt |
| Min.Preise [DM/STK] | Anzeige | Mindestpreis laut Umwelt |
| Angebot [DM/STK] | Eingabe | eigenes Preisgebot |
| Zugänge in der Per. [STK] | Anzeige | Lieferung der Vorperiode |
| Bestand [STK] | Anzeige | Lagerbestand |
| Bestellung [STK] | Eingabe | Bestellmenge |

| Eingabe | Einheit | Bereich / Prüfung | Vorbelegung | Wirkung |
|---|---|---|---|---|
| Preisgebot | DM je Stück, 2 Nachkommastellen | Mindestpreis des Rohstoffs bis 1.000 | Gebot der Vorperiode | Rangfolge bei Knappheit, Bestrafung von Preisschwankungen (MODELL.md, 4.1) |
| Bestellmenge | Stück, ganzzahlig | 0 bis min(Marktvolumen · f, 100.000 · s) | Bestellung der Vorperiode | Zuteilung am Rohstoffmarkt (4.1); Lieferung steht erst in der folgenden Periode zur Verfügung (4, Punkt 5) |

Dabei ist f = 0,6 bei bis zu 5 Unternehmen, 0,4 bei 6 bis 10, 0,3 bei 11 bis 15 und 0,2 darüber; s = 1, 2 oder 4 für die Marktgröße klein, mittel oder groß. Die Hilfe nennt 400.000 als feste Grenze, das entspricht nur dem großen Szenario. Beispiel Testspiel (2 Unternehmen, Volumen 40.000/32.000/28.000/20.000): Höchstbestellung 24.000/19.200/16.800/12.000. Keine weiteren Nebenwirkungen.

#### 2.2.2 Maschinen: Bestellung

Je Maschinentyp t eine Zeile mit den Anzeigen Bestand [STK], Gesamtkapazität [KE], Beschaffungspreis [Mio DM], Verschrottungskosten je Stück, Nutzungsdauer [Perioden], Kapazität einer neuen Maschine [KE/MA] und der Eingabe Bestellmenge.

| Eingabe | Einheit | Bereich / Prüfung | Vorbelegung | Wirkung |
|---|---|---|---|---|
| Bestellmenge | Stück, ganzzahlig, 2 Zeichen | erklärt 0 bis 20, aber nicht geprüft. Geprüft wird nur: Bestellung höchstens freie Plätze (20 − Bestand + Maschinen mit Restlaufzeit 0). | Vorperiode | Investition, neue Maschinen mit den aktuellen Umweltdaten, erst ab der folgenden Periode produktiv; höchstens 20 je Typ (MODELL.md, 4.2) |

Überschreitet eine Bestellung die freien Plätze, erscheint die Warnung „Bitte beachten Sie, daß mit Ihrer Eingabe der maximal zulässige Maschinenbestand von 20 Maschinen pro Typ überschritten wird ...“ mit der Liste der betroffenen Typen, und das Fenster bleibt offen. Maschinen, die das Team in der Verschrottung zum vorzeitigen Ausscheiden markiert hat, rechnet die Warnung nicht als frei.

Fehler: Ein negativer Wert (zum Beispiel −1) passiert die Prüfung und bringt das Programm beim Schließen mit Laufzeitfehler 201 zum Absturz. Ein Wert über 255 tut das beim Abbrechen nach einer Warnung. Die Periodenrechnung begrenzt den Kauf ohnehin auf 20 minus verbleibende Maschinen.

#### 2.2.3 Maschinen: Verschrottung

Eine Liste mit einer Zeile je Maschine des Vorperiodenstands: Typ, Nummer, Kaufpreis und Buchwert (Mio DM), Restlaufzeit (Gesamtlaufzeit), Kapazität (0 bei Maschinen, die noch nicht produktiv sind) und „ja“ oder „nein“ für Verschrottung.

| Eingabe | Einheit | Bereich / Prüfung | Vorbelegung | Wirkung |
|---|---|---|---|---|
| Verschrotten ja/nein | Doppelklick schaltet um | nicht möglich bei Restlaufzeit 0 (die scheiden ohnehin aus) | Stand der Alternative | Maschine scheidet aus; Buchwert als Abgang, Verschrottungskosten laut Umwelt je Maschine (MODELL.md, 4.2) |

OK schreibt alle Markierungen zurück, Abbrechen verwirft sie.

#### 2.2.4 Betriebsstoffe

Je Betriebsstoff eine Zeile mit Verbrauch der Vorperiode, Bestand und der Eingabe Bestellmenge.

| Eingabe | Einheit | Bereich / Prüfung | Vorbelegung | Wirkung |
|---|---|---|---|---|
| Bestellmenge | Stück, ganzzahlig | 0 bis 10.000 | Vorperiode | sofort verfügbar: Deckungsgrad der Maschinen (MODELL.md, 4, Punkte 2 und 3); Mengenrabatt 2 % ab 500, 3,5 % ab 1.000, 5 % ab 1.500 Stück (6, Punkt 3) |

#### 2.2.5 Produktionsmengen

| Eingabe | Einheit | Bereich / Prüfung | Vorbelegung | Wirkung |
|---|---|---|---|---|
| geplante Produktion je Produkt | Stück, ganzzahlig | 0 bis 999.999 (Hilfe: 99.999) | Vorperiode | Fertigungsplan (MODELL.md, 4, Punkt 6); Obergrenze des geplanten Absatzes (2.1.3); Personalbedarf im Einsatzfenster (2.4.11) |
| Präferenzordnung | drei Buchstaben | genau drei Zeichen, enthält A, B und C (Großbuchstaben), sonst „Fehler in der Präferenzordnung (ABC, CAB, ...)“ | Vorperiode | Reihenfolge der Fertigung bei Engpässen (4, Punkt 6) |
| Instandhaltungssatz | % der maximalen Kapazität, ganzzahlig | 50 bis 100 | Vorperiode | nutzbare Kapazität höchstens Satz/100; Instandhaltungskosten (4, Punkte 3 und 7) |

Angezeigt werden außerdem Produktion und Lager der Vorperiode.

#### 2.2.6 Handelsware

| Eingabe | Einheit | Bereich / Prüfung | Vorbelegung | Wirkung |
|---|---|---|---|---|
| Bestellmenge je Produkt | Stück, ganzzahlig | 0 bis 50.000 | Vorperiode | sofort verkaufsfähig (zählt zur verfügbaren Menge, MODELL.md, 5.6), Einkauf zum Grundpreis laut Umwelt, Verbindlichkeiten (6, Punkt 5) |

Angezeigt werden die Grundpreise je Stück und die Bestellmenge der Vorperiode.

### 2.3 Finanzen

Das Menü Finanzen enthält Bilanz, GuV und Selbstkosten (reine Anzeigen, siehe 3.4), Zahlungsverhalten, Kredite und Finanzanlagen.

#### 2.3.1 Zahlungsverhalten

Angezeigt werden das Intervall des Anteils früh zahlender Kunden (laut Umwelt), die Obergrenze des Debitorenskontos und der Kreditorenskontosatz, den die Lieferanten gewähren.

| Eingabe | Einheit | Bereich / Prüfung | Vorbelegung | Wirkung |
|---|---|---|---|---|
| Debitorenskontosatz | % ganzzahlig, Feld und Schieberegler | 0 bis Obergrenze laut Umwelt | Vorperiode (auf ganze % abgeschnitten) | Anteil der Kunden, die sofort mit Skonto zahlen (MODELL.md, 6, Punkt 6) |
| Skontoinanspruchnahme | % ganzzahlig, Feld und Schieberegler | 0 bis 100 | Vorperiode | Anteil der Einkäufe, die sofort mit Lieferantenskonto bezahlt werden (6, Punkt 5) |

Feld und Schieberegler gleichen sich gegenseitig ab. Beim OK speichert das Programm zuerst, wenn beide Werte die Obergrenze nicht überschreiten; eine Untergrenze wird dabei nicht geprüft. Erst danach laufen die normalen Prüfungen, die einen negativen Wert melden, der dann aber schon gespeichert ist. Liegt ein Wert über der Grenze, wird stillschweigend nichts gespeichert. Es sind nur ganze Prozent möglich. Nebenbei schreibt das OK zwei Umweltwerte (Skontoobergrenze und Kreditorenskonto) auf ganze Prozent abgeschnitten zurück.

#### 2.3.2 Kredite

| Eingabe | Einheit | Bereich / Prüfung | Vorbelegung | Wirkung |
|---|---|---|---|---|
| geplanter langfristiger Kredit | DM, nur Ziffern, 8 Zeichen | 0 bis 9.000.000 und kleiner als der Spielraum | Wert der Alternative | Zufluss in der Kasse; Tilgung in zwei Hälften nach 4 und 5 Perioden, Quartalszins (MODELL.md, 6, Punkt 1) |
| geplanter mittelfristiger Kredit | DM, wie oben | wie oben | Wert der Alternative | Zufluss; Tilgung nach 3 Perioden auf einmal (6, Punkt 1) |

Spielraum: Kreditrahmen = (gezeichnetes Kapital + Rücklagen − Verlustvortrag) · Faktor laut Umwelt. Der Spielraum für den langfristigen Kredit ist dieser Rahmen minus (geplanter mittelfristiger Kredit + bestehende mittelfristige Kredite − deren fällige Tilgung), entsprechend umgekehrt. Jede Eingabe wird sofort geprüft; ist der Wert nicht strikt kleiner als der Spielraum, piept das Programm und stellt den alten Text wieder her. OK speichert beide Werte, Abbrechen nichts.

Angezeigt werden Laufzeiten und Zinssätze (lang, mittel, Überziehung), bestehende Kredite, fällige Tilgungen, geplante Kredite, der Kreditrahmen, der verbleibende Spielraum und ein Tilgungsplan in TDM über sechs Perioden mit einer Zeile für die geplanten Kredite.

Fehler:

- Der Tilgungsplan rechnet die Zinsen der geplanten Kredite mit dem vollen Jahreszins, die Periodenrechnung mit einem Viertel. Der Plan zeigt also das Vierfache.
- Bei einer abgelehnten Eingabe im mittelfristigen Feld wird der Text des langfristigen Feldes hineinkopiert. Weil der gespeicherte Text kein Endezeichen hat, können Restzeichen erscheinen.

#### 2.3.3 Finanzanlagen

| Eingabe | Einheit | Bereich / Prüfung | Vorbelegung | Wirkung |
|---|---|---|---|---|
| langfristige Anlage | DM, nur Ziffern | 0 bis 9.000.000 | Wert der Alternative | Zins und Fälligkeit (MODELL.md, 6, Punkt 2) |
| mittelfristige Anlage | DM | 0 bis 9.000.000 | Wert der Alternative | wie oben |
| Anlage mit gesetzlicher Kündigungsfrist (Tagesgeld) | DM | 0 bis 9.000.000 | Wert der Alternative | wie oben |
| Wertpapiere | DM | 0 bis 9.000.000 | Wert der Alternative | wie oben |
| angenommene Kursänderung der Wertpapiere | % | −100 bis 100, wird darauf begrenzt | 0 | nur für die Planungsanzeige, wird nicht gespeichert |

Die vier Anlagebeträge werden ohne Bereichsprüfung übernommen, sobald sie als Zahl lesbar sind (die Felder haben einen Bereichsprüfer 0 bis 9.000.000; wann er im Fenster Finanzanlagen greift, ist ungeklärt). OK speichert, Abbrechen nichts.

Angezeigt werden Laufzeiten, Zinssätze (für Wertpapiere kein Satz), Bestand, Fälligkeiten der laufenden Periode, der neue Bestand und ein Rückzahlungsplan in TDM über sechs Perioden mit einer Zeile für die geplanten Anlagen. Fehler: Spalte 4 des Rückflusses wiederholt die Fälligkeiten der Periode 3; die Planzeile rechnet mit vollem Jahreszins und festen Laufzeiten, die Periodenrechnung mit einem Viertel und Laufzeiten laut Umwelt.

### 2.4 Personal

Alle Personalfunktionen laufen über das Personalfenster (Menü Personal). Sie schreiben direkt in die Personaldatei der aktuellen Alternative, nicht in den Unternehmensdatensatz; „Datei laden“ macht sie nicht rückgängig.

#### 2.4.1 Personalfenster und Liste

Beim Öffnen geschieht dreierlei:

1. Die Personalparameter der Periode (Tariflöhne, Kosten, Fristen) werden geladen.
2. Die Abfindungsvorberechnung läuft (2.4.15). Fehlt die Steuerdatei `ABF<u>.DAT`, öffnet sich das Fenster nicht.
3. Die Liste wird gefüllt. Wer genau das Pensionierungsalter erreicht hat, bekommt dabei das Kennzeichen „Pensionierung“, das sofort in die Datei geschrieben wird.

Eine Listenzeile enthält Personalnummer, Name, Qualifikation, Leistungsgrad (LG), Alter, Einsatzstelle (Ma1 bis Ma4, Mark, F&E, Vert, Verw, neu; GF für jede b5) und die Statustexte krank, Qualifizierung, Inhouse Train., Frühpensionierung, Kuendigung, ges. Pensionierung, Kurzarbeit, Mindereinsatz. Der Lohn steht nicht in der Zeile, obwohl die Überschrift „Lohn/G“ lautet. Die Liste erlaubt Mehrfachauswahl.

| Knopf | Funktion | Abschnitt |
|---|---|---|
| Personalkartei / Doppelklick | Karteikarte mit allen Aktionen für die markierten Personen | 2.4.2 |
| Qualifizieren | Kartei im Modus Qualifizierung | 2.4.3 |
| Fortbildung | Inhouse-Training | 2.4.4 |
| Entlassung | Entlassung | 2.4.5 |
| Frühpensionierung | Frühpensionierung | 2.4.6 |
| Mindereinsatz | Mindereinsatz | 2.4.7 |
| Lohn | Lohn einer Person | 2.4.8 |
| Lohnänderung | prozentuale Änderung für alle Markierten | 2.4.9 |
| Kurzarbeit | Kurzarbeit je a-Stufe | 2.4.10 |
| Personaleinsatz | Einsatzplanung und Bedarf | 2.4.11 |
| Bestand | Bestandsstatistik | 2.4.12 |
| Beschaffung: Anforderung | Personalanforderungen | 2.4.13 |
| Beschaffung: Auswahl | Bewerberauswahl | 2.4.14 |

Solange das Personalfenster offen ist, sind Alternative wechseln, Alternative kopieren und die Modellrechnung gesperrt.

#### 2.4.2 Personalkartei

Die Kartei läuft der Reihe nach über die markierten Personen („i. von n markierten“, Knöpfe hoch und runter). Sind mehr als 30 Personen markiert, setzt das Programm die Zahl auf 100; die Navigation kann dann in leere Plätze laufen.

Die Karte zeigt: Personalnummer und Name, Qualifikation, Lohn (DM/Std.) oder Gehalt (DM/Per.), Leistungsgrad in der Form „x % ==> y %“ (aktuell und nach der geplanten Maßnahme), Alter, Einsatzstelle (Stelle 7 heißt hier „Finanzen“, sonst „Verwaltung“), die Statustexte und gegebenenfalls „(ist ab Per. p weg)“.

Vor jeder Maßnahme läuft eine Vorprüfung. Schlägt sie fehl, öffnet sich die Karte im Modus „gesperrt“: Feld „darf nicht“, Knopf „Info“ zeigt den Grund. Die Gründe sind:

| Code | Grund |
|---|---|
| 1 | Frühpensionierungsalter nicht erreicht |
| 2 | niedrigste Qualifikation, kein Mindereinsatz möglich |
| 3 | Entlassung läuft schon, nicht mehr rücknehmbar |
| 4 | scheidet nächste Periode aus |
| 5 | Qualifizierung nächste Periode, Mindereinsatz sinnlos |
| 6 | geht nächste Periode in Pension, Entlassung nicht möglich |
| 7 | gesetzliches Pensionsalter erreicht, Pensionierung nicht rücknehmbar |
| 8 | bereits entlassen, keine Frühpensionierung |
| 9 | in Training oder Qualifizierung, Entlassung sinnlos |
| 10 | bereits frühpensioniert, keine Entlassung |
| 12, 13, 14 | Frühpensionierung, Krankheit, Kündigung: „Dieser Mitarbeiter kann nicht entwickelt werden.“ |
| 15 | in dieser Periode gesperrt, in der letzten Periode entwickelt |
| 16 | höchste Qualifikation |
| 17 | in einem Qualifizierungslehrgang |
| 18 | durch die letzte Entwicklungsmaßnahme gesperrt |
| 19 | Inhouse-Training bereits geplant |

Nach jeder Karte wird der Datensatz zurückgeschrieben, auch nach Abbrechen oder Schließen. Änderungen in der Karte bleiben also immer erhalten.

#### 2.4.3 Qualifizieren

| Eingabe | Einheit | Bereich / Prüfung | Vorbelegung | Wirkung |
|---|---|---|---|---|
| Qualifizieren ja/nein | Knopf | gesperrt bei höchster Stufe (a4, b5), laufendem Lehrgang aus früherer Periode, Entwicklung in der Vorperiode, Kündigung, Krankheit, geplantem Inhouse-Training | aktueller Stand | Lehrgang über die Dauer laut Parametern; die Person liefert in dieser Zeit keine Produktionsminuten. Kosten laut Parametern werden bei Lehrgangsende gebucht. Erfolg zufällig mit der Erfolgsquote der Stufe: Qualifikation +1, Ziel-LG 100, LG sinkt um 0 bis 19 (MODELL.md, 3.1). Wirkt positiv auf die Kultur (3.4). |

Die Karte zeigt „Ausbildung von <q> nach <q+1>“ und „Entstehende Kosten“. SP2 bucht nichts. Wegen der Sperre nach einer Entwicklungsmaßnahme ist für eine Person höchstens jede zweite Periode eine Maßnahme möglich. Die in der Hilfe genannte Warnung bei einem Leistungsgrad unter 90 % gibt es weder in SP2 noch in LE1.

#### 2.4.4 Fortbildung (Inhouse-Training)

| Eingabe | Einheit | Bereich / Prüfung | Vorbelegung | Wirkung |
|---|---|---|---|---|
| Erhöhung des Leistungsgrads | LG-Punkte, Schieberegler | 0 bis 15; gesperrt bei Kündigung, Krankheit, laufender Qualifizierung oder Entwicklung in der Vorperiode | 0 oder ein schon geplantes Training | während der Periode sinkt der LG um den Betrag, danach steigt er auf LG + Betrag (Ziel-LG, nicht durch MAXLG begrenzt). Kosten = Betrag · Trainingskosten je LG-Punkt der Stufe, gebucht als Trainingskosten (MODELL.md, 3.1, 3.2). Wirkt positiv auf die Kultur (3.4). |

Die Karte zeigt „<LG − Betrag> % ==> <LG + Betrag> %“ und die Kosten in DM. Die Werte werden beim Schließen der Karte angewendet.

#### 2.4.5 Entlassung

| Eingabe | Einheit | Bereich / Prüfung | Vorbelegung | Wirkung |
|---|---|---|---|---|
| Entlassung ja/nein | Knopf | gesperrt bei Pensionierung, laufender Qualifizierung oder Training, Frühpensionierung, schon laufender Entlassung oder Kündigung | aktueller Stand | beim Schließen der Karte: Austrittsperiode = aktuelle Periode + Kündigungsfrist der Stufe, LG sofort · 0,75. Austritt, Abfindung und Rückkehr in den Arbeitsmarkt mit LG · 4/3 (MODELL.md, 3.1). Wirkt negativ auf die Kultur (3.4). |

Die Karte zeigt „Abfindungskosten“ (vorberechnete Abfindung, siehe 2.4.15). Rücknahme ist nur innerhalb derselben Kartensitzung möglich; danach meldet die Vorprüfung Code 3.

#### 2.4.6 Frühpensionierung

| Eingabe | Einheit | Bereich / Prüfung | Vorbelegung | Wirkung |
|---|---|---|---|---|
| Frühpensionierung ja/nein | Knopf | Setzen nur ab Frühpensionierungsalter und ohne Entlassung; Rücknahme nicht ab gesetzlichem Pensionsalter | aktueller Stand | Austritt in der nächsten Periode, Abfindung · 1,1 (MODELL.md, 3.1) |

Die Karte zeigt „Abfindungskosten“ = vorberechnete Abfindung · 1,1.

#### 2.4.7 Mindereinsatz

| Eingabe | Einheit | Bereich / Prüfung | Vorbelegung | Wirkung |
|---|---|---|---|---|
| Mindereinsatz ja/nein | Knopf | nicht bei a0 und b0, nicht bei Pensionierung, nicht bei laufender Qualifizierung; Entlassene mit Austritt in der Vorperiode (Fehler, siehe unten) | aktueller Stand | Qualifikation sofort eine Stufe niedriger (zählt so in Einsatz, Bedarf und Liste), Lohn unverändert. Die Periodenrechnung behandelt das Kennzeichen als Beförderung: Stufe +1, Zähler Beförderungen, positiv für die Kultur (MODELL.md, 3.1, 3.4). |

Die Vorprüfung soll Personen ausschließen, die nächste Periode wegen Entlassung ausscheiden, vergleicht aber mit der Vorperiode statt der Folgeperiode.

#### 2.4.8 Lohn einer Person

| Eingabe | Einheit | Bereich / Prüfung | Vorbelegung | Wirkung |
|---|---|---|---|---|
| Lohn (a-Stufen) | DM je Stunde, Feld und Schieberegler (2 DM je Schritt) | Tariflohn der Stufe bis 200 | aktueller Lohn | Lohnkosten (MODELL.md, 3.2), Lohnniveau gegenüber dem Markt (Fluktuation, 3.1) |
| Gehalt (b-Stufen) | DM je Periode, Schieberegler in 1.000-DM-Schritten | Mindestgehalt der Stufe bis 900.000 | aktuelles Gehalt | wie oben |

Die Karte zeigt „Mindestlohn“. Ein OK-Knopf gibt es nur, wenn die Karte aus der Gesamtkartei heraus in diesen Modus gewechselt hat; dann wird der eingegebene Wert auf das Maximum begrenzt und auf den Tarif angehoben. Wird der Modus direkt über den Knopf „Lohn“ geöffnet, fehlt das OK: Es zählen nur Änderungen über den Schieberegler. Ein getippter Wert wird nur übernommen, wenn danach der Schieberegler bewegt wird, und dann ohne Obergrenze.

#### 2.4.9 Lohnänderung in Prozent

| Eingabe | Einheit | Bereich / Prüfung | Vorbelegung | Wirkung |
|---|---|---|---|---|
| prozentuale Lohnänderung für die markierten Personen (höchstens 350) | % ganzzahlig, Feld und Schieberegler | −100 bis 100 | 0 | neuer Lohn = Lohn · (1 + % / 100), danach a-Stufen auf Tarif bis 200 DM/Std., b-Stufen auf Tarif bis 999.999 DM begrenzt; sofort in die Datei geschrieben |

Auch nach Abbrechen läuft die Schleife mit 0 % und zieht alle markierten Löhne in die erlaubten Bereiche.

#### 2.4.10 Kurzarbeit

Je a-Stufe ein Kästchen mit der Anzeige der Kurzarbeitsstunden.

| Eingabe | Einheit | Bereich / Prüfung | Vorbelegung | Wirkung |
|---|---|---|---|---|
| Kurzarbeit je a-Stufe | ja/nein | nicht, wenn in dieser Periode schon Bewerber dieser Stufe eingestellt wurden; nicht in zwei Perioden hintereinander | gesetzt, wenn jemand der Stufe Kurzarbeit hat | für alle Personen der Stufe: Kurzarbeit an, Überstunden auf 0 |
| Kürzung | Stunden je Periode, ganzzahlig | 0 bis 192 (a0 bis a2), 168 (a3), 144 (a4) | 0 | Produktionsminuten und Lohn mit (Stunden − Kürzung) (MODELL.md, 3.2); negativ für die Kultur (3.4) |

Nach der Stundeneingabe zeigt ein Fenster „Lohnersparnis“ die Ersparnis insgesamt (Kürzung · Summe der Stundenlöhne der Stufe) und im Durchschnitt je Person. Die Beschriftungen der Einheiten sind vertauscht, und die Rechnung zählt auch Kranke, Ausscheidende und Personen in Qualifizierung mit. Ist die Stufe nicht besetzt, kommt der Hinweis, dass die Kurzarbeit keine Auswirkungen hat. OK schreibt in die Personaldatei, Abbrechen nichts. Während Kurzarbeit einer Stufe geplant ist, sperrt die Bewerberauswahl diese Stufe (2.4.14).

#### 2.4.11 Personaleinsatz und Bedarf

Ein eigenes Fenster mit zwei Ansichten (Produktion, Absatz/Verwaltung). Ein Raster zeigt die Zahl der Personen je Stufe (Spalten) und Einsatzstelle (Zeilen: Maschinen 1 bis 4 bzw. Marketing, F&E, Vertrieb, Verwaltung; Zeile 5 „neu“). In der Verwaltungsansicht gibt es eine sechste Spalte für b5 (Geschäftsführung). Personen in Qualifizierung oder krank zählen nicht. Ein Doppelklick auf ein Feld listet dessen Personen mit Arbeitsstunden (Produktion) und LG. Unten steht „Umsetzungen : <Zahl>“.

Zuordnen geht nur per Ziehen und Ablegen: Person aus der Liste auf ein Feld derselben Spalte (Zeilen 1 bis 4) ziehen. Es gibt keine Tastatur, keine automatische Zuordnung und keine Überstundeneingabe. Eine eingesetzte Person kann nicht nach „neu“ zurück.

| Eingabe | Einheit | Bereich / Prüfung | Vorbelegung | Wirkung |
|---|---|---|---|---|
| Einsatzstelle | Ziehen auf ein Feld | nur innerhalb der eigenen Stufe; a-Stufen nur an Maschinen, b-Stufen nur in Abteilungen; b5 auf jede Abteilung (gilt dann als Geschäftsführung) | aktuelle Stelle | Produktionsminuten je Maschinentyp (MODELL.md, 3.2 und 4, Punkt 4); Ist-Besetzung der Verwaltung (3.3) |

Nebenwirkungen jeder Zuordnung:

- Umsetzung (Wechsel von einer besetzten Stelle auf eine andere): Zähler +1 und LG −3. Der Zähler wird beim Schließen in `fin\ums<u>_<alt>.idt` geschrieben und senkt die Kultur um 0,002 je Umsetzung (MODELL.md, 3.4).
- a-Stufen: Die Überstunden werden auf 0 gesetzt, weil die Eingabe entfernt wurde. Wer vorher 10 oder mehr Überstunden hatte, gewinnt dadurch 3 oder 4 LG-Punkte. Beides wird verrechnet; zum Beispiel ergibt eine Umsetzung mit vorher 25 Überstunden +1 LG.

Bedarf (es gibt keinen eigenen Bedarfsdialog, der Bedarf ist im Raster eingezeichnet):

- Produktion: Für jedes Feld werden der Bedarf an Minuten (aus der geplanten Produktion der Alternative, Maschinenzeit je Stück und Minutenfaktor laut Umwelt) und die Differenz (verfügbare Minuten − Bedarf) angezeigt. Farben: Differenz unter −5.000 rot, unter 0 gelb, unter 28.000 grün, darüber rot (überbesetzt).
- Verwaltung: Soll je Abteilung = je 20.000 DM Budget eine Person, Verwaltung Kopfzahl div 20 + 1, verteilt über b0 bis b4 im Verhältnis 1 : 1 : 3 : 2 : 1 (gleiche Formel wie MODELL.md, 3.3). Farbe grün bei Ist ≥ Soll, gelb bei Ist > 0, sonst rot. Geschäftsführung: Soll 1 bis 100 Beschäftigte, 2 bis 500, sonst 3; zu viele b5 werden wieder rot.

Wichtige Nebenwirkung: Die Ansicht Produktion berechnet die verfügbaren Minuten je Maschinentyp und Stufe neu und schreibt sie in die Alternative. Genau diese Werte nutzt die Periodenrechnung als Personalgrenze. Wird die Ansicht nie geöffnet, bleiben die Werte der Vorperiode stehen.

Berechnet, aber nicht angezeigt werden die Maschinenauslastung, die Kapazitätsreserve, die Betriebsstoff- und die Rohstoffbilanz. Das sind Reste der entfernten Planungsfunktion.

#### 2.4.12 Bestand

Nur Anzeige. Je Stufe a0 bis b5: Bestand, Zugänge (neu), Kündigung, krank, Lehrgang, Pensioniert. Nullen erscheinen leer. Lohnklassen und die Summe der b-Stufen werden berechnet, aber nicht gezeigt.

#### 2.4.13 Beschaffung: Anforderungen

Die Anforderungsliste zeigt Qualifikation, Stundenlohn oder Gehalt, Beschaffungsweg und Anzahl, sortiert nach Qualifikation, Lohn und Weg. Mehrere Zeilen derselben Stufe sind erlaubt. Knöpfe: Einfügen, Entfernen, alle löschen (mit Rückfrage), Autofunktion. Doppelklick bearbeitet eine Zeile. OK schreibt die Liste (Zeilen mit Anzahl 0 fallen weg), Abbrechen verwirft alle Änderungen.

Anforderungsprofil (Einfügen oder Doppelklick):

| Eingabe | Einheit | Bereich / Prüfung | Vorbelegung | Wirkung |
|---|---|---|---|---|
| Qualifikation | Auswahl a0 bis b5 | Liste | a0 beim Einfügen | Wechsel setzt alle Felder auf die Vorgaben der Stufe zurück |
| Leistungsgrad | % | keine Prüfung, 3 Zeichen | 100 | Zuordnung im Arbeitsmarkt (MODELL.md, 3.5) |
| Lohn / Gehalt | DM/Std. bzw. DM/Per. | keine Prüfung, 9 Zeichen | Tarif der Stufe (beim Einfügen 10,00) | Rangfolge der Anforderungen und Lohn des Eingestellten (3.5) |
| Alter | Jahre | keine Prüfung, 2 Zeichen | 20 bis 58 je Stufe | Gleichstand bei der Zuordnung (3.5) |
| Anzahl | Personen | keine Prüfung, 2 Zeichen (also auch −9 bis 99) | 1 | Zahl der gesuchten Personen |
| Beschaffungsweg | Arbeitsamt, Anzeigenwerbung, Personalberatung | keine | je Stufe (siehe unten) | Kosten je Person laut Parametern |

Vorgaben bei Wechsel der Stufe: Alter 20 (a0, b0), 30 (a1, b1, b2), 40 (a2, b3), 50 (a3, b4), 58 (a4, b5); Lohn = Tarif; LG 100; Weg Arbeitsamt für a0 bis a2, b0, b1, Anzeige für a3, b2 bis b4, Personalberatung für a4 und b5.

Die Karte zeigt die Beschaffungskosten = Kosten je Person des Wegs und der Stufe · Anzahl. Genau dieser Betrag wird in der Periodenrechnung gebucht, auch wenn kein Bewerber gefunden wird (MODELL.md, 3.5), und bei negativer Anzahl negativ. Testspiel, Periode 2: Personalberatung 12.000 bis 25.000 (a) bzw. 12.000 bis 30.000 DM (b), Anzeige 4.500 bis 7.000 bzw. 4.500 bis 10.000, Arbeitsamt 1.000 bis 2.000 bzw. 1.100 bis 2.000 DM je Person.

Das Profil hat nur einen OK-Knopf. Wird es anders geschlossen, bleibt der Datensatz wie er war; beim Einfügen wird die Zeile trotzdem angehängt. Nach dem Bearbeiten wird nicht neu sortiert.

Autofunktion: Ein Dialog fragt je Stufe eine Anzahl ab (vorbelegt 0, ungeprüft). Dann wird die Liste geleert und je Stufe mit Anzahl > 0 eine Anforderung erzeugt: Weg nach einer eigenen Zuordnung (a0 bis a2, b0, b1 Arbeitsamt; a3, a4, b2, b3 Anzeige; b4, b5 Personalberatung; weicht von den Profilvorgaben ab), LG zufällig 81 bis 149, Lohn und Alter als Durchschnitt der eigenen Belegschaft dieser Stufe oder, wenn niemand da ist, zufällig aus festen Bändern. Auch Abbrechen leert die Liste.

Anforderungen gelten eine Periode.

#### 2.4.14 Beschaffung: Bewerberauswahl

Die Liste zeigt die Bewerber, die die letzte Periodenrechnung dem Unternehmen zugeordnet hat: Nummer, Name, Qualifikation, LG, Lohn, Alter, „einstellen ja/nein“ (Vorbelegung nein). Ohne Angebote: „Keine Angebote vorhanden!“.

| Eingabe | Einheit | Bereich / Prüfung | Vorbelegung | Wirkung |
|---|---|---|---|---|
| einstellen ja/nein | Doppelklick; „alle einstellen“, „keine(n) einstellen“ | gesperrt für a-Stufen mit geplanter Kurzarbeit (Warnung) | nein | wird sofort in die Bewerberdatei geschrieben |
| Speichern (OK) | Rückfrage „... stellen sie diese unwiderruflich ein ...“ | Ja oder Nein | | Eingestellte erhalten eine neue Personalnummer, Einsatzstelle „neu“, Eintrittsperiode = aktuelle Periode, angebotener Lohn; sie stehen sofort in der Belegschaft |

Nebenwirkungen:

- Die abgelehnten Bewerber bleiben in der Bewerberdatei und gehen in der nächsten Periodenrechnung verloren, statt in den Arbeitsmarkt zurückzukehren. Wer auf „ja“ gesetzt, aber nie gespeichert wurde, kehrt dagegen zurück (siehe Abschnitt 5).
- Die Bewerberdatei wird je Alternative geführt. Derselbe Bewerber kann daher in mehreren Alternativen eingestellt werden.
- Neu Eingestellte sind nicht eingesetzt, bis sie im Personaleinsatz zugeordnet werden.
- Wer in dieser Periode Bewerber einer Stufe eingestellt hat, kann für diese Stufe keine Kurzarbeit mehr anordnen (2.4.10).

#### 2.4.15 Abfindungsvorberechnung

Beim Öffnen des Personalfensters berechnet SP2 für jede Person die Abfindung vor:

- Basis = 1,5 · Stundenlohn · Stunden (a-Stufen) bzw. 1,5 · Gehalt (b-Stufen), ganzzahlig abgeschnitten.
- Ist die Basis höher als der gespeicherte Wert, wird sie übernommen.
- Bei 4 und mehr Perioden Betriebszugehörigkeit: Abfindung = gespeicherter Wert · (Perioden/4) · 1,1.

Weil der Faktor auf den schon gespeicherten Wert angewendet wird, wächst die Abfindung von Mal zu Mal (Zinseszins). Eigentlich soll die Rechnung einmal je Periode laufen; für die Alternativen 2 bis 4 läuft sie wegen eines Lesefehlers bei jedem Öffnen des Fensters. Die Periodenrechnung nimmt diesen Wert, wenn er positiv ist, und ersetzt damit ihre eigenen Faktoren (1,5 bei Entlassung, 3 bei Pensionierung; MODELL.md, 3.1). Nur die 1,1 der Frühpensionierung kommt noch dazu.

#### 2.4.16 Personaldateien und Alternativen

Alle vier Alternativen teilen sich eine Arbeitsdatei für Belegschaft, Anforderungen und Bewerber. Beim Wechsel der Alternative wird die Arbeitsdatei als Kopie der alten Alternative abgelegt und die Kopie der neuen geladen. Fehlt die Kopie der neuen Alternative, bleibt die Arbeitsdatei, und die neue Alternative erbt den Personalstand der alten.

Die Periodenrechnung liest die Arbeitsdatei, also den Personalstand der Alternative, die zuletzt aktiv war, nicht den der gewählten Alternative. Den Zähler der Umsetzungen nimmt sie dagegen aus der gewählten Alternative. Stimmen beide nicht überein (zum Beispiel ohne reguläres Abmelden), passen Unternehmensdatensatz und Personal nicht zusammen.

Die Verzeichnisse `persdat\TMP` und `persdat\TMP\BESCH` müssen existieren; die Programme legen keine Verzeichnisse an.

## 3. Werkzeuge der Spielerinnen und Spieler

### 3.1 Marktforschungsbericht

Kosten und Buchung: siehe 2.1.4. Hilfetext: „Die Kosten ... sind bereits erfasst. Sie können nun ohne weitere Kosten beliebig oft ...“.

Datenquelle ist die Marktstatistik `greennam.<u>` mit dem Stand nach der letzten gerechneten Periode. Ist die Datei nicht lesbar: „Der Dateizugriff ist momentan nicht möglich. Bitte versuchen sie es später noch einmal.“; die Kosten sind trotzdem gebucht.

Zwölf Seiten, gewählt über Knöpfe:

| Seite | Knopf | Inhalt | Unternehmen |
|---|---|---|---|
| 1 | Produktion | Verteilung der Produktion auf A, B, C in % | alle |
| 2 | Prod.pol. | Verteilung der F&E-Ausgaben in % | alle |
| 3 | Distribution | Verteilung der Vertriebsausgaben in % | alle |
| 4 | Komm.pol. | Verteilung der Werbeausgaben in %, dazu das Symbol des Cannes-Gewinners mit Nummer | alle |
| 5 | Preise | Preis je Produkt | alle |
| 6 | Marktanteile | Marktanteil je Produkt in % | alle |
| 7 | Absatzmengen | Absatz in Stück je Produkt | alle |
| 8 | Umsatz | Umsatz je Produkt und gesamt, beides in TDM (Überschrift sagt für den Gesamtumsatz DM) | alle |
| 9 | Personal | „Qualifikation A“ = Summe a0 bis a4, „B“ = ein einzelner Verwaltungswert (Feld 0x8f0, in MODELL.md, 3.3 die Soll-Zahl der Verwaltung) | alle |
| 10 | GuV | kumulierter Gewinn, Gewinn der laufenden Periode, Gesamtumsatz (TDM) | alle |
| 11 | Rohstoffe | je Rohstoff Marktvolumen, eigene Bestellung, Preisabweichung vom Durchschnitt in %, Anteil am Gesamtvolumen in % | nur eigenes |
| 12 | Kennzahlen | GK-, Umsatz- und EK-Rentabilität, Liquidität, ROI, Verschuldungsgrad | nur eigenes |

Seiten 1 bis 4 zeigen Anteile innerhalb eines Unternehmens, nicht absolute Beträge. In den Tabellen bleiben Nullwerte leer. Die Spielleitung kann auf den Seiten 11 und 12 jedes Unternehmen wählen.

Eine Absatzprognose mit Trend- und Korrelationsanalyse, wie sie die DOS-Hilfe beschreibt, gibt es im Windows-Spielerprogramm nicht. Einziger Rest ist die Option „eigene Absatzprognose“ in der Modellrechnung (3.2).

Der Kauf beeinflusst auch die Modellrechnung: Mit gekaufter Marktforschung rechnet sie den Rohstoffmarkt bei Knappheit über die Preisrangfolge aller Unternehmen, ohne über einen Durchschnittspreis.

### 3.2 Modellrechnung

Die Modellrechnung (Menü Datei oder Service) ist die Was-wäre-wenn-Rechnung des Teams. Für eine Alternative oder zwei nebeneinander rechnet sie die wichtigsten Ergebnisse der kommenden Periode für das eigene Unternehmen. Nichts davon geht in das Spiel ein; LE1 liest das Ergebnis nie. Sie ist gesperrt, solange das Personalfenster offen ist.

Schritt 1, Dialog „Entwicklungsfaktoren für die Modellrechnung“ (nur Ziffern, Prüfung beim OK mit „Value is not in the range ...“):

| Eingabe | Einheit | Bereich | Vorbelegung |
|---|---|---|---|
| Preisentwicklung je Rohstoff | % | 50 bis 150 | gespeicherter Wert, abgeschnitten (nach jeder Periode 100) |
| Nachfrageentwicklung je Rohstoff | % | 50 bis 150 | wie oben |
| Absatz: Marktwachstumsfaktor je Produkt | % | 50 bis 150 | wie oben |
| oder: eigene Absatzprognose je Produkt | Stück | 0 bis 150.000 | 0 |
| Wertpapierverzinsung | % p. a. | 0 bis 100 | Umweltsatz · 100, abgeschnitten (aus 4,5 wird 4) |
| Forderungsausfall | % | 0 bis 100 | Umweltsatz · 100, abgeschnitten (aus 0,5 wird 0) |
| eine Alternative / zwei vergleichen | Auswahl | | eine |
| erste und zweite Alternative | Auswahl 1 bis 4 | | 1 und 2 |

Die Faktoren werden in allen vier Alternativen gespeichert und bleiben bis zum Periodenende erhalten.

Schritt 2: Rechnung und Ergebnisfenster mit 7 Seiten (eine Alternative) oder 14 Seiten (zwei nebeneinander), geblättert mit Bild auf und Bild ab:

1. Produktionsdaten: Lager, Handelsware, geplante und realisierte Produktion.
2. Maschinenbestand: Maschinen, Kapazität, Instandhaltungssatz, Auslastung.
3. Rohstoffmarkt und Rohstoffdaten: Gebot, Bestellung, erwartete Lieferung, Verbrauch, Endbestand.
4. Betriebsstoffe.
5. Absatz: verfügbare Menge, geplanter Absatz, Prognoseabsatz, Preis.
6. Absatz: Budgets in TDM.
7. und 8. Aktiva und Passiva.
9. und 10. Gewinn- und Verlustrechnung.
11. bis 13. Kalkulation je Produkt.
14. Lagerraum.

Was gerechnet wird, im Vergleich zur Periodenrechnung (MODELL.md):

| Bereich | Modellrechnung | Abweichung von der Periodenrechnung |
|---|---|---|
| Personal | Lohn-, Gehalts-, Überstunden-, Trainings-, Qualifizierungs- und Abfindungskosten aus der Personaldatei der Alternative | kein Zufall, keine Alterung, keine Einstellungen, kein Arbeitsmarkt. Rekrutierungskosten werden unter einem falschen Dateinamen gesucht und sind daher praktisch immer 0. |
| Produktion | Kopie der Fertigungsrechnung (MODELL.md, 4) | keine |
| Rohstoffmärkte | Zuteilung mit den Faktoren aus Schritt 1; die anderen Unternehmen mit ihren Daten der Vorperiode | keine 80-%-Quote nach Bestellmenge; ohne Marktforschung eine Schätzformel über den Durchschnittspreis; keine Fortschreibung des Marktvolumens |
| Maschinen | vereinfachte Abschreibung, Verschrottung, Kauf bis 20 | vereinfacht |
| Absatz | eigenes Modell: Nachfragekurve geteilt durch n, Marktpreis der Vorperiode, Wachstumsfaktor, Zuschläge für Werbung, Vertrieb, F&E (Budget der Vorperiode) und Image | kein Wettbewerb um Preisränge; Vertriebsgrenze bei einer Vertriebskraft je 11.111 Stück (Periodenrechnung: etwa 18.500); ohne Vertriebskraft wird der Absatz 0 statt 5 %; gekürzt auf Verfügbarkeit und geplanten Absatz |
| Finanzen | Kopie der Kassen- und Abschlussrechnung (MODELL.md, 6) | keine Sonderzahlung, keine Mietlagerrechnung, kein Konkurs, keine Kennzahlen, kein Leitzins; Wertpapierzins und Forderungsausfall aus Schritt 1; Vertriebsstückkosten je geplanten statt realisierten Absatz; ein Bilanzungleichgewicht ab 1 DM wird in den Überziehungskredit gebucht |

Im Modus „eigene Absatzprognose“ ersetzt die eingegebene Menge den berechneten Absatz und wird auch als geplanter Absatz verwendet.

Nach dem Schließen sind die Entscheidungen wieder wie vorher. Bleibende Nebenwirkungen: die Entwicklungsfaktoren in allen vier Alternativen; die Personalkopien werden mit der Arbeitsdatei überschrieben; in der Arbeitsdatei stehen danach die berechneten Kosten je Person. Außerdem schreibt die Rechnung Kontrolldateien in `arbdat\kontroll\`.

### 3.3 Alternativen wechseln und kopieren

Beide Befehle gehen nur, wenn kein anderes Fenster offen ist („Zuerst müssen alle Fenster geschlossen werden !“).

- Alternative wechseln: Auswahl unter den drei anderen Alternativen. Die Unternehmensdaten werden nicht kopiert, die Personaldateien werden getauscht (2.4.16). Die Statusleiste zeigt die neue Alternative.
- Alternative kopieren: Ziel ist eine der drei anderen. Kopiert werden der ganze Unternehmensdatensatz, der Zähler der Umsetzungen und die Personaldateien. Die aktuelle Alternative bleibt aktiv.

### 3.4 Berichte

- Ergebnisbericht (Menü Datei): Textanzeige von `arbdat\ber_<u>.txt` (bis 1.200 Zeilen) mit Blättern und Sprungdialog zu Umweltdaten, Personalliste, Produktion, Maschinen, Rohstoffe, Produktdaten, Kennzahlen, Bilanz, GuV, Lagerbericht und Kassenbericht. Inhalt siehe MODELL.md, Abschnitt 7.
- Bilanz, GuV, Selbstkosten (Menü Finanzen): Anzeige aus der Finanzstatistik der letzten Periode, in TDM, Selbstkosten in DM je Stück. Die Bilanz zeigt Maschinen, Finanzanlagen, Rohstoffe, Betriebsstoffe, Fertigerzeugnisse und Waren, Forderungen, flüssige Mittel; Kapital, Rücklagen, Gewinn oder Verlustvortrag, Bankverbindlichkeiten, Lieferverbindlichkeiten und gegebenenfalls einen Überbrückungskredit. Bei Konkurs erscheint eine „Konkursbilanz“ mit Begründung und dem Satz „Das Planspiel ist damit für dieses Unternehmen beendet.“ Die GuV folgt dem Gesamtkostenverfahren, die Selbstkosten zeigen Material-, Fertigungs-, Verwaltungs- und Vertriebskosten mit Gemeinkostensätzen.

### 3.5 Statistik

Liniendiagramme über die bisherigen Perioden aus `greennam.<u>`, nur für das eigene Unternehmen: kumulierter Jahresüberschuss, Gesamtumsatz, F&E-, Werbe- und Vertriebsausgaben je Produkt, Personalbestand, Personalkosten, ROI, Liquidität 1. Grades, EK-, Umsatz- und GK-Rentabilität, Verschuldungsgrad, Produktpreise mit Stückkosten, realisierte Absatzmengen, Selbstkosten. Die Zuordnung der Menüpunkte ab ROI ist erschlossen und am Bildschirm zu bestätigen.

### 3.6 Softfacts

Fünf Verläufe über höchstens 30 Perioden: Unternehmensimage (MODELL.md, 5.5), Unternehmenskultur (3.4), Fluktuation (Kündigungen), Leistungsgrad, Krankenstand (Zahl der Kranken). Kultur und Personalgrößen kommen aus der Personalstatistik `P_GR.DAT`. Das ist die einzige Stelle in SP2, an der die Kultur sichtbar wird; in Liste, Karte und Einsatz erscheint sie nicht.

### 3.7 Vergleich

Laut `spec/rahmen_und_leiter.md` zeigt der Vergleich für alle Unternehmen der letzten Periode Marktanteile, Absatzmengen, Umsatz, Preise, Personal, Gewinnzahlen, Kennzahlen, Budgets und die Rohstoffmärkte (Angebot, Liefermenge, Durchschnittspreis, Preisabweichung, Anteil); insolvente Unternehmen sind markiert. Er verwendet dieselben Prozeduren wie der Marktforschungsbericht. Ob der Menüpunkt Vergleich ohne die Marktforschungskosten auf dieselben Daten zugreift, ist ungeklärt.

### 3.8 Mail

- Senden: Empfänger per Kästchen (Unternehmen 1 bis n, Spielleitung, alle), Freitext. Die Nachricht wird mit Kopfzeile „Nachricht von Unternehmen <u>“, Datum und Uhrzeit an das Postfach jedes Empfängers angehängt; das Kennzeichen „neue Post“ wird gesetzt. Jede Nachricht eines Unternehmens geht als Kopie mit Empfängerliste auch an die Spielleitung.
- Empfangen: zeigt das ganze eigene Postfach; danach erlischt das Kennzeichen. Postfächer werden nie geleert.

## 4. Leiterprogramm außerhalb der Periodenrechnung

### 4.1 Neues Spiel

Dialog:

| Eingabe | Bereich |
|---|---|
| Planspielleiter | Name, bis 18 Zeichen gespeichert |
| Anzahl der Unternehmen | 2 bis 20 |
| Größe des Unternehmens | klein, mittel, groß |
| Arbeitsmarkt | 110, 220 oder 350 Bewerber |
| Konjunktur auf dem Arbeitsmarkt | schlecht, mittelmäßig, gut (wählt die Personalparameter) |

Ablauf in Kürze: Steuerdatei und Status neu, Berichte der Periode 0 angelegt, Dateien eines früheren Spiels gelöscht (nicht alle, siehe unten), Umwelt-Voreinstellungen gesetzt, Unternehmensvorlage nach Größe gefüllt (Maschinenpark, Preise, Mengen, Budgets, Eröffnungsbilanz), Rohstoffmärkte (Angebot = n · 20.000/16.000/14.000/10.000 · Größenfaktor, Mindestpreise 7/6/8/11 DM, Preise 10,50/9/12/16,50 DM), Personaldateien aus den Mustern (Namen erhalten je Unternehmen einen Buchstabenzusatz), Bewerberpool, Personalparameter, Marktstatistik, Finanzstatistik, leere Postfächer. Am Ende sind alle Unternehmen gesperrt. Danach legt die Spielleitung die Passwörter fest, ändert bei Bedarf die Umwelt, rechnet „Neue Periode“ (Periode 0) und gibt frei.

Auffällig für den Nachbau:

- Die Eröffnungsbilanz bewertet die Rohstoffbestände mit den Preisen der Umwelt, die vor dem Setzen der neuen Preise im Speicher stehen. Nach einem frischen Programmstart sind das 0, nach einem vorherigen Spiel dessen Preise. Die Startbilanz hängt also davon ab, ob vorher ein Spiel geladen war.
- Einige Umweltbytes werden nicht gesetzt und erben ebenfalls Werte aus dem Speicher.
- Nicht gelöscht werden unter anderem Personaldateien späterer Perioden, alte Finanzarchive und Marktstatistiken für Unternehmensnummern über n.

### 4.2 Editoren der Spielleitung

Alle Felder prüfen beim OK den Bereich. Die Werte gelten ab der nächsten Periodenrechnung.

| Bereich | Dialog | Felder und Bereiche |
|---|---|---|
| Absatz | Produkt A/B/C | Konjunktur (boomt 150 bis schwach 70), externe Effekte (0 bis 50), Gewichtungen Preis, Werbung, Vertrieb, Forschung (10 bis 80 %), Höchstpreis (100 bis 1.200 DM), Wirkungsdauer (1 bis 7 Perioden), maximale Ausgaben (100 bis 600 TDM) |
| Absatz | Mafokosten | 0 bis 1.000 TDM (Voreinstellung 100) |
| Finanzen | Zahlungsverhalten | fünf Sätze (Voreinstellung 90, 20, 4, 0,5, 3 %) |
| Finanzen | Kreditkonditionen | drei Sätze 5 bis 25 %, zwei weitere 1 bis 10 % |
| Finanzen | Anlagebedingungen | drei Sätze 0,5 bis 20 %, Wertpapiere −20 bis 20 % |
| Finanzen | Besteuerung | 1 bis 99 % (Voreinstellung 56) |
| Produktion | Maschinelle Anlagen | Preis 0,5 bis 5 Mio DM, Verschrottung 10.000 bis 200.000 DM, Kapazität 3.000 bis 9.000 KE, Nutzungsdauer 5 bis 20 Perioden |
| Produktion | Rohstoffe | Mindestpreis 5 bis 100 DM, Angebot 0,01 bis 10 Mio |
| Produktion | Betriebsstoffe, Handelsware | Preise 1 bis 100 DM bzw. 1 bis 10.000 DM |
| Personal | Qualifizierung, Inhouse Training, Kurzarbeit/Kündigung, Beschaffung, Tarife, Fluktuation, Krankheit, Pensionierung, Konjunkturdaten | Kosten, Dauer, Erfolgsquote, Fristen, Kanalkosten, Tarife (je Dialog nur ±10 % Lohn und ±40 % Stunden gegenüber dem bisherigen Wert), Quoten, Altersgrenzen 51 bis 99, Wachstum des Arbeitskräfteangebots |
| Personal | Arbeitsmarkt, Unternehmen | Listeneditoren für Bewerberpool und Belegschaft (nicht im Einzelnen entschlüsselt) |

### 4.3 Passwörter, Kontrolle, Deadline, Sonderzahlung, Namen

- Passwortverwaltung: je ein Feld für die Spielleitung und jedes Unternehmen, bis 11 Zeichen, gespeichert in `pass.dta` in einer einfachen Zahlenverschlüsselung. Das Spielleiterpasswort gilt auch als Generalschlüssel im Spielerprogramm.
- Kontrolle: Status anzeigen, alle sperren (verweigert, solange jemand arbeitet), freigeben, rescue (setzt ein Unternehmen auf frei).
- Deadline: Tag, Monat, Jahr (1967 bis 2005), Stunde, Minute; nur Anzeige (1.4). Der Wochentag wird mit einer fehlerhaften Schaltjahrregel für 2000 berechnet, der Tag nicht gegen die Monatslänge geprüft.
- Sonderzahlung: je Unternehmen 0 bis 10.000.000 DM, einmalig in die Kasse der nächsten Periode.
- Namen: Unternehmensnamen bis 20 Zeichen.

### 4.4 Was eine moderne Fassung automatisieren kann

Die folgenden Punkte sind Vorschläge für die drei geplanten Modi, abgeleitet aus dem, was das Original manuell verlangt.

Automatisch (Perioden laufen ohne Eingriff nach Zeitplan):

- Die Deadline wird wirksam: Zum Termin sperrt das System die Eingabe und rechnet die Periode. Im Original ist sie nur Anzeige.
- Freigeben, Sperren und Statusverwaltung entfallen als Handgriffe; die Zustände „working“ und „rescue“ werden durch sitzungsfeste Speicherung überflüssig.
- Umweltdaten folgen einem vorab festgelegten Szenario oder den Voreinstellungen; Mafokosten und Parameter bleiben fest.
- Gewählte Alternative und Personalstand werden beim Termin aus der zuletzt markierten Alternative genommen, ohne Abmeldezwang.

Moderiert (Spielleitung wie im Original, mit Unterstützung):

- Dashboard mit Status aller Teams, Knopf „Periode rechnen“, Umwelteditoren mit den Bereichen aus 4.2 und Hinweis auf die Wirkung.
- Sonderzahlungen, Rescue (Sitzung eines Teams beenden) und Passwortvergabe als Formulare.
- Optional eine harte Deadline mit Erinnerung.

Solo (ein Team gegen Computergegner):

- Neues Spiel mit festen Startwerten, ohne Abhängigkeit vom vorherigen Spiel.
- Die Gegner brauchen eine Entscheidungslogik; das Original liefert dafür keine Vorlage. Brauchbare Bausteine sind die Autofunktion der Personalbeschaffung (2.4.13) und die Modellrechnung als Prognose.
- Periodenrechnung auf Knopfdruck des Teams.

## 5. Auffälligkeiten und Fehler des Originals im Spielerprogramm

Jeder Punkt ist in den Spezifikationen belegt. Die Empfehlung gilt für die neue Fassung.

1. Tortenfenster: Jedes Öffnen mit OK rechnet die Budgets aus der Pixelgröße neu und senkt sie. Beim größten Budget sind es rund 0,8 % je OK (Kreis 122 statt 122,47 Pixel), bei den anderen je nach Rundung mehr oder weniger. Testspiel Werbung 70.000/40.000/25.000 DM: nach einem OK 69.458,67/39.498,67/24.868,67, nach sechs 66.814/37.995/23.922. Empfehlung: korrigieren (Budgets als Zahl speichern, Grafik nur zur Anzeige).
2. Tortenfenster: Maus links vom Kreis ergibt ein wachsendes positives Budget; Griff 2 setzt die Grenze 5 % zu weit, Sektor 3 kann −4 % werden. Empfehlung: korrigieren.
3. Tortenfenster: Budgets nur per Maus, Wachstum nur im 15-Pixel-Streifen, Obergrenze 300 TDM beim Ziehen. Empfehlung: korrigieren (Zahlenfeld zusätzlich); die Obergrenze von 300 TDM: Entscheidung Tobi.
4. Marktforschung: Die Kosten (Voreinstellung 100 TDM) werden beim Öffnen ohne Rückfrage in allen vier Alternativen gesetzt, auch wenn das Lesen scheitert; ein Wechsel der Alternative entgeht ihnen nicht. Empfehlung: korrigieren (Kaufbestätigung, Kauf je Periode für das Unternehmen, nicht je Alternative).
5. Preispolitik: Obergrenze des geplanten Absatzes ohne Handelsware und beim Öffnen eingefroren. Empfehlung: korrigieren.
6. Preispolitik: Autospeichern läuft vor dem Zurückschreiben, die gespeicherte Datei hat die alten Preise. Empfehlung: korrigieren.
7. Abbrechen verwirft die Eingaben nicht zuverlässig: Preispolitik, Rohstoffe, Maschinen-Bestellung, Betriebsstoffe, Produktionsmengen und Handelsware schreiben beim Schließen immer zurück. Ein einfaches Abbrechen ändert nichts, nach einem gescheiterten OK speichert Abbrechen aber die ungültigen Werte. Empfehlung: korrigieren.
8. Maschinen-Bestellung: Bereich 0 bis 20 nicht geprüft; eine negative Eingabe bringt das Programm beim Schließen mit Laufzeitfehler 201 zum Absturz; die Warnung berücksichtigt vorzeitige Verschrottung nicht. Empfehlung: korrigieren (0 bis freie Plätze einschließlich markierter Verschrottungen).
9. Planungsfunktion (807) nicht erreichbar; ihre Maschinen-, Betriebsstoff- und Rohstoffbilanzen werden gerechnet, aber nie gezeigt. Empfehlung: Entscheidung Tobi (als Planungsansicht wiederbeleben wäre naheliegend).
10. Die Personalgrenze der Produktion (verfügbare Minuten je Maschine und Stufe) wird nur aktualisiert, wenn das Team die Einsatzansicht Produktion öffnet; sonst gelten die Werte der Vorperiode. Empfehlung: korrigieren (immer aus der Belegschaft rechnen).
11. Zahlungsverhalten: keine Untergrenze vor dem Speichern, nur ganze Prozent, stilles Verwerfen über der Grenze, Rückschreiben zweier Umweltwerte. Empfehlung: korrigieren.
12. Kredite und Finanzanlagen: Planzeilen mit vollem Jahreszins statt Quartalszins, feste Laufzeiten, Spalte 4 der Anlagen wiederholt Periode 3; im Kreditfenster wird bei Ablehnung der falsche Text zurückgeschrieben; Spielraumprüfung strikt kleiner. Empfehlung: korrigieren.
13. Bilanzanzeige: Sind Gewinn und Verlustvortrag beide positiv, überlagern sich Beschriftung und Wert; drei Konkurstexte haben falsche Umlaute. Empfehlung: korrigieren.
14. Abfindung: Der Faktor (Jahre · 1,1) wird auf den schon gespeicherten Wert angewendet; die Abfindung wächst je Periode wie Zinseszins (bei 8 Perioden Zugehörigkeit · 2,2 je Lauf). Empfehlung: Entscheidung Tobi (vermutlich gemeint: Basis · Jahre · 1,1, einmal je Periode).
15. Abfindung: Für die Alternativen 2 bis 4 läuft die Vorberechnung bei jedem Öffnen des Personalfensters (Steuerdatei an falscher Stelle geschrieben). Eine fehlende Steuerdatei verhindert das Öffnen. Empfehlung: korrigieren.
16. Personalkartei: Bei mehr als 30 Markierten wird mit 100 gerechnet. Empfehlung: korrigieren.
17. Lohn einer Person: Gehaltsobergrenze 900.000 beim OK, 999.999 bei der prozentualen Änderung; ein über den Schieberegler übernommener getippter Wert hat keine Obergrenze; ohne OK-Knopf geht ein getippter Wert verloren; die Einrastregel am Tarif greift bei Gehältern nie. Empfehlung: korrigieren (eine Grenze, ein Feld).
18. Prozentuale Lohnänderung: Abbrechen begrenzt trotzdem alle markierten Löhne. Empfehlung: korrigieren.
19. Anforderungsprofil ohne jede Bereichsprüfung: negative Anzahl ergibt negative Beschaffungskosten (ausnutzbar), Alter und LG beliebig. Empfehlung: korrigieren.
20. Anforderungen: Einfügen hängt die Zeile auch ohne Bestätigung an; Bearbeiten sortiert nicht neu; die Autofunktion leert die Liste auch bei Abbrechen und ordnet die Beschaffungswege anders zu als das Profil. Empfehlung: korrigieren; Wegezuordnung: Entscheidung Tobi.
21. Beschaffungskosten fallen für jede angeforderte Person an, auch wenn kein Bewerber gefunden wird. Empfehlung: Entscheidung Tobi (Modellregel oder Fehler ist aus dem Code nicht zu entscheiden).
22. Bewerberauswahl: Abgelehnte Bewerber gehen dem Arbeitsmarkt verloren, nicht entschiedene kehren zurück; derselbe Bewerber kann in mehreren Alternativen eingestellt werden. Empfehlung: korrigieren (Abgelehnte in den Pool zurück).
23. Die Periodenrechnung nimmt den Personalstand aus der Arbeitsdatei, also aus der zuletzt aktiven Alternative, nicht aus der gewählten; den Umsetzungszähler aber aus der gewählten. Empfehlung: korrigieren (Personal je Alternative speichern und die gewählte nehmen).
24. Die Überstundeneingabe ist entfernt: Jede Zuordnung einer a-Stufe setzt die Überstunden auf 0 (mit LG-Gewinn); die Prüfungen 0 bis 90 Stunden und „keine Überstunden bei Kurzarbeit“ sind tot. Die Lohnkosten rechnen aber weiter mit Überstunden aus der Datei. Empfehlung: Entscheidung Tobi (Eingabe wieder anbieten oder Überstunden ganz streichen).
25. Tabelle der LG-Änderung bei Überstundenabbau: ein Eintrag −4 statt −2 (20 bis 39 Stunden auf unter 10). Empfehlung: korrigieren.
26. Die 90-%-Warnung der Hilfe bei Qualifizierung fehlt; der Erfolg hängt nur von der Quote der Stufe ab. Empfehlung: Entscheidung Tobi.
27. Mindereinsatz: Die Vorprüfung vergleicht den Austritt mit der Vorperiode statt der Folgeperiode; die Periodenrechnung zählt Mindereinsatz als Beförderung, mit positiver Wirkung auf die Kultur. Empfehlung: korrigieren (Rückkehr auf die alte Stufe ohne Beförderungszählung).
28. Kurzarbeit: Ersparnisanzeige mit vertauschten Einheiten, zählt Kranke und Ausscheidende mit. Empfehlung: korrigieren.
29. Personalkartei nennt die Verwaltung „Finanzen“; Warnung der Bewerberauswahl schreibt „AO“ statt „A0“. Empfehlung: korrigieren.
30. Modellrechnung: Rekrutierungskosten praktisch immer 0 (falscher Pfad); Vertriebsgrenze 11.111 statt etwa 18.500 Stück je Vertriebskraft; ohne Vertriebskraft Absatz 0 statt 5 %; Forderungsausfall-Vorgabe wird durch Abschneiden 0 %. Empfehlung: korrigieren (Vorschau auf derselben Engine wie die Periodenrechnung).
31. Modellrechnung: Entwicklungsfaktoren werden in alle Alternativen geschrieben, Personalkopien überschrieben. Empfehlung: korrigieren (Vorschau ohne Nebenwirkungen).
32. Neues Spiel: Die Eröffnungsbilanz hängt vom vorher geladenen Spiel ab (Rohstoffpreise im Speicher). Empfehlung: korrigieren (Preise vor der Bewertung setzen); welcher Startwert als Referenz gilt: Entscheidung Tobi.
33. Die Verzeichnisse `persdat\TMP` und `persdat\TMP\BESCH` müssen vorhanden sein; die Programme legen sie nicht an, im Archiv fehlen sie. Empfehlung: entfällt in der Web-Fassung (Datenbank).
34. Anmeldung und Abmeldung sind nicht atomar; zwei gleichzeitige Anmeldungen können gelingen, gleichzeitiges Abmelden kann Einträge überschreiben. Empfehlung: korrigieren.
35. Deadline nur Anzeige; „Bang, you're dead“ nur nach rescue und Sperre. Empfehlung: Entscheidung Tobi (in den Modi Automatisch und Moderiert wirksam machen).
36. Mail: Das Kennzeichen „neue Post“ der Spielleitung liegt im falschen Verzeichnis. Empfehlung: korrigieren.
37. Absatzprognose der DOS-Hilfe fehlt im Windows-Programm. Empfehlung: Entscheidung Tobi.
38. Hilfetexte widersprechen dem Code: Produktionsplan höchstens 99.999 (Code 999.999), Rohstoffbestellung fest 400.000 (Code nach Szenario und Zahl der Unternehmen). Empfehlung: korrigieren (Hilfe an die gewählten Grenzen anpassen).

## 6. Verifikationsstand

Alle Rechenteile des Spielerprogramms sind in Python nachprogrammiert (`port/sp2ref/`) und gegen das Original im Emulator geprüft. „Identisch“ heißt: Speicher, Ausgabetexte und Dateien stimmen byte-genau überein.

| Bereich | Port | Geprüft | Ergebnis |
|---|---|---|---|
| Marktforschungstabellen und Cannes-Anzeige | `absatz.py` | Basisspiel (Unternehmen 1 und 2), 8 zufällige Statistiksätze, 9, 15 und 20 Unternehmen | identisch |
| Tortenfenster: Maßstab, Durchmesser, Beschriftung, Treffertest, Ziehen (Größe und Aufteilung), Zeichengeometrie, OK | `absatz.py` | 146 bis 300 Zufallsfälle je Teil, einschließlich negativer Breite, 150-bis-165-Streifen, +5-Fehler | identisch |
| Quadratwurzel, Sinus, Kosinus der Laufzeitbibliothek | `absatz.py` | je 3.000 Werte | identisch |
| Dialogbereiche, Laden und Speichern von Rohstoffe, Maschinen, Betriebsstoffe, Produktionsmengen, Handelsware, Zahlungsverhalten | `prodfin.py` | 100 Zufallsstände | identisch |
| Zahlenprüfung, Maschinenwarnung, Präferenzordnung, Kredit- und Anlagenfelder, Verschrottungszeile, Zahlungsverhalten | `prodfin.py` | 60 bis 300 Fälle je Teil | identisch |
| Anzeige Kredite, Finanzanlagen, Bilanz, GuV, Selbstkosten | `prodfin.py` | 300 Zufallsstände | identisch bis auf die x-Position beim Verschiebefehler; 7 Stände bringen das Original zum Absturz |
| Produktionsbedarf und Minutenmatrix | `prodfin.py`, `personal2.py` | 60 bzw. 200 Personaldateien und Pläne | identisch |
| Abfindungsvorberechnung und Steuerdatei | `personal1.py`, `personal2.py` | 5 Datensätze, Alternativen 1, 2, 4 wiederholt; 200 Fälle | identisch |
| Listenzeile, Bestandsstatistik, prozentuale Lohnänderung, Lohn-OK der Karte | `personal1.py` | 300 Zeilen, 5 Datensätze, bis 100 Personen, 22 Eingaben | identisch |
| Anforderungen: Vorgaben, Kosten, Sortieren, Löschen, Laden, Speichern, Autofunktion | `personal1.py` | alle Stufen, 0 bis 12 Zeilen, 3 Zufallssätze | identisch |
| Bewerberauswahl: Sperre, Umschalten, Einstellen | `personal1.py` | 4 Datensätze einschließlich Kurzarbeitssperre | identisch |
| Personaldateien beim Alternativenwechsel | `personal1.py` | mit und ohne Kopien | identisch |
| Verwaltungsbedarf, Einsatzzählung, Kurzarbeit, Kartei-Vorprüfungen, Umschalten und Schließen der Karte, Umsetzung | `personal2.py` | je 200 Fälle bzw. 20 × 30 und 20 × 40 Datensätze | identisch |
| Modellrechnung, alle Schritte | `modell.py` | 30 Konfigurationen (beide Unternehmen, Periode 2 und 3, eine und zwei Alternativen, Faktorextreme, eigene Prognose, Marktgrößen, Preise in allen Kurvenabschnitten, Rohstoffknappheit mit und ohne Marktforschung, Maschinengrenze, Verschrottung, Personaldateien mit allen Kennzeichen, Anforderungen, ohne Vertrieb, Bilanzungleichgewicht) | 30 von 30 identisch |
| Neues Spiel und Passwortdatei | `neuesspiel.py` | 7 Konfigurationen (klein, mittel, groß; 1 bis 20 Unternehmen; Start aus einem alten Spiel) | identisch; anschließende Periode 0 identisch bis auf zwei Dateien mit nicht initialisiertem Speicher im Original |

Nicht im Emulator geprüft, sondern aus dem Listing übertragen:

- Fensterkonstruktoren der Absatzfenster, Eingabeprüfdialoge, Marktforschungsansicht der Spielleitung, Übernahme in der Preispolitik (Zuordnung nur im Emulator bestätigt);
- Schieberegler des Zahlungsverhaltens, Umschalten der Verschrottung, Speichern bei Krediten und Finanzanlagen;
- Schieberegler beim Einzellohn, OK des Anforderungsprofils, Füllen der Personalliste mit Pensionierungskennzeichen;
- Anfangszustand der Karte, Vorschau der Fortbildung, Kostentexte der Karte, Ablauf des Kurzarbeitsklicks (Teile geprüft), Listenzeile im Einsatzfenster;
- Schließen der Modellrechnung (Rückladen der Datensätze) und die Dialoglogik der Modellrechnung.

Reine Oberflächenteile (Dialogaufbau, Listenfelder, Meldungsfenster, Hilfe) sind nicht nachprogrammiert.
