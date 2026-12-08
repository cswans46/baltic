@echo off
REM ===========================================================================
REM  figures.bat  -  regenerate every figure, table and number of the article, and the PDF
REM
REM  Usage:   figures.bat            full pipeline
REM           figures.bat nopdf      skip the LaTeX compilation
REM
REM  What it runs (all in the "article" folder):
REM    1. diag_reseplus.py   RES-E+ calibration diagnostic  (thesis Table C3 transfer)
REM    2. diag_lithuania.py  BAU-construction / capital-growth check for Lithuania, Estonia, Latvia
REM    3. diag_gdt.py        gas/steam/AC sized with the thesis weights (calls gdt_resize.py + run_scenarios.py)
REM    4. analyze.py         ALL FIGURES (article\paper\fig\*.png), LaTeX tables (article\paper\snip), numbers.json
REM    5. build3.py          assembles article\paper\article.tex (uses build1.py, build2.py, meth_ext.py, concl.py)
REM    6. pdflatex x3        article\paper\article.pdf
REM
REM  Requires Python 3.9+ (pip install -r article\requirements.txt) and, for the PDF, pdflatex.
REM  Inputs: article\res\scenario_results_gtap_full_balanced = output of run.bat (model results and 2030 tables).
REM ===========================================================================
setlocal
set HERE=%~dp0
cd /d "%HERE%article"
if not exist paper mkdir paper

echo [1/5] RES-E+ diagnostic
python diag_reseplus.py   || goto :err
echo [2/5] Lithuania / BAU diagnostic
python diag_lithuania.py  || goto :err
echo [3/5] GDT sized with the thesis weights
python diag_gdt.py        || goto :err
echo [4/5] Figures, tables and numbers (analyze.py)
python analyze.py         || goto :err
echo [5/5] Assembling article.tex
python build3.py          || goto :err

if /i "%1"=="nopdf" goto :done
cd paper
pdflatex -interaction=nonstopmode article.tex
pdflatex -interaction=nonstopmode article.tex
pdflatex -interaction=nonstopmode article.tex
cd ..
:done
echo Done. Figures: %HERE%article\paper\fig   Article: %HERE%article\paper\article.pdf
exit /b 0
:err
echo *** A step failed - see the message above.
exit /b 1
