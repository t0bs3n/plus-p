# PLUS-P: Das Rechenmodell der Periodenfortschreibung

Stand: 13. Oktober 2026. Rekonstruiert aus dem Maschinencode von `LE1.EXE` (Spielleiterprogramm, Fassung April 1997). Grundlage ist eine Python-Nachprogrammierung, die mit dem Original **byte-genau** übereinstimmt. Das gilt für jede Routine einzeln, für eine volle Periode, für sechs Perioden am Stück, für drei Perioden gegen das Originalprogramm unter Wine und für 33 Zufallsspiele mit wechselnden Entscheidungen.

Dieses Dokument beschreibt, *was* gerechnet wird. Der Code dazu liegt in `engine-reference/` (Ordner `ref/`). Die Bereichsnotizen `ref/*_NOTES.md` enthalten die vollständigen Feldtabellen.

**Schreibweise.** U = Datensatz eines Unternehmens in der laufenden Periode, UV = derselbe Datensatz der Vorperiode. `U[0xa02+6p]` ist das Feld an Byteposition 0xa02 + 6·p. Es gilt p = Produkt 1 bis 3 (A, B, C), k = Rohstoff 1 bis 4, t = Maschinentyp 1 bis 4, q = Qualifikation (0 bis 4 = a0 bis a4 in der Produktion, 5 bis 10 = b0 bis b5 in Verwaltung und Vertrieb). Geldbeträge sind DM, Mengen Stück, eine Periode ist ein Quartal. Alle Rechnungen laufen im 6-Byte-Real-Format von Turbo Pascal; die Nachprogrammierung bildet dessen Rundung exakt nach.

## 1. Ablauf einer Periode

Die Spielleitung startet „Neue Periode“. Das Programm rechnet dann in dieser Reihenfolge:

1. **Laden.** Für jedes Unternehmen wird die gewählte Entscheidungsalternative aus `u_N_temp.dat` an `u_N.udt` angehängt; dann werden aktueller und vorheriger Datensatz geladen, dazu die Umweltdaten (`env.tmp`). Die Berichte `ber_N.txt` werden neu angelegt.
2. **Personal** (Abschnitt 3): Personaldateien fortschreiben, Löhne, Leistungsgrade, Fluktuation, Krankheit, Beschaffung, Bewerberpool.
3. **Produktion** (Abschnitt 4): Fertigung nach Engpässen, danach die vier Rohstoffmärkte und der Maschinenpark.
4. **Absatz** (Abschnitt 5): Marktpotenzial, Marktpreis, Werbung, Vertrieb, Forschung, Image, Verteilung der Nachfrage über die Preisränge.
5. **Finanzen** (Abschnitt 6): Kasse, Kredite, Anlagen, Lager, Kalkulation, Gewinn, Steuer, Kreditlimit, Insolvenz, Kennzahlen, Leitzins.
6. **Abschluss und Berichte** (Abschnitt 7): Statistik, Insolvenzabwicklung, Jahresabschluss und Lagerbericht, Personalbericht, Vorbereitung der nächsten Periode.

Zufall gibt es nur im Personalbereich (Qualifizierungserfolg, Kündigungen, Krankheit, neue Bewerber). Der Zufallsgenerator ist der von Turbo Pascal; vor den Kündigungs- und Krankheitsziehungen wird er je Unternehmen auf 0 zurückgesetzt.

## 2. Datenbestände

| Datei | Inhalt |
|---|---|
| `u_N.udt` | Unternehmensdatensätze (3.263 Bytes) aller Perioden, einer pro Periode |
| `u_N_temp.dat` | vier Entscheidungsalternativen und eine unveränderte Kopie für die nächste Periode |
| `env.edt`, `env.tmp` | Umweltdaten (991 Bytes je Periode): Märkte, Preise, Zinsen, Parameter |
| `persdat\MU<u>_P<n>.DAT` | Belegschaft von Unternehmen u in Periode n, ein Datensatz von 95 Bytes je Person |
| `persdat\A_P<n>.DAT` | Arbeitsmarkt (Bewerberpool) |
| `persdat\MA_P<n>.DAT` | Arbeitsmarkt- und Kostenparameter je Qualifikation |
| `persdat\BEN_U<u>.DAT`, `BES_U<u>.DAT` | Personalanforderungen und eingestellte Bewerber |
| `persdat\mustdat\` | Vorlagen: Startbelegschaften (klein, mittel, groß), Bewerbermuster, Namensliste, Statistik `P_GR.DAT` |
| `fin.dat`, `fin\fin<n>.dat` | Finanzstatistik je Unternehmen (739 Bytes) |
| `img.dat` | Imagehistorie je Unternehmen |
| `greenname`, `greennam.*` | Marktstatistik aller Unternehmen je Periode (für Vergleich und Statistik) |
| `sonderz.dat` | Sonderzahlungen der Spielleitung (gelten einmal) |
| `kontroll\*` | Kontrollausgaben (Debugprotokolle von Absatz, Produktion und Werbung) |

**Personaldatensatz** (95 Bytes): Personalnummer, Alter, Name, Qualifikation, Lohn je Stunde (a-Stufen) oder Gehalt je Periode (b-Stufen), Einsatzstelle (0 bis 3 = Maschinentyp, 4 Marketing, 5 F&E, 6 Vertrieb, 7 Verwaltung, 8 neu), Leistungsgrad, Arbeitsstunden, Überstunden und Überstundenzuschlag, Abfindung. Dazu kommen Kennzeichen für Kündigung (mit Austrittsperiode), Qualifizierung, Beförderung, Krankheit, Pensionierung, Kurzarbeit (mit Stunden) und Inhouse-Training (mit Ziel-Leistungsgrad), die laufenden Kosten und der Zufriedenheits- oder Kulturindex.

## 3. Personal

### 3.1 Fortschreibung je Unternehmen

- **Alterung.** Alle vier Perioden (einmal im Jahr) altern alle um ein Jahr. Wer das Pensionierungsalter erreicht, wird pensioniert.
- **Qualifizierung.** Die Kosten aus der MA-Tabelle werden gebucht. Der Erfolg ist zufällig mit der Erfolgsquote der Stufe. Bei Erfolg steigt die Qualifikation um eins, der Ziel-Leistungsgrad wird 100 und der Leistungsgrad sinkt um 0 bis 19 Punkte. Laut Hilfe ist eine Qualifizierung nur alle zwei Perioden möglich und unter 90 % Leistungsgrad riskant.
- **Beförderung** hebt die Qualifikation um eins. **Inhouse-Training** setzt den Leistungsgrad auf den Zielwert (laut Hilfe höchstens +15 %).
- **Austritte in der neuen Periode** (Kündigung, Entlassung, Pensionierung, Frühpensionierung):
  - Gekündigte und Entlassene gehen mit Leistungsgrad × 4/3 zurück in den Arbeitsmarkt.
  - Abfindung bei Kündigung oder Entlassung: 1,5 × Stundenlohn × Stunden (a-Stufen) bzw. 1,5 × Gehalt (b-Stufen).
  - Pensionierung: Faktor 3. Frühpensionierung: Faktor 3 × 1,1.
- **Fluktuation.** Je Person: f = (Kultur − 1) · 3 + 1, minus 0,2, wenn der eigene Lohn unter dem Marktniveau liegt, begrenzt auf 0 bis 1,99. Die Person kündigt, wenn Zufall(100) < Kündigungsquote[q] · 0,8 · (2 − f). Sie verliert dann zweimal 25 % Leistungsgrad und geht nach der Kündigungsfrist.
- **Krankheit** wird gleich gezogen, mit Krankheitsquote[q] · (2 − f).

### 3.2 Arbeitszeit, Löhne, Leistung

- **Produktionsminuten.** Je Maschinentyp und a-Stufe: Stunden · 60 · Leistungsgrad/100, plus Überstunden bzw. minus Kurzarbeitsstunden. Personen in Qualifizierung oder krank zählen nicht. Diese Minuten begrenzen die Produktion (Abschnitt 4).
- **Lohnkosten je Person.** Stunden · Lohn + Überstunden · Lohn · Zuschlag/100. Der Zuschlag ist fest: 125/130/130/135/140 % für a0 bis a4. Bei Kurzarbeit wird (Stunden − Kurzarbeitsstunden) · Lohn gerechnet. Die b-Stufen erhalten ihr Gehalt.
- **Kosten je bezahlter Minute** je a-Stufe: Löhne + Überstunden + Training + Sonderkosten + Einstellungs- und Entlassungskosten + Abfindungen, geteilt durch die Minuten.
- **Mindestlöhne und Höchststunden** (Tariflohn, Mindestgehalt, Tarifstunden) werden in Belegschaft, Arbeitsmarkt und Mustern erzwungen.
- **Lohnniveau.** Liegt der eigene Durchschnittslohn je Stufe unter dem Marktdurchschnitt (bezogen auf den Leistungsgrad), wird ein Kennzeichen gesetzt. Es wirkt auf Bewerbungen und Fluktuation.
- **Training** hebt den Leistungsgrad um den Faktor ((Trainingsfaktor − 1)/3 + 1), höchstens bis MAXLG (`config.pp`, Standard 130).

### 3.3 Soll-Besetzung und Leistungsgrad der Verwaltung

- **Soll-Besetzung je Abteilung.** Marketing-, F&E- und Vertriebsbudget je 20.000 DM eine Person; Verwaltung: Kopfzahl div 20 + 1. Verteilt über b0 bis b4 im Verhältnis 1 : 1 : 3 : 2 : 1.
- **Leistungsgrad je Abteilung** = Mittel aus Ist/Soll, mindestens 1. Der Gesamtwert ist das Mittel der vier Abteilungen und des mittleren Leistungsgrads aller Verwaltungsangestellten.
- Daraus folgt die Zahl „100-%-Verwaltungskräfte“ (`U[0x8fc]`). Das Verhältnis zur Soll-Zahl (`U[0x8f0]`) beschränkt später Werbung, F&E und Absatz. Unterbesetzung kostet also Umsatz.

### 3.4 Unternehmenskultur (Zufriedenheit)

Je Qualifikationsstufe werden Anteile ermittelt: Kurzarbeit, Entlassungen (vor oder nach Erreichen der Frist), Kündigungen, Beförderungen, Qualifizierungen, Trainings und das mittlere Überstundenverhältnis. Daraus ergibt sich eine Veränderung des Kulturindex:

Δ = 0,02 + Beförderungen + Qualifizierungen − Kurzarbeit − Entlassungen − Kündigungen − Überstundenbelastung − 0,002 · (Wert aus `ums<u>_<alt>.idt`) + 0,02, wenn die Vorperiode Gewinn brachte.

Jeder Anteil ist einzeln gedeckelt. Δ wird mit UKUWIRKUNGSGRAD aus `config.pp` (1,2) multipliziert und zum Index jeder Person addiert. Der Index wirkt über f auf Fluktuation und Krankheit (3.1). Damit ist das Hilfe-Versprechen „Qualifizierung und Fortbildung wirken positiv, Kündigungen negativ auf den Kulturindex“ im Modell umgesetzt.

### 3.5 Beschaffung und Arbeitsmarkt

- **Anforderungen.** Je Kanal (Personalberatung, Anzeige, Arbeitsamt) kostet eine Anforderung den Kanalpreis je Stufe.
- **Zuordnung.** Die bestbezahlte Anforderung wird zuerst bedient, mit dem Bewerber, dessen Lohn/Leistungs-Verhältnis am nächsten liegt; bei Gleichstand entscheidet das Alter. Eingestellte erscheinen in der Folgeperiode.
- **Bewerberpool.** Er wird je Stufe aus Mustern aufgefüllt: Anzahl = Round(Poolgröße · Arbeitskräftepotenzial/100) + 1. Lohn und Leistungsgrad variieren um ±5 %, das Alter ist zufällig zwischen 20 und 64, die Namen kommen aus der Namensliste.
- **Statistik** nach `P_GR.DAT`: Kranke, Kündigungen, Quoten, Potenziale. Daraus speist sich der Personalbeitrag zum Image (5.5).

## 4. Produktion

1. **Produktive Maschinen.** Nur Maschinen, die vor der laufenden Periode gekauft wurden.
2. **Betriebsstoffe** (3 Arten). Bedarf = Σ Maschinen · Bedarf je Typ. Deckungsgrad = min(1, (Bestand + Kauf)/Bedarf).
3. **Nutzbare Maschinenkapazität** = Kapazität · min(Deckungsgrade, Instandhaltungssatz/100).
4. **Personalengpass** je Maschinentyp: min über die a-Stufen von (Minuten der Stufe am Typ / benötigte Minuten je Einheit). Die nutzbaren Stunden sind das Minimum aus Maschine und Personal.
5. **Rohstoffe wirken eine Periode verzögert.** Verfügbar ist der Bestand der Vorperiode plus die Lieferung der Vorperiode.
6. **Fertigung in der Präferenzreihenfolge** (zum Beispiel A, B, C): je Produkt min(Plan, Rohstoffgrenze, Maschinengrenze). Danach werden Rohstoffe und Maschinenstunden für das nächste Produkt reduziert.
7. **Ergebnisse.** Realisierte Mengen, Verbräuche und Auslastung je Typ. Instandhaltungskosten = Σ (Kaufpreis − Buchwert) · 1 % · Instandhaltungssatz.

### 4.1 Rohstoffmärkte (je Rohstoff)

- **Angebot reicht:** Jeder erhält seine Bestellung.
- **Knappheit:**
  - 80 % des Angebots gehen anteilig nach Bestellmenge.
  - Die übrigen 20 % gehen nach einer Rangfolge. Die Punktzahl ist Preisgebot · (1 − Preisschwankung/20 − Mengenschwankung/20). Die Schwankung ist das Verhältnis zur eigenen Vorperiode; stark schwankende Bieter werden also bestraft.
  - Die Ränge werden voll bedient, solange der Rest reicht, sonst anteilig.
- **Durchschnittspreis** = Ausgaben/Liefermenge.
- **Neues Marktvolumen** = Volumen · Faktor, gerundet auf 1.000, höchstens 10 Millionen. Der Faktor hängt von Durchschnittspreis/Mindestpreis ab: über 2,5 → 1,5; ab 1,9 → 1,3; ab 1,6 → 1,2; ab 1,4 → 1,0; ab 1,2 → 0,9; sonst 0,8.
- Je Unternehmen werden die Preisabweichung und der Marktanteil gespeichert.

### 4.2 Maschinenpark

- **Abschreibung.** Linear: Preis/Nutzungsdauer, nicht in der ersten Periode.
- **Verschrottung.** Eine Maschine wird verschrottet, wenn Laufzeit oder Buchwert aufgebraucht sind. Kosten je Maschine laut Umwelt; ein Restbuchwert geht in die Abschreibung.
- **Neue Maschinen.** Höchstens 20 je Typ, mit den aktuellen Umweltdaten (Preis, Kapazität, Nutzungsdauer).

## 5. Absatz

### 5.1 Nachfragekurve und Marktpreis

- **Nachfragekurve.** Je Produkt eine dreiteilige lineare Kurve (Menge über Preis). Sie skaliert mit der Zahl aktiver Unternehmen, dem Prohibitivpreis (200/250/350) und der Marktgröße des Szenarios (klein, mittel, groß).
- **Marktpreis und Marktpotenzial:**
  - Die Unternehmen werden nach Preis gereiht. Vom billigsten Rang an werden die Angebotsmengen min(verfügbar, geplant) aufsummiert.
  - Solange die Zahlungsbereitschaft bei dieser Menge über dem Preis des Rangs liegt, wird dieser Preis der Marktpreis und die Summe das Potenzial.
  - Sonst ist das Potenzial die Kurvenmenge bei diesem Preis.
- **Anpassung des Potenzials:** · Konjunkturindex/100, dann · (1 − externe Effekte/100).

### 5.2 Aufteilung des Potenzials

- **Unternehmenspolitischer Teil.** Ein Anteil je Produkt (Umweltparameter) hängt von der Unternehmenspolitik ab und wird auf Werbung, Vertrieb und F&E aufgeteilt. Die Gewichte sind Budgetsummen mit Umweltgewichten.
- **Preisreagibler Teil.** Der Rest des Potenzials reagiert auf den Preis (5.6).

### 5.3 Werbung

- **Personalgrenze.** Höchstens 27.778 DM Werbebudget je Marketingkraft, außerdem · Verwaltungs-Ist/Soll (3.3).
- **Wirkung über die Zeit.** Die Wirkung verteilt sich über die Werbewirkdauer D nach der digitalen Abschreibung (Rate 2A/(D(D+1))). Noch wirksame Raten früherer Perioden werden addiert (Datei `wfile<u>`).
- **Werbeabsatz** = Anteil an der wirksamen Werbung · Werbeanteil des Potenzials · (100 − Preisanteil)/100 · Potenzial · Faktor / max(eigener Preis, ½ Marktpreis), mal ein Mediamix-Faktor (0,6 bis 1,0). Der Mediamix-Faktor hängt von der prozentualen Verteilung auf drei Medien mit produktspezifischen Schwellen ab.

### 5.4 Vertrieb und F&E

- **Vertriebsabsatz** = Anteil an den Vertriebsausgaben · Vertriebsanteil · Potenzial · Mittelpreis / eigener Preis, mal einen Qualitätsfaktor aus dem Mix der Vertriebswege (Reisende, Fachverkauf, Logistik). Auch hier gelten produktspezifische Mindestanteile.
- **F&E** wirkt wie Werbung, aber auf das Budget der Vorperiode, mit fünf Mixfaktoren (Verbesserung, Variation, Innovation, Umweltschutz und eine Mindestsumme von 10.000 DM).

### 5.5 Image und „Cannes-Rolle“

- **Cannes-Rolle.** Das Unternehmen mit den meisten Werbe-Mixpunkten erhält den Preis.
- **Imageindex** (−100 bis +100). Er verändert sich je Periode um die Summe aus:
  - Cannes-Gewinn (+10 neu, +6 bestätigt, −6 verloren);
  - antizyklischer Preispolitik (±2/3 je Produkt);
  - Preisstabilität (Änderung unter 30 % ist positiv);
  - Mengenstabilität;
  - Forschungsniveau, Qualitäts- und Umweltindex;
  - Personal (aus der Personalstatistik);
  - eigenem Imageniveau.
- **Fortschreibung.** Der Zuwachs ist bei +15 gedeckelt; neuer Index = 0,61 · Summe + alter Index.
- **Imageabsatz** = 10 % der Absätze der letzten drei Perioden, gewichtet mit dem damaligen Image (jüngste Periode voll, davor halb, davor ein Viertel). Er wird vom Potenzial abgezogen.

### 5.6 Verteilung über die Preisränge

- **Absatzwunsch** je Unternehmen = Preisanteil · Plan (oder · Verfügbarkeit, wenn weniger da ist).
- **Ranggruppen.** Ranggruppe nach Preis. Unternehmen innerhalb einer Toleranz gehören zur selben Gruppe; die Toleranz liegt bei 1,25 für billige und 1,02 für teure Produkte.
- **Verteilung.** Solange das Potenzial reicht, erhält jede Gruppe ihre Wünsche. Sonst wird der Rest anteilig nach Wunsch · Mittelpreis/eigener Preis verteilt.
- **Gesamtabsatz** = Preisabsatz + Politikabsatz (Werbung, Vertrieb, F&E) + Imageabsatz.
- **Danach gekürzt:**
  - bei weniger als einer Vertriebskraft je etwa 18.500 Stück (ohne Vertriebskraft auf 5 %);
  - mit dem Verwaltungs-Ist/Soll;
  - auf Verfügbarkeit und Plan.

### 5.7 Personalkosten der Abteilungen

Die Kosten der Werbe-, F&E-, Vertriebs- und Finanzkräfte werden nach den jeweiligen Ausgaben auf die Produkte verteilt und fließen in die Kalkulation.

## 6. Finanzen

1. **Kasse.**
   - Zugänge: Kasse der Vorperiode, neue mittel- und langfristige Kredite, Sonderzahlung.
   - Abgänge: fällige Tilgungen und Zinsen, alter Überziehungskredit.
   - Mittelfristige Kredite werden nach drei Perioden auf einmal getilgt, langfristige in zwei Hälften. Die Zinsen sind Quartalszinsen (Jahreszins/4).
2. **Anlagen.** Tagesgeld, mittel- und langfristige Anlagen und Wertpapiere, mit Zins- und Fälligkeitsplänen über mehrere Perioden.
3. **Lager.**
   - Rohstoffe und Betriebsstoffe zu gleitenden Durchschnittspreisen.
   - Betriebsstoffe mit Mengenrabatt: 2 % ab 500, 3,5 % ab 1.000, 5 % ab 1.500 Stück.
   - Lagerbedarf in m² über die eigene Lagergröße hinaus (5.000/10.000/15.000 m² je Szenario) wird gemietet.
4. **Kalkulation.** Vollkostenrechnung mit Material-, Fertigungs-, Verwaltungs- und Vertriebsgemeinkostensätzen, mit Herstell- und Selbstkosten je Stück. Fertigwaren werden zu Durchschnittskosten bewertet.
5. **Verbindlichkeiten.** Ein Anteil der Einkäufe wird sofort mit Skonto bezahlt, der Rest in der Folgeperiode.
6. **Forderungen.**
   - Forderungsausfall nach Umweltsatz.
   - Kunden zahlen sofort mit Skonto, je nach gewährtem Skontosatz; der Rest zahlt in der Folgeperiode.
7. **Ausgaben.** F&E, Werbung, Vertrieb, Marktforschung, alle Personalkosten, Verschrottung, Instandhaltung.
8. **Gewinn und Steuer.**
   - Der Gewinn wird mit dem Verlustvortrag verrechnet, der Rest versteuert.
   - Thesaurierter Gewinn geht in der Folgeperiode in die Rücklagen.
   - Negative Kasse wird zum Überziehungskredit zu Leitzins + 24,5 %.
9. **Kreditlimit und Insolvenz.**
   - Kreditlimit = Eigenkapital · Faktor − Verschuldung.
   - Negatives Eigenkapital oder zwei Perioden in Folge über dem Limit führen in den Konkurs.
   - Abwicklung: 70 % für Vorräte und Maschinen, 95 % für Forderungen; Anlagen werden mit 2,5 % je Periode abgezinst.
10. **Kennzahlen.** Gesamt-, Umsatz- und Eigenkapitalrentabilität, Liquidität, Umsatz je Mitarbeiter, Verschuldungsgrad, Marktanteile.
11. **Leitzins** (ab Periode 3).
    - Er folgt dem Verhältnis von Krediten zu Wertpapieren am Markt gegenüber der Vorperiode, abgerundet auf 0,25 %, begrenzt auf 0,5 bis 5,5 %.
    - Abgeleitete Sätze: Anlagen +2 bzw. +4 %, Kredite +9,5 bzw. +12,5 %, Überziehung +24,5 %.

## 7. Abschluss, Berichte, Statistik

- **Ergebnisbericht** `ber_N.txt`:
  - Personalbereich, Produktionsbereich, Absatzbereich;
  - Eröffnungsbilanz, GuV nach dem Gesamtkostenverfahren mit Steuer und Verlustvortrag;
  - Selbstkostenkalkulation, Lager- und Rohstoffbericht;
  - Kassenprotokoll und Personalliste.
- **Statistik:**
  - `greenname` sammelt je Periode die Marktdaten aller Unternehmen (für den Unternehmensvergleich der Spieler);
  - `fin\fin<n>.dat` archiviert die Finanzstatistik;
  - `env.edt` die Umweltdaten.
- **Insolvente Unternehmen:**
  - Ihre Belegschaft geht bis auf zehn Platzhalter in den Arbeitsmarkt.
  - Ihre Entscheidungen werden gelöscht, ihr Status wird „pleite“.
  - Sie erhalten einen eigenen Konkursbericht.
- **Nächste Periode.** Vier Entscheidungsalternativen werden angelegt, die Sonderzahlungen auf null gesetzt.

## 8. Auffälligkeiten im Original

Die Nachprogrammierung bildet diese Stellen absichtlich unverändert nach. Für die moderne Fassung ist je Punkt zu entscheiden: beibehalten (Treue) oder korrigieren (Fehler).

**Wirken auf das Spielgeschehen**

1. **Werbe-Übertrag.** Beim Fortschreiben der Werbewirkung wird jede ältere Werbeperiode mit der neuesten überschrieben. Ab der zweiten Periode ist der Werbe-Übertrag dadurch verzerrt.
2. **F&E-Personalgrenze.** Sie wird berechnet und sofort überschrieben, wirkt also nie.
3. **F&E-Mixzähler.** Er wächst je Periode um bis zu 10.000 mit Bereichsprüfung. Nach etwa drei Perioden mit voller F&E-Streuung kann das Original mit Laufzeitfehler 201 abbrechen.
4. **Antizyklik-Kennzeichen (Image).** Es wird nie zurückgesetzt; einmal gesetzt, wirkt es für immer.
5. **Preisänderung ab 30 % (Image).** Sie löscht die Preisbeiträge der anderen Produkte.
6. **Vertriebsgemeinkostensatz.** Er ist faktisch immer null; eine Hilfsgröße wird kurz vor Gebrauch genullt.
7. **Kennzahl „Umsatz Produkt 3“.** Sie wird in einer Schleife überschrieben und enthält nur den Umsatz von Produkt C.
8. **Steuerposten im Bericht.** In einem Sonderfall des Verlustvortrags bleibt er uninitialisiert; es erscheint ein alter Wert.

**Kleinere Unstimmigkeiten**

9. **Spalte „Vorjahr“ im Eigenkapital.** Sie addiert den aktuellen statt den Vorjahresgewinn.
10. **Frühpensionierungen.** Der Zähler wird falsch hochgezählt (Pensionierungen + 1).
11. **Rationierung am Rohstoffmarkt.** Ein Rundungs-Korrekturkennzeichen ist nicht initialisiert. Folge: höchstens Rundungsunterschiede.
12. **Gleich benannte neue Bewerber.** Alle neuen Bewerber einer Periode bekommen denselben Namen, weil der Zufallsgenerator vor jedem Namen neu gestartet wird.

Dazu kommen tote Programmteile:

- eine vollständige zweite Stückkostenrechnung in der Produktion, mit fest eingetragenen Preisen;
- der erste Cannes-Vergleich;
- einige Zweige, die nie erreicht werden.

## 9. Was noch fehlt

- Das Spielerprogramm `SP2.EXE` und „Neues Spiel“ sind inzwischen ebenfalls entschlüsselt und nachprogrammiert. Eingaben, Grenzen, Werkzeuge und Fehler beschreibt `SPIELER.md`.
- **Editoren der Spielleitung** für die Umweltdaten: Wertebereiche stehen in der Hilfe und in `spec/rahmen_und_leiter.md`; nicht nachprogrammiert, weil die neue Fassung eigene Eingabemasken bekommt.
- Reine Oberflächenteile (Dialogaufbau, Meldungsfenster, Hilfe) werden nicht nachprogrammiert, sondern neu gestaltet.
