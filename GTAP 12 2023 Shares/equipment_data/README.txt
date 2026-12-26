Evidence for the imported-equipment sensitivity (equipment_imports.py).  NOTHING in this folder is read by the model:
the import shares of wind and solar capex are assumptions in equipment_imports.CASES; these files document and cross-check them.

comtrade_equipment_imports_2022_2024.csv
  UN Comtrade, imports (million USD, current) of each reporter, world partner, annual 2022-2024.
  HS 854143 PV modules, 854142 PV cells, 850440 static converters (inverters), 850231 wind-powered generating sets.
  (A 730820 steel-structures and 850300 generator-parts pull exists but was not saved here; trade codes cannot isolate wind
  equipment, so the wind import share stays an assumption.)  Use: PV modules per kW of capacity added (JRC-IDEES capacity 2021->2023;
  modules of 2022-23): about 355 (EST), 374 (LVA), 328 (LTU) USD/kW, i.e. 40-50 % of an installed cost of 690-900 USD/kW.
  China supplies 97 % (EST) and 78 % (LTU) of the module imports.

exiobase_baltic_electricity_imports_2024.csv
  EXIOBASE 3 v3.10.1, 2024, product by product (IOT_2024_pxp), electricity-producing activities of EE, LV and LT.
  direct_import_coef = imports (non-domestic) in the activity's intermediate purchases / output; embodied_import_coef = the
  Leontief-embodied value; imp_fuel / imp_nonfuel = direct split; interm_share = intermediate purchases / output.
  Use: cross-check of the GTAP coefficients.  EXIOBASE applies a generic cost structure, so it flattens differences between
  technologies and is an upper bound for wind and solar (direct 0.18-0.35 wind, 0.15-0.24 solar) rather than a replacement for GTAP-Power.
  It is not used for the scenarios.
