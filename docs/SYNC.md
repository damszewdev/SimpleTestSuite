# Szyfrowana synchronizacja Google Drive

Komputer i telefon wymieniają się kluczami testów i wynikami skanów przez
ukryty folder aplikacji na Dysku Google (`appDataFolder`). Pliki są szyfrowane
na urządzeniu: Google widzi tylko zaszyfrowane koperty.

## Co jest synchronizowane

- **Komputer → telefon**: klucze sprawdzianów (te same pliki, które daje
  „Klucz do telefonu”), dla każdego sprawdzianu z zrobionym PDF-em.
- **Telefon → komputer**: wyniki skanów z każdego klucza, scalane po kodzie
  arkusza. Komputer przelicza punkty z klucza i oznacza arkusze jako ocenione.
- **Konflikty**: nowszy skan (`scanned_at`) wygrywa ze starszym. Ręczna
  poprawka nauczyciela na komputerze nigdy nie jest nadpisywana przez telefon.
  Klucze na telefonie są zastępowane najnowszą wersją z komputera.
- **Bez automatycznego tła**: synchronizację uruchamia przycisk na komputerze
  i na telefonie.

## Konto Google i Google Cloud

Oba urządzenia muszą używać **jednego projektu Google Cloud** i tego samego
konta Google. Folder aplikacji jest prywatny dla projektu: klient OAuth z
innego projektu nie zobaczy plików.

1. W [Google Cloud Console](https://console.cloud.google.com/) utwórz projekt.
2. Włącz **Google Drive API**.
3. W ekranie zgody OAuth dodaj zakres
   `https://www.googleapis.com/auth/drive.appdata`. To zakres niepoufny, więc
   Google nie wymaga weryfikacji aplikacji.
4. Utwórz **OAuth client ID** typu **Desktop app** — Client ID i Client secret
   wklej na komputerze w ekranie **Synchronizacja → Dane OAuth**.
5. Utwórz **OAuth client ID** typu **Android**:
   - package name: `dev.simpletestsuite.mobile`,
   - SHA-1 podpisania APK: dla dołączonego `debug.keystore` to
     `SHA1` z `keytool -list -v -keystore android/keystore/debug.keystore
     -alias androiddebugkey -storepass android`; dla własnego release
     dodaj też SHA-1 swojego klucza.
6. Dodaj swoje konto jako **test user** na ekranie zgody (tryb External), jeśli
   projekt nie jest wewnętrzny.

Na telefonie nie ma pola Client ID: Google Play services dobiera klienta
Android po nazwie pakietu i podpisie. Telefon musi mieć Google Play services,
a użytkownik zalogować się na to samo konto Google co na komputerze.

## Szyfrowanie

- Hasło synchronizacji jest znane tylko urządzeniom. Nie jest wysyłane do
  Google ani zapisywane na Dysku.
- Klucz: PBKDF2-HMAC-SHA256, 210 000 iteracji, losowa sól 16 B w pliku
  `sts-vault.json`.
- Pliki: AES-256-GCM, losowy nonce 12 B, dodatkowe dane uwierzytelniające
  `simpletestsuite.sync:v1`.
- Telefon może zapamiętać hasło w Android Keystore; komputer trzyma je tylko
  w pamięci formularza.
- Nazwy plików (`sts-key-<id>.sts`, `sts-results-<id>.sts`) nie są szyfrowane;
  nie zawierają pytań ani odpowiedzi.

Pierwsze urządzenie tworzy sejf z losową solą i weryfikacją hasła. Drugie
urządzenie pobiera go i musi podać to samo hasło. Jeśli hasło zostanie
zgubione, dane w chmurze są nieczytelne.

## Użycie

Komputer:

1. Zrób PDF sprawdzianu (powstają klucze arkuszy).
2. **Synchronizacja → Dane OAuth** — wklej Client ID i secret, zapisz.
3. **Połącz z Google** — potwierdź dostęp w przeglądarce.
4. Wpisz hasło i kliknij **Synchronizuj teraz**.

Telefon:

1. **Synchronizacja** na ekranie głównym.
2. Wpisz to samo hasło (możesz włączyć „Pamiętaj hasło na tym telefonie”).
3. **Synchronizuj z Google Drive** — przy pierwszym razie wybierz konto i
   zezwól na dostęp.

Telefon pobiera klucze i od razu pokazuje je na liście. Po skanach kolejna
synchronizacja wysyła wyniki, a komputer importuje je przy swoim najbliższym
uruchomieniu synchronizacji.

## Ograniczenia

- Zmiana hasła nie jest jeszcze obsługiwana; trzeba usunąć stary sejf i pliki
  z folderu aplikacji (np. przez API Drive) i utworzyć nowy.
- Dwa urządzenia tworzące sejf pierwszy raz w tym samym momencie mogą wybrać
  różne sole; w praktyce pierwsza synchronizacja powinna się odbyć na jednym
  urządzeniu.
- Telefon wysyła wyniki tylko dla kluczy, które ma lokalnie. Usunięcie klucza
  na telefonie nie usuwa wyników z Dysku.
