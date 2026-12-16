# Supabase — opcjonalna chmura dla bazy

SimpleTestSuite działa lokalnie na SQLite. Supabase jest opcjonalnym,
ręcznym kanałem kopii/synchronizacji dla nauczyciela, nie zewnętrznym
serwerem aplikacji: desktop i Android nadal pracują offline, a połączenie z
chmurą jest testowe i włączane tylko wtedy, gdy użytkownik je skonfiguruje.

## Model prywatności i kont

- **Jedno konto Supabase = jedna baza pytań użytkownika.** Każdy wiersz w
  `sts_sync_meta` i `sts_snapshots` ma `user_id` i politykę RLS
  `auth.uid() = user_id`. Użytkownik nie widzi danych innego użytkownika.
- **Brak `service_role` w klencie.** Aplikacja używa wyłącznie klucza
  publishable/anon i sesji Supabase Auth (e-mail + hasło). Klucz `service_role`
  omija RLS, więc nigdy nie wolno go wpisywać do desktopu ani Androida.
- **Szyfrowanie po stronie klienta.** Zrzut bazy jest pakowany do ZIP
  (SQLite + `uploads/questions/`), szyfrowany AES-256-GCM hasłem użytkownika
  (PBKDF2-HMAC-SHA256, 210 000 iteracji) i dopiero wtedy trafia do Supabase.
  Chmura widzi tylko zaszyfrowaną kopertę, rozmiar, SHA-256 i identyfikator
  urządzenia.
- **Pliki lokalne:** konfiguracja, sesja i znaczniki synchronizacji leżą w
  katalogu danych z uprawnieniami `0600`. Hasło Supabase nie jest zapisywane;
  hasło szyfrowania kopii jest używane tylko w pamięci operacji.
- **HTTPS:** adres inny niż HTTPS jest odrzucany (HTTP dopuszczono wyłącznie
  dla `localhost`/`127.0.0.1` w testach).

Jeśli kilku nauczycieli używa jednego komputera, każdy powinien mieć osobny
profil systemowy albo osobny `STS_DATA_DIR` / `--data-dir`. Lokalna aplikacja
celowo nie ma własnego systemu haseł ani serwera multi-tenant — to mały,
prywatny program na jednym komputerze. W chmurze rozdzielenie kont zapewnia
Supabase Auth + RLS.

## Konfiguracja Supabase (test)

1. Utwórz projekt testowy w Supabase.
2. W **Authentication → Providers** włącz Email/Password i utwórz konto
   nauczyciela (np. w **Authentication → Users**). Nie musisz włączać
   publicznej rejestracji.
3. W **SQL Editor** uruchom migrację
   `supabase/migrations/20261216000000_simpletestsuite.sql`. Tworzy tabele
   `sts_sync_meta` i `sts_snapshots`, włącza RLS i nadaje prawa tylko roli
   `authenticated`.
4. W **Project Settings → API** skopiuj URL projektu oraz klucz publishable/anon.
5. W SimpleTestSuite:
   - web: **Ustawienia → Supabase (chmura, opcjonalnie)**,
   - Qt: **Ustawienia → Supabase (chmura, opcjonalnie)**,
   - API: `PUT /api/v1/supabase/config`, `POST /api/v1/supabase/login`,
     `POST /api/v1/supabase/test`.
6. **Wyślij kopię** tworzy (przy pierwszym użyciu) sejf z solą i hasłem
   szyfrowania, pakuje bazę i wysyła zaszyfrowany zrzut.
7. **Pobierz kopię** pobiera najnowszy zrzut, weryfikuje SHA-256, odszyfrowuje
   i zastępuje lokalną bazę (wcześniej zapisując kopię bezpieczeństwa).

## Co jest synchronizowane

- cała baza SQLite (pytania, odpowiedzi, uczniowie, szablony, testy, sprawdziany,
  wyniki, skany),
- pliki zdjęć pytań z `uploads/questions/`.

Nie są wysyłane wygenerowane PDF-y ani zdjęcia skanów z `uploads/scans/` —
można je odtworzyć lokalnie. To zrzut „ostatni wygrywa” (jeden aktualny
snapshot na użytkownika), a nie scalanie wiersz po wierszu między dwoma
urządzeniami. Dwa urządzenia pracujące jednocześnie nad tą samą bazą mogą
nadpisać się nawzajem — przy takim scenariuszu należy najpierw pobrać kopię,
potem pracować i na końcu wysłać.

## Znaczniki czasu

Lokalny plik `supabase-state.json` przechowuje osobno:

- `last_upload_at` — czas ostatniej udanej wysyłki,
- `last_download_at` — czas ostatniego udanego pobrania,
- `device_id` i `last_error`.

Znacznik jest aktualizowany tylko po udanej operacji; błąd sieci nie gubi
informacji o ostatnim sukcesie. Migracja SQL i endpointy API nie przyjmują
klucza `service_role`.
