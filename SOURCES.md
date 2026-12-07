# Sources

One entry per source. "Earliest date" is the earliest data that the endpoint gives. The dates were checked against each API on 7 December 2026 (binary search on the date parameter). Fixtures in `tests/fixtures/` were recorded on the same day.

"Backfill" says whether `pipeline.backfill` (workflow `backfill.yml`) can load history for the source. Live-only sources build their history from this project's own collection, from the first run on 7 December 2026.

Sources that are not in this list yet: SEPA, NRW, drought status, DNO outages, GIE AGSI+, Fuel Finder, National Highways, Rail Data Marketplace.

## Elexon BMRS (`elexon`)
- URLs: `https://data.elexon.co.uk/bmrs/api/v1/` → `datasets/FUELINST/stream`, `demand/outturn`, `system/frequency`, `balancing/settlement/system-prices`, `forecast/system/loss-of-load`, `datasets/SYSWARN`. Public page for warnings: https://bmrs.elexon.co.uk/system-warnings
- Licence: Elexon BMRS data licence (open, attribution required).
- Attribution: "Contains BMRS data © Elexon Limited copyright and database right 2026".
- Cadence: every 15 min. Stale after 45 min.
- Gives: generation by fuel, interconnector flows, demand (INDO, ITSDO), frequency, system price, de-rated margin and LOLP (next 24 h), and NESO system warnings (Electricity Margin Notice, High Risk of Demand Reduction, Demand Control Imminent, NRAPM).
- Earliest date: FUELHH (half-hourly generation) 2016-01-01; demand outturn 2016-02-29; system price 2015-11-06. FUELINST (5-minute) is used live only.
- Backfill: yes, from 2016-01-01. FUELHH by month (stream endpoint), demand in 28-day requests (the API limit), system price one request per day. About 30 seconds for each month. History keeps half-hourly rows only: live 5-minute FUELINST rows are reduced to :00 and :30 before they are stored.
- Known issues: SYSWARN is free text. The adapter reads the period from text such as "from 16:00 hrs to 19:00 hrs on Monday 07/12/2026" (UK local time). A cancellation removes the notice for the same period; a re-issue replaces it. Warnings of type OTHER are kept for 6 hours. If NESO changes the wording, the parser can miss the period; the test `test_syswarn_*` will show this.

## NESO Capacity Market Notices (`neso_cmn`)
- URL: `https://gbcmn.nationalenergyso.com/api/notifications` (types 1 = CMN, 4 = CMN expiry). Public page: https://gbcmn.nationalenergyso.com/
- Licence: NESO open data (terms on the site).
- Attribution: "Capacity Market Notices from the National Energy System Operator (NESO)".
- Cadence: every 15 min. Stale after 60 min.
- Earliest date: the API returns notices from 2024 onwards; older notices were not checked.
- Backfill: no. Notices are alerts, not a time series.
- Known issues: the JSON API is not documented. It was found in the site's own JavaScript and can change without notice. A CMN stays active until a later expiry record; a guard ends it 12 hours after its stated end.

## NESO Carbon Intensity API (`carbon_intensity`)
- URLs: `https://api.carbonintensity.org.uk/intensity`, `/regional`
- Licence: CC BY 4.0.
- Attribution: "Carbon Intensity API, NESO, CC BY 4.0".
- Cadence: every 30 min. Stale after 90 min.
- Earliest date: national 2017-09-12; regional 2018-05-11.
- Backfill: national only, in 28-day requests.
- Known issues: context only. No rules use it.

## National Gas Transmission Data Portal (`national_gas`)
- URLs: `https://data.nationalgas.com/api/latest-gas-flows-download` (CSV with section header rows), `/api/find-gas-data-download?ids=PUBOB28,PUBOB30,PUBOB693,PUBOB603,PUBOB1859` (CSV), `/api/notifications` (JSON). Public page: https://data.nationalgas.com/
- Licence: National Gas Transmission data portal terms (open, attribution).
- Attribution: "Contains data from National Gas Transmission Data Portal".
- Cadence: every 15 min. Stale after 45 min.
- Gives: supply and demand rates (mcm/d), linepack, supply groups, demand forecast, predicted closing linepack (PCLP1), SAP, LNG stock; Gas Balancing Notifications, Gas Deficit Warnings and ANS messages.
- Earliest date: the data item API serves a rolling window of about 5 years (2021-12-06 when checked on 2026-12-07). The live "latest flows" file has no history.
- Backfill: data items only, by month, over the rolling window. New item for history: PUBOB637 "Demand Actual, NTS, D+1" (mcm), published the next day.
- Known issues: the APIs are not documented (found in the portal's JavaScript). Units for the data items must be checked against the portal (the adapter assumes mcm for forecast and linepack, p/kWh for SAP, GWh for LNG stock). PCLP1 is zero before it is published; the adapter skips zeros. GBN replaced the Margins Notice in 2023; the rules use GBN.

## Environment Agency flood monitoring (`ea_flood`)
- URL: `https://environment.data.gov.uk/flood-monitoring/id/floods`. Public page for each area: https://check-for-flooding.service.gov.uk/target-area/<id>
- Licence: Open Government Licence v3.0.
- Attribution: "This uses Environment Agency flood and river level data from the real-time data API (Beta)".
- Cadence: every 15 min. Stale after 45 min.
- Geography: England only. Scotland (SEPA) and Wales (NRW) are Phase 4.
- Earliest date: the API gives current warnings only. History comes from this project's own log.
- Backfill: no. A historic flood warnings dataset exists on the Defra data services platform; it is not used yet.
- Known issues: severity 4 ("no longer in force") is skipped.

## Met Office Weather Warnings (`met_office_warnings`)
- URL: `https://www.metoffice.gov.uk/public/data/PWSCache/WarningsRSS/Region/UK` (RSS). Public page: https://www.metoffice.gov.uk/weather/warnings-and-advice/uk-warnings
- Licence: Open Government Licence v3.0. Name the product as "Met Office Weather Warnings".
- Attribution: "Met Office Weather Warnings. Contains public sector information licensed under the Open Government Licence".
- Cadence: every 15 min. Stale after 45 min.
- Earliest date: current warnings only.
- Backfill: no.
- Known issues: the feed was empty on the recording day. The fixture `uk_synthetic.xml` is synthetic and is labelled as such; it follows the item format of the live feed. Check the parser against the first real warning. Warnings for Northern Ireland are dropped. Areas are Met Office regions, mapped to ONS regions for the map.

## UKHSA weather-health alerts (`ukhsa_weather_health`)
- URL: `https://ukhsa-dashboard.data.gov.uk/api/proxy/alerts/v1/{cold|heat}` and `/{cold|heat}/{geography code}`. Public page: https://ukhsa-dashboard.data.gov.uk/weather-health-alerts
- Licence: Open Government Licence v3.0.
- Attribution: "UKHSA data dashboard, Open Government Licence v3.0".
- Cadence: every hour. Stale after 26 h.
- Geography: England only (9 regions).
- Earliest date: current alerts only (each region shows its latest alert and refresh date).
- Backfill: no.
- Known issues: the documented API host returned 404, so the adapter uses the dashboard's proxy route. It can change.

## TfL national-rail status (`tfl_rail`)
- URL: `https://api.tfl.gov.uk/line/mode/national-rail/status`
- Licence: TfL Open Data licence. National Rail Enquiries data is under OGL.
- Attribution: "Powered by TfL Open Data. Contains OS data © Crown copyright and database rights".
- Cadence: every 15 min. Stale after 45 min.
- Earliest date: current status only.
- Backfill: no. The rail baseline rules need 3 years of this project’s own collection (from about December 2029); a provisional baseline is used for Watch after one year.
- Known issues: third-party relay of National Rail data (`official = false`); the site says so. Planned engineering work counts as a disruption. Rules that use a baseline stay "not checked" until 3 years of history exist.

## DESNZ weekly road fuel prices (`desnz_fuel`)
- URL: GOV.UK content API `https://www.gov.uk/api/content/government/statistics/weekly-road-fuel-prices`, which links the CSV for 2018 onwards. Public page: https://www.gov.uk/government/statistics/weekly-road-fuel-prices
- Licence: Open Government Licence v3.0.
- Attribution: "DESNZ Weekly road fuel prices, Open Government Licence v3.0".
- Cadence: daily check. Stale after 9 days (published on Tuesdays).
- Earliest date: 2018-01-01 in the CSV this adapter reads. An older Excel file goes back to 2003; it is not used.
- Backfill: yes, one request (the whole CSV).
- Known issues: the CSV file name changes each week; the adapter finds it through the content API.

## Bank of England Database (`boe`)
- URL: `https://www.bankofengland.co.uk/boeapps/database/_iadb-fromshowcolumns.asp` (CSV), series IUDBEDR (Bank Rate), IUDMNPY (10-year gilt), XUDLUSS (GBP/USD), XUDLERS (GBP/EUR).
- Licence: Open Government Licence v3.0.
- Attribution: "Bank of England Database, Open Government Licence v3.0".
- Cadence: every 6 h. Stale after 4 days (business-day series).
- Earliest date: Bank Rate and GBP/USD 1975-01-02, 10-year gilt 1993-11-01, GBP/EUR 1999-01-04.
- Backfill: yes, one request from 1975.
- Known issues: UK-wide figures. No status rules.

## ONS real-time indicators (`ons_rti`)
- URLs: dataset pages under `https://www.ons.gov.uk/economy/economicoutputandproductivity/output/datasets/` → `dailyukflights`, `weeklyshippingindicators`, `automotivefuelspending`. The adapter reads `<page>/data` (JSON) to find the latest edition and its Excel file, so a new file name each week needs no change.
- Licence: Open Government Licence v3.0.
- Attribution: "Source: Office for National Statistics, real-time indicators, Open Government Licence v3.0". The workbooks name their own sources: EUROCONTROL (flights), exactEarth (shipping), ONS and DESNZ (fuel).
- Cadence: daily check. Stale after 15 days. ONS publishes on Thursdays, about weekly.
- Gives: daily UK flights and the 7-day average; weekly visits of cargo ships and tankers to major UK ports; road fuel sales index and fuel bought per transaction index (100 = same week of the previous year).
- Earliest date: flights 2019-01-02; shipping 2019-01-06; fuel 2021-01-31.
- Backfill: yes, one request (each workbook holds the full history).
- Known issues: these are "official statistics in development". The fuel indexes compare with the same week a year earlier, so a baseline of the index measures change in the yearly change. Some fuel weeks are "[x]" (not available); those rows are skipped. UK card spending was stopped by ONS in 2024 and is not used. The baseline window (last 5 complete years) includes 2021, when COVID-19 kept flights low, so the low end of the usual flights range is too low until 2027.

