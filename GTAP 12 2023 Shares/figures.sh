#!/usr/bin/env bash
# Linux/macOS equivalent of figures.bat.  Usage: ./figures.sh [nopdf]
set -e
cd "$(dirname "$0")/article"; mkdir -p paper
python3 diag_reseplus.py; python3 diag_lithuania.py; python3 diag_gdt.py
python3 analyze.py
python3 build3.py
if [ "$1" != "nopdf" ]; then cd paper; for i in 1 2 3; do pdflatex -interaction=nonstopmode article.tex >/dev/null; done; fi
echo "Done: article/paper/fig and article/paper/article.pdf"
