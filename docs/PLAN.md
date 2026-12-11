# Plan projektu

Status (2026-12-11): **etap 0 – szkielet gotowy**. Czekamy na klucz API ENTSO-E.

## Kluczowa zasada
Prognoza na dzień D może używać **tylko informacji dostępnych przed 12:00 dnia D-1**
(zamknięcie aukcji day-ahead). Pilnować przy cechach i backteście – bez wycieku danych z przyszłości.
Od 1.10.2025 rynek day-ahead działa w okresach 15-minutowych (wcześniej godzinowych).

## Dane
| Co | Skąd |
|---|---|
| Ceny day-ahead PL (+ DE) | ENTSO-E (`entsoe-py`), strefa PL: `10YPL-AREA-----S` |
| Prognoza zapotrzebowania, wiatru, PV | ENTSO-E, API PSE (raporty.pse.pl) – do potwierdzenia |
| Pogoda | Open-Meteo (archive API, bez klucza) |
| Święta | `holidays` |
| (opcj.) gaz TTF, CO2 EUA | później |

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
Inne kraje (DE, CZ, SK), intraday, N-HiTS, codzienna automatyczna prognoza przez GitHub Actions.
