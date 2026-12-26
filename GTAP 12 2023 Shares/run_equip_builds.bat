@echo off
REM ---------------------------------------------------------------------------------------------------------------------------
REM  run_equip_builds.bat  -  all builds of the imported-equipment comparison, then the article
REM
REM  Put this file in the folder "GTAP 12 2023 Shares" (next to run.bat) and run it from a cmd window:
REM      run_equip_builds.bat                 variant mixedsec (generation basis)
REM      run_equip_builds.bat mixedsecdem     variant mixedsecdem (demand / thesis basis)
REM
REM  What it does (stops at the first error):
REM    1. builds the 2022 and 2030BAU tables with the imported equipment of wind and solar inside them, one per case
REM       (keys gtapeqlow, gtapeqcentral, gtapeqhigh, gtapeqexiobase)       -> heat_split.py --equip_case <case>
REM    2. scenarios for the baseline key gtapheat (with the case runs and the overlay sensitivity) and for each gtapeq key (no case runs)
REM    3. figures for gtapheat
REM    4. compare_equip_builds.py  (table and figure of all builds, ranges for the abstract and the conclusion)
REM    5. the paper for gtapheat
REM
REM  Settings (set them before calling, or edit below):
REM    SEC_CSV            path to the sector growth csv (needed by mixedsec / mixedsecdem; run.bat has a default)
REM    IMPORT_WEIGHTS     default vmfb       TECH_COLUMNS   default jrc
REM    EQUIP_CASES        default "low central high exiobase"
REM    SKIP_BUILD=1       skip step 1 (tables already built)
REM    SKIP_SCEN=1        skip step 2 (results already exist)
REM    FULL_BUILD=1       step 1 with "run.bat build" per case (reruns application.py, slow) instead of heat_split.py alone
REM ---------------------------------------------------------------------------------------------------------------------------
setlocal
cd /d "%~dp0"
set VARIANT=%1
if "%VARIANT%"=="" set VARIANT=mixedsec
if "%IMPORT_WEIGHTS%"=="" set IMPORT_WEIGHTS=vmfb
if "%TECH_COLUMNS%"=="" set TECH_COLUMNS=jrc
if "%EQUIP_CASES%"=="" set EQUIP_CASES=low central high exiobase
set BALTIC_EQUIP_OVERLAY=
set EQUIP_CASE=
set SKIP_CASES=
echo Variant %VARIANT%, IMPORT_WEIGHTS=%IMPORT_WEIGHTS%, TECH_COLUMNS=%TECH_COLUMNS%, cases: %EQUIP_CASES%

REM  IO_ROOT: taken from run.bat unless already set
if "%IO_ROOT%"=="" for /f "tokens=1,* delims==" %%a in ('findstr /b /c:"set IO_ROOT=" run.bat') do set "IO_ROOT=%%b"
if "%IO_ROOT%"=="" (echo IO_ROOT not found - set it first & exit /b 1)
echo IO_ROOT=%IO_ROOT%

if "%SKIP_BUILD%"=="1" goto scen
echo ======= Step 1: tables with the imported equipment =======
for %%C in (%EQUIP_CASES%) do (call :build %%C || goto fail)

:scen
if "%SKIP_SCEN%"=="1" goto figs
echo ======= Step 2: scenarios =======
cmd /c run.bat scenarios gtapheat %VARIANT% scenarios
if not exist "scenario_results_gtapheat_%VARIANT%\EST_quantity_scenarios.csv" goto fail
for %%C in (%EQUIP_CASES%) do (call :runscen %%C || goto fail)

:figs
echo ======= Step 3: figures (gtapheat) =======
cmd /c run.bat figures gtapheat %VARIANT% figures
if errorlevel 1 goto fail
echo ======= Step 4: comparison of the builds =======
set KEYS=gtapheat
for %%C in (%EQUIP_CASES%) do call set "KEYS=%%KEYS%% gtapeq%%C"
python compare_equip_builds.py --variant %VARIANT% --keys %KEYS%
if errorlevel 1 goto fail
echo ======= Step 5: paper (gtapheat) =======
cmd /c run.bat paper gtapheat %VARIANT%
echo Done. Send equip_builds.csv and article\article.pdf.
exit /b 0

:build
echo ----- build, case %1
if "%FULL_BUILD%"=="1" goto fullbuild
set HSO=
if /i "%TECH_COLUMNS%"=="jrc" set HSO=--jrc_shares_dir "%IO_ROOT%\Disaggregated IO"
python heat_split.py --tables_dir "%IO_ROOT%\Disaggregated IO" --src_key gtap_full --key gtapeq%1 --out "%IO_ROOT%\Disaggregated IO" --io_database_root "%IO_ROOT%" --jrc_year 2022 %HSO% --equip_case %1
if errorlevel 1 exit /b 1
goto checkbuild
:fullbuild
cmd /c "set EQUIP_CASE=%1&& run.bat build"
:checkbuild
if not exist "%IO_ROOT%\Disaggregated IO\EST2022_gtapeq%1_baseline_disaggregated_2030BAU.csv" (echo EST table for case %1 not written & exit /b 1)
exit /b 0

:runscen
echo ----- scenarios, key gtapeq%1
cmd /c "set SKIP_CASES=1&& run.bat scenarios gtapeq%1 %VARIANT% scenarios"
if not exist "scenario_results_gtapeq%1_%VARIANT%\EST_quantity_scenarios.csv" (echo no results for gtapeq%1 & exit /b 1)
exit /b 0

:fail
echo *** stopped: see the messages above
exit /b 1
