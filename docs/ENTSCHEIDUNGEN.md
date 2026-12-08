# PLUS-P: Entscheidungen für die neue Fassung

Stand: 13. Oktober 2026. Getroffen im Chat, von Tobi bestätigt. Maßstab: Die Hilfetexte von Prof. Dr. Christian Scholz sind die einzige Quelle, in der er selbst beschreibt, wie das Spiel gemeint war. Wo Code und Hilfe auseinandergehen, gilt im Zweifel die Hilfe.

## 1. Grundsatz

- Die Engine hat zwei Regelwerke. **„1997“** rechnet byte-genau wie das Original (Prüfstein, als historischer Modus spielbar). **„2026“** ist das korrigierte Regelwerk und die Voreinstellung.
- Korrigiert wird, was abstürzt, falsch anzeigt, ausnutzbar ist oder der Hilfe widerspricht.
- Jede Korrektur, die das Spielgleichgewicht berührt, wird mit einigen hundert Zufallsspielen gegen „1997“ geprüft (Verschiebung der Durchschnittsergebnisse).
- Alle Punkte in `SPIELER.md`, Abschnitt 5, mit der Empfehlung „korrigieren“ gelten als entschieden.

## 2. Spielerprogramm (SPIELER.md, Abschnitt 5)

| Nr. | Punkt | Entscheidung |
|---|---|---|
| 3 | Budgetgrenze 300 TDM | Grenze entfällt. Eingabe als Zahl, 0 bis 2.000 TDM je Produkt, Hinweis „ungewöhnlich hoch“ über 300 TDM. Tortendiagramm nur zur Anzeige. |
| 9 | Planungsfunktion (807) | Zurück als Ansicht „Kapazitätsplanung“ (Maschinen-, Betriebsstoff-, Rohstoffbilanz), live gerechnet. |
| 14 | Abfindung | Basis · Jahre · 1,1, einmal berechnet; kein Aufzinsen. |
| 20 | Beschaffungswege der Autofunktion | Eine Tabelle: die Vorgaben des Anforderungsprofils. |
| 21 | Beschaffungskosten ohne Bewerber | Beibehalten als Modellregel; die Maske sagt ausdrücklich, dass Suchkosten auch ohne Erfolg anfallen. |
| 24 | Überstunden | Eingabe wieder da: 0 bis 90 Stunden, keine Überstunden bei Kurzarbeit. |
| 26 | 90-%-Warnung bei Qualifizierung | Als Hinweis ohne Sperre; Rechnung unverändert. |
| 32 | Startwerte bei Neues Spiel | Referenz: neues Spiel aus frisch installierter Fassung, Rohstoffpreise aus der Umwelt-Voreinstellung. |
| 35 | Deadline | Automatisch: harte Sperre, dann Periodenrechnung. Moderiert: Erinnerung, Sperre nach Bestätigung durch die Spielleitung. Solo: keine Deadline. |
| 37 | Absatzprognose | Trendlinie je Produkt in der Statistik, kostenlos. Keine Korrelationsanalyse in Version 1. |

## 3. Periodenrechnung (MODELL.md, Abschnitt 8)

| Nr. | Punkt | Entscheidung |
|---|---|---|
| 1 | Werbe-Übertrag | Korrigieren, mit Gleichgewichtsprüfung |
| 2 | F&E-Personalgrenze | Streichen, nicht aktivieren (hat nie gewirkt) |
| 3 | F&E-Mixzähler | Korrigieren (Absturz) |
| 4 | Antizyklik-Kennzeichen | Korrigieren: wirkt eine Periode |
| 5 | Preisänderung ab 30 % | Korrigieren |
| 6 | Vertriebsgemeinkostensatz | Streichen, nicht aktivieren (war immer null) |
| 7 | Kennzahl „Umsatz Produkt 3“ | Korrigieren |
| 8 | Steuerposten im Bericht | Korrigieren |
| 9 | Spalte „Vorjahr“ im Eigenkapital | Korrigieren |
| 10 | Zähler Frühpensionierungen | Korrigieren |
| 11 | Rationierung am Rohstoffmarkt | Korrigieren |
| 12 | Gleiche Namen neuer Bewerber | Korrigieren, neue Namenslisten (auch für die englische Fassung) |

Tote Programmteile (zweite Stückkostenrechnung, erster Cannes-Vergleich, unerreichbare Zweige) werden nicht übernommen.

## 4. Konzept (KONZEPT_Modernisierung.md, Abschnitt 10)

1. **Quellcode:** erledigt durch die Rekonstruktion.
2. **Treue oder Neuinterpretation:** Das Modell von 1997 bleibt der Kern. Moderne Themen (Remote-Arbeit, Weiterbildung, Employer Branding) später als zuschaltbare Module, nicht in Version 1.
3. **Sprache:** zweisprachig ab Version 1; Prüfung zuerst auf Deutsch.
4. **Währung:** DM wie im Original (geändert am 14. Oktober 2026; zuvor war Euro vorgesehen). Die Beträge gehören zur Zeit des Spiels.
5. **Produkte:** abstrakt A, B, C wie im Original.
6. **Hosting:** geändert am 14. Oktober 2026: PHP-Webspace bei all-inkl (https://plusp.esportslab.org); gerechnet wird im Browser, der Server speichert nur. Ein Node-Server ist als Alternative vorhanden.
7. **Rechte und Lizenz:** Die Rechte liegen bei der Familie Scholz; die PRISMA Prof. Scholz GmbH ist aufgelöst. Das Spiel wird frei für alle veröffentlicht, als Erinnerung an Prof. Dr. Christian Scholz. Vorschlag für die Lizenzen: Code unter MIT, Texte und Grafiken unter CC BY 4.0.
8. **Geschichte von PLUS-P:** eine eigene Seite in der Web-Fassung, umgesetzt am 14. Oktober 2026: PLUS-P von Prof. Dr. Christian Scholz und Maria Scholz, Universität des Saarlandes; 1991 auf der Tagung der Gesellschaft für Operations Research vorgestellt, Windows-Fassung 1993 bis 1997; mit Quellen und dem Abschnitt „Was 2026 anders ist“.

## 5. Spielmodi

Automatisch, Moderiert und Solo, wie in `SPIELER.md`, Abschnitt 4.4, beschrieben. Die Computergegner im Solo-Modus brauchen eine eigene Entscheidungslogik; Bausteine sind die Autofunktion der Personalbeschaffung und die Modellrechnung.

## 6. Nachträge bei der Umsetzung (13. Oktober 2026)

Beim Einbau des Regelwerks 2026 kamen Detailfragen auf. Entschieden nach demselben Maßstab:

| Punkt | Entscheidung |
|---|---|
| Preisänderung ab 30 % (MODELL.md 8.5) | Eine Änderung ab 30 % zählt mit dem Wert bei genau 30 % (Image-Beitrag −20/3). Sie löscht nicht mehr die Beiträge der anderen Produkte und ist nicht mehr kostenlos. |
| Frühpensionierungen (MODELL.md 8.10) | Neben dem Zähler wird ein zweiter Fehler korrigiert, der dabei sichtbar wurde: Nach einem Austritt konnte die letzte Person der Datei erneut pensioniert werden (doppelte Pension, eine andere Person gelöscht). |
| Mindereinsatz (SPIELER.md 5.27) | Zählt nicht mehr als Beförderung. Anders als in SPIELER.md vermutet, senkte er schon im Original die Kultur, statt sie zu heben. |
| Abfindung (SPIELER.md 5.14) | Der Zinseszins entsteht nur im Spielerprogramm; korrigiert in den Personalaktionen (Basis × Jahre × 1,1, jedes Mal neu von der Basis gerechnet). |
| Anforderungsprofil (SPIELER.md 5.19) | Anzahl 1 bis 99, Alter 16 bis 64, Leistungsgrad 50 bis 150, Lohn vom Tarif der Stufe bis 200 DM je Stunde, Gehalt bis 900.000 DM je Periode. |
| Gehaltsobergrenze (SPIELER.md 5.17) | Eine Grenze für das ganze Spiel: 900.000 DM je Periode, auch bei der prozentualen Lohnänderung. |
| Personaldateien der gewählten Alternative (SPIELER.md 5.23) | Vor jeder Periodenrechnung werden die Personaldateien der gewählten Alternative eingesetzt; nicht eingestellte Bewerber kehren in den Arbeitsmarkt zurück. |
| Modellrechnung (SPIELER.md 5.30) | Ersetzt durch die Vorschau: Die kommende Periode wird mit der echten Periodenrechnung auf einer Kopie des Spiels gerechnet; für die Konkurrenz gelten ihre Entscheidungen der Vorperiode. |

### Nachträge vom 14. Oktober 2026 (restliche Masken)

| Punkt | Entscheidung |
|---|---|
| Maschinen verschrotten (SPIELER.md 2.2.3 und 5.8) | Die Liste steht im Schritt Produktion unter „Maschinenpark und Verschrottung“. Die Bestellmenge reicht bis zu den freien Plätzen einschließlich der Maschinen, die auslaufen oder zum Verschrotten markiert sind; das ist dieselbe Grenze, die die Periodenrechnung anwendet. |
| Statistik (SPIELER.md 3.5 und 3.6) | Eine eigene Seite mit drei Bereichen: Mein Unternehmen (Verläufe aus der Marktstatistik), Softfacts (Image, Kultur, Fluktuation, Leistungsgrad, Krankenstand) und Vergleich. Die Trendlinie der Absatzmengen (Nr. 37) ist eine lineare Fortschreibung der letzten bis zu vier Perioden, ausdrücklich keine Prognose. |
| Vergleich (SPIELER.md 3.7) | Kostenlos, aber nur mit den Zahlen, die die Ergebnisse jedes Unternehmens ohnehin öffentlich machen: Umsatz, Gewinn, kumulierter Gewinn, Marktanteile, Rentabilitäten, Liquidität, Verschuldungsgrad, Personalbestand, Insolvenz. Preise und Budgets der Konkurrenz bleiben im kostenpflichtigen Marktforschungsbericht. |
| Post (SPIELER.md 3.8) | Nur in den Modi Moderiert und Automatisch. Empfänger sind die Spielleitung, einzelne Unternehmen oder alle; die Spielleitung liest wie im Original jede Nachricht mit. Die Nachrichten liegen auf dem Server (Node oder PHP). Grenzen gegen Missbrauch: 1.000 Zeichen je Nachricht, 20 Nachrichten je Absender in 10 Minuten, 3.000 je Spiel. Der Fehler mit dem Kennzeichen „neue Post“ (SPIELER.md 5.36) entfällt, weil das Kennzeichen jetzt im Browser geführt wird. |
| Rücknahme einer Entlassung | Bis zur Periodenrechnung möglich (Regelwerk 2026, Nr. 30 der Korrekturen): Kündigungsfrist und Leistungsgrad werden genau wiederhergestellt. Nicht zurücknehmbar bleiben Kündigungen durch die Mitarbeiter selbst und Entlassungen aus früheren Perioden. Damit das unterscheidbar ist, merkt sich das Spiel die Entlassungen der laufenden Periode je Alternative in einer eigenen Datei (`KU<u>.DAT`), die die Periodenrechnung nicht liest. In der Personalliste nimmt der Knopf „Zurücknehmen“ alle zurücknehmbaren Maßnahmen der markierten Personen zurück. |

Damit sind alle offenen Punkte aus SPIELER.md entschieden.
