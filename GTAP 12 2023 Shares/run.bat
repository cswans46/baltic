@echo Produce GTAP 2023 Shares
@ECHO on
REM ---------------------------------------------------------------------------
REM  run.bat            build the model, run the scenarios, make the figures and the paper   (default)
REM  run.bat build      build the model only (shares -> disaggregation -> RAS -> 2030 projection)
REM  run.bat scenarios  run the scenarios (+ validation) on the tables already in "Disaggregated IO"
REM  run.bat figures    figures, tables and numbers of the article from the results folder (article\analyze.py)
REM  run.bat paper      assemble article\article.tex and compile the PDF
REM
REM  The stages run in this order:   shares -> build -> scenarios -> figures -> paper
REM  The first argument is the stage to START at; the optional 4th argument is the stage to STOP after:
REM     run.bat scenarios gtap_full balanced           scenarios, figures and paper
REM     run.bat figures gtap_full balanced             figures and paper only (results must exist)
REM     run.bat paper gtap_full balanced               only re-assemble / re-compile the paper
REM     run.bat scenarios gtap_full balanced scenarios scenarios only (no figures, no paper)
REM     run.bat build gtap_full balanced build         build the model only
REM  "all" (default) = build -> paper.  Add "nopdf" as 5th argument to skip pdflatex.
REM ---------------------------------------------------------------------------
set MODE=%1
if "%MODE%"=="" set MODE=all
set STOP=%4
if "%STOP%"=="" set STOP=paper
set NOPDF=%5

REM ---- settings for the scenarios step (edit these) -------------------------
set IO_ROOT=D:\Research\Baltic Paper Daria\Carl - Baltic states methodology
set DATA=scenario_data
set NRG_XLSX=%DATA%\nrg_pc_204.xlsx
set HICP_XLSX=%DATA%\prc_hicp_midx.xlsx
set PWT_XLSX=%DATA%\pwt110.xlsx
REM  OECD Trade in Employment 2025 (CSV from data-explorer.oecd.org, see employment.py); optional, employment is skipped if missing
set TIM_FILE=%DATA%\tim
set RESULTS=scenario_results
REM  Sector electricity growth file (with the EXPORTS rows).  The export projection (forecast_electricity_trade.py) is run in the scenarios stage and writes
REM  its result into the EXPORTS rows of this file for the mixedsec / mixedsecdem variants.  set SKIP_TRADE_FORECAST=1 to keep the rows as they are;
REM  set EXPORT_B=<n> to change the number of wild-bootstrap replications per model (default 399).  The IEA file is searched in "Trilemma metrics data\1. Energy security".
if "%SEC_CSV%"=="" set SEC_CSV=elec_sector_growth_ref2020_exports.csv
if "%EXPORT_B%"=="" set EXPORT_B=399
REM  adequacy: unserved-energy share per country from published shortfalls (adequacy_inputs.py; --case baseline|stress|severe)
set ADEQUACY_CASE=baseline
REM  Table variant to analyse when several exist in Disaggregated IO (substring of the file name, e.g. eia or gtap_full); empty = first match
set TABLE_KEY=%2
REM  The heat split (heat taken out of the thermal activities into its own sector HEAT, heat_split.py) is part of the build by default; set HEAT_SPLIT=0 before calling run.bat to skip it.
if "%HEAT_SPLIT%"=="" set HEAT_SPLIT=1
if "%TABLE_KEY%"=="" if "%HEAT_SPLIT%"=="1" set TABLE_KEY=gtapheat
REM  Structural imported equipment (equipment_imports.py, heat_split.py --equip_case): set EQUIP_CASE=low|central|high before the build; the tables get the key gtapeq<case>,
REM  and the scenario-stage overlay of the same equipment is switched off for them (run.bat scenarios gtapeqcentral mixedsec)
if not "%EQUIP_CASE%"=="" if "%2"=="" set TABLE_KEY=gtapeq%EQUIP_CASE%
if /i "%TABLE_KEY:~0,6%"=="gtapeq" set BALTIC_EQUIP_OVERLAY=off
REM  Add --thesis_cost_structure to RUN_OPTS to give every generating technology the same intermediate share (thesis Eq. 17-18)
REM  Folder with the thesis files (Final Disaggregated Vectors..., Scenarios Info...): set THESIS_DIR=<...>\Carl - Baltic states methodology  to also run compare_thesis_data.py
REM  Sensitivity cases (run_cases.py, collect_cases.py) run for mixedsec and mixedsecdem (each case sets its own NECP basis, so the case set is the same); set SKIP_CASES=1 to skip them (they take about 9 times one scenario run)
set RUN_OPTS=
set ADEQUACY_JSON=%DATA%\adequacy_eps.json
set VALDIR=validation_report
REM  run.bat scenarios eia  ->  variant "eia", results in scenario_results_eia and validation_report_eia (second argument = TABLE_KEY)
if not "%TABLE_KEY%"=="" set RESULTS=scenario_results_%TABLE_KEY%
if not "%TABLE_KEY%"=="" set VALDIR=validation_report_%TABLE_KEY%

REM  run.bat scenarios eia balanced     row-balance the electricity activities only (recommended first test)
REM  run.bat scenarios eia thesisbau   thesis-style BAU (Eq. 68-71: y grows, fixed coefficients, Table 4 BAU shares)
REM  run.bat scenarios eia commoncol    all generating technologies share one input column (tests the Table 8 sign)
REM  run.bat scenarios eia both         both; results in scenario_results_<key>_<variant>, tables used in <results>\tables
set VARIANT=%3
set TDIR=%IO_ROOT%\Disaggregated IO
if /i "%VARIANT%"=="balanced" set RUN_OPTS=--balance_techs
if /i "%VARIANT%"=="thesisbau" set RUN_OPTS=--balance_techs --thesis_bau thesis
if /i "%VARIANT%"=="commoncol" set RUN_OPTS=--common_column --balance_techs
if /i "%VARIANT%"=="both" set RUN_OPTS=--balance_techs --thesis_bau thesis --common_column
REM  balancedgen = balanced + NECP targets applied to GENERATION shares (every buyer buys its electricity at the target mix);
REM  BALTIC_NECP_BASIS is inherited by every python script below (validation, diagnoses, article builders)
if /i "%VARIANT%"=="balancedgen" set RUN_OPTS=--balance_techs --necp_basis generation
if /i "%VARIANT%"=="balancedgen" set BALTIC_NECP_BASIS=generation
REM  demanddriven: BAU rebuilt from final demand (Eq. 68-71 structure) with each demand aggregate grown by its own projected rate (demand_growth.py);
REM  generation-basis NECP; electricity final demand grows by the projected consumption factor. demandcal: additionally calibrates total electricity output.
if /i "%VARIANT%"=="demanddriven" set RUN_OPTS=--balance_techs --necp_basis generation --thesis_bau keep --fd_growth demand
if /i "%VARIANT%"=="demanddriven" set BALTIC_NECP_BASIS=generation
if /i "%VARIANT%"=="demandcal" set RUN_OPTS=--balance_techs --necp_basis generation --thesis_bau keep --fd_growth demand --elec_calibrate
if /i "%VARIANT%"=="demandcal" set BALTIC_NECP_BASIS=generation
REM  mixedgva: other sectors' OUTPUT grows by Table C1 (GVA); electricity and heat are demand driven, applied to ALL electricity use (calibrated to D_ELEC)
if /i "%VARIANT%"=="mixedgva" set RUN_OPTS=--balance_techs --necp_basis generation --thesis_bau keep --fd_growth mixed --elec_calibrate
if /i "%VARIANT%"=="mixedgva" set BALTIC_NECP_BASIS=generation
if /i "%VARIANT%"=="mixedfd" set RUN_OPTS=--balance_techs --necp_basis generation --thesis_bau keep --fd_growth mixed
if /i "%VARIANT%"=="mixedfd" set BALTIC_NECP_BASIS=generation
REM  mixedfd: electricity (and heat) growth rate applied to FINAL DEMAND only, i.e. total generation grows less than the consumption projection because
REM  industry's electricity use follows its own GVA growth.  To use a specific final-consumption growth rate instead of D_ELEC, put it in a CSV
REM  (country,good,factor with good = ELEC and optionally HEAT) and  set FD_CSV=<path>  before calling run.bat.
REM  With mixedgva the same CSV replaces D_ELEC as the growth target of TOTAL electricity use (intermediate + final), e.g. REF2020 final electricity consumption.
REM  mixedsec: electricity use of every buyer group (EII, other industry, services, transport, households, public) follows its own projected rate
REM  (elec_sector_growth.py).  Needs  set SEC_CSV=<path to elec_sector_growth_ref2020.csv>  before calling run.bat.
if /i "%VARIANT%"=="mixedsec" set RUN_OPTS=--balance_techs --necp_basis generation --thesis_bau keep --fd_growth mixed
if /i "%VARIANT%"=="mixedsec" set BALTIC_NECP_BASIS=generation
if /i "%VARIANT%"=="mixedsec" if "%SEC_CSV%"=="" echo mixedsec needs SEC_CSV to be set & exit /b 1
if /i "%VARIANT%"=="mixedsec" set RUN_OPTS=%RUN_OPTS% --elec_sector_csv "%SEC_CSV%"
REM  mixedsecdem: same BAU as mixedsec, but the NECP mix is imposed on final demand for electricity only (thesis basis; intermediate purchases keep the
REM  2022 supplier mix, exports excluded as in scenarios.py).  Also needs SEC_CSV.
if /i "%VARIANT%"=="mixedsecdem" set RUN_OPTS=--balance_techs --necp_basis demand --thesis_bau keep --fd_growth mixed
if /i "%VARIANT%"=="mixedsecdem" set BALTIC_NECP_BASIS=demand
if /i "%VARIANT%"=="mixedsecdem" if "%SEC_CSV%"=="" echo mixedsecdem needs SEC_CSV to be set & exit /b 1
if /i "%VARIANT%"=="mixedsecdem" set RUN_OPTS=%RUN_OPTS% --elec_sector_csv "%SEC_CSV%"
if not "%FD_CSV%"=="" if /i "%VARIANT%"=="mixedfd" set RUN_OPTS=%RUN_OPTS% --fd_growth_csv "%FD_CSV%"
if not "%FD_CSV%"=="" if /i "%VARIANT%"=="mixedgva" set RUN_OPTS=%RUN_OPTS% --fd_growth_csv "%FD_CSV%"
if not "%VARIANT%"=="" set RESULTS=%RESULTS%_%VARIANT%
if not "%VARIANT%"=="" set VALDIR=%VALDIR%_%VARIANT%
if not "%VARIANT%"=="" set TDIR=%RESULTS%\tables

if /i "%MODE%"=="shares" goto shares
if /i "%MODE%"=="scenarios" goto scenarios
if /i "%MODE%"=="figures" goto figures
if /i "%MODE%"=="paper" goto paper
goto application

:shares
@ECHO ======= Stage 1: shares =======
@ECHO ======= Running shares.py ============
call python shares.py --database "../GTAP 2023 Baltic countries RE sector input cost structure.xlsx"
@ECHO ======= Running shares_gams.py ============
call python shares_gams.py --shares_database "..\GDX12aPower23\GSDFDAT.GDX"
@ECHO ======= Finished running shares_gams.py ============
if /i "%STOP%"=="shares" goto end

:application
@ECHO ======= Stage 2: build the tables (application.py) =======
REM  Add --ras_rows_to_output to APP_OPTS to balance the technology rows at the RAS stage (then 'balanced' variants are not needed)
set APP_OPTS=--emissions_file other_emissions.csv --jrc_year 2022
REM  set IMPORT_WEIGHTS=vmfb before calling run.bat to share the aggregate electricity column's imported inputs by GTAP VMFB instead of by sales
if /i "%IMPORT_WEIGHTS%"=="vmfb" set APP_OPTS=%APP_OPTS% --import_weights vmfb
REM  set TECH_COLUMNS=jrc before the build to fit each technology column to its JRC generation share (GTAP 12 Power cost structure as seed)
if /i "%TECH_COLUMNS%"=="jrc" set APP_OPTS=%APP_OPTS% --tech_columns jrc
call python application.py %APP_OPTS%
REM  Optional heat split: JRC-IDEES 2022 heat taken out of the thermal activities (input by input) into the new sector HEAT, RAS in 2022 and after the 2030 projection.
REM  set HEAT_SPLIT=1 before calling run.bat; tables are written with key gtapheat -> then  run.bat scenarios gtapheat balanced   (heat_split.py --heat_sector gdt merges heat into GDT)
REM  with TECH_COLUMNS=jrc the split table is refitted to the JRC electricity shares afterwards (jrc_refit.py)
set HS_OPTS=
if /i "%TECH_COLUMNS%"=="jrc" set HS_OPTS=--jrc_shares_dir "%IO_ROOT%\Disaggregated IO"
set HS_KEY=gtapheat
set HS_EQ=
if not "%EQUIP_CASE%"=="" set HS_KEY=gtapeq%EQUIP_CASE%
if not "%EQUIP_CASE%"=="" set HS_EQ=--equip_case %EQUIP_CASE%
if "%HEAT_SPLIT%"=="1" call python heat_split.py --tables_dir "%IO_ROOT%\Disaggregated IO" --src_key gtap_full --key %HS_KEY% --out "%IO_ROOT%\Disaggregated IO" --io_database_root "%IO_ROOT%" --jrc_year 2022 %HS_OPTS% %HS_EQ%
if /i "%MODE%"=="build" if "%4"=="" goto end
if /i "%STOP%"=="build" goto end

:scenarios
@ECHO ======= Stage 3: scenarios =======
set DO_TRADE=0
if /i "%VARIANT%"=="mixedsec" set DO_TRADE=1
if /i "%VARIANT%"=="mixedsecdem" set DO_TRADE=1
if "%SKIP_TRADE_FORECAST%"=="1" set DO_TRADE=0
if "%DO_TRADE%"=="1" @ECHO ======= Running forecast_electricity_trade.py (gross electricity exports 2030: seasonally adjusted ARIMA/ETS, HC3 wild bootstrap) ============
if "%DO_TRADE%"=="1" call python forecast_electricity_trade.py --B %EXPORT_B% --update_csv "%SEC_CSV%"
@ECHO ======= Running run_price_projection.py (ARIMA + wild bootstrap, 2030 price) ============
call python run_price_projection.py --hicp "%HICP_XLSX%" --nrg "%NRG_XLSX%" --B 999 --out "%DATA%\price_projection_2030.json"
@ECHO ======= Running adequacy_inputs.py ============
call python adequacy_inputs.py --case %ADEQUACY_CASE% --out "%ADEQUACY_JSON%"
@ECHO ======= Running run_scenarios.py ============
set ADE=--adequacy_json "%ADEQUACY_JSON%"
call python run_scenarios.py --tables_dir "%IO_ROOT%\Disaggregated IO" --out "%RESULTS%" --price_json "%DATA%\price_projection_2030_for_scenarios.json" --pwt "%PWT_XLSX%" --tim "%TIM_FILE%" --key "%TABLE_KEY%" %RUN_OPTS% %ADE%
set DO_CASES=0
if /i "%VARIANT%"=="mixedsec" set DO_CASES=1
if /i "%VARIANT%"=="mixedsecdem" set DO_CASES=1
if "%SKIP_CASES%"=="1" set DO_CASES=0
if "%DO_CASES%"=="1" (
  @ECHO ======= Running run_cases.py: demand / export growth and structural cases, ranges =======
  call python run_cases.py --out "%RESULTS%_cases" --sec_csv "%SEC_CSV%" -- --tables_dir "%IO_ROOT%\Disaggregated IO" --key "%TABLE_KEY%" --price_json "%DATA%\price_projection_2030_for_scenarios.json" --pwt "%PWT_XLSX%" --tim "%TIM_FILE%" %ADE%
  call python collect_cases.py --cases "%RESULTS%_cases"
)
@ECHO ======= Validating results against the thesis ============
call python validate_against_thesis.py --results "%RESULTS%" --tables_dir "%TDIR%" --price_json "%DATA%\price_projection_2030.json" --key "%TABLE_KEY%" --out "%VALDIR%"
call python compare_output_shares.py --tables_dir "%TDIR%" --results "%RESULTS%" --key "%TABLE_KEY%" --out "%VALDIR%"
call python diagnose_results.py --tables_dir "%TDIR%" --key "%TABLE_KEY%" --out "%VALDIR%" > "%VALDIR%\diagnosis.txt"
if not "%THESIS_DIR%"=="" call python compare_thesis_data.py --thesis_dir "%THESIS_DIR%" --tables_dir "%TDIR%" --key "%TABLE_KEY%" --bau_dir "%RESULTS%\tables" --out "%VALDIR%"
@ECHO ======= Recreating article / thesis tables and figures ============
call python reproduce_articles\make_tables_figures.py --results "%RESULTS%" --out reproduce_articles\output
if /i "%STOP%"=="scenarios" goto end

:figures
@ECHO ======= Stage 4: figures, tables and numbers of the article =======
REM  the article scripts read the results folder written above (BALTIC_RESULTS); the article is built on the gtap_full / balanced variant
set BALTIC_RESULTS=%CD%\%RESULTS%
set BALTIC_KEY=%TABLE_KEY%
if "%BALTIC_KEY%"=="" set BALTIC_KEY=gtap_full
if not exist "%BALTIC_RESULTS%\tables" echo *** %BALTIC_RESULTS%\tables not found - run the scenarios stage first (same TABLE_KEY and variant) & goto end
pushd article
if not exist paper mkdir paper
call python diag_reseplus.py  || goto figerr
call python diag_lithuania.py || goto figerr
call python diag_gdt.py       || goto figerr
call python analyze.py        || goto figerr
call python ranges.py         || goto figerr
popd
if /i "%STOP%"=="figures" goto end
goto paper
:figerr
popd
@ECHO *** figures stage failed
goto end

:paper
@ECHO ======= Stage 5: assemble article.tex and compile the PDF =======
if "%BALTIC_RESULTS%"=="" set BALTIC_RESULTS=%CD%\%RESULTS%
if "%BALTIC_KEY%"=="" set BALTIC_KEY=%TABLE_KEY%
if "%BALTIC_KEY%"=="" set BALTIC_KEY=gtap_full
pushd article
call python build3.py || (popd & goto end)
if /i not "%NOPDF%"=="nopdf" (
  cd paper
  call pdflatex -interaction=nonstopmode article.tex
  call pdflatex -interaction=nonstopmode article.tex
  call pdflatex -interaction=nonstopmode article.tex
  cd ..
)
popd
@ECHO Article: article\paper\article.pdf   Figures: article\paper\fig

:end
@ECHO ======= Finished ============
