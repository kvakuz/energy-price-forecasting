# Plan projektu

Status (2026-12-11): **etap 0 – szkielet gotowy**. Klucz ENTSO-E **nie jest wymagany** –
startujemy na PSE + Energy-Charts + Open-Meteo (sprawdzone 2026-12-11). ENTSO-E = opcjonalne rozszerzenie.

## Kluczowa zasada
Prognoza na dzień D może używać **tylko informacji dostępnych przed 12:00 dnia D-1**
(zamknięcie aukcji day-ahead). Pilnować przy cechach i backteście – bez wycieku danych z przyszłości.
Od 1.10.2025 rynek day-ahead działa w okresach 15-minutowych (wcześniej godzinowych).

## Dane
Wszystko bez klucza API.

| Co | Skąd | Zakres |
|---|---|---|
| Ceny day-ahead PL (EUR, godzinowe; + DE i inne strefy) | Energy-Charts `api.energy-charts.info/price?bzn=PL` (licencja CC BY 4.0) | od 2016 |
| RCE – cena rynkowa PL (PLN, 15 min) | PSE `api.raporty.pse.pl/api/rce-pln` | od 14.06.2024 |
| Prognozy D-1: zapotrzebowanie, wiatr, PV (z `publication_ts`!) | PSE `pk5l-wp` | od 14.06.2024 |
| Zapotrzebowanie i generacja faktyczna (wiatr, PV) | PSE `kse-load`, `his-wlk-cal`; Energy-Charts `public_power?country=pl` | PSE od 06.2024, E-C dłużej |
| Ceny bilansujące (rozszerzenie) | PSE `crb-rozl` | od 06.2024 |
| Pogoda | Open-Meteo (archive + historical forecast) | dziesiątki lat |
| Święta | `holidays` | – |
| (opcj.) ENTSO-E, gaz TTF, CO2 EUA | później | – |

API PSE: OData, parametry `$filter=business_date eq 'RRRR-MM-DD'`, `$first=N`, stronicowanie przez `nextLink`
(`$top` nie działa).

**Strategia okresów:** długa historia (2016+) z Energy-Charts + pogoda → EDA i trening;
główny, „uczciwy” backtest na okresie 06.2024+ (prawdziwe prognozy PSE z czasem publikacji).
Uwaga: generacja faktyczna to NIE prognoza – jako cecha tylko z opóźnieniem (wyciek danych!).

## Etapy (każdy = osobna gałąź + Pull Request)
- [x] **0. Szkielet** – uv, struktura, README, .gitignore, CLAUDE.md
- [ ] **0b. Narzędzia** – ruff, pytest, GitHub Actions; repozytorium na GitHubie
- [ ] **1. Pipeline danych** (~1 tydz.) – pobieranie 2019–2025, DST, braki, 60→15 min, Parquet + DuckDB, testy jakości
- [ ] **2. EDA** (~3–4 dni) – sezonowość, krzywa kaczki, ujemne ceny, kryzys 2022
- [ ] **3. Baseline + backtest** (~1 tydz.) – modele naiwne, rolling-origin, MAE/RMSE/sMAPE, LEAR (`epftoolbox`)
- [ ] **4. ML + niepewność** (~1–2 tyg.) – LightGBM, kwantyle, conformal prediction, SHAP
- [ ] **5. Bateria** (~1–2 tyg.) – LP (`pulp`/`cvxpy`): SoC, moc, sprawność, koszt cyklu;
      strategie: perfect foresight / prognoza modelu / baseline / reguła noc-wieczór
- [ ] **6. Dashboard + README** (~1 tydz.) – Streamlit, wykresy, wnioski

## Rozszerzenia
Inne kraje (DE, CZ, SK), intraday, bateria na rynku bilansującym (PSE `crb-rozl`), N-HiTS,
codzienna automatyczna prognoza przez GitHub Actions, ENTSO-E (prognozy sprzed 2024, sąsiednie kraje).
