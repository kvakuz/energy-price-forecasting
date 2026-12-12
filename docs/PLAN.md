# Plan projektu

Status (2026-12-12): **wszystkie etapy 0–7 gotowe**; projekt działa na żywo (gałąź `live`), raport na GitHub Pages.
Klucz ENTSO-E **nie jest wymagany** – PSE + Energy-Charts + Open-Meteo. ENTSO-E = opcjonalne rozszerzenie.

## Kluczowa zasada
Prognoza na dzień D może używać **tylko informacji dostępnych przed 12:00 dnia D-1**
(zamknięcie aukcji day-ahead). Pilnować przy cechach i backteście – bez wycieku danych z przyszłości.
Od 1.10.2025 rynek day-ahead działa w okresach 15-minutowych (wcześniej godzinowych).

## Dane
Wszystko bez klucza API.

| Źródło w kodzie | Co | Skąd | Zakres |
|---|---|---|---|
| `energy_charts_price` | Cena day-ahead PL, EUR/MWh (godz., od 10.2025 15 min) | Energy-Charts `price?bzn=PL`, CC BY 4.0 | od 2016 |
| `pse_price` | **Cena day-ahead (SDAC) PL, PLN/MWh, 15 min – TARGET** | PSE `csdac-pln` (publikacja ~13:00–14:00 D-1) | od 14.06.2024 |
| `pse_actuals` | Faktyczne zapotrzebowanie, wiatr, PV (MW) | PSE `his-wlk-cal` | od 14.06.2024 |
| `pse_load` | Faktyczne obciążenie KSE (+ najnowsza prognoza PSE) | PSE `kse-load` | od 14.06.2024 |
| `weather_forecast` | **Prognozy pogody wydane 2 dni wcześniej** (temp., wiatr 100 m, promieniowanie, zachmurzenie), 8 punktów | Open-Meteo previous-runs (`*_previous_day2`) | od ~03.2024 |
| (rozszerzenie) | Ceny bilansujące | PSE `crb-rozl` | od 06.2024 |

API PSE: OData, `$filter=business_date ge '…' and business_date le '…'`, `$select`, `$first`,
stronicowanie przez `nextLink` (`$top` nie działa). `dtime_utc` = KONIEC okresu.

**⚠️ Ważne ustalenie (2026-12-11):** prognozy PSE (`pk5l-wp`, `load_fcst` w `kse-load`) API zwraca tylko
w **najnowszej wersji** (aktualizowanej w trakcie doby D) – to NIE są prognozy znane o 12:00 D-1.
Używanie ich = wyciek danych. Dlatego point-in-time zapewniają **prognozy pogody Open-Meteo z wyprzedzeniem
2 dni** (wydane najpóźniej D-2 23:00 UTC < D-1 12:00), a z nich budujemy własne prognozy wiatru/PV/popytu.
Dane faktyczne PSE – tylko jako cechy opóźnione (np. wczoraj i wcześniej, z uwzględnieniem `publication_ts`).

**Jakość danych (pierwsze pobranie 2026-12-11, `uv run epf check`):** PSE i pogoda bez luk i duplikatów.
Energy-Charts ma luki tylko w 2016 (~115 dni) i 2017 (~14 dni) → historię cen bierzemy **od 2018**.
Kontrola krzyżowa: cena PSE (PLN) vs Energy-Charts (EUR) – korelacja 0,9995, implikowany kurs ~4,26 EUR/PLN.

**Strategia okresów:** długa historia cen (2016+) → EDA, sezonowość, modele tylko-cenowe;
główny „uczciwy” backtest na okresie 06.2024+ (cena PSE + prognozy pogody point-in-time).

## Co wyróżnia projekt (obowiązkowe, nie opcjonalne)
1. **Uczciwe dane z chwili decyzji (point-in-time / vintage data)** – model widzi tylko informacje
   dostępne przed 12:00 D-1: prognozy pogody wydane ≥ 2 dni wcześniej, dane faktyczne z `publication_ts`
   przed bramką; testy, które to sprawdzają.
2. **Wartość prognozy w złotówkach** – porównanie modeli nie tylko po MAE, ale po zysku baterii;
   pokazać, że ranking po błędzie ≠ ranking po zysku (liczy się trafienie dołków i szczytów).
3. **Optymalizacja w warunkach niepewności** – plan baterii na scenariuszach z rozkładu prognozy
   (stochastic programming) vs plan deterministyczny na prognozie punktowej vs perfect foresight.
4. **Działanie na żywo** – GitHub Actions codziennie: pobranie danych → prognoza → plan baterii → zapis
   do publicznej historii; po kilku miesiącach prawdziwe wyniki out-of-sample (paper trading).

Warsztat przeniesiony z projektu piłkarskiego: testy Diebolda-Mariano, bootstrap blokowy, raport w Quarto.

## Etapy (każdy = osobna gałąź + Pull Request)
- [x] **0. Szkielet** – uv, struktura, README, .gitignore, lokalne notatki
- [x] **0b. Narzędzia** – ruff, pytest, GitHub Actions; repozytorium na GitHubie
- [x] **1. Pipeline danych** (~1 tydz.) – Energy-Charts 2016+, PSE 06.2024+, Open-Meteo; czas w UTC,
      DST, braki, 60→15 min, Parquet + DuckDB, testy jakości, `publication_ts` zachowane
- [x] **2. EDA** – `notebooks/01_eda.ipynb`, wykresy w `report/figures/`. Wnioski:
      krzywa kaczki (luka południe–wieczór ~650–870 zł/MWh), cena ~ obciążenie rezydualne (ρ=0,75,
      nieliniowo → modele drzewiaste), prognozy pogody point-in-time: r=0,82 wiatr, 0,92 PV;
      ujemne ceny 0 → ~300 h/rok; benchmark „ta sama godzina wczoraj”: MAE 143 zł/MWh
- [x] **3. Baseline + backtest** – cechy point-in-time + test perturbacyjny braku wycieku,
      rolling-origin (`epf backtest`), MAE/RMSE/sMAPE/rMAE, test DM (dzienne straty, HAC),
      modele naiwne + LEAR (własna implementacja, LassoLarsIC/AIC, okno 364 dni).
      Wynik (01.07.2025–12.12.2026, 530 dni): LEAR MAE 118 vs naiwny D-1 160 zł/MWh (rMAE 0,73,
      DM p<0,001); naiwny tygodniowy ≈ D-1. Dane PSE o rzeczywistym zapotrzebowaniu/OZE
      publikowane ~1 dzień po dobie → w cechach z opóźnieniem 2 dni.
- [x] **4. ML + niepewność** – LightGBM (7 modeli kwantylowych, okno rosnące, refit co tydzień,
      hiperparametry i wariant celu wybrane na walidacji 04–06.2025), ensemble LEAR+LightGBM,
      CQR i conformal dla LEAR (okno 56 dni), pinball/CRPS, pokrycie przedziałów, SHAP.
      Wynik: LightGBM MAE 109 (−8% vs LEAR, DM p<0,001), ensemble 107; surowe kwantyle za wąskie
      (90% → pokrycie 75%), CQR → 88% i istotnie niższy pinball. Jesień 2026: ceny powyżej zakresu
      treningowego → drzewa tracą przewagę nad LEAR.
- [x] **5. Bateria** – LP (scipy/HiGHS), 1 MW / 2 MWh, sprawność 88%, koszt zużycia 40 zł/MWh,
      SoC 50% na początku i końcu doby; strategie: doskonała wiedza, prognozy punktowe,
      56 scenariuszy (empiryczna kopuła / Schaake shuffle z PIT ostatnich dni), CVaR λ;
      bootstrap blokowy różnic zysku. Wynik (474 dni): LightGBM ≈ 398 tys. zł/MW/rok (78% ideału),
      +75 tys. vs naiwny, +29 tys. vs LEAR; scenariusze +4,5 tys. vs mediana LightGBM (istotne);
      CVaR: najgorszy dzień −750 → −450 zł kosztem średniego zysku.
- [x] **6. Na żywo** – `epf live` + `.github/workflows/live.yml` (codziennie 07:15 UTC): pobranie danych
      (cache w Actions), filtr `as_of` (to samo co w backteście), LightGBM + CQR na ostatnich 84 dniach,
      scenariusze → plan baterii; ocena wcześniejszych prognoz → `track_record.csv`, raport README
      na gałęzi `live` (commit dziennie = audyt). Replay przeszłych dni: `epf live --day ...`.
- [x] **7. Raport** – Quarto (`report/index.qmd`) na GitHub Pages, budowany z małych tabel
      `report/tables/` (`epf report`), odświeżany po każdym przebiegu live; README z kluczowymi
      wynikami. Streamlit pominięty: raport statyczny + gałąź `live` wystarczają.

## Rozszerzenia
Inne kraje (DE, CZ, SK), intraday, bateria na rynku bilansującym (PSE `crb-rozl`), N-HiTS,
codzienna automatyczna prognoza przez GitHub Actions, ENTSO-E (prognozy sprzed 2024, sąsiednie kraje).
