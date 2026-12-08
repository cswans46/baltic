@echo off
REM  Figures, tables and the article PDF from the results already in scenario_results_gtap_full_balanced.
REM  This is the same as:  run.bat figures gtap_full balanced      (add "nopdf" as 5th argument to skip LaTeX: figures.bat nopdf)
setlocal
cd /d "%~dp0"
if /i "%1"=="nopdf" ( call run.bat figures gtap_full balanced paper nopdf ) else ( call run.bat figures gtap_full balanced )
