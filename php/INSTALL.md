# PLUS-P auf dem Webspace (all-inkl) installieren

Dieser Ordner ist das komplette Spiel für normalen PHP-Webspace. Es läuft kein Server-Programm: PHP speichert
nur die Spielstände und prüft die Schlüssel, gerechnet wird im Browser (bei der Spielleitung bzw. bei den Teams).

## Einmalig einrichten

1. **PHP-Version:** Im KAS unter *Domain* (bzw. *Subdomain*) bei der Domain, unter der das Spiel laufen soll,
   PHP 8.1 oder neuer einstellen (8.3 ist gut). Ebenfalls dort: SSL (Let's Encrypt) einschalten, damit die
   Seite über `https://` läuft.
2. **Hochladen:** Den ganzen Inhalt dieses Ordners per FTP in einen Ordner auf dem Webspace laden, zum
   Beispiel `plusp/`. Wichtig: auch die versteckten Dateien `.htaccess` (im Hauptordner und in `data/`).
   Im FTP-Programm gegebenenfalls "versteckte Dateien anzeigen" einschalten.
3. **Konfiguration:** Auf dem Webspace `config.sample.php` kopieren und die Kopie `config.php` nennen
   (oder lokal umbenennen und hochladen). Darin eintragen:
   * `create_key`: ein selbst gewähltes, langes Passwort. Nur wer es kennt, kann neue Spiele anlegen.
4. **Prüfen:** `https://ihre-domain.de/plusp/` öffnen: Das Spiel erscheint. Dann
   `https://ihre-domain.de/plusp/config.php` und `https://ihre-domain.de/plusp/data/.secret` öffnen: Beide
   müssen *Forbidden* (403) melden. Wenn nicht, wurden die `.htaccess`-Dateien nicht mit hochgeladen.

Mehr ist nicht nötig. Der Ordner `data/` füllt sich selbst; er ist durch seine `.htaccess` gesperrt.

## Ein Spiel anlegen

1. Die Seite öffnen, *Spiel leiten* wählen, die Einstellungen setzen, unten den **Schlüssel zum Anlegen**
   (`create_key` aus `config.php`) eingeben.
2. *Spiel anlegen*: Der Browser erzeugt das Spiel (einige Sekunden) und lädt es hoch. Die Übersicht zeigt die
   **Spiel-ID**, den **Schlüssel der Spielleitung** (bitte notieren) und je Unternehmen einen
   **Beitrittsschlüssel** für die Teams.
3. Die Teams öffnen dieselbe Adresse, wählen *Einem Spiel beitreten* und geben Spiel-ID und ihren
   Beitrittsschlüssel ein.

## Während des Spiels

* **Moderiert:** Wenn alle abgegeben haben, in der Übersicht *Periode rechnen* drücken. Gerechnet wird in
  diesem Browser; die Seite bis zur Meldung "Periode gerechnet" offen lassen (wenige Sekunden).
* **Automatisch:** Zur Deadline schließt der Webspace die Abgabe von selbst. Gerechnet wird, sobald die
  Übersicht der Spielleitung offen ist: Ist sie zur Deadline offen, rechnet sie sofort; sonst kommt (mit
  Cronjob) eine E-Mail mit Link, und die Periode wird beim Öffnen gerechnet.
* Eine Abgabe mit ungültigen Werten (nur möglich, wenn jemand die Seite umgeht) wird beim Rechnen abgelehnt;
  das Team sieht den Grund.
* *Sicherung herunterladen* speichert den ganzen Spielstand als Datei. Zusätzlich kann der Ordner `data/`
  per FTP gesichert werden.

## Neue Version einspielen

Alle Dateien überschreiben, **außer** `config.php` und dem Ordner `data/`. Laufende Spiele bleiben erhalten.
