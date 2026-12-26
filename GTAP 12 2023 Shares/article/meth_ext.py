"""Appended methodology (Section 3.5): every addition of the revised analysis, in the thesis' style (numbered equations in align)."""

METH_EXT = r"""
\subsection{Extensions to the framework in the revised analysis}\label{sec:ext}
The revised analysis keeps the input-output framework above and extends it in the nine respects listed in Table~\ref{tab:addsum}. Each extension is documented in the subsections below with the equations that the code implements, the literature that motivates the choice and the data it uses. Appendix~D gives the scenario code, the parameter values and the replication log. Equation numbers continue those of the baseline methodology. The two changes that matter most for the interpretation of the results, applying the NECP shares to generation and building the 2030 baseline from sector output, are set out in Section~\ref{sec:m_diff}.

\begin{table}[!htbp]\centering\scriptsize
\caption{Additions to the baseline methodology: method, data and the place where they enter the results.}\label{tab:addsum}
\begin{tabular}{@{}p{2.9cm}p{4.9cm}p{4.9cm}p{2.0cm}@{}}\toprule
Component & Method & Data and sources & Results\\\midrule
Technology-level disaggregation & 11 generating activities (base and peak), T\&D and GDT with their own cost structures and imports; balancing of generation rows; RAS & GTAP 12 Power Data Base \citep{Chepeliev2023}; OECD input-output tables \citep{OECDIO2025} & Sections 6--8\\
Imported equipment of new wind and solar capacity & Annualised capex $\times$ imported share added to the imports of the wind and solar columns (Eq.~\ref{eq:equip}), in the 2022 table or as an overlay; low, central, high cases & IRENA, JRC and WindEurope costs; UN Comtrade (HS 8541, 8504); EXIOBASE 3 cross-check; import shares assumed & Appendix~E, Table~\ref{tab:equip}\\
Environmental extension & Sector emissions from the OECD AEA; D35 split by fuel group (JRC-IDEES) and base/peak (GTAP); constant intensities & OECD Air Emissions Accounts; JRC-IDEES-2023 \citep{Rozsai2025}; GTAP emission records & Section 6.3\\
RES-E+ calibration & Transfer sized on the GTAP table or on the thesis' Table~C3 demand & Table~C3; GTAP GDT final demand & Section 6.1, App.~E\\
Price scenarios & Weighted tariff shocks on three bases (Table C6, generation weights, own projection) & Eurostat nrg\_pc\_204 \citep{EurostatPrices}; thesis Table C5/C6 & Section 7\\
Price forecast and sensitivity & ARIMA on the log price with a crisis dummy, BIC selection, wild bootstrap, $k\hat\sigma$ shocks & Eurostat nrg\_pc\_204 and HICP CP0451 \citep{EurostatHICP}; \citealp{BoxJenkins1976,DavidsonMacKinnon2004} & Section 7.4\\
Capital stock & Perpetual-inventory projection chosen by backtest; capital-sufficiency factor & Penn World Table 11.0 \citep{Feenstra2015} & Section 8.2\\
Resource adequacy & Published shortfalls $\rightarrow$ unserved-energy share; inoperability input-output model; PRAS-type Monte Carlo engine & Elering \citep{Elering2025}, AST \citep{AST2025}, Litgrid/Artelys \citep{Litgrid}, ENTSO-E \citep{ERAA}; \citealp{PRAS} & Section 8.1\\
Employment & Employment coefficients from OECD TiM & OECD Trade in Employment 2025 \citep{OECDTiM2025} & Section 6.2\\
Diagnostics & Thesis-style BAU, equal-intermediate-share and capital-growth variants & as above & App.~E\\\bottomrule
\end{tabular}
\end{table}

\subsubsection{Technology-level disaggregation with GTAP12-Power}\label{sec:m_disagg}
The aggregated electricity sector D35 of the OECD tables is split into the generating activities of the GTAP12-Power data base \citep{Chepeliev2023}. The data base distinguishes base-load and peak-load operation and provides eleven generating activities---nuclear, coal, gas, wind, hydro, oil and other (base load), gas, hydro and oil (peak load) and solar PV (peak load)---together with electricity transmission and distribution (T\&D, which the thesis did not model separately) and gas, steam and air conditioning supply (GDT). Let $\mathcal K$ denote the eleven generating activities. Activities with zero output (nuclear in all three countries) remain in the table. The concordance between the GTAP sectors and the OECD sectors is given in Table~A3.

\paragraph{Cost structures.} In the thesis every technology had the intermediate-input share of the aggregated sector (thesis Eq.~17--18). In the revised tables each activity keeps its GTAP-Power input structure. For $k\in\mathcal K$ the domestic technical coefficient, the import coefficient and the value-added coefficient are
\begin{align}
a_{ik}=\frac{z^{D}_{ik}}{x_k},\qquad s_k=\frac{\sum_{i}z^{M}_{ik}}{x_k},\qquad v_k=\frac{V_k}{x_k},\qquad \sum_i a_{ik}+s_k+v_k+\tau_k=1, \label{eq:techcoef}
\end{align}
where $z^{D}_{ik}$ and $z^{M}_{ik}$ are the domestic and imported purchases of input $i$ by activity $k$, $V_k$ is value added, and $\tau_k$ the net product taxes per unit of output. Wind and solar PV are consequently factor-intensive ($v_k$ large) and thermal plants fuel-intensive ($a_{ik}$ large for fuel suppliers).

\paragraph{Imports by technology.} The imported intermediate inputs of each user activity are shared out with the GTAP-Power import values at firm prices by activity ($VMFB$), and the imported-electricity row $M^{el}_j$ of purchaser $j$ is allocated to the generating activities with the same shares:
\begin{align}
M_{kj}=M^{el}_j\,\frac{VMFB_{kj}}{\sum_{l\in\mathcal K\cup\{TnD\}}VMFB_{lj}},\qquad \sum_k \frac{VMFB_{kj}}{\sum_l VMFB_{lj}}=1, \label{eq:impshare}
\end{align}
so the import content of wind or solar differs from that of coal or gas. The thesis instead built the technology imports from IEA gas and electricity flows and the generation mixes of the partner countries (Table~B3 of the thesis); this alternative is retained in the code (variant \texttt{eia}) and used for the comparison in Appendix~E.

\paragraph{Splitting heat out of the thermal activities.} GTAP12-Power's output of a thermal activity includes the value of the heat it sells, whereas GDT in the GTAP tables covers gas manufacture and distribution only. The thesis sized gas, steam and air conditioning with production-value weights (Appendix~1 of the thesis, Eq.~7--13) and thereby merged district heat with gas distribution. Heat from combined heat and power plants has nothing in common with gas distribution, so the model offers a heat split in which heat becomes an activity of its own, HEAT (default; the heat can alternatively be merged into GDT), applied after the eleven generating activities and GDT have been built (variant \texttt{gtapheat}, \texttt{heat\_split.py}; the headline results use the GTAP-sized table, the split is reported as a sensitivity in Appendix~E). It uses JRC-IDEES 2022 \citep{Rozsai2025}: net electricity generation $E_f$ (sheet \texttt{Thermal}), CHP electricity $E^{CHP}_f$ and heat from combined heat and power plants $H^{CHP}_f$ (sheet \texttt{Thermal\_CHP}), heat from heat-only boilers $H^{DH}_f$ (sheet \texttt{DistHeat}), all in GWh by fuel group $f\in\{$coal, gas, oil, other$\}$ (coal and lignite; gas, biogas, derived and refinery gas; diesel and fuel oil; biomass and waste), the fossil CO$_2$ of electricity-only plants, CHP plants and heat-only plants by fuel group, $C^{E}_f$, $C^{CHP}_f$, $C^{H}_f$ (EmissionBalance sheets \texttt{TI\_EHG\_E\_E}, \texttt{TI\_EHG\_CHP\_E}, \texttt{TI\_EHG\_H\_E}, used as the measure of fuel burned), and prices $p_e$, $p_h$ (EUR/MWh) of electricity and district heat from Appendix~1 of the thesis. The heat price is the 2022 district-heating price of the thesis (82.19, 68.00 and 75.10 EUR/MWh for Estonia, Latvia and Lithuania), which the thesis takes as the average of regional tariffs published by the heat suppliers and regulators (Utilitas in Estonia, R\={\i}gas Siltums in Latvia, NERC in Lithuania); the Latvian value therefore reflects the Riga tariff. The electricity price is the thesis' average price (174.15, 220.00 and 194.95 EUR/MWh). The heat is split input by input because the cost of producing heat is dominated by fuel, and fuel is shared between heat and electricity by energy, not by value. Two shares are used. The \emph{value share} applies to all inputs other than fuel (materials, services, value added, taxes and imports),
\begin{align}
s_f=\frac{(H^{CHP}_f+H^{DH}_f)\,p_h}{(H^{CHP}_f+H^{DH}_f)\,p_h+E_f\,p_e},\qquad s_k=s_{f(k)}\ \ (k\in\mathcal K^{th}),\qquad s_k=0\ \ (k\notin\mathcal K^{th}), \label{eq:heatshare}
\end{align}
and the \emph{fuel share} applies to the purchases from the fuel-supplying sectors of the fuel group (coal: B05; gas: B06 and GDT; oil: C19; other: A02, E and C16; domestic and imported),
\begin{align}
\varphi_f=\frac{C^{H}_f+\theta_f\,C^{CHP}_f}{C^{E}_f+C^{CHP}_f+C^{H}_f},\qquad \theta_f=\frac{H^{CHP}_f}{H^{CHP}_f+E^{CHP}_f}, \label{eq:fuelshare}
\end{align}
i.e.\ the fuel of heat-only boilers goes wholly to heat and the fuel of CHP plants is divided by the energy method ($\theta_f$ is the heat share of CHP output). Write $s_{rk}=\varphi_{f(k)}$ for fuel-supplier rows $r$ and $s_{rk}=s_{f(k)}$ for all other rows. Here $\mathcal K^{th}$ are the thermal activities and the same share applies to the base-load and peak-load activity of a fuel (CoalBL; GasBL and GasP; OilBL and OilP; OtherBL). Wind, solar PV, hydropower and nuclear produce no heat. The share is deliberately taken from the JRC volumes and the thesis prices and not from the MWh $\times$ EUR/MWh implied by GTAP, so it does not have to reproduce GTAP. Because the shares are applied to the output of the GTAP activities, which can be larger than the JRC volumes valued at the thesis prices, the heat taken from each fuel group is capped at its JRC value,
\begin{align}
\sum_{k\in f}m_k\le \kappa\,(H^{CHP}_f+H^{DH}_f)\,p_h/1000, \label{eq:heatcap}
\end{align}
where $\kappa$ is the 2022 average USD/EUR rate (1.053; the tables are in million USD) and $m_k$ is the heat taken from activity $k$ in Eq.~\eqref{eq:heatmove}. If the cap binds, the input shares of all activities of the group are scaled down by the same factor, so that GTAP's output only determines how the capped heat value is shared between the base-load and peak-load activities of the group. By construction the heat moved then cannot exceed the thesis' heat value of Appendix~1 (543, 501 and 649 million EUR), which was derived from the same JRC volumes. Heat taken from an activity is also limited to 98\% of its domestic sales so that the activity keeps a sales row for the balancing. Heat is produced with the technology of its parent activity, so the cost column of $k$ is split input by input with $s_{rk}$ and moved to the new activity HEAT ($G=HEAT$ below), and the domestic sales row of $k$ follows,
\begin{gather}
z_{rG}\leftarrow z_{rG}+\sum_{k\in\mathcal K^{th}}s_{rk}\,z_{rk},\quad z_{rk}\leftarrow(1-s_{rk})\,z_{rk}\ \ \forall r;\notag\\ z_{G j}\leftarrow z_{Gj}+\sum_k\phi_k z_{kj},\quad z_{kj}\leftarrow(1-\phi_k)\,z_{kj}, \label{eq:heatmove}
\end{gather}
where the sum over $r$ runs over all rows of the table including value added, $\phi_k=m_k/\sum_{j\neq EXPO}z_{kj}$, $m_k=\sum_r s_{rk}z_{rk}$ is the value of the heat of activity $k$ and exports remain with the generator, so that $x_G\leftarrow x_G+\sum_k m_k$ and $x_k\leftarrow x_k-m_k$ (the heat of $k$ is therefore not exactly $s_kx_k$: it is larger or smaller depending on the fuel intensity of $k$). The table is then RAS-balanced to the new output vector (full mode, as for the 2022 table), projected to 2030 with the growth factors of the BAU and RAS-balanced again after the projection, as in the baseline. For the emission extension, the share of each thermal activity's CO$_2$ that belongs to CHP heat, $s^{CHP}_f=\theta_f C^{CHP}_f/(C^{E}_f+C^{CHP}_f)$, is moved to HEAT in step~(i) of the emission allocation below, together with the emissions of heat-only boilers that step~(i) assigns to GDT. HEAT has no imports. Its 2030 growth factor is the weighted mean of the growth factors of GDT (the gas, steam and air-conditioning row of the thesis' Table~C1, appropriate for heat-only boilers) and of electricity (appropriate for CHP heat), $g_{HEAT}=w\,g_{GDT}+(1-w)\,g_{ELEC}$, with the weight $w=\sum_f H^{DH}_f/\sum_f(H^{DH}_f+H^{CHP}_f)$ the share of boiler heat in boiler plus CHP heat; in the scenarios it is treated like GDT (no tariff shock, not a generating technology), the household gas/steam expenditure is shared between GDT and HEAT in proportion to their household sales, and the RES-E+ transfer of Eq.~\eqref{eq:resEplus} applies to the final demand for GDT and HEAT together. The heat moved is compared with the thesis' heat values (543, 501 and 649 million EUR for Estonia, Latvia and Lithuania) as a check. Tables and figures that list sectors report GDT and HEAT separately (Tables~A2 and~B1, the sectoral price, emission and embodied-emission results). Wherever results are compared with the thesis, in which gas, steam, air conditioning and heat form one sector, HEAT is aggregated back into GDT: the 2022 D35 emissions of Appendix~4.1 of the thesis, the gas, steam and air-conditioning final demand of Table~C3 that calibrates RES-E+, and the thesis-weight sizing of Appendix~E (the thesis share $w_{gh}$ applies to GDT and HEAT together).

\paragraph{Balancing.} After disaggregation the sales row of each generating activity (and of GDT and T\&D) is rescaled to equal its output, so that the Leontief system reproduces the table,
\begin{align}
z_{kj}\leftarrow z_{kj}\,\frac{x_k}{\sum_j z_{kj}+y_k},\qquad k\in\mathcal K\cup\{GDT,TnD\}, \label{eq:salesrow}
\end{align}
and the remaining transactions are balanced with the RAS procedure \citep{Bacharach1970,MillerBlair2009}, which alternately scales rows and columns,
\begin{align}
\mathbf Z^{(n+1)}=\hat{\mathbf r}^{(n)}\,\mathbf Z^{(n)}\,\hat{\mathbf c}^{(n)}, \label{eq:ras}
\end{align}
until row and column totals match, preserving total output of the OECD table.

\paragraph{Scenario generation by technology.} The scenarios of Section~5 are defined for four groups $g\in\{$wind, solar PV, hydropower, other$\}$. The NECP mixes describe where the electricity supplied in 2030 is generated, so they are applied to generation and not to final demand. Let $e_j=\sum_{k\in\mathcal G}z_{kj}$ be the electricity that column $j$ buys from the generating activities $\mathcal G$; $j$ runs over every industry (including the generators themselves and transmission and distribution) and every final-demand column (including exports). In RES-E each column keeps its quantity $e_j$ but buys it at the target generation mix $\pi_k$,
\begin{align}
z^{RES}_{kj}=\pi_k\,e_j,\qquad \pi_k=\pi_{g(k)}\,\frac{x^{BAU}_k}{\sum_{h\in g(k)}x^{BAU}_h}, \label{eq:resE}
\end{align}
so that the technologies of a group keep their BAU proportions and the generation shares equal $\pi_g$. Wind and solar PV take the NECP generation shares $\sigma_g$ of Table~4. Hydropower never expands, because the NECPs assume that existing capacity is maintained, so $\pi_{hydro}=\min(s^{BAU}_{hydro},\sigma_{hydro})$, where $s^{BAU}_{hydro}$ is its BAU generation share; Estonian hydropower therefore keeps its BAU share, Latvian hydropower is capped at its NECP share of 54.7\% (its BAU share in the GTAP-based table is 60.9\%) and Lithuanian hydropower falls to its NECP share of 2\%. Conventional generation (``other'') is the residual, $\pi_{other}=1-\pi_{wind}-\pi_{solar}-\pi_{hydro}$. Because the purchases of every sector change, the scenario has its own technical coefficients $\mathbf A^{RES}$ and Leontief inverse; emission intensities and employment coefficients per unit of output of each activity are kept at their 2030 BAU values. The thesis applied the shares to the final demand for electricity only, leaving the electricity bought by industries, by transmission and distribution and by exports at the BAU supplier mix; this variant is retained as an option (\texttt{--necp\_basis demand}) and reported in Appendix~E. The RES-E+ scenario additionally moves a share $\rho_c$ (10, 15 and 20\% for Estonia, Latvia and Lithuania) of the final demand for gas, steam and air conditioning to renewable electricity. The transferred value $\Delta_c$ is added as final demand for the technologies of the receiving groups $\mathcal R_c$, pro rata to their RES-E shares and to their BAU proportions within the group, and is spread over the domestic final-demand columns in proportion to their electricity purchases; the final demand for gas, steam and air conditioning falls by $\rho_c$:
\begin{align}
\Delta_c&=\rho_c\,G_c,\qquad y^{GDT,RES+}=(1-\rho_c)\,y^{GDT},\notag\\ \Delta_{kj}&=\Delta_c\,\frac{\sigma_{g(k)}}{\sum_{h\in\mathcal R_c}\sigma_h}\,\frac{x^{BAU}_k}{\sum_{i\in g(k)}x^{BAU}_i}\,\frac{e_j}{\sum_{i\in\mathcal F}e_i}\ \ (g(k)\in\mathcal R_c), \label{eq:resEplus}
\end{align}
with $\mathcal F$ the set of domestic final-demand columns. Here $G_c$ is the 2030 BAU final demand for gas, steam and air conditioning and $\mathcal R_c$ the set of receiving groups (wind and solar PV in Latvia; wind, solar PV and hydropower in Estonia and Lithuania, as in the thesis' Table~4). Two bases for $G_c$ are used: the GTAP12-Power table (the default of the revised model) and the thesis' Table~C3 (385, 723 and 862 million USD). Section~6.1 and Appendix~E report both.

\paragraph{The 2030 baseline.} The BAU table grows every sector's output by the cumulative factor $g_j$ of Table~C1 and re-balances the technical coefficients with RAS (Eq.~\ref{eq:ras}), so that $x^{2030}_j=g_jx^{2022}_j$. The capital stock does not enter the construction of the BAU: output growth is exogenous. Appendix~E documents the thesis-style alternative in which final demand grows by $g_j$ with fixed coefficients and $\mathbf x=(\mathbf I-\mathbf A)^{-1}\mathbf y$.

\subsubsection{Environmental extension}\label{sec:m_env}
The environmental extension quantifies greenhouse-gas emissions in CO$_2$-equivalents (AR5 global warming potentials, 100 years) by producing sector for 2022 and projects them to 2030; Eq.~(4) of the baseline methodology then gives the emissions induced by a vector of final demand. The data and steps are as follows.

\paragraph{Sectoral emissions.} For all sectors other than electricity and gas/steam, the emissions $E_j$ (tonnes CO$_2$e) are the OECD Air Emissions Accounts (AEA) by activity \citep{OECDAEA2025}, the source used by the thesis for every sector. The AEA workbook follows the residence principle and groups some activities; grouped satellite sectors are split to the input-output classification with output shares. The sector D35 is taken from the same accounts in total, $E_{D35}$, and split below.

\paragraph{Splitting D35.} The emissions of D35 are allocated to the eleven generating activities and to GDT with JRC-IDEES-2023 \citep{Rozsai2025} and the GTAP emission records, in three steps. (i) \emph{Electricity versus heat.} The CO$_2$ of electricity-only plants and of combined heat and power (JRC EmissionBalance, \texttt{TI\_EHG\_E\_E} and \texttt{TI\_EHG\_CHP\_E}) is assigned wholly to electricity; the CO$_2$ of heat-only plants (\texttt{TI\_EHG\_H\_E}) is assigned to GDT. In the heat-split variant the CHP heat share $s^{CHP}_f$ (defined with Eq.~\eqref{eq:heatshare}) is moved from the thermal activities to HEAT as well. Biogenic CO$_2$ (renewable and biofuel category RA000) is excluded; non-renewable waste remains in the group `other'. (ii) \emph{Fuel groups.} The JRC fuel-specific fossil CO$_2$ gives the shares $\varphi_g$ of the groups coal, gas, oil and other in the electricity emissions. (iii) \emph{Base versus peak.} Inside a group the GTAP activity output weights separate base-load from peak-load activities (gas, oil, hydro). The emissions of generating activity $k$ in group $g$ are then
\begin{align}
E_k=E^{el}_{D35}\;\varphi_{g(k)}\;\frac{x_k\,r_k}{\sum_{j\in g(k)}x_j\,r_j}, \label{eq:d35alloc}
\end{align}
where $E^{el}_{D35}$ are the D35 emissions assigned to electricity, $x_k$ the output of activity $k$ and $r_k$ its relative emission intensity (the GTAP MDF/MMF-based weights); this is Eq.~(3) of the baseline methodology with the JRC group shares added. Non-CO$_2$ gases (CH$_4$, N$_2$O) of the activities are allocated with the GTAP \texttt{EMI\_IO} records, converted with the country-specific AR5 global warming potentials; they are small in the energy sector. Zero-output activities and wind, solar PV and hydropower have no combustion emissions. The resulting 2022 emissions by generating activity are reported in Table~B1.

\paragraph{Emission intensities and projection.} The emission intensity of sector $j$ is $e_j=E_j/x_j$ (Mt CO$_2$e per million USD) and is held constant between 2022 and 2030, so that each sector's emissions grow with its output (Eq.~4 of the baseline),
\begin{align}
\mathbf g=\hat{\mathbf e}\,(\mathbf I-\mathbf A)^{-1}\mathbf y,\qquad E^{dir}=\mathbf e'\mathbf y,\qquad E^{ind}=\mathbf 1'\mathbf g-E^{dir}, \label{eq:emis}
\end{align}
with the direct component generated by the sector that supplies the final demand and the indirect component embodied in its supply chain \citep{MillerBlair2009}. The technical coefficients of the non-electricity sectors do not change across the scenarios, so supply-chain emissions respond only through the electricity inputs. The assumption of constant intensities means that the model cannot represent energy-efficiency gains or fuel switching outside electricity, which is one of the limitations in Section~10.

\subsubsection{Electricity prices: weighted tariff shocks, price forecast and bootstrap sensitivity}\label{sec:m_price}
The tariff scenarios P1--P4 and the Leontief price model of the baseline methodology (Eqs.~(7)--(8)) are unchanged. Three additions make the price analysis less dependent on the baseline tariff.

\paragraph{Weighted tariff shocks on three bases.} With the technology shocks $\Delta p_k$ of Table~C5 (hydropower is never shocked), the weighted shock on the household tariff is
\begin{align}
\Delta T_s=\sum_{k}w_k\,\Delta p_k,\qquad w_k=\frac{x_k}{\sum_{j\in\mathcal K}x_j}, \label{eq:wtshock}
\end{align}
where, in the thesis, $w_k$ are the four group shares of Table~4 (P1 with the BAU shares and P2--P4 with the RES-E shares), and in the revised analysis $w_k$ are the output shares of each of the eleven activities under the scenario's final demand (P1: BAU table; P2--P4: RES-E table). The household bill, the extra annual cost and the subsidy requirement follow thesis Eq.~(61)--(64):
\begin{align}
T_s=T_0\,(1+\Delta T_s),\qquad \Delta E_s=(T_s-T_0)\,Q_h,\qquad \mathrm{Sub}_s=\max(\Delta E_s,0)\,\mathrm{HH}_{pov}\times10^{-6}, \label{eq:monetary}
\end{align}
where $T_0$ is the baseline tariff (EUR/kWh), $Q_h$ the annual household electricity consumption (kWh) and $\mathrm{HH}_{pov}$ the number of households at risk of poverty (Table~B5). Three bases are compared: (a)~the thesis' weighted shocks of Table~C6 with the thesis' trend tariff, (b)~the generation-weighted shocks of Eq.~(\ref{eq:wtshock}) with the thesis tariff, and (c)~the generation-weighted shocks with the own-projected 2030 tariff below.

\paragraph{Price projection.} The thesis projects the 2030 tariff with a linear trend through the annual Eurostat averages of 2015--2025 for the household band DC (2\,500--4\,999 kWh, all taxes and levies), excluding the crisis years 2022--2023 \citep{EurostatPrices}. The revised analysis models the logarithm of the semi-annual price series, $y_t=\ln P_t$ (2007S2--2026S1, 38 observations), as an ARIMA$(p,d,q)$ process with a crisis dummy \citep{BoxJenkins1976},
\begin{align}
\phi(L)\,\Delta^{d}\!\left(y_t-\mathbf x_t'\boldsymbol\beta\right)=c+\theta(L)\,\varepsilon_t,\qquad \phi(L)=1-\sum_{i=1}^{p}\phi_iL^i,\quad \theta(L)=1+\sum_{j=1}^{q}\theta_jL^j, \label{eq:arima}
\end{align}
where $\mathbf x_t$ is the dummy for the 2022--2023 price crisis (zero in the forecast period). The orders are chosen by the Bayesian information criterion \citep{Schwarz1978} over $p,q\le2$, with $d$ from an augmented Dickey--Fuller test \citep{DickeyFuller1979} unless fixed, in the spirit of the automatic forecasting of \citet{HyndmanKhandakar2008},
\begin{align}
\mathrm{BIC}(p,q)=n\ln\hat\sigma^2+(p+q+k+1)\ln n. \label{eq:bic}
\end{align}
Parameters are estimated by conditional sum of squares with the covariance $\hat\sigma^2(J'J)^{-1}$ from the Jacobian of the residuals (Gauss--Newton; \citealp{DavidsonMacKinnon2004}). The selected model is a driftless random walk in $\ln P$ for all three countries (Section~7.4). As an alternative series, the Eurostat HICP electricity index (CP0451, monthly, 2017--2025) is fitted in the same way and converted to EUR/kWh by anchoring the last full-year mean of the index to the observed mean price; the semi-annual series is the one that enters the results because it is the level used in the monetary block. Day-ahead wholesale prices, gas (TTF) and carbon (EUA) prices and hydro availability are supported as exogenous regressors by the code \citep{Weron2014} but were not used in the reported runs.

\paragraph{Wild bootstrap.} The predictive distribution of the 2030 price is obtained with a self-coded wild bootstrap rather than the normal approximation, because the residuals are heteroskedastic during the crisis \citep{Liu1988,Wu1986,Mammen1993,GoncalvesKilian2004,Pascual2004,Thombs1990}. The bootstrap data-generating process rebuilds $y^{*}$ recursively from the estimated parameters with innovations
\begin{align}
\varepsilon^{*}_t=s\,\hat\varepsilon_t\,v_t,\qquad s=\sqrt{\frac{n}{n-k}},\qquad \Pr(v_t=1)=\Pr(v_t=-1)=\tfrac12, \label{eq:wild}
\end{align}
with $v_t$ independent Rademacher draws ($\mathrm E\,v=0$, $\mathrm E\,v^2=1$; Mammen weights are also implemented), the model is re-estimated on each of $B=999$ bootstrap samples, and each replicate is projected to 2030 with future innovations drawn from the rescaled residuals times $v$. The mean $\bar P_{2030}$ and standard deviation $\hat\sigma$ of the annual 2030 price are computed across the replicates; the 5--95\% percentiles are reported alongside.

\paragraph{Price sensitivity.} A deviation of $k$ standard deviations ($k=\pm1,\pm2,\pm3$) from the projected mean is imposed as a uniform price change on every generating technology of the price model,
\begin{align}
\delta_k=\frac{k\hat\sigma}{\bar P_{2030}},\qquad \Delta HPI(k)=m\,\delta_k,\qquad \Delta\mathrm{Bill}(k)=\bar P_{2030}\,\delta_k\,Q_h, \label{eq:sdband}
\end{align}
where $m=\Delta HPI/\delta$ is the household-price-index multiplier from the Leontief price model. Because the price model is linear, $m$ does not depend on $k$. The normal approximation implies negative prices at $k=-3$ in Latvia and Lithuania; percentile bands should be used for the downside.

\subsubsection{Capital stock and capital sufficiency}\label{sec:m_cap}
\paragraph{Where the Penn World Table capital growth rate is used.} The capital stock enters the analysis in one place only: the capital-sufficiency sensitivity of Section~8.2. The BAU and all quantity and price scenarios of Sections~6 and~7 grow output with the exogenous factors of Table~C1 and do not depend on the capital stock. The capital growth factor $\kappa$ estimated from the Penn World Table is also used, as a diagnostic, in the Lithuanian robustness check of Appendix~E, where the growth of electricity final demand in a thesis-style BAU is replaced by $\kappa$.

\paragraph{Projection.} Capital is taken from the Penn World Table 11.0 \citep{Feenstra2015}: the capital stock at constant national prices (\texttt{rnna}), real GDP (\texttt{rgdpna}), the average depreciation rate (\texttt{delta}) and the labour share (\texttt{labsh}), 1995--2023. Three projection models are compared: a perpetual-inventory model (PIM, \citealp{Berlemann2014,Kamps2006}, the capital block of the production-function method of the European Commission, \citealp{Havik2014}), a constant capital--output ratio and a log-linear trend. For the PIM,
\begin{align}
K_{t+1}=(1-\delta)\,K_t+i\,Y_t,\qquad Y_t=Y_{2022}(1+g_Y)^{t-2022},\qquad \hat\delta=\frac{\sum_t(I_t-\Delta K_t)K_t}{\sum_tK_t^{2}},\quad i=\overline{(I/Y)}, \label{eq:pim}
\end{align}
where investment is implied by the accounting identity $I_t=K_{t+1}-(1-\delta_t)K_t$ and $\hat\delta$ and $i$ are estimated on the most recent eight years. The growth rate $g_Y$ of GDP is the aggregate output growth of the BAU table. The models are compared by the mean absolute percentage error in a rolling-origin pseudo-out-of-sample design with horizons of three and five years,
\begin{align}
\mathrm{MAPE}_m=\frac{1}{|\mathcal O||\mathcal H|}\sum_{o\in\mathcal O}\sum_{h\in\mathcal H}\left|\frac{\hat K^{m}_{o+h}-K_{o+h}}{K_{o+h}}\right|, \label{eq:mape}
\end{align}
and the model with the lowest error is used (the PIM in all three countries). Because the Penn World Table builds its capital stock with a perpetual-inventory method, the PIM has an advantage by construction. The capital growth factor is $\kappa=K_{2030}/K_{2022}$.

\paragraph{Capital sufficiency.} BAU output growth $g_Y$ requires capital to grow at least as fast. If $\kappa<g_Y$, a Cobb--Douglas technology transmits the shortfall to output with the output elasticity of capital $\alpha$ \citep{Caselli2005}, estimated as one minus the average labour share of the last ten years, $\alpha=1-\overline{labsh}$:
\begin{align}
\phi=\min\left\{1,\left(\frac{\kappa}{g_Y}\right)^{\alpha}\right\},\qquad x^{cap}_j=\phi\,x^{BAU}_j,\qquad \Delta x=\phi-1. \label{eq:capfactor}
\end{align}
The sensitivity is one-sided: surplus capital ($\kappa>g_Y$) does not raise output above BAU.

\subsubsection{Resource adequacy and the inoperability model}\label{sec:m_adeq}
Reliability is assessed with a sequential Monte Carlo method of the type used in the Probabilistic Resource Adequacy Suite (PRAS, \citealp{PRAS}) and in the ENTSO-E European Resource Adequacy Assessment \citep{ERAA}, following the reliability-evaluation methods of \citet{BillintonAllan1996}.

\paragraph{PRAS-type engine.} Every dispatchable unit is a two-state Markov chain (available/forced out) with failure rate $\lambda$ and repair rate $\mu=1/\mathrm{MTTR}$, so that the forced-outage rate is $\mathrm{FOR}=\lambda/(\lambda+\mu)$. Variable resources and demand are drawn from the same historical weather year to preserve their correlation. An hour is a loss-of-load hour when available capacity $C_{s,t}$ is smaller than demand $L_{s,t}$ in the single-region (copper-plate) system of a country:
\begin{align}
\mathrm{LOLE}=\frac{1}{S}\sum_{s=1}^{S}\sum_{t=1}^{8760}\mathbf 1\{C_{s,t}<L_{s,t}\},\qquad \mathrm{EUE}=\frac{1}{S}\sum_{s=1}^{S}\sum_{t=1}^{8760}\max\{L_{s,t}-C_{s,t},0\},\qquad \varepsilon=\frac{\mathrm{EUE}}{\sum_tL_t}. \label{eq:lole}
\end{align}
The engine is an independent Python implementation (\texttt{adequacy.py}) because PRAS itself (Julia) and its system data could not be run in the build environment; storage, line outages and multi-region network flows are not implemented. \emph{The results of Section~8.1 do not use the Monte Carlo engine}, because hourly system data (capacities, forced-outage rates, profiles) for the three countries were not available. They use published capacity shortfalls and the reliability standards as parameters, below.

\paragraph{Published shortfalls.} The reliability standards are a capacity margin of 10\% for Estonia (equivalent to a loss-of-load expectation of 9 hours per year, the standard recommended by Elering) and loss-of-load expectations of 3 and 8 hours per year for Latvia and Lithuania. The capacity inadequacy $S_c$ (MW) is the firm capacity missing to meet the standard, taken from the transmission system operators and ENTSO-E (Elering, AST, Litgrid/Artelys, ERAA). Assuming that the shortfall is constant in the loss-of-load hours, the unserved-energy share is
\begin{align}
\varepsilon_c=\frac{\mathrm{LOLE}_c\,S_c}{8760\,\bar L_c},\qquad \bar L_c=\frac{\text{generation}+\text{imports}-\text{exports}}{8760}, \label{eq:epsilon}
\end{align}
with $\bar L_c$ the average load of the 2022 electricity balance. Three cases are used: \emph{baseline} (Estonia: Elering's 2030 market-only gap of 549 MW; Latvia: none, because the ERAA loss of load of 0.3 h/yr in 2035 is inside the 3 h standard; Lithuania: 0.4 GW of remedial capacity in the Litgrid central scenario), \emph{stress} (Estonia: the 2035 gap of 1\,124 MW; Latvia: the 617 MW deficit of AST's EU2030 scenario; Lithuania: 0.8 GW with short HVDC outages) and \emph{severe}. Only Lithuania has a published severe study (2.6 GW with long HVDC outages). For Estonia and Latvia no severe study exists, so the severe case is \emph{constructed} as the stress deficit plus the capacity that the Elering Baltic Sea region adequacy webinar (2025) flags as at risk: in Estonia the 236 MW of ancillary-service-capable plants procured for 2027--2030 does not arrive (1\,360 MW), and in Latvia the Riga CHP-2 plant (884 MW), which `could have some constraints' from September 2028, is lost entirely (1\,501 MW). These two severe values are scenario assumptions, not published figures.

\paragraph{Inoperability input-output model.} The unserved energy is mapped to economic output with the demand-reduction inoperability model of \citet{HaimesJiang2001} and \citet{Santos2004}. Let $\mathbf x$ be the 2030 BAU output, $\mathbf A$ the domestic coefficient matrix and $\mathbf A^{*}=\hat{\mathbf x}^{-1}\mathbf A\hat{\mathbf x}$ the interdependence matrix. The inoperability of each sector $q_i$ (the fractional loss of output) is
\begin{gather}
\mathbf q=(\mathbf I-\mathbf A^{*})^{-1}\mathbf c^{*},\qquad c^{*}_i=\begin{cases}\varepsilon_c& i\in\mathcal K\cup\{TnD\}\\ 0&\text{otherwise,}\end{cases}\notag\\ \Delta x_i=q_ix_i,\quad \Delta\mathrm{GDP}=\sum_i\frac{V_i}{x_i}\,q_ix_i, \label{eq:inop}
\end{gather}
where the perturbation $\mathbf c^{*}$ is the unserved-energy share applied to the generating activities and T\&D. A demand-side alternative cuts the electricity final demand by $\varepsilon_c$ and propagates it with $(\mathbf I-\mathbf A)^{-1}$; it omits the loss carried through the supply chains of the electricity sectors and is reported for comparison.

\subsubsection{Employment}\label{sec:m_emp}
Employment follows thesis Eq.~(66): the direct coefficient $\ell_j=\mathrm{emp}^{2022}_j/x^{2022}_j$ (thousand jobs per million USD) is computed from OECD Trade in Employment (TiM) 2025 data \citep{OECDTiM2025} matched to the input-output sectors, and employment is $\mathbf\ell'\,(\mathbf I-\mathbf A)^{-1}\mathbf y$. The TiM code D35 is shared among all electricity activities in proportion to their 2022 output, so they have the same jobs-per-output coefficient.

\subsubsection{Data sources}\label{sec:m_data}
The data added to the baseline are: the GTAP 12 Power Data Base for cost structures, output and import values by technology \citep{Chepeliev2023}, the GTAP Data Base for the sectoral concordance \citep{Aguiar2022}, the OECD Air Emissions Accounts and the OECD Trade in Employment database \citep{OECDAEA2025,OECDTiM2025}, JRC-IDEES-2023 for electricity and heat emissions and, for the heat split, JRC-IDEES 2022 electricity, CHP-heat and heat-only generation and the fuel CO$_2$ of electricity-only, CHP and heat-only plants by fuel \citep{Rozsai2025}, the heat and electricity prices of the thesis' Appendix~1, Eurostat household electricity prices (nrg\_pc\_204) and the HICP electricity index for the price projection \citep{EurostatPrices,EurostatHICP}, the Penn World Table 11.0 for the capital stock and labour share \citep{Feenstra2015}, and, for the imported equipment of new wind and solar capacity, the installed costs of IRENA (Renewable power generation costs in 2024), the JRC wind report and WindEurope, UN Comtrade imports of PV modules, cells and converters (HS 854143, 854142, 850440) of 2022--24, and EXIOBASE~3 (2024) as a cross-check of the import coefficients; the import shares of the equipment are assumptions informed by these data (Appendix~E); they enter the 2022 table before the projection (low, central and high cases) or, in the default tables, as a scenario-stage sensitivity, and the adequacy assessments of Elering \citep{Elering2025}, AST \citep{AST2025}, Litgrid and Artelys \citep{Litgrid} and ENTSO-E \citep{ERAA}.

\subsubsection{Forecast uncertainty and sensitivity cases}\label{sec:m_unc}
Three kinds of uncertainty are reported separately. (i)~\emph{Statistical forecast uncertainty}: the 2030 electricity exports and the 2030 household price are projected with seasonally adjusted ARIMA/ETS models selected by rolling-origin backtests, with confidence intervals from a heteroskedasticity-robust (HC3) wild bootstrap that re-estimates the model in every replicate \citep{DavidsonFlachaire2008,Pascual2004,GoncalvesKilian2004}; the top three backtest models are combined with equal weights \citep{StockWatson2004,Timmermann2006,Makridakis2020} (Appendix~D). The scenario model is run at the 10th and 90th percentile of the export forecast, and the price percentiles are carried through the price scenarios. (ii)~\emph{Demand and export growth}: the central case uses the estimated export path; alternative cases let exports grow with national final demand, with exports of goods and services, stay at their 2022 level, or let final demand and exports grow at the thesis rates. (iii)~\emph{Structural choices}: the quantity basis of the NECP mix, the cost structure of the generating technologies and the treatment of imported inputs in the price model. In the price model (Eq.~7--8) the coefficient matrix contains domestic and imported purchases of each product, imported inputs being priced like the domestic product, as in the thesis' total (TTL) supply rows, so that a change in the electricity price is passed on through imported inputs too; the alternative, imports at a fixed price, is reported as a case. The intervals combine statistical and scenario uncertainty and are shown side by side and not added up, following the practice of reporting scenario ranges separately from probabilistic intervals in the energy-modelling literature. Results are in Section~\ref{sec:ranges} and Appendix~F.
"""

METH_EXT += r"""
\subsubsection{Changes relative to the thesis}\label{sec:m_diff}
\paragraph{The NECP shocks act on generation, not on final demand.} The NECP targets are shares of the electricity \emph{generated} by each technology. In the thesis the RES-E shares $\sigma_g$ were imposed on the final demand for electricity only. Let $y^{BAU}_k$ be the BAU final demand for the output of electricity activity $k$, $g(k)$ its technology group and $\mathbf y^{e}$ the domestic final demand for electricity. The thesis scenario replaces the final-demand vector by
\begin{align}
y^{th}_k=\sigma_{g(k)}\,\frac{x^{BAU}_k}{\sum_{h\in g(k)}x^{BAU}_h}\sum_{j}y^{e}_j,\qquad \mathbf A^{th}=\mathbf A^{BAU},\qquad \mathbf x^{th}=(\mathbf I-\mathbf A^{th})^{-1}\mathbf y^{th}, \label{eq:thesisbasis}
\end{align}
so that only the electricity bought by households, government and investment is re-mixed, while the electricity bought by industries, by transmission and distribution and by exports remains at the BAU supplier mix. If $\varphi_c$ is the share of domestic final demand in the electricity purchases of country $c$ ($\varphi_c\approx 20$, 16 and 26\% for Estonia, Latvia and Lithuania in the 2030 BAU tables), the generation share that results from Eq.~\ref{eq:thesisbasis} is approximately
\begin{align}
s^{th}_{g}\approx (1-\varphi_c)\,s^{BAU}_{g}+\varphi_c\,\sigma_g, \label{eq:implied}
\end{align}
so that the RES-E scenario of the thesis does not attain the share it is named for: the Estonian wind share, for instance, is about 22\% under Eq.~\ref{eq:implied} and not the 73\% of the NECP. The scenario therefore understates both the emission reduction and the effect on the rest of the economy. In the revised analysis the shares act on the purchases of every buyer (Eq.~\ref{eq:resE}): the technical coefficients $\mathbf A^{RES}$ re-mix the electricity input of every column, including industries, transmission and distribution, and exports, so that the generation of each technology equals the NECP share by construction. The projection of electricity demand to 2030 is unchanged, and output is endogenous: the output that the generating sectors have to supply is the result of the model and is tested against the capacity and generation of the JRC database in Table~\ref{tab:required}. The thesis variant is retained as option \texttt{--necp\_basis demand} and reported as case \texttt{demandbasis} (Table~\ref{tab:cases}).

\paragraph{The 2030 baseline.} The thesis projected the 2030 economy by growing final demand with the factors of Table~C1 and re-computing output with fixed coefficients ($\mathbf x=(\mathbf I-\mathbf A)^{-1}\mathbf y$). The revised BAU grows sector output with the same factors and re-balances the table with the RAS procedure, which keeps the coefficients of the GTAP-based table consistent with the projected output. The answer to the question of how much output the demand growth requires is therefore taken from the BAU (Table~C1 and the required generation), and the answer to the question of whether the NECP shares can be met comes from comparing the generation implied by the RES-E scenario with the capacity of the JRC database. The thesis-style growth is kept as case \texttt{thesis} (generation basis with final-demand growth) and as the BAU variants B--D of Appendix~E.

\begin{table}[!htbp]\centering\scriptsize
\caption{Main differences between the thesis and the revised analysis}\label{tab:diffs}
\begin{tabular}{p{2.6cm}p{4.4cm}p{5.2cm}p{1.6cm}}
\toprule
Element & Thesis & Revised analysis & Section\\
\midrule
NECP shares applied to & final demand for electricity only (Eq.~\ref{eq:thesisbasis}) & generation of every buyer (Eq.~\ref{eq:resE}) & \ref{sec:m_diff}\\
Hydropower & kept at BAU share & minimum of BAU and NECP share & \ref{sec:base}\\
2030 BAU & final demand grown, fixed coefficients & sector output grown, RAS re-balancing & \ref{sec:m_diff}\\
Electricity growth, exports & demand growth only & growth with output, exports in the balance & \ref{sec:base}\\
Cost structures & aggregated D35 shares for all technologies & GTAP12-Power input structure by activity & \ref{sec:m_disagg}\\
Technology imports & aggregated sector import share & technology-specific import coefficients & \ref{sec:m_disagg}\\
Transmission, gas/steam, heat & aggregated & separate activities & \ref{sec:m_disagg}\\
Emission data & thesis emission factors & fuel-based coefficients by activity & \ref{sec:m_env}\\
RES-E+ & fixed transfers & share $\rho_c$ of gas, steam and air conditioning demand & \ref{sec:m_disagg}\\
Price model & four-group weights & generation weights, import rows included & \ref{sec:m_price}\\
Tariff projection & linear trend & ARIMA with bootstrap intervals & \ref{sec:m_price}\\
Feasibility & not tested & required generation against JRC capacity (Table~\ref{tab:required}) and adequacy & \ref{sec:m_adeq}\\
Ranges & single run & demand, price, structure and cost cases & \ref{sec:m_unc}\\
\bottomrule
\end{tabular}
\end{table}
"""
