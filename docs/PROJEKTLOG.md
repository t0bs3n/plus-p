> Projektlog der Rekonstruktion aus dem Arbeitsordner (Oktober 2026). Die Pfade beziehen sich auf diesen Ordner: `engine-reference/` ist hier `port/`, `engine-ts.tgz` der Inhalt von `engine/`, `web/`, `server/` und `php/`, `original/` liegt im Wurzelverzeichnis.

# Plus P

PLUS-P ist das computergestützte Unternehmens- und Personalplanspiel von Prof. Dr. Christian Scholz und Maria Scholz (Universität des Saarlandes, PRISMA Prof. Scholz GmbH; 1991 erstmals auf der Tagung der Gesellschaft für Operations Research vorgestellt, Windows-3.x-Fassung 1993 bis 1997). Online: https://plusp.esportslab.org. Der Quellcode ist verloren. Dieser Ordner sichert das Original, enthält das per Reverse Engineering rekonstruierte Rechenmodell und begleitet die Modernisierung zu einer Webanwendung.

**Zuerst lesen:**

1. `MODELL.md`: was das Spiel in einer Periode rechnet (Personal, Produktion, Absatz, Finanzen, Abschluss) und welche Fehler das Original hat.
2. `SPIELER.md`: was Spielerinnen und Spieler entscheiden und sehen, mit welchen Grenzen, und welche Fehler das Spielerprogramm hat.
3. `ENTSCHEIDUNGEN.md`: was in der neuen Fassung beibehalten, korrigiert oder neu gebaut wird, dazu Lizenz und Rechte.
4. `KONZEPT_Modernisierung.md`: Zielbild, Phasen, offene Entscheidungen.

## Inhalt

| Pfad | Was |
|---|---|
| `MODELL.md` | Rekonstruiertes Rechenmodell, Stand 13. Okt 2026 |
| `SPIELER.md` | Spielerprogramm und „Neues Spiel“: Entscheidungskatalog, Werkzeuge, 38 Auffälligkeiten mit Empfehlung, Verifikationsstand |
| `ENTSCHEIDUNGEN.md` | Entscheidungen für die neue Fassung (13. Okt 2026) |
| `spec/` | Technische Spezifikationen (Englisch) je Bereich, mit Datensatz-Offsets und Steuerelement-IDs |
| `screenshots/` | Alle Masken des Original-Spielerprogramms (32 Bilder) |
| `KONZEPT_Modernisierung.md` | Konzept und Arbeitsplan (13. Okt 2026; ergänzt im Chat: drei Spielmodi Automatisch/Moderiert/Solo, Deutsch und Englisch) |
| `original/` | Originalarchiv, unverändert, plus entpackte Fassung. Nicht bearbeiten |
| `analyse/` | Dekodierte Hilfetexte, ein Beispiel-Ergebnisbericht, das Debugprotokoll der Absatzrechnung |
| `engine-reference/` | Die verifizierte Python-Nachprogrammierung der Periodenrechnung (`ref/`, je Bereich ein Modul mit `_NOTES.md`) samt Werkzeugen: Emulator des Originals (`le1emu.py`), Prüfstände (`proctest.py`, `difftest.py`, `chain.py`, `fuzz.py`), exakte Turbo-Pascal-Arithmetik (`r48.py`, `bpstr.py`), Übersetzer Maschinencode → Pseudocode (`re/`). Anleitung: `engine-reference/PORTING.md`, für das Spielerprogramm `engine-reference/SP2_GUIDE.md` |
| `ENGINE.md`, `engine-ts.tgz` | Die neue Spiel-Engine in TypeScript (läuft im Browser und in Node): aus der Python-Referenz maschinell übersetzt, mit Laufzeitumgebung, Datenwörterbuch (421 benannte Felder, deutsch und englisch), Spiel-Schnittstelle, Personalaktionen, Vorschau und dem Quellcode des Prototyps (`web/`). Mit Regelwerk „1997“ byte-genau gleich wie das Original |
| `PlusP_Prototyp.html` | Das Spiel als eine Datei (gleich wie online): im Browser öffnen, der Modus Solo läuft darin vollständig (mit Computergegnern); die Modi Moderiert und Automatisch brauchen den Server |
| `PlusP_allinkl.zip`, `PHP.md` | Fertiger Upload-Ordner für den all-inkl-Webspace (nur PHP, kein Server-Programm; Anleitung `INSTALL.md` in der Zip-Datei) und die technische Beschreibung |
| `GLOSSAR.md` | Deutsche und englische Fachbegriffe der Oberfläche mit Belegen |
| `AI.md`, `SERVER.md` | Computergegner (fünf Managementstile, Simulationsergebnisse) und Mehrspieler-Server (Schnittstelle, Datensicherheit, Betrieb), auf Englisch |
| `engine-reference_pseudocode.tgz` | Der aus `LE1.EXE` und `SP2.EXE` gewonnene Pseudocode aller Prozeduren, dazu die Ressourcen (Masken, Menüs, Texte) als JSON |
| `engine-reference_testdaten.tgz` | Spielstand für die Tests (Archivspiel, Periode 2, aufbereitet) |
| `PlusP_Leiter_laeuft.png` | Das Original-Leiterprogramm, wieder lauffähig |

## Stand

- 13. Okt 2026: Ordner angelegt, Archiv gesichtet, Hilfetexte dekodiert, Konzept geschrieben.
- 13. Okt 2026: Reverse Engineering der Periodenrechnung abgeschlossen.
  - Das Original läuft wieder, unter Wine und in einem eigenen Emulator.
  - Die gesamte Periodenrechnung ist in Python nachprogrammiert: 129 Prozeduren, rund 8.300 Zeilen.
  - Sie ist byte-genau mit dem Original verifiziert:
    - jede Routine einzeln;
    - volle Periode auf sechs Spielständen;
    - sechs Perioden am Stück;
    - drei Perioden gegen das Original unter Wine;
    - 33 Zufallsspiele mit wechselnden Spielerentscheidungen, einschließlich Insolvenz.
- 13. Okt 2026: Spielerprogramm `SP2.EXE` und „Neues Spiel“ entschlüsselt.
  - Alle Rechenteile (Marktforschung, Tortenfenster, Produktions- und Finanzmasken, Personalaktionen, Modellrechnung, Neues Spiel) sind in Python nachprogrammiert (`engine-reference/sp2ref/`) und gegen das Original geprüft, zum Beispiel die Modellrechnung in 30 von 30 Konfigurationen byte-genau.
  - Ein frisch erzeugtes Spiel mit vier Unternehmen lief acht Perioden mit Zufallsentscheidungen identisch zum Original.
- 13. Okt 2026: Entscheidungen für die neue Fassung getroffen (`ENTSCHEIDUNGEN.md`). Rechte bei der Familie, Spiel frei für alle als Erinnerung an Prof. Dr. Christian Scholz.
- 13. Okt 2026: Engine in TypeScript fertig (`ENGINE.md`).
  - Neues Spiel und Periodenrechnung laufen in TypeScript und sind byte-genau gleich wie die Python-Referenz und damit wie das Original.
  - Geprüft mit 50 Zufallsspielen über 6 bis 8 Perioden und allen 27 Startvarianten.
- 13. Okt 2026: Regelwerk „2026“, Personalaktionen und erster Prototyp.
  - Die Korrekturen der Periodenrechnung sind hinter dem Schalter „2026“ eingebaut (`engine-reference/ref/RULES2026.md`); mit „1997“ rechnet alles weiter wie das Original.
  - Personalbeschaffung und Maßnahmen an der Belegschaft sind als Aktionen der Engine nachgebaut und gegen das Original-Spielerprogramm geprüft.
  - Die Modellrechnung ist durch eine Vorschau mit der echten Periodenrechnung ersetzt.
  - Erster spielbarer Prototyp im Browser (`PlusP_Prototyp.html`).
- 13. Okt 2026: Computergegner und Mehrspieler.
  - Fünf Managementstile steuern die Konkurrenz im Modus Solo; in 104 simulierten Spielen über 12 Perioden ohne Absturz und ohne Insolvenz.
  - Server für die Modi Moderiert und Automatisch, mit Teamzugängen, Abgabe, Spielleiter-Übersicht und Terminen; alle Tests bestanden.
- 14. Okt 2026: Variante für all-inkl (nur PHP): Speicherung und Zugangscodes auf dem Webspace, gerechnet wird im Browser der Spielleitung. Alle Tests bestanden.
- 14. Okt 2026: Online unter https://plusp.esportslab.org (all-inkl, PHP-Variante).
  - Erster Mehrspieler-Test mit zwei Unternehmen über das Netz: Ergebnisse auf beiden Seiten gleich.
  - Neue Oberfläche: Periode in sechs geführten Schritten, drei Detailstufen, Helfer, Einstieg.
  - Grafiken aus `grafiken/` eingebaut (als WebP in die Seite eingebettet).
  - Seite „Geschichte von PLUS-P“ mit Quellen; Maria Scholz als Mitentwicklerin genannt, die Rekonstruktion mit Claude erwähnt.
- 14. Okt 2026: Restliche Masken.
  - Maschinenpark mit Verschrottung im Schritt Produktion; die Bestellgrenze zählt verschrottete und auslaufende Maschinen mit.
  - Statistik mit drei Bereichen: Mein Unternehmen (Verläufe, Absatztrend), Softfacts und Vergleich aller Unternehmen.
  - Post zwischen Teams und Spielleitung in den Modi Moderiert und Automatisch, gespeichert auf dem Server. Dafür sind `api.php` und `lib.php` neu.
  - Entscheidungen dazu in `ENTSCHEIDUNGEN.md`, Abschnitt 6. Alle Tests bestanden.
- 14. Okt 2026: Entlassungen lassen sich bis zur Periodenrechnung zurücknehmen (Knopf „Zurücknehmen“ in der Personalliste, Regelwerk 2026). Kündigungen durch Mitarbeiter und ältere Entlassungen bleiben bestehen.
- 14. Okt 2026: Abschnitt „Was 2026 anders ist“ auf der Geschichtsseite. Englische Fachbegriffe anhand von ZBW-Thesaurus, IFRS und REFA geprüft und angepasst (`GLOSSAR.md`).
- 14. Okt 2026: Erinnerungs-Mails (Cronjob, `notify.php`) komplett entfernt. Im Modus Automatisch rechnet die Übersicht der Spielleitung, sobald sie offen ist.
- Offen: nichts Dringendes.

## Regeln für diesen Ordner

- `original/` bleibt unangetastet.
- `engine-reference/` ist die Referenz und die einzige Quelle des Modells; die TypeScript-Engine wird daraus erzeugt, nicht von Hand geändert.
- Korrekturen für das Regelwerk „2026“ kommen nur hinter einen Schalter. Mit dem Regelwerk „1997“ muss die Referenz byte-genau gleich wie das Original bleiben.
