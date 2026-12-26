# How-to guide: Baltic disaggregated IO tables, 2030 projection, emissions and price model

This guide covers running `application.py` (via `run.bat`), what it produces, how to
change what it produces, and how the 2030 BAU projection, environmental extension and
price model work. For the electricity/heat emissions allocation itself see
`README_JRC_allocation.md`.

## 1. What the pipeline does

`application.py` runs these steps for Estonia, Latvia and Lithuania:

1. Read the OECD domestic IO tables (`<code><year>dom.csv`).
2. Calculate domestic and import allocation shares from GTAP (`shares_gams.py`).
3. Disaggregate the OECD electricity sector (D) into the 12 GTAP generating activities
   plus `GDT` (district heat), using the JRC-IDEES generation mix, then split the
   electricity imports (`IMP_D` row) across those activities. By default imports are
   shared out with the **GTAP 12 Power** import shares (`VMFB`, imported intermediate
   purchases by activity) for all three countries. An **EIA**-based alternative
   (Estonia and Lithuania only) is available as an option.
4. Rebalance the 2022 table with RAS.
5. Export the balanced 2022 table.
6. **Project** the balanced table to 2030 (BAU), **rebalance it with RAS again**, grow the
   environmental extension, and run the **price model** on both years.

## 2. Folder layout and inputs

Everything is relative to `--io_database_root` (default is set at the top of
`application.py`; override it on the command line).

| Input | Location |
|---|---|
| OECD domestic IO table | `<root>\<Country>\1. OECD Tables\2. Domestic output & imports\<code><year>dom.csv` |
| EIA import workbook (Estonia, Lithuania) | anywhere under `<root>\<Country>\`, named `<Country> - import disaggregation .xlsx` |
| JRC-IDEES PowerGen and EmissionBalance workbooks | under `<root>\<Country>\` (patterns `--jrc_powergen_pattern`, `--jrc_emission_balance_pattern`) |
| OECD AEA emissions workbook | under `<root>\<Country>\`, `OECD <Country> 2022 emissions.xlsx` |
| GTAP GDX files | `..\GDX12aPower23\GSDFEMISS.GDX` and `GSDFNCO2.GDX` (relative to the code folder) |
| GAMS | `C:\GAMS\51` (`--gams_system_directory`) |
| Equipment-import evidence (not read by the model) | `equipment_data\` (UN Comtrade HS 8541/8504/8502 imports 2022-24; EXIOBASE 3 2024 electricity import coefficients; see `equipment_data\README.txt`) |

All outputs go to `<root>\Disaggregated IO`. The code only **writes** to that folder
(it is created if missing); it is never read as an input.

## 3. Running it

`run.bat` calls `python application.py` with default settings. Add options to that line.

| Option | Default | Meaning |
|---|---|---|
| `--ras_modes` | `full` | RAS mode; only `full` is offered (the intermediate-only RAS was removed) |
| `--ras_sensitivities` | `baseline` | From `baseline`, `sensitivity_10pct`, `sensitivity_25pct` (space-separated) |
| `--import_alternatives` | `GTAP` | `GTAP` = GTAP 12 Power VMFB shares, all countries (default). `EIA` = EIA weights (Estonia, Lithuania only). `preferred` = EIA where an EIA workbook exists, otherwise GTAP. `all` = every available alternative |
| `--keep_diagnostics` | off | Also write the unbalanced import-alternative CSVs, JRC generation shares, RAS convergence plots and before/after comparison files |
| `--skip_projection` | off | Stop after the 2022 tables (skip step 6) |
| `--emissions_file` | none | Optional emissions for the non-electricity sectors (section 7) |
| `--household_column` | `HFCE` | Final-demand column holding household consumption (price model) |
| `--countries_to_share` | `Latvia Lithuania Estonia` | Countries to run, by name, space-separated |
| `--drop_inactive` | off | Omit technologies with no activity in a country (default keeps all 13 columns) |

Example (everything, as before the cleanup):

```
python application.py --ras_modes full --ras_sensitivities "baseline sensitivity_10pct sensitivity_25pct" --import_alternatives all --keep_diagnostics
```

### What the options mean

* **Full RAS.** The whole table is balanced, including value added and final demand. The
  intermediate-only RAS (which left final demand and OUTPUT outside the balance) is no longer
  offered. Add `--ras_rows_to_output` to make each generating technology's row total equal
  its column OUTPUT.
* **Sensitivities.** `baseline` keeps the original allocation as the RAS seed; the 10% and
  25% variants blend in a proportional seed.
* **GTAP vs EIA imports.** Both split the electricity import row `IMP_D` across the
  generating activities, purchaser by purchaser. **GTAP** (default) applies the GTAP 12
  Power `VMFB` shares directly, so each purchaser's imported electricity is split exactly
  as GTAP records it. **EIA** weights instead set each purchaser's imported electricity
  across five categories (Gas, Wind, Solar, Hydro, Other); GTAP/VMFB shares then split
  only *within* a category (Hydro between `HydroBL` and `HydroP`, Other across the
  remaining technologies; Gas maps directly to `GDT`). Latvia has no EIA workbook, so it
  always uses GTAP. The EIA workbook is only loaded when EIA is requested.

## 4. Output files (default settings)

For each country, with `<code>` = `EST`, `LVA`, `LTU`, `<year>` = `--year` (default 2022),
and `<alt>` = `gtap` (default; `eia` if you choose `--import_alternatives EIA`):

| File | Contents |
|---|---|
| `<code><year>_<alt>_full_baseline_disaggregated.csv` | Balanced 2022 table |
| `<code><year>_<alt>_full_baseline_disaggregated_2030BAU.csv` | Projected and rebalanced 2030 BAU table |
| `<code>2023_AEA_D35_GTAP_emissions.csv` | Electricity/heat emissions allocation (2022 OECD total, 2023 JRC/GTAP weights); input to the emissions projection |
| `<code><year>_<alt>_full_baseline_emissions_2022.csv` | Emissions extension used for the projection |
| `<code><year>_<alt>_full_baseline_emissions_2030BAU.csv` | Emissions grown to 2030 |
| `<code>_<alt>_full_baseline_price_model_2022.csv` | Price-model summary, 2022 table |
| `<code>_<alt>_full_baseline_price_model_2030BAU.csv` | Price-model summary, 2030 BAU table |

The `<year>` in the 2030 file name is the IO table year (2022), not 2030.

## 5. Cleaning out old outputs

Deleting the whole `Disaggregated IO` folder is safe: no input is stored there, and the
next run recreates it with only the files above. Copy anything you want to keep first
(for example earlier sensitivity results), because old files are not regenerated unless you
re-run with the matching options.

## 6. 2030 BAU projection (step 6)

Method, following the paper's BAU scenario:

* Each sector has a cumulative 2022-to-2030 growth factor `g` (**Table C1**, in `growth.py`).
  All 12 generating activities use the electricity factor (Estonia 1.460, Latvia 1.427,
  Lithuania 1.553); `GDT` uses the gas, steam and air-conditioning factor (0.979, 1.104,
  1.126). `growth_factor()` also accepts the OECD codes used in the IO table.
* Every cost entry in a sector's column (domestic and imported inputs, taxes, value added)
  is scaled by that sector's `g`, so 2022 technical, import and value-added coefficients are
  preserved.
* Each final-demand cell is scaled by the `g` of the supplying sector.
* The result no longer balances (rows grow with their buyers, sectors grow with `g`), so RAS
  runs again, in the same mode and blend as the 2022 balancing, to row targets
  `g x (2022 row total)` for domestic supplier rows and column targets
  `g x (2022 column total)`. Projected sector output therefore equals `g x` 2022 output.
  Import and tax rows (or final-demand columns in `full` mode) are the free margin that
  closes the grand total.
* The log prints a **closing factor** for each projection. Values near 1 are normal; a value
  far from 1 means the growth inputs are inconsistent with the table's structure.

To change growth rates, edit `TABLE_C1` in `growth.py`. If the run stops with
`No Table C1 growth factor for these sector labels: [...]`, add those labels to
`TABLE_C1` or `ALIASES`.

## 7. Environmental extension

Emissions follow the paper (Eq. 3 and 4): constant emission intensity per unit of output,
so each sector's emissions grow with its projected output. There is no separate growth
rate for fossil inputs.

* **Electricity and district heat** are read automatically from
  `<code>2023_AEA_D35_GTAP_emissions.csv` (`CO2_tonnes`, `nonCO2_tCO2e`, `GHG_tCO2e`) and
  become the rows `CO2`, `nonCO2` and `GHG` of the technology columns.
* **Other sectors (optional).** Supply `--emissions_file <stem>.csv`; the code reads
  `<stem>_EST.csv`, `<stem>_LVA.csv`, `<stem>_LTU.csv`. Rows must be `CO2`, `nonCO2`, `GHG`
  in tonnes, columns are IO sector codes. An aggregate `D` column is ignored.
* If the emission inputs are missing or inconsistent, the run prints a `WARNING` and
  continues; the projected tables are still written.

## 8. Price model

`price_model.py` implements the paper's cost-push Leontief price model (Eq. 7 and 8):
baseline prices are 1 for every sector; electricity tariff shocks (**Table C5**,
scenarios P1 to P4; hydropower unchanged) are imposed as exogenous prices `1 + shock`
on the technologies; all other sectors' prices follow from fixed technical, import,
tax and value-added coefficients. The output file reports, for P0 (baseline) and P1 to
P4: the household price index, its change in percent, and the direct (electricity) and
indirect parts. Household weights come from the `--household_column` column of the
table (domestic plus imported purchases by sector).

The paper reallocates household electricity, gas and heat spending using residential
energy expenditure (Table B4). This is not part of the automatic run. To use it, call
`run_price_scenarios(table, country_code, hh_energy={"electricity": value, "gas_steam": value})`
with values in the table's currency and units.

## 9. Tests

Run from the code folder; neither needs GTAP, GAMS or the OECD files.

```
python test_projection.py              # growth factors, projection, emissions, price model on a toy table
python test_pipeline_integration.py    # real disaggregation, import split and RAS on a synthetic table,
                                       # then projection, emissions, price model and the output options
```

Both end with a `PASSED` line. `python -m pytest test_jrc_allocation.py` tests the JRC
allocation code.

## 10. Troubleshooting

| Message | Cause and fix |
|---|---|
| `No Table C1 growth factor for these sector labels` | A sector code in the table is not in `growth.TABLE_C1`; add it (or an alias) |
| `Household column 'X' not in the table` (price model warning) | Set `--household_column` to a final-demand column that exists |
| `Import alternative 'EIA' is not available here` | `--import_alternatives EIA` was used for Latvia; use `GTAP`, `preferred` or `all` |
| `--ras_modes must be ...` / `--ras_sensitivities must be ...` | Misspelled value; see section 3 |
| `cannot close grand total ...` | The projected margins cannot be reconciled; check the growth inputs and the table's import and tax rows |
| `emissions allocated to [...] are dropped` | An activity with emissions is not a column of the table (for example removed by `--drop_inactive`) |

## Scenarios (articles' scenarios plus price, capital and adequacy extensions)

`run.bat` takes an optional argument: `run.bat` (build, then scenarios), `run.bat build` (model only), `run.bat scenarios`
(scenarios only, on the tables already in `Disaggregated IO`).

Put these downloads in `scenario_data\` with these names (edit the `set` lines at the top of `run.bat` to change them):

| File | Source |
|---|---|
| `nrg_pc_204.xlsx` | Eurostat nrg_pc_204 data-browser spreadsheet, all bands/taxes/currencies, 1985-S1 onwards |
| `prc_hicp_midx.xlsx` | Eurostat prc_hicp_midx, COICOP electricity, index 2015=100, monthly |
| `pwt110.xlsx` | Penn World Table 11.0 (ggdc.net/pwt) |

Steps run by the scenarios part: `run_price_projection.py` (ARIMA + self-coded wild bootstrap, 2030 mean and SD, thesis replication,
2023-vintage projection), `run_scenarios.py` (S0-S4, P0-P4, SD-band price scenarios, capital-constrained growth from PWT, optional adequacy
output losses) and `reproduce_articles\make_tables_figures.py`. Results go to `scenario_results\`, article/thesis tables and figures to
`reproduce_articles\output\`. Adequacy: `adequacy.py` needs system data (units, outage rates, hourly profiles); write the resulting
unserved-energy share per country to a JSON `{"EST": {"eps": 0.001}, ...}` and set `ADEQUACY_JSON` in `run.bat`.
Tests: `python test_scenarios.py`. Methodology: `ISIE 2027\Appendix\methodology_appendix_scenarios.tex`.

### Validating against the thesis

`python validate_against_thesis.py --results scenario_results --tables_dir "<IO_ROOT>\Disaggregated IO" --out validation_report`
(also called at the end of `run.bat`). It compares the model with the numbers printed in the thesis and writes
`validation_report/validation_report.csv` and `.md`; `--strict` returns exit code 1 on any FAIL.

| layer | what | needs |
|---|---|---|
| A | Table 4/6 shares vs levels, RES-E+ uplift, Table C6 weighted shocks, Table 14 costs/subsidies, baseline tariff replication (0.2746/0.2733/0.2544) | nothing (repo parameters; optional price json) |
| B | Table 7 and 8 (output, GDP, employment), emissions (Fig. 7/8), Table 12, Table 13 (S4), Fig. 12 dHPI, Fig. 13 top sector | `scenario_results/*.csv` |
| C | Table 6 demand levels and shares rebuilt from the 2030 BAU table | `--tables_dir` |

Status: PASS within tolerance (`--rel_tol` % for levels, `--pp_tol` percentage points, `--ratio_tol` for ratios);
WARN within 3x tolerance, a known thesis inconsistency (Lithuania Table C6 P3/P4; Estonia S4 coefficient 20 % vs 40 %)
or a quantity that depends on inputs outside this repository (2030 BAU levels, employment coefficients, direct/indirect
split definition); FAIL otherwise; N/A when the result file or column is missing (employment is N/A until employment
coefficients are supplied). Not validated because the thesis prints no number: P1/P2 dHPI except the quoted ones,
SD-band, capital and adequacy extensions (these are new, not in the thesis).
Test: `python test_validation.py`.

### Generation-weighted average electricity price deviation

`scenarios.generation_weighted_tariff_shock(bau, country, scenario)` computes dT = sum_k w_k dp_k over each GTAP-Power
generating technology (T&D and gas/steam excluded), w_k = technology k's share of generation (gross output; P1 from the
BAU table, P2-P4 from the RES-E table via the Leontief inverse), dp_k the Table C5 deviation (hydro 0).
`run_scenarios.py` writes `{C}_generation_weights.csv` and `{C}_monetary_block_generation_weighted.csv`, and the
"own projection" monetary block now uses these weights. The thesis' four-group version (Table C6) stays in
`{C}_monetary_block_paper_inputs.csv` for validation.

### Employment (labour) coefficients

The thesis (Section 3.3.4, Eq. 66; Table 5, Section 4.3) uses sectoral employment 2022 from the **OECD Trade in
Employment (TiM) database, 2025 edition** (ISIC Rev. 4; dataset `DSD_TIM_2025@DF_TIM_2025`), matched to the OECD IO sectors,
`e_c = employment_2022 / output_2022`, held fixed to 2030. `employment.py` rebuilds this. Download from
https://data-explorer.oecd.org (search "Trade in employment (TiM) 2025 edition") -> Download -> filtered tabular CSV with
Measure = Employment (EMPN), Counterpart area = World, Unit = persons, Time = 2022, Reference area = EST, LVA, LTU,
all activities; save it as `scenario_data\tim.csv` (any name containing "tim"/"employment" works). Then
`run.bat scenarios` writes `{C}_employment_coefficients.csv` (TiM codes used, jobs, output, coefficient) and fills the
employment columns. Check: 2022 totals must be about 665.6 / 906.1 / 1451.4 thousand jobs (thesis Appendix 14.3);
the validator tests this. Limitation shared with the thesis: D35 employment is not split by technology, so wind, solar,
hydro, other, T&D and gas/steam get the same jobs per USD million.

### Technology shares differ from the thesis?

`python diagnose_electricity_shares.py --io_root "<IO_ROOT>" --tables_dir "<IO_ROOT>\Disaggregated IO"` lines up the thesis
(Appendix 2, JRC-IDEES **2022** physical generation), JRC 2022 and 2023 rebuilt from the PowerGen workbook, and the model's
2022 and 2030 BAU tables, and says whether the gap comes from the data year, the table build or the projection.
`application.py --jrc_year 2022` rebuilds the tables on the thesis' year (default stays 2023).

### Diagnosing differences from the thesis (`diagnose_results.py`)

`run.bat` writes `validation_report\diagnosis.txt` (and CSVs) with: (1) the channel decomposition of the RES-E / RES-E+ change in
output and GDP (technology-specific GTAP cost structures vs the thesis' equal intermediate share, Eq. 17-18); (2) household
expenditure weights on each electricity activity and dHPI under the three T&D treatments; (3) 2022 emissions by block in Mt and the
BAU-vs-2022 growth split into output growth and intensity change. Options: `TABLE_KEY` in `run.bat` selects one table variant when
several exist (e.g. `eia` = import allocation by partner generation mix, the thesis' method; `gtap_full` = GTAP/VMFB shares);
`RUN_OPTS=--thesis_cost_structure` reproduces the thesis' equal intermediate share; `--tnd_mode average|endogenous|conventional`
sets how the transmission-and-distribution price reacts to the technology tariffs (default `average`: generation-weighted).
Emissions files are read as tonnes CO2e (`--emission_unit`) and reported in Mt.

### Output-share comparison and the two table variants

    run.bat scenarios eia          (variant "eia": results in scenario_results_eia, report in validation_report_eia)
    run.bat scenarios gtap_full    (variant "gtap_full": scenario_results_gtap_full, validation_report_gtap_full)

`compare_output_shares.py` (called by run.bat) writes `output_share_comparison.csv`, `<C>_output_shares.csv`,
`<C>_output_shares_by_activity.csv`, `output_share_heatmap.xlsx` (colour scales) and `output_share_heatmap.png`: output and
final-demand shares of wind, solar, hydro and other (all other generating activities) for the model's 2022, 2030 BAU, RES-E and
RES-E+ tables against thesis Appendix 2 and Table 6, differences in percentage points.

## Thesis-style BAU and the common-column test

`run.bat scenarios eia thesisbau` (or `commoncol`, `both`) writes `scenario_results_<key>_<variant>`, `validation_report_<key>_<variant>` and the tables it used to `<results>\tables` (the validator and diagnoses read those).

* `--thesis_bau thesis|output` (`thesis_bau.py`): thesis Eq. 68-71. Final demand grows by the Table C1 factor of its supplying sector, technical / import / value-added coefficients stay at their 2022 values and output follows as x = (I-A)^-1 y, instead of forcing every sector's output to grow by g (RAS in `projection.py`). Electricity final demand is split by the Table 4 BAU shares (`thesis`, technologies within a group by 2022 output) or by 2022 output shares (`output`); the total is unchanged. 2030 emissions use the 2022 intensities. Expect: lower thermal output and emissions growth, BAU demand shares equal to Table 4.
* `--common_column`: every generating technology gets the output-weighted average input column (DOM_*, IMP_*, taxes; value added absorbs the rest). If the Table 8 sign then matches the thesis, technology-specific cost structures are the cause; if not, look at the final-demand reallocation.
* Not changed: the definition of the Table 6 demand total (the thesis total is about 60 % of the model's all-domestic final demand), and S0 stays the observed table.

## NECP targets on generation shares (`balancedgen`)

`run.bat all gtapheat balancedgen` = `balanced` (our RAS BAU) with the NECP shares of Table 4 applied to **generation**, not final demand. Every buyer of electricity (industries, T&D, households, exports) keeps its electricity quantity but buys it at the target generation mix, so the generation (output) shares equal the targets: wind and solar take the NECP shares, hydro takes min(BAU share, NECP share), 'other' is the residual; technologies inside a group keep their BAU output proportions. RES-E+ then moves 10/15/20 % of the gas, steam and district-heat final demand to the receiving renewable groups as extra final demand. The scenario needs the coefficients of its own table, so the quantity model is rebuilt per scenario (`scenarios.scenario_model`). Switch: `--necp_basis generation` or environment variable `BALTIC_NECP_BASIS=generation` (set by the `balancedgen` variant); default `generation` since the NECP shares are generation mixes; `--necp_basis demand` (variant `mixedsecdem`) reproduces the thesis. Results go to `scenario_results_<key>_balancedgen`.

## Imported inputs of the technology columns (`--import_weights`)

`application.py` splits the aggregate electricity column D into the technology columns. By default the imported inputs
of D (IMP_B06, IMP_C19, ..., IMP_OTHER, taxes) are shared by each technology's electricity sales, so wind, solar and
hydro carry the fuel imports of the gas and coal plants and their value-added share of output is low
(EST wind 0.43, LTU 0.32 in the test tables, although GTAP-Power wind has no fuel input).
`--import_weights vmfb` shares IMP_<sector> by the technology's GTAP VMFB purchases of that sector (falling back to its
domestic VDFB purchases of the sector, then to its total non-factor intermediate purchases).
With `run.bat`: `set IMPORT_WEIGHTS=vmfb` before the tables stage. Keep the old tables if you want to compare (the

`--tech_columns jrc` (run.bat: `set TECH_COLUMNS=jrc` before the tables stage) makes the technology columns agree with the JRC mix. The sales rows
always followed the JRC generation shares, but the cost columns kept GTAP 12 Power volumes, so the 2022 table's output mix differed from JRC
(Lithuania: thermal 76 % against 41 %). With the flag the column OUTPUT of every technology is its JRC share of the aggregate electricity OUTPUT;
the JRC groups are first mapped to GTAP technologies (coal, gas, oil, other = biomass and waste, wind, solar, hydro, nuclear) and gas, oil and hydro
are split into base and peak load with GTAP's activity volumes. The GTAP cost structure of each technology is the seed of a biproportional (RAS)
fit whose row totals are the aggregate D-column inputs, so nothing is created or lost; technologies without GTAP cost data get the average structure.
Emissions need no change: the CO2 allocation already uses the JRC EmissionBalance fuel groups of the same --jrc_year with the same GTAP base/peak split.
output file names do not change). The article's Appendix E and Section 6 mention the artefact automatically when
wind carries more than 2 % of its output as imported fuels.

## Imported equipment of new wind and solar capacity (`equipment_imports.py`)

The import dependence of the tables is operational: turbines and PV modules are capital goods and are not bought by the technology columns,
so wind and solar look almost import-free (EST coefficients 0.07 and 0.05). `equipment_imports.py` adds the annualised imported equipment to the
import coefficient of the wind and solar columns: e = capex x import share x CRF / (capacity factor x 8760 h x unit value of output), where CRF = 0.0782
(6 % over 25 years) and the unit value is the 2022 table output of the group divided by its 2022 JRC-IDEES generation (constants `JRC_GWH_2022`).
`scenarios.run_quantity_scenarios` reports, besides `import_dependence`, the columns `import_dependence_equip_<case>` and `..._vs_BAU_%`
for the cases `low`, `central`, `high` and `central_cost` (output valued at the cost of supply, capex x CRF + O&M, instead of the 2022 table price; an upper bound).
The collected cases table has one row per low/central/high case; the article has Table `tab:equip` and the methodology paragraph in Appendix E.

**Which import shares are used.** The model uses assumed import shares of capex, not shares estimated from Comtrade or EXIOBASE:

| case | wind USD/kW, imported | PV USD/kW, imported |
|---|---|---|
| low | 1,050, 45 % | 800, 45 % |
| central | 1,300, 60 % | 900, 55 % |
| high | 1,700, 70 % | 1,000, 65 % |

Capacity factors 28 % (wind) and 11 % (PV). Evidence for the values (`equipment_data/`): IRENA (2025) global installed cost 1,041 USD/kW onshore wind and
691 USD/kW PV (European costs are higher); JRC (2025) 962 EUR/kW; WindEurope (2024) about 1,660 EUR/kW blended with offshore; Comtrade PV module imports of
330-375 USD per kW added (40-50 % of installed cost); EU manufacturers supply most turbines (JRC, 2025) but no trade code isolates wind equipment, so the wind share is an assumption
(range 45-70 %). EXIOBASE 3 (2024) electricity activities have direct import coefficients of 0.18-0.35 (wind) and 0.15-0.24 (PV), a generic cost structure that serves as a cross-check of the GTAP operating coefficients, not as an input.
Override: `BALTIC_EQUIP_JSON='{"central": {"capex_wind": 1500, "imp_wind": 0.5, "capex_solar": 900, "imp_solar": 0.55}}'`.

Rerun: `run.bat scenarios gtapheat mixedsec`, then `figures` and `paper` (the paper stage needs the new `import_dependence_equip_*` columns, so scenario results from before this change will not work).
Tests: `python test_scenarios.py` checks lifecycle >= operating and the closed form of e.

## Ranges in the abstract, conclusion and import sensitivity (`article/rangeval.py`)

`rangeval.py` reads `<results>_cases/cases_wide.csv` (and `price_percentile_ranges.csv`) and gives the minimum and maximum of a metric over every case
(export p10/p90, demand and export growth, structural alternatives) and, for import dependence, over the imported-equipment cases. The abstract (`build1.py`) and the
conclusion (`concl.py`, paragraph "Ranges") report the central value with this range for the RES-E effect on emissions, GDP and import dependence and for the household price index
(range over the cases and the 5th to 95th percentile of the 2030 price). `ranges.py` adds Figure `fig:importsens` and Table `tab:importsens` (operating versus equipment cases) to Section "Uncertainty ranges".
When the case runs are missing the text falls back to the central values. The case runs must be rerun (`run.bat scenarios gtapheat mixedsec`) so that `cases_wide.csv` has the equipment metrics.

## Imported equipment inside the tables (structural, `EQUIP_CASE`)

The overlay above is an indicator-only sensitivity. The structural option puts the annualised imported equipment of wind and solar into the **2022 table**, before the 2030
projection, so that the shares grow to 2030 with the RAS like every other coefficient and also drive the price pass-through and the scenario effects.

```
set TECH_COLUMNS=jrc
set IMPORT_WEIGHTS=vmfb
set EQUIP_CASE=central        (low | central | high | exiobase)
run.bat build                 REM heat_split.py --equip_case central; tables get the key  gtapeqcentral
run.bat scenarios gtapeqcentral mixedsec
run.bat figures  gtapeqcentral mixedsec
run.bat paper    gtapeqcentral mixedsec
```
For the three cases run the build once per `EQUIP_CASE`; the results go to `scenario_results_gtapeq<case>_mixedsec`. The baseline tables (`gtapheat`) are untouched, so they remain the operating-only reference.
`run.bat` switches the scenario-stage overlay off for keys starting with `gtapeq` (`BALTIC_EQUIP_OVERLAY=off`), so the equipment is not counted twice.

What `equipment_imports.apply_structural_equipment` does: the non-fuel imports (all IMP_* rows except IMP_B05, IMP_B06, IMP_C19, IMP_OTHER, IMP_D) of the wind and solar columns are raised by the
annualised imported equipment M = capex x imported share x CRF / (capacity factor x 8760 h) x 2022 JRC generation (million USD per year, independent of the table price of electricity); the same amount is taken
out of the value added (capital income) of the column; the non-fuel imports of the other generating technologies are lowered row by row by the amount added, with the offsetting rise in their
value added. Import row totals, column outputs and all other sectors are unchanged, so nothing needs rebalancing before the projection. Assumed shares: see the table above (low, central, high).
Test on the Estonian 2022 table (central case): wind import coefficient 0.065 -> 0.143, PV 0.045 -> 0.171; the RES-E change in import dependence -45.9 % -> -14.2 %.
Not changed: `application.py` (the tables before the heat split) and the 2022 tables of the key `gtapheat`.

`EQUIP_CASE=exiobase` is a fourth case: instead of capex x import share, the total import coefficient (imports / output, all IMP_* rows except IMP_OTHER) of the wind and solar columns is raised to the direct coefficient of the corresponding EXIOBASE 3 (2024) activity,
read from `equipment_data/exiobase_baltic_electricity_imports_2024.csv` (EST 0.177 wind / 0.238 PV, LVA 0.196 / 0.192 (mean of EST and LTU, no PV activity), LTU 0.352 / 0.146). Imports are never lowered if the table is already above the target.
Same offsetting changes in value added and in the other technologies' imports. EXIOBASE uses a generic cost structure, so this case is an upper bound for renewables and a source sensitivity; keys `gtapeqexiobase`.

## Comparing the builds (`compare_equip_builds.py`)

After running `scenarios` for the builds you want (keys `gtapheat`, `gtapeqlow`, `gtapeqcentral`, `gtapeqhigh`, `gtapeqexiobase`, same variant), run from this folder

```
python compare_equip_builds.py --variant mixedsec
```
It writes `equip_builds.csv` and, for the article, `article/paper/equip_builds.csv`, `paper/snip/tab_equipbuilds.tex` and `paper/fig/fig_equipbuilds.png`. Run it **after** `run.bat figures` (which creates the paper folder) and **before** `run.bat paper`.
`build3.py` then adds Table `tab:equipbuilds` and Figure `fig:equipbuilds` to Appendix E, and `rangeval.py` includes the builds in the import-dependence range reported in the abstract and the conclusion.
The article is built for one key (`run.bat paper gtapheat mixedsec`, or another key): its tables and figures come from that key, the builds table from all of them.
