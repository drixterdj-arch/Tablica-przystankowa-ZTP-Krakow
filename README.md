<div align="center">

<img src="assets/icon.png" width="128" alt="Ikona: T w matrycy LED">

# Tablica przystankowa

**Odjazdy tramwajów i autobusów ZTP Kraków na żywo – jak na prawdziwej tablicy LED.**

![Licencja](https://img.shields.io/badge/licencja-MIT-ffa31a)
![Python](https://img.shields.io/badge/Python-3.8%2B-ffa31a)
![Platformy](https://img.shields.io/badge/Windows%20%C2%B7%20macOS%20%C2%B7%20Linux-ffa31a)

[**⬇ Pobierz**](../../releases/latest) · [Historia zmian](CHANGELOG.md) · [Budowanie ze źródeł](docs/BUDOWANIE.md)

</div>

<!-- Dodaj zrzut ekranu: zapisz go jako docs/screenshot.png i odkomentuj linię niżej
![Tablica przystankowa](docs/screenshot.png)
-->

## Co potrafi

-  **Odjazdy na żywo** tramwajów i autobusów (MPK i Mobilis) z oficjalnych otwartych danych ZTP Kraków.
-  **Wiele przystanków** z automatyczną rotacją, profile i filtry linii.
-  **Wygląd tablicy LED**: kolory, czcionki, kształt i siatka diod, jasność, tryb nocny.
-  **Tryb kiosk** (pełny ekran, bez kursora) – idealny na telewizor lub Raspberry Pi.
-  **Strona WWW** z tą samą tablicą, do otwarcia na tablecie lub telewizorze w sieci domowej.
-  **Powiadomienia** o wybranej linii, podpowiedź „wyjdź za X min”, utrudnienia (ServiceAlerts).
-  **Jakość powietrza i pogoda** dla Krakowa (Open-Meteo), data, własny komunikat.
-  Wygaszanie o wybranych godzinach, język polski i angielski.
-  **Kreator pierwszego uruchomienia**: wybór przystanku, pojazdów i koloru oraz krótkie pokazanie, jak działa program (później pod `F1`).

## Instalacja

### Windows
1. Wejdź w [**Releases**](../../releases/latest) i pobierz `Tablica-przystankowa-instalator.exe`.
2. Uruchom instalator i postępuj według kreatora (nie wymaga uprawnień administratora).
3. Jeśli SmartScreen ostrzeże o „nieznanym wydawcy” – *Więcej informacji → Uruchom mimo to*
   (program nie jest podpisany certyfikatem).

Wolisz bez instalacji? Pobierz sam `Tablica przystankowa.exe` – działa po dwukliku.

### macOS
Pobierz `Tablica-przystankowa-macos.zip`, rozpakuj, przeciągnij aplikację do *Programów*.
Przy pierwszym uruchomieniu: prawy przycisk → *Otwórz* (lub
`xattr -dr com.apple.quarantine "Tablica przystankowa.app"`).

### Linux
Pobierz `Tablica-przystankowa-linux.tar.gz`, rozpakuj i uruchom plik `Tablica przystankowa`.

### Ze źródeł (Python 3.8+)
```
python tablica_przystankowa.py
```
Wymaga tkintera (Linux: `sudo apt install python3-tk`). Opcjonalnie `pip install pillow`
(czcionki systemowe jako czcionka LED).

## Pierwsze uruchomienie
Przy pierwszym starcie otworzy się kreator: wybierzesz pojazdy, przystanek, kolor diod i pełny ekran,
a na końcu zobaczysz najważniejsze klawisze. Możesz go pominąć, a otworzyć ponownie klawiszem `F1`.
Kreator nie pojawia się w trybie `--kiosk` ani gdy podasz przystanek w poleceniu (`--stop`).

## Użycie

| Polecenie | Efekt |
|---|---|
| `tablica_przystankowa.py` | okno z tablicą |
| `tablica_przystankowa.py Rondo Mogilskie` | inny przystanek (na tę sesję) |
| `--stop "Teatr Bagatela" --stop "Rondo Mogilskie"` | kilka przystanków |
| `--kiosk` | pełny ekran, bez menu i kursora |
| `--web 8765 --lan` | dodatkowo strona w przeglądarce (także w sieci lokalnej) |
| `--headless --lan` | bez okna, tylko strona WWW (np. Raspberry Pi → telewizor) |
| `--version` | wersja i autor |

Ten sam zestaw opcji działa po zainstalowaniu, np. w skrócie do `Tablica przystankowa.exe`.

**Klawisze:** `F1` – pierwsze kroki · `F2` / prawy przycisk – ustawienia · `F11` – pełny ekran · `←` `→` – zmiana przystanku ·
`Spacja` – pauza rotacji · `R` – odśwież · `1`–`9` – przystanek nr… · `Ctrl+Q` – wyjście.

### Raspberry Pi / kiosk
Przykład autostartu (systemd, `~/.config/systemd/user/tablica.service`):
```ini
[Unit]
Description=Tablica przystankowa
After=graphical-session.target network-online.target
[Service]
ExecStart=/usr/bin/python3 /home/pi/tablica_przystankowa.py --kiosk
Restart=always
Environment=DISPLAY=:0
[Install]
WantedBy=default.target
```
Następnie: `systemctl --user enable --now tablica.service`.
Wersja `--headless` nie potrzebuje tkintera ani środowiska graficznego.

## Dane i prywatność
- Rozkład jazdy i dane na żywo: [otwarte dane ZTP Kraków](https://gtfs.ztp.krakow.pl) (GTFS / GTFS-Realtime).
- Jakość powietrza i pogoda: [Open-Meteo](https://open-meteo.com).
- Program nie zbiera żadnych danych o użytkowniku. Ustawienia, pobrane rozkłady i log
  leżą lokalnie w `~/.tablica_przystankowa/`.

## Autor
**Xyro**

## Licencja
[MIT](LICENSE). Dane transportowe pochodzą od ZTP Kraków i podlegają ich warunkom udostępniania.
