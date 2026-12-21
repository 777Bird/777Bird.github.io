# My KKNEKKI Collection

Deine persönliche KKNEKKI-Produktbibliothek – eine ruhige, moderne Website (kein Onlineshop), mit der du alle
KKNEKKI-Produkte entdecken, deine Lieblingsstücke markieren und deine Sammlung sowie deine Wunschliste
geräteübergreifend in einem Konto speichern kannst. Die Website ist ohne Anmeldung nutzbar; zum Speichern und
Verwalten der eigenen Sammlung oder Wunschliste ist ein kostenloses Benutzerkonto nötig.

Technisch besteht die App aus einem statischen Frontend (ES-Module, kein Build-Schritt) und wahlweise einem lokalen
Backend aus der Python-Standardbibliothek mit SQLite-Datenbank oder – für den Betrieb auf GitHub Pages – aus einer
direkten Anbindung an Supabase (Auth + Postgres/PostgREST + Row Level Security) im Browser. Für GitHub Pages setzt
ein Workflow die öffentlichen Supabase-Werte (Projekt-URL + Publishable Key) zur Build-Zeit aus
GitHub-Secrets/-Variablen ein; im Repository stehen nur Platzhalter. Es gibt keine externen Laufzeit-Abhängigkeiten
(kein Node, kein npm, keine zusätzlichen Python-Pakete).

> Kein Shop: Es gibt keine Warenkörbe, Bestellungen, Bezahlung, Preise, Checkout- oder Kaufanimationen.
> Die App ist ein unabhängiges, privates Sammlungs-Tool und steht in keiner offiziellen Verbindung zu KKNEKKI.

## Funktionen

- **Startseite** mit exaktem Titel „Deine persönliche KKNEKKI-Sammlung“, Beschreibungstext, Live-Statistik
  (Produkte insgesamt, eigene Sammlung, Fortschritt in Prozent), Erklärkarten, Kategorie-Kacheln, Sammlungsvorschau
  und echtem Produktbild-Motiv. Gäste sehen einen Hinweis, dass Sammlung und Wunschliste im Konto gespeichert
  werden.
- **Alle Produkte**: 716 echte Produkte der Kollektion `kknekki.com/collections/view-all` mit Originalbildern,
  Suche nach Name, Filtern (Farbe, Kategorie, Bestand), Sortierung (Empfohlen, A–Z, Z–A, Neueste Produkte,
  Bereits in meiner Sammlung), Grid-/Listenansicht und „Mehr laden“ (24 Produkte pro Schritt).
- **Meine Bibliothek**: ausschließlich die selbst markierten Produkte, Suche, Filter nach Farbe/Kategorie,
  Sortierung (Zuletzt hinzugefügt, A–Z, Z–A, Neueste Produkte), Grid-/Listenansicht, Anzahl und Fortschritt.
  Angemeldete Nutzer mit leerer Sammlung sehen „Deine Sammlung ist noch leer.“ mit Button „Produkte entdecken“.
  Gäste sehen stattdessen einen Hinweis mit „Anmelden“ und „Registrieren“.
- **Besitz-Button** auf jeder Karte und im Produktdetail: „Besitze ich“ ↔ „In meiner Sammlung ✓“, erneuter Klick
  entfernt das Produkt. Die Beschriftung ist zugleich der zugängliche Name (`aria-pressed` wird gepflegt).
  Als Gast öffnet der Klick einen Dialog, der zur Anmeldung oder Registrierung führt – inklusive Rückkehr zur
  aktuellen Ansicht. Es wird nichts vorgetäuscht oder lokal zwischengespeichert.
- **Wunschliste** (parallel zur Sammlung, unabhängig von ihr): Ein Herz-Button auf jeder Produktkarte, in der
  Listenansicht und im Produktdetail fügt ein Produkt hinzu (ausgefülltes Herz, dezente Puls-Animation, Toast
  „… wurde zu deiner Wunschliste hinzugefügt.“ mit Aktion „Zur Wunschliste“) bzw. entfernt es (Toast mit
  „Rückgängig“, das den ursprünglichen Hinzufüge-Zeitpunkt wiederherstellt). Die Navigation zeigt die Anzahl der
  Wunschlisten-Einträge als Badge. Gäste erhalten beim Klick auf das Herz denselben Anmeldehinweis wie beim
  Besitz-Button („Speichere deine Wunschliste in deinem Konto.“) und können ohne Konto nichts auf die Wunschliste
  setzen. Die Wunschliste ist serverseitig an das Konto gebunden, für jeden Nutzer strikt getrennt und auf allen
  Geräten verfügbar; sie wird weder in den LocalStorage geschrieben noch in die Sammlung importiert.
- **Wunschlisten-Seite** (`#/wunschliste`): eigener Seitenkopf mit Titel „Wunschliste“, Rückweg „Zur Produktübersicht“,
  Fakten (Anzahl Wunschlisten-Produkte und Kataloggröße), Suche, Filter nach Farbe/Kategorie, Sortierung
  (Zuletzt hinzugefügt, A–Z, Z–A, Neueste Produkte), Grid-/Listenansicht und „Mehr laden“. Jede Karte zeigt Bild,
  Name, Kategorie/Farbe, „Besitze ich“-Button, Herz und „Entfernen“-Button; in der Listenansicht ersetzt „Entfernen“
  den Herz-Button. Deep-Links mit Query (`#/wunschliste?suche=…&farbe=…&kategorie=…&sort=…`) überleben ein
  Neuladen. Leerzustand: „Deine Wunschliste ist noch leer.“ / „Entdecke unsere Produkte und füge deine Favoriten
  hinzu.“ mit Button „Zur Produktübersicht“; Gäste sehen stattdessen einen Anmeldehinweis mit „Anmelden“ und
  „Registrieren“ (Rückkehrziel `/wunschliste`).
- **Produktdetail-Dialog** mit Galerie, Thumbnails, Fakten (Farbe, Kategorie, Katalogeintrag, Produkt-ID),
  Besitz-Button, Herz-Button für die Wunschliste und Link zur Original-Produktseite auf kknekki.com.
- **Benutzerkonto**: Registrierung mit Benutzername, E-Mail-Adresse und Passwort; Anmeldung mit E-Mail und Passwort;
  Abmeldung jederzeit über das Kontomenü oder die Kontoeinstellungen; Passwort vergessen/zurücksetzen;
  Benutzername und Passwort in den Kontoeinstellungen ändern.
- **Kopfzeile**: Gäste sehen oben rechts „Anmelden“ und „Registrieren“. Angemeldete sehen ihren Benutzernamen mit
  Dropdown-Menü: „Collection öffnen“, „Kontoeinstellungen“, „Abmelden“.
- **Geräteübergreifende Synchronisation**: Sammlung und Wunschliste liegen nach der Anmeldung ausschließlich in der
  Datenbank und werden auf jedem Gerät automatisch geladen. Änderungen erscheinen in anderen Tabs sofort
  (`BroadcastChannel`, getrennte Kanäle für Sammlung und Wunschliste) und auf anderen Geräten beim Zurückkehren in
  den Tab (Fokus/Visibility) sowie spätestens beim 20-sekündigen Abgleich.
- **Übernahme lokaler Altbestände**: Eine aus der früheren rein lokalen Version vorhandene Sammlung unter
  `kknekki.collection.v1:local` wird beim ersten erfolgreichen Login/Registrieren einmalig ins Konto importiert
  (nur fehlende Einträge, inklusive ursprünglichem Hinzufüge-Zeitpunkt) und danach lokal entfernt.
- **Toasts**: nach dem Hinzufügen zur Sammlung mit Aktion „Zur Bibliothek“, nach dem Entfernen mit „Rückgängig“;
  für die Wunschliste nach dem Hinzufügen mit Aktion „Zur Wunschliste“ und nach dem Entfernen ebenfalls mit
  „Rückgängig“ (die Rückgängig-Aktion stellt den Eintrag inklusive ursprünglichem Zeitpunkt wieder her); nach
  Abmeldung oder abgelaufener Sitzung mit klarer Meldung.
- **Robuste Fehlerbehandlung**: Katalogfehler mit „Erneut versuchen“, Bild-Fallback auf einen lokalen Platzhalter,
  Hinweis bei nicht erreichbarem Sammlungs- oder Wunschlisten-Server ohne Geisteränderungen, erneute Anmeldung bei
  abgelaufener Sitzung.
- **Responsive** für Desktop, Tablet und Smartphone (kompakte mobile Navigation, Safe-Area-Insets für iPhones,
  `prefers-reduced-motion`).

## Schnellstart

Voraussetzung: Python 3.10 oder neuer (nur Standardbibliothek). Kein Node, kein npm, kein Build-Schritt.

```powershell
cd kknekki-collection
python scripts/serve.py
# optional: python scripts/serve.py --port 8080 --open
```

Danach `http://127.0.0.1:8080/` im Browser öffnen. Der Server liefert die statische Website **und** die API unter
`/api/*` aus. Ist der Standardport 8080 belegt, wählt er automatisch den nächsten freien Port und gibt ihn aus.
Beenden mit `Strg+C`. Die SQLite-Datenbank wird beim ersten Start automatisch unter `data/kknekki.sqlite3` angelegt.

Optionen von `scripts/serve.py`:

| Option | Bedeutung |
| --- | --- |
| `--host` | Bind-Adresse (Standard: `127.0.0.1`) |
| `--port` | Port (Standard: `8080`; nächster freier Port wird gesucht) |
| `--db PFAD` | Pfad zur SQLite-Datenbank (Standard: `data/kknekki.sqlite3`; relativ zum aktuellen Verzeichnis) |
| `--env development\|production` | Laufzeitumgebung (überschreibt `KKNEKKI_ENV`; Standard: `development`) |
| `--open` | Startseite automatisch im Standardbrowser öffnen |

Im Entwicklungsmodus (`development`) zeigt die Seite nach „Passwort vergessen“ zusätzlich einen direkten
Reset-Link an und schreibt ihn ins Server-Log, damit der Ablauf ohne SMTP-Server getestet werden kann. In
Produktion (`production`) wird kein Link in der API-Antwort ausgeliefert; der Versand erfolgt dann per SMTP.

Die Seite muss über den Server aufgerufen werden (nicht per Doppelklick als `file://` öffnen), weil sie ES-Module,
`fetch` und die API nutzt. Für die Anzeige der Originalbilder wird eine Internetverbindung zu `cdn.shopify.com`
benötigt; ohne Verbindung greift automatisch der lokale Platzhalter. Für den rein statischen Betrieb ohne
Python-Server (GitHub Pages) siehe „Supabase direkt im Browser (GitHub Pages)“.

## Konten, Routen & Bedienung

| Route | Inhalt |
| --- | --- |
| `#/` | Startseite |
| `#/produkte` | Alle Produkte |
| `#/bibliothek` | Meine Bibliothek (für Gäste mit Anmeldehinweis) |
| `#/wunschliste` | Wunschliste (für Gäste mit Anmeldehinweis) |
| `#/anmelden` | Anmeldung; optional `?weiter=/ziel` |
| `#/registrieren` | Registrierung; optional `?weiter=/ziel` |
| `#/passwort-vergessen` | E-Mail für Passwort-Reset anfordern |
| `#/passwort-zuruecksetzen?token=…` | Neues Passwort mit Reset-Token festlegen |
| `#/konto` | Kontoeinstellungen (nur angemeldet; Gäste werden zur Anmeldung geleitet) |
| unbekannte Route | 404-Ansicht mit Rückwegen |

- **Rückkehrziel `weiter`**: Nur interne App-Pfade sind erlaubt (kein `//`, kein Schema, keine Auth-Seiten); sonst
  gilt `/bibliothek`. Gäste auf `#/konto` landen bei `#/anmelden?weiter=%2Fkonto` und danach wieder auf der
  Kontoseite; Gäste auf `#/wunschliste` werden mit `weiter=%2Fwunschliste` zur Anmeldung geführt und landen danach
  wieder auf der Wunschliste. Angemeldete Nutzer, die `#/anmelden` oder `#/registrieren` aufrufen, werden auf
  `weiter` bzw. `/bibliothek` umgeleitet.
- **Filterzustände** stehen in der Hash-Query und sind teilbar bzw. überleben ein Neuladen:
  `#/produkte?suche=slim&farbe=WHITE&kategorie=slim&bestand=owned&sort=name-desc`,
  `#/bibliothek?suche=…&farbe=…&kategorie=…&sort=…` bzw.
  `#/wunschliste?suche=…&farbe=…&kategorie=…&sort=…`. Ungültige Werte werden ignoriert.
- **Mehr laden** hängt jeweils 24 weitere Produkte an; die Grid-/Listenansicht wird lokal in `kknekki.ui.v1` gemerkt.
- **Produktkarte**: Bild oder Titel öffnet den Detail-Dialog; der Besitz-Button schaltet die Sammlung um.
- **Dialog** schließt per Schließen-Button, `Escape` oder Klick auf den Hintergrund. Der Anmeldehinweis für Gäste
  (`dialog.auth-prompt`) ist ebenfalls per `Escape`, Schließen-Button oder Klick auf den Hintergrund schließbar.
- **Bibliothek**: Der Besitz-Button entfernt das Produkt sofort; „Rückgängig“ im Toast stellt es inklusive
  ursprünglichem Hinzufüge-Zeitpunkt wieder her (sofern die Sitzung noch gültig ist).
- **Wunschliste**: Das Herz auf Karte, Listenzeile oder im Produktdetail schaltet den Eintrag sofort um (ohne
  Neuladen); die Oberfläche aktualisiert Herz, Kartenklasse `is-wishlisted`, Badge und alle betroffenen Ansichten.
  „Rückgängig“ nach dem Entfernen stellt den Eintrag mit dem ursprünglichen `addedAt` wieder her; erneutes
  Hinzufügen erzeugt keine Duplikate. Auf der Wunschliste entfernt „Entfernen“ den Eintrag samt Undo-Angebot; fällt
  der letzte Eintrag weg, erscheint direkt der Leerzustand (Undo baut die Liste daraus wieder auf).
- **Kontoeinstellungen**: Benutzername ändern (der Header zieht sofort nach), Passwort ändern (aktuelles Passwort
  nötig; die aktuelle Sitzung bleibt, alle anderen Sitzungen werden beendet), Abmelden. Die E-Mail-Adresse ist fest
  mit dem Konto verknüpft und wird schreibgeschützt angezeigt.
- **Passwort vergessen**: Die Antwort verrät nicht, ob ein Konto existiert. Ein neuer Link macht ältere, noch nicht
  verwendete Links ungültig. Der Link ist 30 Minuten gültig und nur einmal verwendbar. Nach erfolgreichem Reset sind
  alle bestehenden Sitzungen beendet; Sammlung und Wunschliste bleiben erhalten und sind nach der Anmeldung mit dem
  neuen Passwort wieder da.
- **Abgelaufene Sitzung**: Antwortet die API auf eine Sammlungs- oder Wunschlistenaktion mit `401`, wechselt die App
  in den Gastzustand (Sammlung und Wunschliste werden geleert), zeigt „Deine Sitzung ist abgelaufen. Bitte melde dich
  erneut an.“ und öffnet den Anmeldehinweis, damit die Aktion nach der Anmeldung fortgesetzt werden kann.

## Projektstruktur

```
kknekki-collection/
├─ index.html                    App-Shell: Header/Nav, Loading-Skelett, Footer, Dialog-, Toast-Container
├─ README.md
├─ _config.yml                   Jekyll-Build (GitHub Pages): Backend, Tests, Konfiguration, SQL nicht veröffentlichen
├─ .gitignore                    schließt lokale Konfiguration/Secrets, Datenbanken, Logs aus
├─ .github/workflows/
│  ├─ checks.yml                 GitHub Actions: Secret-Scan, Tests, optionale Supabase-Verbindungsprüfung
│  └─ pages.yml                  GitHub Actions: baut die Seite, setzt Supabase-URL/Key aus Secrets/Variablen ein, deployt
├─ config/
│  ├─ supabase.example.json      Vorlage (ohne echte Werte, darf versioniert werden)
│  └─ supabase.local.json        echte Projekt-URL + Service-Role-Key (per .gitignore ausgeschlossen)
├─ data/
│  ├─ products.json              synchronisierter Katalog (Schema v1, 716 Produkte, keine Preisangaben)
│  └─ kknekki.sqlite3            wird zur Laufzeit angelegt (Konten, Sessions, Sammlungen, Wunschlisten) – nicht ausliefern
├─ supabase/
│  └─ schema.sql                 Tabellen + Row Level Security für den Browser-Betrieb (idempotent)
├─ server/                       Backend nur mit Python-Standardbibliothek
│  ├─ config.py                  Laufzeitkonfiguration aus Umgebungsvariablen (ENV, DB, SMTP, Rate-Limits)
│  ├─ db.py                      SQLite-Schema (user_version 2 inkl. v1→v2-Migration), WAL, Transaktionen
│  ├─ security.py                scrypt-Hashing, Tokens, Validierung, Zeit-Helfer
│  ├─ rate_limit.py              In-Memory-Rate-Limiter (Sliding Window, thread-sicher)
│  ├─ mailer.py                  Passwort-Reset per SMTP (optional) oder Entwicklungs-Log
│  ├─ auth.py                    Registrierung, Login, Sessions, CSRF, Passwort-Reset, Konto
│  ├─ collection.py              Sammlung + gemeinsame Basisklasse ProductItemsService, Import
│  ├─ wishlist.py                Wunschliste (WishlistService, ohne Import-Endpunkt)
│  ├─ supabase.py                Supabase-Konfiguration + REST-Client (PostgREST, stdlib, Key maskiert)
│  ├─ errors.py                  einheitliche API-Fehler (Code, Meldung, Feld-Fehler)
│  └─ api.py                     REST-Routen, Cookies, JSON-Verarbeitung
├─ assets/
│  ├─ css/styles.css             komplettes Designsystem (Tokens, Komponenten, Responsive, Animationen)
│  ├─ fonts/                     Figtree Variable (latin + latin-ext, woff2) + OFL.txt
│  ├─ img/                       favicon.svg, product-placeholder.svg
│  └─ js/
│     ├─ app.js                  App-Controller: Auth-/Store-Aufbau (Sammlung + Wunschliste), Router, Views, Toggle-Logik, Toasts
│     ├─ config.js               Routen, Storage-Keys, API-Basis, Sync-Intervalle, Filter-/Sortieroptionen
│     ├─ supabase-config.js      öffentliche Projekt-URL + Publishable Key, Moduswahl, Key-/URL-Prüfung
│     ├─ router.js               Hash-Router inkl. Query-Parametern (?suche=…&farbe=…)
│     ├─ components/
│     │  ├─ account-menu.js      Kopfzeile: Gast-Links bzw. Benutzername + Dropdown-Menü
│     │  ├─ auth-prompt.js       Dialog für Gäste bei „Besitze ich“ und Herz (Sammlung/Wunschliste)
│     │  ├─ controls.js          Suchfeld, Selects, Layout-Umschalter, Filter-Chips, Bild-URLs, Besitz-/Herz-Buttons
│     │  ├─ icons.js             Inline-SVG-Icons, Markenzeichen, Illustration
│     │  ├─ product-card.js      Produktkarte für Grid-/Listenansicht inkl. Herz und optionalem „Entfernen“
│     │  ├─ product-modal.js     Produktdetail-<dialog> mit Galerie, Besitz- und Herz-Button
│     │  └─ toast.js             Toast-Controller
│     ├─ services/
│     │  ├─ api-client.js        fetch-Wrapper für /api inkl. CSRF-Header und ApiError
│     │  ├─ supabase-client.js   Supabase Auth/PostgREST im Browser, gleiche request()-Schnittstelle wie /api
│     │  ├─ auth-store.js        Auth-Zustand (loading/authenticated/guest), Login/Logout/Konto-API
│     │  ├─ api-collection-adapter.js  Sammlungs-Adapter gegen die API inkl. Geräte-/Tab-Abgleich
│     │  ├─ api-wishlist-adapter.js    Wunschlisten-Adapter gegen die API (eigener BroadcastChannel, kein Import)
│     │  ├─ catalog-loader.js    Laden/Validieren von products.json, Facetten, Filter-/Sortierlogik
│     │  ├─ collection-adapter.js  CollectionStore + LocalStorage-/Memory-Adapter + Altbestand-Helfer
│     │  └─ preferences.js       UI-Präferenzen (Grid/Liste), getrennt von Sammlung und Wunschliste
│     ├─ utils/                  dom.js, format.js, products.js, redirect.js (Rückkehrziele absichern)
│     └─ views/
│        ├─ auth-views.js        Login, Registrierung, Passwort vergessen/zurücksetzen, Konto
│        ├─ home-view.js         Startseite
│        ├─ products-view.js     „Alle Produkte“
│        ├─ library-view.js      „Meine Bibliothek“
│        └─ wishlist-view.js     „Wunschliste“
├─ scripts/
│  ├─ serve.py                   Static- + API-Server (stdlib), Sicherheits-Header, CLI
│  ├─ inject_supabase_config.py  setzt Supabase-URL/Publishable Key aus Secrets/Variablen zur Build-Zeit ein
│  ├─ check_supabase.py          prüft Supabase-Konfiguration und REST-Verbindung (CLI)
│  ├─ check_repo_secrets.py      verhindert Secrets/Datenbanken im Commit (lokal + CI)
│  └─ sync_products.py           Katalog-Sync von kknekki.com (stdlib)
└─ tests/
   ├─ api_check.py               Backend-/Sicherheitsprüfung (8 Gruppen, stdlib)
   ├─ supabase_check.py          Supabase-Konfiguration/REST-Client/Einsetz-Skript gegen Mock-Server (7 Gruppen)
   ├─ supabase_browser_check.py  Browser-Betrieb gegen Mock-Supabase (12 Gruppen, Playwright)
   └─ e2e_check.py               Playwright-End-to-End-Prüfung (20 Gruppen)
```

## Architektur, Datenbank & Authentifizierung

### Überblick

Die App kennt zwei Betriebsarten, die über `assets/js/supabase-config.js` gewählt werden:

- **Lokaler Modus** (Platzhalter in der Konfigurationsdatei): Das Python-Backend unter `/api/*` mit SQLite ist aktiv.
  Läuft auf `scripts/serve.py` (Entwicklung, Tests) oder einem eigenen Server.
- **Supabase-Browser-Modus** (echte öffentliche Projekt-URL + Publishable Key in der Konfigurationsdatei): Das
  statische Frontend spricht direkt mit Supabase Auth (`/auth/v1`) und PostgREST (`/rest/v1`). Es wird kein `/api`
  aufgerufen; GitHub Pages kann die Dateien dann ohne eigenen Server ausliefern. Details im Abschnitt
  „Supabase direkt im Browser (GitHub Pages)“.

Im lokalen Modus gilt:

1. Der Browser lädt die statische App (`index.html`, JS-Module, CSS, Fonts) und den Katalog `data/products.json`.
2. Beim Start fragt `AuthStore` über `GET /api/auth/me` den Sitzungszustand ab. Ohne gültige Sitzung ist man Gast.
3. Gäste erhalten einen rein flüchtigen `CollectionStore` mit `MemoryCollectionAdapter` (nichts wird gespeichert).
4. Nach Anmeldung/Registrierung ersetzt die App den Store durch einen `CollectionStore` mit `ApiCollectionAdapter`
   und der Benutzer-ID als `ownerId`. Jede Sammlungsoperation läuft über die API; der Server ordnet sie ausschließlich
   über die Session dem angemeldeten Benutzer zu.
5. Es gibt keine clientseitige Wahrheit für die Sammlung: Die Datenbank ist die einzige Quelle. Der Adapter hält nur
   einen Cache zur Anzeige und gleicht ihn mit dem Server ab.

Im Supabase-Modus bleiben `AuthStore`, Adapter und Views unverändert; `assets/js/services/supabase-client.js` bildet
dieselben Pfade und Antwortformate wie die lokale API ab und leitet sie auf Supabase Auth und PostgREST um.

### SQLite-Datenbank

Datei: standardmäßig `data/kknekki.sqlite3` (änderbar per `--db` / `KKNEKKI_DB_PATH`). Beim ersten Start wird das
Schema mit `PRAGMA user_version = 2` angelegt. SQLite läuft im WAL-Modus (`journal_mode=WAL`), mit
`foreign_keys=ON`, `busy_timeout=5000` und `BEGIN IMMEDIATE` für Schreibtransaktionen. Zeitstempel sind ISO-8601 in
UTC mit Millisekunden (`…Z`). Eine bestehende Datenbank mit Schema v1 wird beim Start additiv migriert (neue
Tabelle `wishlist_items` + Index; bestehende Konten, Sessions und Sammlungen bleiben unverändert); `user_version`
wird erst nach allen Migrationsschritten gesetzt.

| Tabelle | Spalten | Zweck |
| --- | --- | --- |
| `users` | `id` (32 Hex-Zeichen), `username`, `username_norm` UNIQUE, `email`, `email_norm` UNIQUE, `password_hash`, `created_at`, `updated_at`, `password_changed_at` | Konten. Benutzername und E-Mail sind case-insensitiv eindeutig (`username_norm`, `email_norm`). |
| `sessions` | `id`, `user_id` → `users.id` (CASCADE), `token_hash` UNIQUE, `csrf_token`, `created_at`, `last_used_at`, `expires_at`, `user_agent`, `ip` | Angemeldete Sitzungen. Gespeichert wird nur der SHA-256-Hash des Sitzungstokens. |
| `password_resets` | `id`, `user_id` → `users.id` (CASCADE), `token_hash` UNIQUE, `created_at`, `expires_at`, `used_at` | Einmalige Reset-Tokens (30 Minuten gültig); ebenfalls nur als SHA-256-Hash gespeichert. |
| `collection_items` | `user_id` → `users.id` (CASCADE), `product_id`, `added_at`, `created_at`, PRIMARY KEY (`user_id`, `product_id`), `WITHOUT ROWID` | Persönliche Sammlung. Ein Produkt kann pro Benutzer nur einmal vorkommen; derselbe Produkt-ID-Eintrag verschiedener Benutzer ist getrennt. |
| `wishlist_items` | `user_id` → `users.id` (CASCADE), `product_id`, `added_at`, `created_at`, PRIMARY KEY (`user_id`, `product_id`), `WITHOUT ROWID` | Persönliche Wunschliste, unabhängig von `collection_items`. Ein Produkt kann pro Benutzer nur einmal auf der Wunschliste stehen; verschiedene Benutzer sind strikt getrennt. |

Indizes existieren auf `sessions(user_id)`, `sessions(expires_at)`, `password_resets(user_id)`,
`password_resets(expires_at)`, `collection_items(user_id, added_at DESC)` sowie
`idx_wishlist_items_user_added` auf `wishlist_items(user_id, added_at DESC)`. Alle Sammlungs- und
Wunschlistenabfragen filtern mit `WHERE user_id = ?` aus der serverseitig authentifizierten Session – eine vom
Client mitgeschickte Benutzer-ID gibt es nicht. Beim Hinzufügen wird die Produkt-ID gegen den aktuellen Katalog
(`data/products.json`) geprüft; der Altbestand-Import der Sammlung prüft nur das Format und übernimmt nur noch nicht
vorhandene Einträge. Für die Wunschliste gibt es bewusst keinen Import-Endpunkt (`POST /api/wishlist/import` → 404).

### Passwörter, Sessions & CSRF

- **Passwort-Hashing**: `hashlib.scrypt` mit `n=32768`, `r=8`, `p=1`, 32-Byte-Ableitung und 16-Byte-Zufallssalz
  (`secrets.token_bytes`). Gespeichertes Format:
  `scrypt$n$r$p$salt$hash` (Url-safe Base64 ohne Padding). Die Prüfung erfolgt zeitkonstant
  (`hmac.compare_digest`); bei unbekannter E-Mail wird gegen einen Dummy-Hash gerechnet, um Timing-Unterschiede zu
  vermeiden. Entspricht ein gespeicherter Hash nicht den aktuellen Parametern, wird er bei der nächsten
  erfolgreichen Anmeldung automatisch neu berechnet. Klartext-Passwörter werden weder gespeichert noch geloggt.
- **Passwortregeln**: 8–200 Zeichen, mindestens ein Buchstabe und eine Ziffer. **Benutzername**: 3–30 Zeichen,
  Buchstaben (inkl. `À–ÿ`), Ziffern, Leerzeichen sowie `. _ -` (nicht am Anfang/Ende). **E-Mail**: normalisiert
  (getrimmt, kleingeschrieben), Formatprüfung, max. 254 Zeichen.
- **Sitzungen**: Beim Registrieren/Anmelden erzeugt der Server ein zufälliges, undurchsichtiges Token
  (`secrets.token_urlsafe(32)`). Im Browser wird es als `HttpOnly`-Cookie mit `Path=/`, `SameSite=Lax` und
  `Max-Age` (Standard 30 Tage) gesetzt. Über HTTPS heißt das Cookie `__Host-kknekki_session` und trägt `Secure`;
  sonst `kknekki_session`. In der Datenbank steht nur der SHA-256-Hash. Abgelaufene Sitzungen werden bei
  Auth-Vorgängen aufgeräumt. Logout löscht die aktuelle Sitzung und das Cookie; eine Passwortänderung beendet alle
  anderen Sitzungen; ein Passwort-Reset beendet alle Sitzungen.
- **CSRF-Schutz**: Jede Sitzung hat ein eigenes CSRF-Token. Der Server liefert es bei Registrierung, Login und
  `/api/auth/me` an den Browser; `api-client.js` sendet es bei allen verändernden Anfragen im Header
  `X-CSRF-Token`. Fehlt oder passt es nicht, antwortet die API mit `403 csrf_failed` (Vergleich zeitkonstant).
  Ausgenommen sind nur die unauthentifizierten Endpunkte Registrierung, Login, Passwort vergessen und Passwort
  zurücksetzen.
- **Sitzungsablauf im Frontend**: Jede Sammlungsantwort mit `401` (auch aus Hintergrund-Abgleich oder Tab-Sync)
  führt über `onUnauthorized` zu `AuthStore.handleSessionExpired()`: Gastzustand, Toast und – bei einer
  Nutzeraktion – der Anmeldehinweis. Nach erneuter Anmeldung erscheint die unveränderte Sammlung vom Server.

### Rate-Limits

Der Rate-Limiter arbeitet in-memory (Sliding Window, thread-sicher) mit `429 rate_limited` und `Retry-After`.
Die Standardwerte sind über Umgebungsvariablen anpassbar:

| Zweck | Standard | Umgebungsvariablen |
| --- | --- | --- |
| Registrierung pro IP | 30 / Stunde | `KKNEKKI_REGISTER_MAX`, `KKNEKKI_REGISTER_WINDOW_SECONDS` |
| Login-Fehlversuche pro IP + E-Mail | 10 / 15 Min. | `KKNEKKI_LOGIN_MAX_FAILS`, `KKNEKKI_LOGIN_WINDOW_SECONDS` |
| Login-Fehlversuche pro IP (alle Konten) | 60 / 15 Min. | `KKNEKKI_LOGIN_IP_MAX_FAILS` (Fenster wie oben) |
| Passwort vergessen pro IP | 15 / 15 Min. | `KKNEKKI_FORGOT_IP_MAX`, `KKNEKKI_FORGOT_WINDOW_SECONDS` |
| Passwort vergessen pro E-Mail | 5 / 15 Min. | `KKNEKKI_FORGOT_EMAIL_MAX` (Fenster wie oben) |
| Passwort-Reset pro IP | 20 / 15 Min. | `KKNEKKI_RESET_IP_MAX`, `KKNEKKI_RESET_WINDOW_SECONDS` |
| Komplett deaktivieren (nur Entwicklung/Test) | – | `KKNEKKI_RATE_LIMIT_DISABLED=1` |

Ein erfolgreicher Login setzt die Fehlversuchszähler für IP + E-Mail und die IP zurück. Das Limit für eine IP gilt
für alle Konten; gezählt werden Fehlversuche (auch bei unbekannter E-Mail).

### Weitere Absicherungen

- **API**: JSON-Pflicht für Body-Anfragen (`415` sonst), max. 512 KB Body (`413`), kaputtes JSON → `400`,
  unbekannte Methoden → `405` mit `Allow`, JSON-Fehlerobjekt `{ "error": { "code", "message", "fieldErrors"? } }`,
  `Cache-Control: no-store` auf allen API-Antworten, keine Stacktraces nach außen. Login-Fehler nennen nie, ob die
  E-Mail existiert („E-Mail-Adresse oder Passwort ist nicht korrekt.“); „Passwort vergessen“ antwortet immer gleich.
- **Statischer Server**: liefert `/server`, `/scripts`, `/tests`, `/config`, `/supabase`, `/.git`, `/.env`, versteckte
  Dateien, Dateien mit Endungen `.py/.pyc/.sql/.sqlite/.sqlite3/.db/.log` usw. sowie die konfigurierte Datenbankdatei
  nicht aus (404). Sicherheits-Header: `Content-Security-Policy` (nur eigene Skripte, Bilder von `self`, `data:` und
  `https://cdn.shopify.com`, Verbindungen zu `self` sowie `https://*.supabase.co`/`wss://*.supabase.co` für den
  Supabase-Browser-Modus), `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy:
  strict-origin-when-cross-origin`, `Permissions-Policy`, HSTS bei HTTPS (`X-Forwarded-Proto: https`).
  HTML/JS/CSS/JSON werden mit `no-cache` ausgeliefert, API-Antworten mit `no-store`.
- **Logs**: Request-Logs enthalten keine Query-Strings, damit Reset-Tokens nicht im Zugriffslog landen. Der
  Entwicklungsmodus schreibt Reset-Links nur ins Server-Log, wenn kein SMTP konfiguriert ist.
- **Kein Tracking**: keine Analyse-, Werbe- oder Tracking-Skripte, keine externen Schriften, kein `localStorage`
  für Sammlungsdaten nach der Anmeldung.

### Sammlung & Wunschliste im Frontend

- **Gemeinsame Store-Basis**: Sammlung und Wunschliste laufen als zwei parallele `CollectionStore`-Instanzen mit
  eigenem Adapter, eigener `ownerId` und eigenen Fehlermeldungen. Gäste erhalten je einen flüchtigen Store mit
  `MemoryCollectionAdapter` (nichts wird gespeichert); nach Anmeldung werden beide auf API-Adapter umgeschaltet.
  `CollectionStore` kapselt Laden, Hinzufügen, Entfernen, Wiederherstellen, Signaturen, Abgleich und Fehlerabbildung.
- **`ApiCollectionAdapter`** (`assets/js/services/api-collection-adapter.js`) implementiert `load`, `addItem`,
  `removeItem`, `importItems` und `subscribe`. Er abonniert `BroadcastChannel('kknekki.collection.sync')` für
  andere Tabs, reagiert auf `focus` und `visibilitychange` (wenn der Tab sichtbar wird) und gleicht sichtbare Tabs
  alle 20 Sekunden ab (`COLLECTION_SYNC_POLL_MS`). Nur wenn sich die Signatur der Einträge tatsächlich ändert, wird
  der Store benachrichtigt. Netzwerkfehler im Hintergrund-Abgleich werden still ignoriert; `401` löst den
  Sitzungsablauf aus.
- **`ApiWishlistAdapter`** (`assets/js/services/api-wishlist-adapter.js`) nutzt dieselbe Basis, aber den Endpunkt
  `/wishlist`, den Kanal `kknekki.wishlist.sync` und ein eigenes Abfrageintervall `WISHLIST_SYNC_POLL_MS`
  (20 Sekunden). `importItems` wirft absichtlich einen Fehler (kein Import für die Wunschliste).
- **Verdrahtung in `app.js`**: Die App hält `store` (Sammlung) und `wishlistStore` getrennt, serialisiert alle
  Sitzungswechsel (`_syncSession`), aktualisiert Badges, Kartenherzen, Modal und die aktive Ansicht bei jeder
  Änderung und öffnet bei Gästen den `AuthPrompt` mit passendem Text und Rückkehrziel. Ein `401` beim Umschalten
  führt zu `handleSessionExpired()`, ein sonstiger Ladefehler zu einem `UnavailableCollectionAdapter` mit
  Fehler-Toast statt Geisterzustand.
- **Ladefehler ≠ 401**: Der betroffene Store wird mit einem `UnavailableCollectionAdapter` aufgebaut (Sammlung:
  „Deine Sammlung konnte nicht geladen werden…“, Wunschliste: eigene Meldung). Änderungsversuche schlagen fehl und
  werden nicht als Geisterzustand angezeigt.
- **Altbestand**: `collection-adapter.js` kennt weiterhin `LocalStorageCollectionAdapter` und
  `MemoryCollectionAdapter`. Der LocalStorage-Adapter wird nur noch für die Erkennung/Übernahme des alten
  Schlüssels `kknekki.collection.v1:local` genutzt. Der Import erfolgt nach dem ersten Login/Registrieren als
  `POST /api/collection/import`; erst nach Erfolg wird der alte Schlüssel entfernt. Schlägt der Import fehl, bleibt
  der Altbestand für den nächsten Versuch erhalten. Defekte Altbestände werden als Gast ignoriert und nicht
  angetastet. Nach erfolgreichem Import zeigt ein Toast die Anzahl der übernommenen Produkte. Die Wunschliste
  besitzt keinen Altbestand und wird nicht importiert.
- **UI-Präferenzen** (Grid/Liste) liegen weiterhin getrennt unter `kknekki.ui.v1` im LocalStorage.

### API-Überblick

Basis: `/api`, JSON, same-origin. `S` = gültige Session erforderlich, `C` = zusätzlich `X-CSRF-Token` erforderlich.

| Methode & Pfad | Auth | Zweck / Body |
| --- | --- | --- |
| `GET /api/health` | – | `{ "status": "ok", "time": … }` |
| `GET /api/auth/me` | optional | Ohne Sitzung `{ "user": null }`; sonst `{ user, csrfToken, expiresAt }` |
| `POST /api/auth/register` | – | `{ username, email, password }` → `201`, setzt Session-Cookie, `{ user, csrfToken }` |
| `POST /api/auth/login` | – | `{ email, password }` → `200`, setzt Session-Cookie, `{ user, csrfToken }` |
| `POST /api/auth/logout` | S + C (falls angemeldet) | beendet aktuelle Sitzung, löscht Cookie → `{ "ok": true }` |
| `POST /api/auth/forgot-password` | – | `{ email }` → generische Meldung; im Entwicklungsmodus zusätzlich `devResetUrl`/`devNote` |
| `POST /api/auth/reset-password` | – | `{ token, password }` → `200`, beendet alle Sitzungen, löscht Cookie |
| `POST /api/auth/change-password` | S + C | `{ currentPassword, newPassword }` → `200`; aktuelle Sitzung bleibt, andere werden beendet |
| `PATCH /api/account` | S + C | `{ username }` → `{ user }` |
| `GET /api/collection` | S | `{ items: [{ productId, addedAt }], count, updatedAt }`, sortiert nach `addedAt` absteigend |
| `POST /api/collection/items` | S + C | `{ productId, addedAt? }` → `201` neu oder `200` bereits vorhanden; `{ item, created, count }` |
| `DELETE /api/collection/items/{productId}` | S + C | idempotent → `{ removed, item, count }` (`item` ist der entfernte Eintrag oder `null`) |
| `POST /api/collection/import` | S + C | `{ items: [{ productId, addedAt? }] }` (max. 2000) → `{ imported, skipped, count }`; nur fehlende Einträge |
| `GET /api/wishlist` | S | `{ items: [{ productId, addedAt }], count, updatedAt }`, sortiert nach `addedAt` absteigend |
| `POST /api/wishlist/items` | S + C | `{ productId, addedAt? }` → `201` neu oder `200` bereits vorhanden (idempotent, keine Duplikate); `{ item, created, count }` |
| `DELETE /api/wishlist/items/{productId}` | S + C | idempotent → `{ removed, item, count }` (`item` ist der entfernte Eintrag oder `null`) |

Wichtige Fehlercodes: `400 invalid_json` / `invalid_reset_token`, `401 authentication_required` /
`invalid_credentials`, `403 csrf_failed`, `404 not_found`, `405 method_not_allowed`, `409 account_exists` /
`username_taken`, `413 payload_too_large`, `415 unsupported_media_type`, `422 validation_error` /
`invalid_product` (mit `fieldErrors`), `429 rate_limited` (mit `Retry-After`), `500 internal_error`.

Die App bildet die Fehler in `assets/js/views/auth-views.js` als verständliche Feld- und Formularfehler ab. Das
Sitzungstoken selbst wird nie im JSON zurückgegeben – nur im `HttpOnly`-Cookie.

### Supabase direkt im Browser (GitHub Pages)

Für den Betrieb ohne eigenen Python-Server (z. B. auf GitHub Pages) kann die App Konten, Sammlung und Wunschliste
direkt gegen Supabase sprechen. GitHub Pages liefert dann nur die statischen Dateien aus; Supabase Auth übernimmt
Registrierung, Login, E-Mail-Bestätigung und Passwort-Reset, PostgREST die Tabellen.

**Moduswahl**: In `assets/js/supabase-config.js` stehen zwei öffentliche Werte:

```js
export const SUPABASE_URL = 'https://<ref>.supabase.co';
export const SUPABASE_PUBLISHABLE_KEY = 'sb_publishable_…'; // oder Legacy-anon-JWT
```

- Sind beide Werte gesetzt und gültig, nutzt `app.js` den fetch-basierten Client `assets/js/services/supabase-client.js`;
  `/api` wird nie aufgerufen.
- Solange die Platzhalter (`DEIN-PROJEKT…`, `DEIN_PUBLISHABLE_KEY`) stehen, bleibt der lokale Modus gegen das
  Python-Backend aktiv (Entwicklung, `tests/e2e_check.py`).
- Ein Secret-/`service_role`-Key, ein halb ausgefülltes Paar, eine URL mit Pfad oder ein sonst ungültiger Schlüssel
  werden abgelehnt: Die App bleibt im lokalen Modus und schreibt einen Fehler in die Browser-Konsole. Ein Secret-Key
  wird dabei niemals an Supabase gesendet.
- Im Repository stehen nur die Platzhalter. Für GitHub Pages setzt der Workflow `.github/workflows/pages.yml` die
  echten Werte zur Build-Zeit aus GitHub-Secrets/-Variablen ein (siehe Einrichtung).

**Einrichtung**:

1. Im Supabase-Dashboard unter *SQL Editor* den Inhalt von `supabase/schema.sql` ausführen. Das Skript ist idempotent
   und legt `collection_items` und `wishlist_items` an (Spalten `user_id uuid`, `product_id text`, `added_at`,
   `created_at`; Schlüssel `(user_id, product_id)`), aktiviert Row Level Security und erteilt nur `authenticated`
   Zugriff. Policies beschränken jede Zeile auf `auth.uid() = user_id`.
2. *Authentication → URL Configuration*: `Site URL` auf die Pages-Adresse setzen (z. B.
   `https://<name>.github.io/<repo>/`) und unter *Redirect URLs* `https://<name>.github.io/<repo>/**`, die genaue
   Adresse `https://<name>.github.io/<repo>/` sowie optional `http://localhost:8080/**` eintragen. Ohne diese Einträge
   landen Bestätigungs- und Reset-Links nicht in der App.
3. Projekt-URL und Publishable Key als GitHub-**Secret oder -Variable** hinterlegen (*Settings → Secrets and
   variables → Actions*):
   - `SUPABASE_URL` = `https://<ref>.supabase.co` (kann mit dem bestehenden Secret des Verbindungstests geteilt
     werden; Aliase: `SUPABASE_PROJECT_URL`, `SUPABASE_API_URL`)
   - `SUPABASE_PUBLISHABLE_KEY` = Publishable Key (`sb_publishable_…`, alternativ ein Legacy-`anon`-JWT; Alias:
     `SUPABASE_ANON_KEY`)
   Beide Werte sind öffentlich; im Repository stehen weiterhin nur die Platzhalter. **Niemals** den
   `SUPABASE_SERVICE_ROLE_KEY` oder einen `sb_secret_…`-Key als `SUPABASE_PUBLISHABLE_KEY` hinterlegen – das
   Einsetz-Skript lehnt ihn ab.
4. In GitHub unter *Settings → Pages → Build and deployment* als *Source* **GitHub Actions** wählen. Der Workflow
   `.github/workflows/pages.yml` läuft bei jedem Push auf `main` (und manuell über *Actions → GitHub Pages → Run
   workflow*):
   - `scripts/inject_supabase_config.py` setzt `SUPABASE_URL` und `SUPABASE_PUBLISHABLE_KEY` aus Secrets/Variablen in
     `assets/js/supabase-config.js` ein – nur im Build-Arbeitsverzeichnis, nicht im Repository. Das Skript prüft URL
     und Schlüssel nach denselben Regeln wie die App und lehnt Secret-Keys ab.
   - `actions/jekyll-build-pages` baut die statische Seite nach `_site` (`_config.yml` hält `server/`, `scripts/`,
     `tests/`, `config/`, `supabase/`, `README.md` und `.github` heraus).
   - `actions/upload-pages-artifact` und `actions/deploy-pages` veröffentlichen das Artefakt. Öffentlich erreichbar
     sind nur `index.html`, `assets/` (mit der eingesetzten `supabase-config.js`) und `data/products.json`.
   - Fehlt einer der beiden Werte oder ist er ungültig, bricht der Build mit klarer Meldung ab; das zuletzt
     veröffentlichte Deployment bleibt online.
5. Nach dem ersten Lauf die Pages-URL öffnen und Registrierung (inkl. Bestätigungs-E-Mail), Anmeldung, Sammlung,
   Wunschliste und Passwort-Reset prüfen.

**Hinweis zur Pages-Quelle**: Wird Pages stattdessen klassisch aus dem Branch veröffentlicht (*Deploy from a branch*),
bleiben dort die Platzhalter aktiv. Die App läuft dann im lokalen Modus und ruft `/api/...` auf, was GitHub Pages mit
`405` beantwortet. Für den Browser-Modus muss die Quelle *GitHub Actions* sein.

**Lokale Alternative**: Für Entwicklung mit einem echten Supabase-Projekt können dieselben Umgebungsvariablen lokal
gesetzt und `python scripts/inject_supabase_config.py` ausgeführt werden (schreibt in
`assets/js/supabase-config.js`). Die Datei ist dann lokal geändert und darf nicht mit echten Werten committet werden;
vor dem Commit die Platzhalter wiederherstellen (z. B. `git checkout -- assets/js/supabase-config.js`).

**Anmeldung und Sitzung**:

- Die Supabase-Session (Access-/Refresh-Token, Nutzerdaten) liegt unter `kknekki.supabase.session.v1` im
  `localStorage`; Sammlungs- und Wunschlistendaten liegen ausschließlich in Supabase.
- Access-Tokens werden 30 Sekunden vor Ablauf automatisch erneuert. Bei einer `401` versucht der Client einmalig einen
  Refresh und wiederholt die Anfrage; schlägt auch das fehl, wird die Sitzung gelöscht und der bestehende
  Sitzungsablauf-Flow (Gastzustand, Toast, erneute Anmeldung) greift.
- Ein `storage`-Event übernimmt An- und Abmeldungen zwischen Tabs; Sammlung und Wunschliste nutzen wie im lokalen
  Modus `BroadcastChannel`, Fokus/Visibility und den 20-Sekunden-Abgleich.
- Der Benutzername liegt in `auth.users.user_metadata.username`; eine zusätzliche Profiltabelle ist nicht nötig. Die
  Kontoeinstellungen ändern ihn per `PUT /auth/v1/user`, die E-Mail-Adresse bleibt unverändert.
- Sammlung und Wunschliste werden per PostgREST gelesen/geschrieben (`collection_items`, `wishlist_items`), inklusive
  idempotentem Hinzufügen per Upsert (`on_conflict=user_id,product_id`, `resolution=ignore-duplicates`), Entfernen mit
  `return=representation`, Import (max. 2000, nur fehlende Einträge) und Zählung per `Prefer: count=exact`. Der Client
  filtert zusätzlich explizit `user_id=eq.<uid>`; Produkt-IDs werden wie im Backend validiert und – sobald der
  Katalog geladen ist – gegen die bekannten Katalog-IDs geprüft.

**E-Mail-Bestätigung und Passwort-Reset**:

- Ist „Confirm email“ aktiv (Supabase-Standard), liefert die Registrierung noch keine Sitzung. Die App zeigt dann
  „Fast geschafft – bitte bestätige deine E-Mail-Adresse“ mit Link zur Anmeldung statt einer Weiterleitung. Ist die
  Bestätigung aus, ist man nach der Registrierung sofort angemeldet.
- `POST /auth/v1/recover` verschickt den Reset-Link. Bevorzugt nutzt der Client PKCE (`?code=…`, Verifier im
  `localStorage`); ebenso werden `?token_hash=…&type=recovery` (`POST /auth/v1/verify`) und der Implicit-Flow
  (`#access_token=…`) verarbeitet. `app.js` wertet die Rücksprung-URL vor dem Hash-Router aus und entfernt
  Tokens/Fehler aus der Adresszeile; die Route bleibt `#/passwort-zuruecksetzen`.
- Eine Recovery-Sitzung ist nur für das Setzen eines neuen Passworts gültig. Wer auf „Zurück zur Anmeldung“,
  Registrierung oder „Passwort vergessen“ wechselt, wird zuvor abgemeldet. Nach dem Reset beendet der Client alle
  Sitzungen (`scope=global`), nach einer Passwortänderung alle anderen (`scope=others`).
- Beim Passwort ändern authentifiziert sich die App mit dem aktuellen Passwort neu (Supabase verlangt das nicht selbst)
  und übernimmt die neue Sitzung für dieses Gerät; falsches aktuelles Passwort erscheint als Feldfehler.

**Sicherheit**:

- Im Browser darf ausschließlich der Publishable Key (`sb_publishable_…`) oder ein Legacy-`anon`-JWT stehen. Der
  Secret-Key/`service_role`-Key umgeht RLS und gehört nur in Server/CI; `scripts/check_repo_secrets.py` lehnt ihn im
  Repository ab (ein `anon`-JWT ist nur in `assets/js/supabase-config.js` erlaubt, ein `service_role`-JWT nirgends).
- Der Datenschutz kommt aus RLS in `supabase/schema.sql`: Grants nur für `authenticated`, Policies auf `auth.uid()`,
  zusätzlich filtert der Client explizit `user_id`. Direkte Fremdzugriffe scheitern mit `403`/`42501` oder liefern
  keine Zeilen.
- Publishable Key und Projekt-URL sind öffentlich. Im Repository stehen nur Platzhalter; für GitHub Pages kommen die
  echten Werte aus GitHub-Secrets/-Variablen und landen im veröffentlichten `assets/js/supabase-config.js` – dort
  sind sie wie bei jeder Browser-App sichtbar. Datenbankpasswort, SMTP-Zugangsdaten und Secret Keys bleiben aus dem
  Repository und aus GitHub Pages heraus.
- GitHub Pages erlaubt keine eigenen HTTP-Header; die CSP mit `connect-src` für Supabase gilt nur beim lokalen
  Python-Server. Auf Pages schützen Supabase Auth und RLS die Daten.
- `_config.yml` sorgt dafür, dass beim Jekyll-Build (Pages-Workflow oder Branch-Veröffentlichung) `server/`,
  `scripts/`, `tests/`, `config/`, `supabase/`, `README.md` und `.github` nicht mit veröffentlicht werden. Auf GitHub
  selbst (Repository-Ansicht) sind versionierte Dateien natürlich sichtbar – dort dürfen niemals Secrets liegen.
- GitHub Pages beantwortet direkte `POST`-Aufrufe an `/api/...` mit `405`; die App ruft im Supabase-Modus
  grundsätzlich kein `/api` auf.
- Erscheint nach dem Einrichten ein Hinweis auf fehlende Tabellen (`schema_missing`, Code `42P01`/`PGRST205`), wurde
  `supabase/schema.sql` noch nicht ausgeführt; bei `42501`/RLS-Hinweisen die Grants und Policies aus dem Skript prüfen.

## Produktdaten synchronisieren

```powershell
python scripts/sync_products.py            # schreibt data/products.json neu
python scripts/sync_products.py --insecure # nur bei SSL-Zertifikats-/Zeitproblemen (siehe unten)
```

Optionen: `--output PFAD`, `--timeout SEKUNDEN` (Standard 35), `--no-proxy`, `--quiet`, `--insecure`.

Ablauf: Der Sync liest die 15 Seiten der Kollektion `https://kknekki.com/collections/view-all` (24 Produkte je
Seite), ruft die fehlenden Produkte über Shopifys `products/<handle>.js` ab, normalisiert die Daten, entfernt
alle Preisangaben und schreibt `products.json` inklusive `meta.syncedAt`, `meta.source`, `meta.attribution`
und `facets`. Ein Eintrag im Footer zeigt „Stand des Katalogs“ und die Produktanzahl.

Hinweise aus der Praxis:

- `kknekki.com` drosselt direkte Seitenabrufe teils mit HTTP 429. Das Skript fällt dann automatisch auf eine
  Reader-/Translate-Proxy-Fassung der Kollektionsseiten zurück (`--no-proxy` deaktiviert das).
- In Umgebungen mit falsch gestellter Systemuhr schlägt die Zertifikatsprüfung fehl; dafür gibt es `--insecure`
  (deaktiviert die Prüfung ausschließlich für diesen Lauf).
- Der Sync benötigt nur die Python-Standardbibliothek. Nach dem Sync einfach die Seite neu laden
  (`Cache-Control: no-cache` für `products.json`). Der Server prüft neue Sammlungseinträge gegen die beim Start
  geladene `products.json`; damit er neu hinzugekommene Produkt-IDs akzeptiert, anschließend den Server neu starten.

## Bild- und Rechtehinweis

- Produktnamen, Produkttexte, Bilder und Marken liegen bei KKNEKKI. Die App verbreitet die Bilder nicht weiter,
  sondern lädt sie per Hotlink direkt vom Original-CDN (`cdn.shopify.com`) mit Größenparameter. Es werden keine
  Bilder in dieses Repository heruntergeladen oder weitergegeben.
- Fehlt ein Bild oder ist das CDN nicht erreichbar, tauscht ein globaler Fehler-Listener das Bild gegen
  `assets/img/product-placeholder.svg`.
- Der Footer nennt die Quelle (`kknekki.com`), den Stand des Katalogs und verlinkt die Originalkollektion.
  Diese Website ist ein unabhängiges, privates Sammlungs-Tool und kein Angebot von KKNEKKI.
- Schrift: **Figtree** unter SIL Open Font License 1.1, lokal eingebunden (`assets/fonts/`, Lizenztext in
  `assets/fonts/OFL.txt`). Keine externen Schrift- oder Tracking-Requests.
- **Datenschutz**: Der Server speichert Benutzername, E-Mail-Adresse, Passwort-Hash, Session-Metadaten
  (Token-Hash, CSRF-Token, Zeitstempel, User-Agent, IP-Adresse), optional Reset-Token-Hashes sowie die
  Sammlungs- und Wunschlisteneinträge. Das Session-Cookie ist technisch notwendig; es gibt keine Analyse- oder
  Werbe-Cookies.
  Passwort-Reset-E-Mails werden über den konfigurierten SMTP-Server versendet. UI-Präferenzen und ein noch nicht
  übernommener Altbestand bleiben im LocalStorage des Browsers. Produktbilder werden direkt vom Shopify-CDN
  geladen (dabei wird die Server-Origin als Referrer übermittelt, keine vollständige Seite).

## Produktion & Konfiguration

Der mitgelieferte Server spricht HTTP und ist für den Betrieb hinter einem HTTPS-Reverse-Proxy (nginx, Caddy,
Apache o. ä.) gedacht. Das Backend liest seine Laufzeitkonfiguration aus Umgebungsvariablen und CLI-Optionen
(`--env`, `--db`, `--host`, `--port`); es wird keine `.env`-Datei automatisch geladen. Die optionale
Supabase-Anbindung nutzt zusätzlich die nicht versionierte Datei `config/supabase.local.json` (siehe
[Supabase-Anbindung](#supabase-anbindung)).

### Pflichtschritte für den Produktivbetrieb

1. **HTTPS-Reverse-Proxy** vor den Server setzen und den Python-Prozess nur lokal binden
   (`--host 127.0.0.1 --port 8080`). Der Proxy muss `Host`, `X-Forwarded-Proto` und `X-Forwarded-For` weitergeben.
   Beispiel (nginx):

   ```nginx
   server {
       listen 443 ssl;
       server_name sammlung.example.de;
       # ssl_certificate …; ssl_certificate_key …;

       location / {
           proxy_pass http://127.0.0.1:8080;
           proxy_set_header Host $host;
           proxy_set_header X-Forwarded-Proto $scheme;
           proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
       }
   }
   ```

2. **Produktionsmodus und Basis-URL** setzen, damit Reset-Links auf die richtige Domain zeigen und der
   Entwicklungs-Reset-Link verschwindet:

   ```powershell
   $env:KKNEKKI_ENV = "production"
   $env:KKNEKKI_BASE_URL = "https://sammlung.example.de"
   $env:KKNEKKI_TRUST_PROXY = "1"          # nur hinter dem Reverse-Proxy!
   $env:KKNEKKI_DB_PATH = "D:\kknekki-data\kknekki.sqlite3"
   $env:KKNEKKI_SMTP_HOST = "smtp.example.de"
   $env:KKNEKKI_SMTP_PORT = "587"
   $env:KKNEKKI_SMTP_USER = "mailer@example.de"
   $env:KKNEKKI_SMTP_PASSWORD = "…"
   $env:KKNEKKI_SMTP_FROM = "My KKNEKKI Collection <no-reply@example.de>"
   python scripts/serve.py --host 127.0.0.1 --port 8080
   ```

3. **SMTP konfigurieren**: Ohne SMTP wird in Produktion zwar weiterhin die generische Erfolgsmeldung angezeigt,
   aber keine E-Mail versendet (im Log erscheint ein Fehler) – Passwort-Reset wäre dann nicht nutzbar. `STARTTLS`
   ist standardmäßig aktiv (`KKNEKKI_SMTP_STARTTLS=1`, Port 587); für implizites TLS (`SSL`, meist Port 465)
   `KKNEKKI_SMTP_SSL=1` und `KKNEKKI_SMTP_STARTTLS=0` setzen.
4. **Datenbank sichern** (siehe unten) und **Dateirechte** einschränken: Das Datenverzeichnis sollte außerhalb des
   Web-Roots liegen und nur vom Dienstbenutzer lesbar/beschreibbar sein. Der mitgelieferte Server blockiert
   Datenbankdateien und Backend-Verzeichnisse zwar zusätzlich, aber Dateisystemrechte bleiben die wichtigste
   Grenze.
5. **Prozess überwachen** (z. B. systemd, NSSM, Task Scheduler) und hinter dem Proxy für HTTPS/HTTP-zu-HTTPS-
   Weiterleitung sorgen. Die App setzt Sicherheits-Header selbst; HSTS sendet sie, sobald der Request als HTTPS
   ankommt (`X-Forwarded-Proto: https`).

### Umgebungsvariablen im Überblick

| Variable | Standard | Bedeutung |
| --- | --- | --- |
| `KKNEKKI_ENV` | `development` | `production` (oder `prod`) unterdrückt `devResetUrl` und mahnt fehlendes SMTP an |
| `KKNEKKI_BASE_URL` | `http://127.0.0.1:8080` (Dev: aus Host/Port berechnet) | Öffentliche Basis für Reset-Links; in Produktion zwingend auf `https://…` setzen |
| `KKNEKKI_DB_PATH` | `data/kknekki.sqlite3` | Pfad zur SQLite-Datei (alternativ `--db`) |
| `KKNEKKI_COOKIE_SECURE` | automatisch | `1`/`0` erzwingt `Secure`-Cookie; automatisch gesetzt bei HTTPS-Base-URL bzw. HTTPS-Request |
| `KKNEKKI_TRUST_PROXY` | `0` | `1` nur hinter vertrauenswürdigem Proxy: übernimmt `X-Forwarded-For` und `X-Forwarded-Proto` |
| `KKNEKKI_SESSION_TTL_DAYS` | `30` | Gültigkeitsdauer der Session in Tagen |
| `KKNEKKI_RESET_TTL_MINUTES` | `30` | Gültigkeitsdauer eines Reset-Links in Minuten |
| `KKNEKKI_SMTP_HOST` | leer | SMTP-Server; leer = kein Versand (Dev: Link im Log/UI, Prod: Fehler im Log) |
| `KKNEKKI_SMTP_PORT` | `587` | SMTP-Port |
| `KKNEKKI_SMTP_USER` / `KKNEKKI_SMTP_PASSWORD` | leer | SMTP-Zugangsdaten (Login nur, wenn `USER` gesetzt ist) |
| `KKNEKKI_SMTP_FROM` | `My KKNEKKI Collection <no-reply@localhost>` | Absenderadresse |
| `KKNEKKI_SMTP_STARTTLS` | `1` | STARTTLS nach EHLO (bei Port 587) |
| `KKNEKKI_SMTP_SSL` | `0` | Implizites TLS (z. B. Port 465); dann kein STARTTLS |
| `KKNEKKI_RATE_LIMIT_DISABLED` | `0` | `1` deaktiviert alle Rate-Limits (nur Test/Entwicklung) |
| `KKNEKKI_LOGIN_MAX_FAILS` / `KKNEKKI_LOGIN_WINDOW_SECONDS` | `10` / `900` | Login-Fehlversuche pro IP+E-Mail und Fenster |
| `KKNEKKI_LOGIN_IP_MAX_FAILS` | `60` | Login-Fehlversuche pro IP im Login-Fenster |
| `KKNEKKI_REGISTER_MAX` / `KKNEKKI_REGISTER_WINDOW_SECONDS` | `30` / `3600` | Registrierungen pro IP und Fenster |
| `KKNEKKI_FORGOT_IP_MAX` / `KKNEKKI_FORGOT_EMAIL_MAX` / `KKNEKKI_FORGOT_WINDOW_SECONDS` | `15` / `5` / `900` | Passwort-vergessen-Anfragen pro IP bzw. E-Mail |
| `KKNEKKI_RESET_IP_MAX` / `KKNEKKI_RESET_WINDOW_SECONDS` | `20` / `900` | Passwort-Reset-Versuche pro IP |

### Betriebshinweise & Grenzen

- **Ein Prozess mit SQLite**: SQLite (WAL) ist für diese Anwendung und einen einzelnen App-Prozess ausgezeichnet
  geeignet. Mehrere parallele App-Instanzen auf derselben SQLite-Datei oder ein Netzwerk-Dateisystem werden nicht
  unterstützt. Für horizontale Skalierung mit mehreren Instanzen wäre ein Umstieg auf PostgreSQL (gemeinsame
  Datenbank) plus ein zentraler Rate-Limit-Speicher (z. B. Redis) nötig; die Datenzugriffe sind in
  `server/db.py`, `server/auth.py`, `server/collection.py` (gemeinsame Basis `ProductItemsService`) und
  `server/wishlist.py` gebündelt.
- **Rate-Limits sind pro Prozess in-memory** und werden bei einem Neustart zurückgesetzt. Bei einem einzelnen
  Prozess ist das ausreichend; bei mehreren Instanzen müsste der Limiter zentralisiert werden.
- **Backups**: Für eine konsistente Sicherung im laufenden Betrieb die SQLite-Online-Backup-API nutzen (enthält
  WAL-Inhalte automatisch):

  ```powershell
  python -c "import sqlite3; s=sqlite3.connect(r'data\kknekki.sqlite3'); d=sqlite3.connect(r'D:\backups\kknekki.sqlite3'); s.backup(d); d.close(); s.close()"
  ```

  Alternativ den Dienst kurz stoppen und `kknekki.sqlite3` samt `-wal`- und `-shm`-Dateien gemeinsam kopieren.
  Niemals nur die `.sqlite3`-Datei bei laufendem WAL-Schreibbetrieb kopieren. Backups regelmäßig auf einer Kopie
  auf Wiederherstellbarkeit testen.
- **Testdaten**: `tests/e2e_check.py` legt echte Konten auf dem laufenden Server an. Für Tests eine eigene
  Datenbank (z. B. `--db C:\temp\kknekki-test.sqlite3`) verwenden und für Produktion mit einer frischen Datenbank
  starten.

## Supabase-Anbindung

Das Backend enthält eine optionale Supabase-Anbindung, die ohne Zusatzpakete über die PostgREST-REST-API
(`https://<ref>.supabase.co/rest/v1`) arbeitet. **Im lokalen Modus bleibt die SQLite-Datenbank die aktive Datenhaltung
der App** (Konten, Sessions, Sammlung, Wunschliste); `server/supabase.py` stellt Konfiguration, Verbindungsprüfung und
einen Tabellen-Client (`select`, `insert` mit Upsert, `update`, `delete`, `rpc`) für die Supabase-Datenbank bereit.
**Im Supabase-Browser-Modus** (GitHub Pages) übernimmt Supabase dagegen direkt im Browser Konten, Sammlung und
Wunschliste (siehe „Supabase direkt im Browser (GitHub Pages)“).

### Konfigurationsdatei (nicht auf GitHub)

1. `config/supabase.example.json` nach `config/supabase.local.json` kopieren.
2. Werte eintragen:
   - `url`: Projekt-URL aus dem Supabase-Dashboard, z. B. `https://<ref>.supabase.co` (HTTPS; `/rest/v1` wird
     automatisch ergänzt).
   - `service_role_key`: Schlüssel aus *Settings → API Keys*. Für das Backend den **Secret Key** (`sb_secret_…`)
     verwenden; alternativ funktioniert der ältere Legacy-`service_role`-Key (JWT, beginnt mit `eyJ…`). Das Feld
     akzeptiert auch `secret_key` als Namen. **Nicht** den Publishable Key (`sb_publishable_…`) verwenden – der ist
     für den Browser gedacht, hat nur `anon`-Rechte und wird am `/rest/v1/`-Root mit `401` abgelehnt.
   - optional `schema` (Standard `public`) und `timeout` (Sekunden, 1–120, Standard 15).
3. `.gitignore` schließt `config/*.local.json`, `.env`, `.env.*` (außer `.env.example`), Datenbanken, Logs und
   Screenshots aus. `config/supabase.example.json` enthält nur Platzhalter (`DEIN-PROJECT-REF`, …) und darf
   versioniert werden. Zusätzlich liefert der Static-Server nichts unter `/config` aus (404, geprüft in
   `tests/api_check.py`).

**Wichtig:** Der `service_role`-Key umgeht Row Level Security und bleibt ausschließlich im Backend. Er gehört
niemals in Frontend-Code, Logs oder Commits. Falls das Projekt bereits in einem Git-Repository liegt, vor dem
ersten Push prüfen:

```powershell
git check-ignore -v config/supabase.local.json    # muss die .gitignore-Regel zeigen
git ls-files config/supabase.local.json           # muss leer bleiben
git status --short                                 # supabase.local.json darf nicht auftauchen
```

### Secrets für GitHub (GitHub Actions)

Damit die Supabase-Zugangsdaten weder im Repository noch in Workflow-Dateien stehen, werden sie als
**verschlüsselte Repository-Secrets** (oder bei öffentlichen Werten als Variablen) hinterlegt und vom Workflow nur
zur Laufzeit als Umgebungsvariablen injiziert:

1. Auf GitHub: *Settings → Secrets and variables → Actions* → **New repository secret** anlegen:
   - `SUPABASE_URL` = `https://<ref>.supabase.co`
   - `SUPABASE_SERVICE_ROLE_KEY` = `service_role`-Schlüssel (nur für Verbindungstest/Backend, niemals für Pages)
   - `SUPABASE_PUBLISHABLE_KEY` = Publishable Key (`sb_publishable_…` oder Legacy-anon-JWT) für den
     Supabase-Browser-Modus auf GitHub Pages – darf als Secret **oder** Variable liegen; alternativ wird
     `SUPABASE_ANON_KEY` als Alias akzeptiert
   - optional als **Variable** (nicht Secret): `SUPABASE_SCHEMA` (Standard `public`)
2. Alternativ per GitHub CLI (`gh`):

   ```powershell
   gh secret set SUPABASE_URL --body "https://<ref>.supabase.co"
   gh secret set SUPABASE_SERVICE_ROLE_KEY --body "<service_role-key>"
   gh secret set SUPABASE_PUBLISHABLE_KEY --body "<publishable-key>"
   # optional: gh variable set SUPABASE_SCHEMA --body "public"
   ```

3. `.github/workflows/checks.yml` läuft bei Push auf `main`, bei Pull Requests und manuell:
   - **Backend-Tests & Secret-Scan**: `scripts/check_repo_secrets.py` schlägt fehl, wenn z. B.
     `config/*.local.json`, `.env`, SQLite-Dateien oder Supabase-Secrets/JWTs/private Schlüssel im Commit
     auftauchen; danach laufen `tests/api_check.py` und `tests/supabase_check.py` (Mock, ohne Secrets).
   - **Supabase-Verbindung prüfen**: setzt `SUPABASE_URL` und `SUPABASE_SERVICE_ROLE_KEY` aus den Secrets als
     Umgebungsvariablen und führt `python scripts/check_supabase.py` aus. Fehlen die Secrets, wird der Job mit
     Warnung übersprungen (kein Fehlschlag).
4. `.github/workflows/pages.yml` veröffentlicht die App auf GitHub Pages (siehe „Supabase direkt im Browser
   (GitHub Pages)“): Er setzt `SUPABASE_URL` und `SUPABASE_PUBLISHABLE_KEY` aus Secrets/Variablen über
   `scripts/inject_supabase_config.py` in das Build-Arbeitsverzeichnis ein, baut die statische Seite mit Jekyll und
   deployt das Artefakt über `actions/deploy-pages`. Der `service_role`-Key wird in diesem Workflow nicht verwendet.

Wichtig zu wissen:

- GitHub Secrets sind ausschließlich in GitHub Actions verfügbar (verschlüsselt gespeichert, in Logs maskiert).
  Der Pages-Workflow nutzt die öffentlichen Supabase-Werte (URL + Publishable Key) zur Build-Zeit und schreibt sie in
  das veröffentlichte `assets/js/supabase-config.js`; im Browser sind sie wie bei jeder Browser-App sichtbar. Der
  `service_role`-Key wird dort niemals eingesetzt.
- Der `service_role`-Key bleibt reines Server-Secret. Für den laufenden Python-Server dieselben
  Umgebungsvariablen setzen (`SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, optional `SUPABASE_SCHEMA`) oder die
  nicht versionierte `config/supabase.local.json` verwenden.
- GitHub Pages liefert nur statische Dateien. Entweder läuft das Python-Backend auf einem eigenen Server, oder die App
  nutzt den Supabase-Browser-Modus (siehe „Supabase direkt im Browser (GitHub Pages)“) – auf GitHub Pages darf niemals
  ein `service_role`-Key landen. Voraussetzung für den Browser-Modus ist die Pages-Quelle *GitHub Actions*; bei
  *Deploy from a branch* bleiben die Platzhalter aktiv.
- Pull Requests aus Forks erhalten keine Secrets; der Verbindungs-Job wird dort automatisch übersprungen.
- Der Job gibt in einer Diagnose nur aus, **welche Secret-/Variablen-Namen sichtbar sind** (`true`/`false`), niemals
  Werte. Als URL werden `SUPABASE_URL`, `SUPABASE_PROJECT_URL`, `SUPABASE_API_URL` (auch als Variable) akzeptiert,
  als Key `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_SERVICE_KEY`, `SUPABASE_SECRET_KEY`, `SUPABASE_KEY`,
  `SERVICE_ROLE_KEY` und als Fallback für den Verbindungstest `SUPABASE_ANON_KEY` – jeweils ausschließlich als
  Secret. Ein Key als *Variable* wird nicht verwendet, sondern als Warnung gemeldet.
- Die Workflows nutzen `actions/checkout@v7`, `actions/setup-python@v7` und (im Pages-Workflow)
  `actions/configure-pages@v6`, `actions/jekyll-build-pages@v1`, `actions/upload-pages-artifact@v5` sowie
  `actions/deploy-pages@v5` (Node 24, keine Node-20-Warnung mehr).

Typische Ursachen, wenn der Job trotz gesetzter Secrets „übersprungen“ meldet:

1. Der Lauf wurde vor dem Speichern der Secrets gestartet → neuen Lauf starten (*Actions → Prüfungen → Run
   workflow* oder neuen Commit pushen).
2. Secrets liegen unter *Variables*, *Dependabot* oder *Codespaces* statt unter *Actions → Secrets*.
3. Secrets wurden als *Environment-Secrets* angelegt; ohne `environment:` im Job sind sie nicht sichtbar.
4. Abweichender Name oder anderes Repository als das, in dem der Workflow läuft. Prüfen mit
   `gh secret list -R <owner>/<repo>` und `gh variable list -R <owner>/<repo>`.

### Auflösungsreihenfolge der Konfiguration

1. `KKNEKKI_SUPABASE_CONFIG` = Pfad zu einer JSON-Konfigurationsdatei
2. Umgebungsvariablen `SUPABASE_URL` + `SUPABASE_SERVICE_ROLE_KEY` (optional `SUPABASE_SCHEMA`, `SUPABASE_TIMEOUT`)
3. Standarddatei `config/supabase.local.json`

Platzhalter, fehlende Werte, ungültige URLs (HTTP nur für localhost) oder ungültige Schemanamen werden mit einer
klaren `SupabaseConfigError` abgelehnt. Der Schlüssel erscheint nie in `repr()`, Logs oder der CLI-Ausgabe (dort
nur maskiert, z. B. `sb_sec…cdef`).

Header-Verhalten des Clients: Der Schlüssel wird immer im `apikey`-Header gesendet. Nur Legacy-JWT-Keys (`eyJ…`)
kommen zusätzlich als `Authorization: Bearer` mit; neue `sb_secret_…`/`sb_publishable_…`-Keys sind keine JWTs und
würden im Bearer-Header als `Invalid JWT` (401) abgelehnt.

### Verbindung prüfen

```powershell
python scripts/check_supabase.py
python scripts/check_supabase.py --table users --table sessions --json
```

- Exit `0`: Konfiguration gültig, PostgREST erreichbar, Schlüssel akzeptiert (und alle `--table`-Tabellen lesbar).
- Exit `1`: Verbindung oder Anfrage fehlgeschlagen (z. B. `401` bei falschem Schlüssel, Tabelle existiert nicht).
- Exit `2`: Konfigurationsfehler (fehlende Datei, Platzhalter, ungültige URL/Schema).

### Nutzung im Python-Code

```python
from server.supabase import SupabaseClient

client = SupabaseClient()  # lädt config/supabase.local.json bzw. Umgebungsvariablen
client.ping()             # {"ok": True, "url": ..., "schema": "public"}

rows = client.select("wishlist_items", "*", filters={"user_id": "<uuid>"}, order="added_at.desc", limit=50)
client.insert("wishlist_items", {"user_id": "<uuid>", "product_id": "9204135067903"})
client.update("wishlist_items", {"notiz": "…"}, {"id": 1})
client.delete("wishlist_items", {"id": 1})
client.rpc("meine_funktion", {"arg": 1})
```

- Tabellen-, Spalten-, Sortier- und Filterangaben werden validiert; `update`/`delete` ohne Filter werden
  abgelehnt, damit nicht versehentlich ganze Tabellen geändert werden.
- HTTP-/PostgREST-/Netzwerkfehler werden als `SupabaseError` mit Status, Code, Details und Hinweis abgebildet.
- Das Modul wird derzeit nicht von `scripts/serve.py` oder `server/api.py` importiert – die App läuft weiterhin
  vollständig auf SQLite. Eine Umstellung der Auth-/Sammlungs-/Wunschlisten-Services auf Supabase-Tabellen ist ein
  separater Schritt und benötigt ein passendes SQL-Schema in Supabase.

## Tests

### Backend- & Sicherheitsprüfung (ohne Zusatzpakete)

```powershell
python tests/api_check.py
```

Startet einen eigenen Server mit temporärer SQLite-Datenbank und prüft in 8 Gruppen: Health/Sicherheits-Header/
Dateisperren; Registrierung inkl. Validierung und Konflikten; Session-Cookie, Login, CSRF und Logout; Sammlung
inkl. Benutzertrennung, Idempotenz und Import; Wunschliste inkl. Authentifizierung, CSRF, Benutzertrennung,
Idempotenz, Unabhängigkeit von der Sammlung und fehlendem Import-Endpunkt; Kontoeinstellungen, Passwortänderung,
Passwort-Reset und Erhalt von Sammlung/Wunschliste; JSON-/Methoden-/Pfadvalidierung; Rate-Limits; sowie die
additive Schema-Migration v1 → v2 (bestehende Daten bleiben erhalten, `wishlist_items` kommt hinzu, `user_version`
wird erst nach der Migration gesetzt). Dauer wenige Sekunden.

Zusätzlich prüft `python scripts/check_repo_secrets.py`, dass keine lokalen Konfigurations-/Secret-Dateien,
Datenbanken, Logs oder Supabase-Secrets/JWTs/private Schlüssel im Repository landen (läuft auch in GitHub Actions).

### Supabase-Prüfung (ohne echte Supabase-Instanz)

```powershell
python tests/supabase_check.py
```

Startet einen lokalen Mock-Server, der PostgREST nachbildet, und prüft in 7 Gruppen: Konfigurationsdatei,
Schlüsselmaskierung und URL-Normalisierung; Platzhalter-/Datei-/URL-/Schema-Validierung; Umgebungsvariablen und
Vorrang der Quellen; Client-Header, Filter und Select/Insert/Update/Delete/RPC; Fehlerabbildung, Filterpflicht,
Namensvalidierung und Netzwerkfehler; das CLI-Skript `scripts/check_supabase.py` (Erfolg, falscher Schlüssel,
Platzhalter, maskierte Textausgabe); sowie `scripts/inject_supabase_config.py` für den Pages-Build (URL/Key aus
Umgebungsvariablen in eine Kopie von `supabase-config.js`, Ablehnung von Secret-/Platzhalter-Key, Pfad-URL und
fehlenden Werten, unveränderte Datei bei Fehlern). Echte Supabase-Zugangsdaten sind nicht nötig.

### Supabase-Browserprüfung (Mock, ohne echte Supabase-Instanz)

```powershell
python tests/supabase_browser_check.py
# optional sichtbarer Browser:
python tests/supabase_browser_check.py --headed
```

Voraussetzungen wie bei der End-to-End-Prüfung (Playwright + Chrome/Edge). Ein lokaler Mock-Server liefert die echte
App aus, überschreibt `assets/js/supabase-config.js` dynamisch mit einer Test-Projekt-URL und einem Test-Publishable-Key
und bildet Supabase Auth (`/auth/v1/*`) sowie PostgREST (`/rest/v1/*`) nach; `/api` wird bewusst nicht angeboten.
Geprüft werden in 12 Gruppen: Konfigurationsschutz (Platzhalter, Secret-Key-Ablehnung, `anon`/`service_role`-Erkennung,
Client lehnt Secrets ab); Registrierung mit E-Mail-Bestätigung und clientseitiger Validierung; Login vor/nach
Bestätigung; Sammlung und Wunschliste über PostgREST (Upsert, Entfernen, Undo, getrennte Tabellen, Header); Persistenz
über Neuladen und automatischer Token-Refresh; Tab-Sync (`BroadcastChannel` und `storage`-Event); Kontoeinstellungen
(Name, Passwort mit Re-Authentifizierung und `scope=others`); Abmelden und Anmeldung mit neuem Passwort; Passwort-Reset
per PKCE-Code-Link inkl. `scope=global`; ungültige/abgelaufene Links (`error`-Parameter); Implicit-Fragment und Abbruch
einer Recovery-Sitzung; `token_hash`-Link inkl. Einmal-Verwendung; zweites Konto mit Sofort-Login, Datenisolation und
RLS-Gegenprobe. Zusätzlich prüft der Lauf, dass im Supabase-Modus kein `/api`-Aufruf erfolgt. Dauer ca. 15 Sekunden.

### End-to-End-Prüfung mit Playwright

Diese Prüfung deckt den lokalen Modus gegen das Python-Backend ab (Platzhalter in `supabase-config.js`).

Voraussetzungen: `pip install playwright` sowie ein installiertes Chrome/Edge (Pfad über `KKNEKKI_BROWSER`
überschreibbar; sonst werden übliche Installationspfade und Playwrights Chrome-Kanal probiert).

```powershell
# Terminal 1: Server im Entwicklungsmodus mit separater Testdatenbank starten
python scripts/serve.py --port 8765 --db C:\temp\kknekki-test.sqlite3

# Terminal 2
python tests/e2e_check.py --base-url http://127.0.0.1:8765
# optional: Screenshots in einen Ordner schreiben
python tests/e2e_check.py --base-url http://127.0.0.1:8765 --screenshots .\tests\screenshots
# einzelne Gruppen: --only wishlist | --only wishlist_sync | --only auth | --only device_sync | …
```

Der Passwort-Reset-Test benötigt den Entwicklungsmodus (die API liefert dann `devResetUrl`). Jeder Test nutzt einen
frischen Browserkontext mit leerem LocalStorage und eigenen Cookies; Testkonten werden über die echte API erzeugt.
Die Standard-Rate-Limits (30 Registrierungen pro Stunde und IP) gelten auch hier: Bei vielen direkt
aufeinanderfolgenden Läufen den Testserver mit frischem Limit starten, eine neue Testdatenbank nutzen oder für den
Testserver `KKNEKKI_RATE_LIMIT_DISABLED=1` setzen. Der vollständige Lauf dauert ca. 2–3 Minuten.

Getestete Gruppen (20, in Klammern der Name für `--only`):

1. **Startseite & Navigation** (`home`): exakter Titel/Beschreibung, Statistik, Navbar, Gast-Header, Gast-Hinweis
   auf der Startseite, 404, keine Shop-Begriffe.
2. **Katalogdatei** (`data`): 716 eindeutige Produkte, Schema, Quelle/Rechtehinweis, keine Preis-/Variantenfelder.
3. **Alle Produkte** (`all_products`): 24 → 716 Karten über 29 „Mehr laden“-Klicks, alle Katalog-IDs vorhanden,
   Bilder mit `alt`/`srcset`, keine Preisangaben, Dialog öffnen/schließen.
4. **Suche, Filter, Sortierung, Deep-Links** (`filters`): Debounce-Suche, Farb-/Kategorie-/Bestandsfilter, Chips,
   „Filter zurücksetzen“, A–Z, Z–A, Neueste, „Bereits in meiner Sammlung“, Reload mit Query.
5. **Bibliothek leer als Gast** (`library_empty`): Gast-Hinweis mit Anmelden/Registrieren, kein Empty State und
   keine Toolbar.
6. **Sammlung & Bibliothek** (`collection`): Hinzufügen, Button-Texte inkl. zugänglichem Namen, Badge, Toast,
   serverseitige Speicherung (Sammlung liegt nicht im LocalStorage), sofortige Bibliotheksanzeige, Entfernen +
   „Rückgängig“, Persistenz nach Reload, ausschließlich eigene Produkte, Empty State nach Entfernen aller Einträge.
7. **Bibliothek-Werkzeuge** (`library_tools`): Grid/Liste inkl. Persistenz, Suche, Farbe/Kategorie, Sortierungen,
   Deep-Links, ungültige Query-Werte.
8. **Produktdetail** (`modal`): Galerie/Thumbnails, Fakten, Besitz-Toggle (synchron mit Karte), Schließen per
   Button, `Escape` und Hintergrund.
9. **Fehlerbehandlung** (`errors`): Katalog nicht erreichbar + „Erneut versuchen“, alle CDN-Bilder blockiert →
   Platzhalter, beschädigter Altbestand wird als Gast ignoriert, nicht erreichbarer Sammlungsserver → Hinweis-Toast
   ohne Geisteränderungen.
10. **Tab-Synchronisation** (`cross_tab`): Änderungen erscheinen über `BroadcastChannel` sofort im zweiten Tab.
11. **Konto & Authentifizierung** (`auth`): Gast-Header, Gast-Callout, Gast-Bibliothek, AuthPrompt beim
    „Besitze ich“-Klick inkl. Rückkehrziel, Registrierungsvalidierung (leere Felder, Passwort-Mismatch,
    Passwort-Sichtbarkeit), Registrierung mit Weiterleitung, serverseitige Speicherung, Kontomenü, Bibliothek,
    Kontoeinstellungen, Benutzername ändern, Passwort ändern (falsches/aktuelles Passwort), Abmelden mit Toast,
    Gast-Guard für `/konto`, Login-Fehler, Login mit Rückkehrziel, Redirect für Angemeldete, zweites Konto mit
    strikt getrennter Sammlung.
12. **Lokaler Altbestand** (`legacy_import`): zwei gültige lokale Produkte, Registrierung über die Kopfzeile →
    Bibliothek zeigt beide, Import-Toast, LocalStorage-Schlüssel entfernt, `addedAt` in der API erhalten,
    Reload bleibt bei zwei Produkten.
13. **Geräte-Synchronisation** (`device_sync`): zwei getrennte Browserkontexte (Desktop + Smartphone) mit demselben
    Konto; Hinzufügen auf Gerät B erscheint auf Gerät A beim Fokus, Entfernen auf A erscheint auf B, Datenbank und
    Reload bestätigen den Stand.
14. **Passwort vergessen/zurücksetzen** (`password_reset`): Anfrage mit Entwicklungs-Reset-Link, Mismatch-Fehler,
    erfolgreicher Reset („Passwort geändert“), Abmeldung, altes Passwort wird abgelehnt, neues Passwort führt zur
    Bibliothek mit erhaltenem Produkt; fehlender, ungültiger und bereits verwendeter Token (auch mobil 390 px).
15. **Sitzungsablauf** (`session_expiry`): Gerät B ändert das Passwort, Gerät A erhält bei der nächsten
    Sammlungsaktion `401`, wird Gast, zeigt Toast und AuthPrompt, die Sammlung ist geleert; Gerät B bleibt
    angemeldet; Gerät A meldet sich mit dem neuen Passwort an und sieht die Sammlung wieder.
16. **Responsive** (`responsive`): 1440×1000, 820×1180, 390×844 und 320×700 – kein horizontaler Overflow, mobile
    Navigation, Grid-Spalten, Dialog passt ins Viewport, sichtbare Bedienelemente, Gast-Hinweis in der Bibliothek.
17. **Wunschliste** (`wishlist`): Gast-Herz öffnet den AuthPrompt „Speichere deine Wunschliste in deinem Konto.“
    mit Rückkehrziel; angemeldet Herz-Toggle auf Karte (ausgefüllt, Animation, `aria-pressed`, Titel), Toast,
    Badge, Datenbank, Sammlung bleibt unberührt; Entfernen + „Rückgängig“ stellt den Original-Zeitpunkt wieder her;
    Hinzufügen ohne Duplikate; Listenansicht mit Herzen; Herz im Produktdetail; Wunschlisten-Seite mit Fakten,
    Karten, „Entfernen“, Rückweg, Suche/Filter/Sortierung, Deep-Link, Grid/Liste; Leerzustand mit exakten Texten und
    Button; Undo aus dem Leerzustand; Persistenz nach Reload, Logout (Gast-Hinweis) und erneuter Anmeldung mit
    Rückkehr auf die Wunschliste.
18. **Wunschlisten-Trennung** (`wishlist_isolation`): zwei Konten mit getrennten Wunschlisten (API und UI),
    unabhängige Sammlungen, Startseiten-Vorschau-Herz wird ohne Neuaufbau aktualisiert, Gast sieht keine Einträge
    (`401`, Gast-Hinweis, Herz öffnet AuthPrompt).
19. **Wunschlisten-Sync** (`wishlist_sync`): zwei Geräte (Desktop + Mobil) mit demselben Konto; Hinzufügen auf
    Gerät B erscheint auf Gerät A per Fokus, Entfernen auf der Wunschlisten-Seite von B erscheint auf A per
    Fokus/Visibility; zweiter Tab im selben Browser synchronisiert über `BroadcastChannel` in beide Richtungen.
20. **Wunschliste responsiv** (`wishlist_responsive`): 1440×1000, 820×1180, 390×844 und 320×700 – kein horizontaler
    Overflow auf der Wunschlisten-Seite (Raster und Liste) und der Produktübersicht, Herz-/Entfernen-/Besitz-Buttons
    innerhalb der Karten und im Viewport, mobile Navigation mit Wunschlisten-Link, Modal mit Herz-Button,
    Leerzustand und Gast-Hinweis auf 320 px.

Zusätzlich wurden die Ansichten (Startseite, Katalog, Filter, Bibliothek gefüllt/leer, Wunschliste gefüllt/leer,
Gast-Hinweis, AuthPrompt, Kontomenü, Kontoeinstellungen, Sitzungsablauf, 404) auf Desktop, Tablet und Smartphone
visuell per Screenshot geprüft.

## Bekannte Hinweise & Grenzen

- Die Originalbilder werden vom Shopify-CDN geladen; ohne Internet oder bei blockiertem CDN erscheint der
  lokale Platzhalter.
- Der Katalog ist eine Momentaufnahme (siehe `meta.syncedAt` im Footer). Neue Produkte erscheinen nach einem
  erneuten Sync und einem Neustart des Servers (das Backend lädt die Katalog-IDs beim Start); die Sammlung selbst
  bleibt dabei erhalten.
- Gäste haben weder eine dauerhafte Sammlung noch eine dauerhafte Wunschliste: „Besitze ich“ und das Herz führen zur
  Anmeldung/Registrierung. Eine noch vorhandene lokale Sammlung aus der früheren Version wird beim ersten
  Login/Registrieren übernommen; für die Wunschliste gab es keinen Altbestand und sie wird nicht importiert.
- Die Wunschliste ist eine reine Merkliste ohne Preis-, Warenkorb- oder Kauf-Funktion und bleibt bis zum Entfernen
  im Konto gespeichert.
- Die E-Mail-Adresse ist im Konto nicht änderbar; Benutzername und Passwort lassen sich in den Kontoeinstellungen
  ändern. Eine Kontolöschung ist nicht implementiert.
- Im Supabase-Browser-Modus liegt die Sitzung (Access-/Refresh-Token) im `localStorage` des Browsers – wie bei
  Supabase-üblich ohne `HttpOnly`-Cookie. Wer auf einem gemeinsamen Gerät arbeitet, sollte sich abmelden. Die
  Tab-Synchronisation von Sammlung und Wunschliste bleibt auf `BroadcastChannel`/Fokus begrenzt; der 20-Sekunden-Abgleich
  lädt beide bei Sichtbarkeit neu.
- GitHub Pages liefert keine eigenen Header (keine CSP, kein HSTS); die Sicherheit hängt dort von Supabase Auth und der
  RLS-Konfiguration aus `supabase/schema.sql` ab. Nach Änderungen an `supabase/schema.sql` muss das Skript erneut im
  SQL Editor ausgeführt werden.
- GitHub Pages muss als Quelle *GitHub Actions* nutzen (`.github/workflows/pages.yml`), damit Projekt-URL und
  Publishable Key zur Build-Zeit aus den GitHub-Secrets/-Variablen in `assets/js/supabase-config.js` eingesetzt
  werden. Bei *Deploy from a branch* bleiben die Platzhalter aktiv (lokaler Modus; `/api`-Aufrufe beantwortet Pages
  mit `405`). Fehlen `SUPABASE_URL` oder `SUPABASE_PUBLISHABLE_KEY` oder ist der Wert ungültig, schlägt der
  Pages-Build mit klarer Meldung fehl und das zuletzt veröffentlichte Deployment bleibt online.
- Die in `tests/supabase_browser_check.py` geprüften Flows laufen gegen einen Mock; der erste echte Test gegen das
  Supabase-Projekt erfolgt durch Registrieren/Anmelden auf der Pages-URL (inkl. Bestätigungs-E-Mail und Passwort-Reset).
- Auf sehr schmalen Displays (320 px) werden lange Select-Texte wie „Alle Kategorien“ nativ mit Ellipse
  gekürzt; die Beschriftung bleibt über das Label und die Auswahl selbst verständlich.
- Der Fortschritt wird auf eine Nachkommastelle gerundet (z. B. `0,1 %` bei 1 von 716 Produkten).
"# 777Bird.github.io" 
