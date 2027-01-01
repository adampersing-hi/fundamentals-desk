"""Turn SEC companyfacts JSON into annual figures, metrics and red-flag checks for the Analyzer.

Usage: python3 extract.py TICKER [TICKER ...]   (raw files must already be in raw/)
Writes out/<TICKER>.json and out/index.json
"""
import json, sys, os, datetime as dt

YEARS = 5  # fiscal years shown

# ---- concept -> ordered list of candidate tags (first one with a value for that year wins) ----
FLOW = {
    "revenue": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet",
                "RevenuesNetOfInterestExpense", "RevenueFromContractWithCustomerIncludingAssessedTax",
                "RegulatedAndUnregulatedOperatingRevenue", "OperatingLeaseLeaseIncome", "OperatingLeasesIncomeStatementLeaseRevenue"],
    "cogs": ["CostOfGoodsAndServicesSold", "CostOfRevenue", "CostOfGoodsSold"],
    "grossProfit": ["GrossProfit"],
    "opIncome": ["OperatingIncomeLoss"],
    "netIncome": ["NetIncomeLoss", "NetIncomeLossAvailableToCommonStockholdersBasic", "ProfitLoss"],
    "nciIncome": ["NetIncomeLossAttributableToNoncontrollingInterest"],
    "nii": ["InterestIncomeExpenseNet"],
    "nonii": ["NoninterestIncome"],
    "niiAfterProv": ["InterestIncomeExpenseAfterProvisionForLoanLoss"],
    # insurance measures
    "premiums": ["PremiumsEarnedNet"],
    "ble": ["BenefitsLossesAndExpenses"],
    "insLoss": ["PolicyholderBenefitsAndClaimsIncurredNet", "LiabilityForUnpaidClaimsAndClaimsAdjustmentExpenseIncurredClaims1"],
    "dacAmort": ["DeferredPolicyAcquisitionCostAmortizationExpense", "SupplementaryInsuranceInformationAmortizationOfDeferredPolicyAcquisitionCosts"],
    "otherUW": ["OtherUnderwritingExpense"],
    "gaExp": ["GeneralAndAdministrativeExpense"],
    # REIT measures
    "reGain": ["GainsLossesOnSalesOfInvestmentRealEstate", "GainLossOnSaleOfProperty", "GainLossOnDispositionOfAssets1",
               "GainLossOnDispositionOfAssets", "GainLossOnSaleOfPropertyPlantEquipment"],
    "reImpair": ["ImpairmentOfRealEstate"],
    # bank measures
    "nonintExp": ["NoninterestExpense"],
    "provision": ["ProvisionForLoanLeaseAndOtherLosses", "ProvisionForLoanLossesExpensed", "ProvisionForCreditLosses",
                  "FinancingReceivableExcludingAccruedInterestCreditLossExpenseReversal", "ProvisionForLoanAndLeaseLosses"],
    "ncoTag": ["FinancingReceivableExcludingAccruedInterestAllowanceForCreditLossWriteoffAfterRecovery",
               "FinancingReceivableAllowanceForCreditLossWriteoffAfterRecovery", "AllowanceForLoanAndLeaseLossesWriteOffsNet"],
    "writeoffs": ["FinancingReceivableExcludingAccruedInterestAllowanceForCreditLossWriteoff", "FinancingReceivableAllowanceForCreditLossesWriteOffs",
                  "AllowanceForLoanAndLeaseLossesWriteOffs"],
    "recoveries": ["FinancingReceivableExcludingAccruedInterestAllowanceForCreditLossRecovery", "FinancingReceivableAllowanceForCreditLossesRecovery",
                   "AllowanceForLoanAndLeaseLossRecoveryOfBadDebts"],
    "pretax": ["IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
               "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments"],
    "tax": ["IncomeTaxExpenseBenefit"],
    "pretaxDom": ["IncomeLossFromContinuingOperationsBeforeIncomeTaxesDomestic"],
    "pretaxFor": ["IncomeLossFromContinuingOperationsBeforeIncomeTaxesForeign"],
    "epsDiluted": ["EarningsPerShareDiluted", "EarningsPerShareBasicAndDiluted", "IncomeLossFromContinuingOperationsPerDilutedShare"],
    "epsBasic": ["EarningsPerShareBasic", "EarningsPerShareBasicAndDiluted"],
    "dilShares": ["WeightedAverageNumberOfDilutedSharesOutstanding"],
    "basicShares": ["WeightedAverageNumberOfSharesOutstandingBasic"],
    "ocf": ["NetCashProvidedByUsedInOperatingActivities", "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"],
    "capex": ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets", "PaymentsToAcquireMachineryAndEquipment",
              # oil and gas: drilling and development first, then the general oil and gas line, and only then
              # purchases of acreage or whole companies (Diamondback's $5.9B of acquisitions sat beside $3.5B of
              # drilling; SM Energy uses the general line for acquisitions, $2.1B in 2024 beside $1.3B of drilling)
              "PaymentsToExploreAndDevelopOilAndGasProperties", "PaymentsToAcquireOilAndGasPropertyAndEquipment",
              "PaymentsToAcquireOilAndGasProperty",
              # oil and gas producers report "other" equipment as a small extra next to their main drilling line,
              # so the oil and gas lines come first
              "PaymentsToAcquireOtherPropertyPlantAndEquipment", "PaymentsToAcquireOtherProductiveAssets",
              "PaymentsForConstructionInProcess", "PaymentsForCapitalImprovements",
              # last resorts when no standard payments tag is used: net productive-asset payments, then the
              # capital additions total from the segment note (accrual-based, very close to cash capex)
              "PaymentsForProceedsFromProductiveAssets", "SegmentExpenditureAdditionToLongLivedAssets"],
    "da": ["DepreciationDepletionAndAmortization", "DepreciationAndAmortization", "DepreciationAmortizationAndAccretionNet"],
    "dep": ["Depreciation"],
    "daCogs": ["CostOfGoodsAndServicesSoldDepreciationAndAmortization", "CostOfServicesDepreciationAndAmortization"],
    "amort": ["AmortizationOfIntangibleAssets"],
    "interest": ["InterestExpenseNonoperating", "InterestExpense", "InterestExpenseDebt", "InterestAndDebtExpense", "InterestPaidNet", "InterestPaid"],
    "divPaid": ["PaymentsOfDividendsCommonStock", "PaymentsOfDividends", "PaymentsOfOrdinaryDividends", "DividendsCommonStockCash", "DividendsCommonStock"],
    "divPerShare": ["CommonStockDividendsPerShareDeclared", "CommonStockDividendsPerShareCashPaid"],
    "excise": ["ExciseAndSalesTaxes"],
    "buyback": ["PaymentsForRepurchaseOfCommonStock"],
    "sbc": ["ShareBasedCompensation", "AllocatedShareBasedCompensationExpense"],
    "issuance": ["ProceedsFromIssuanceOfCommonStock", "ProceedsFromStockOptionsExercised"],
    "sga": ["SellingGeneralAndAdministrativeExpense"],
    "leaseCost": ["OperatingLeaseCost", "OperatingLeaseExpense", "LeaseCost"],
    # industry measures
    "rd": ["ResearchAndDevelopmentExpense", "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost"],
    "fuel": ["FuelCosts", "AircraftFuelCost"],
    "labor": ["LaborAndRelatedExpense"],
    "afudcEq": ["PublicUtilitiesAllowanceForFundsUsedDuringConstructionCapitalizedCostOfEquity",
                "AllowanceForFundsUsedDuringConstructionCapitalizedCostOfEquity"],
}
INSTANT = {
    "ppe": ["PropertyPlantAndEquipmentNet", "PropertyPlantAndEquipmentAndFinanceLeaseRightOfUseAssetAfterAccumulatedDepreciationAndAmortization"],
    "supplierFin": ["SupplierFinanceProgramObligation", "SupplierFinanceProgramObligationCurrent"],
    # bank measures
    "deposits": ["Deposits"],
    "loansGross": ["FinancingReceivableExcludingAccruedInterestBeforeAllowanceForCreditLoss", "LoansAndLeasesReceivableGrossCarryingAmount", "NotesReceivableGross"],
    "loansNet": ["FinancingReceivableExcludingAccruedInterestAfterAllowanceForCreditLoss", "LoansAndLeasesReceivableNetReportedAmount", "NotesReceivableNet"],
    "allowance": ["FinancingReceivableAllowanceForCreditLossExcludingAccruedInterest", "FinancingReceivableAllowanceForCreditLosses",
                  "LoansAndLeasesReceivableAllowance"],
    "cet1Ratio": ["CommonEquityTierOneCapitalRatio"],
    "cet1Cap": ["CommonEquityTierOneCapital"],
    "rwa": ["RiskWeightedAssets"],
    "tier1Ratio": ["TierOneRiskBasedCapitalToRiskWeightedAssets"],
    "assetsCur": ["AssetsCurrent"],
    "liabCur": ["LiabilitiesCurrent"],
    "cash": ["CashAndCashEquivalentsAtCarryingValue", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents", "Cash",
             "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalentsIncludingDisposalGroupAndDiscontinuedOperations"],
    "cashSti": ["CashCashEquivalentsAndShortTermInvestments"],
    "sti": ["ShortTermInvestments", "MarketableSecuritiesCurrent", "AvailableForSaleSecuritiesDebtSecuritiesCurrent",
            "DebtSecuritiesAvailableForSaleExcludingAccruedInterestCurrent", "AvailableForSaleSecuritiesDebtSecurities"],
    "ar": ["AccountsReceivableNetCurrent", "ReceivablesNetCurrent", "AccountsAndOtherReceivablesNetCurrent", "AccountsNotesAndLoansReceivableNetCurrent"],
    # retailers, distributors and defense contractors often use a narrower inventory tag as their total
    "inventory": ["InventoryNet", "RetailRelatedInventoryMerchandise", "InventoryFinishedGoodsNetOfReserves", "InventoryFinishedGoods",
                  "InventoryNetOfAllowancesCustomerAdvancesAndProgressBillings", "InventoryGross"],
    "ap": ["AccountsPayableCurrent", "AccountsPayableTradeCurrent", "AccountsPayableAndAccruedLiabilitiesCurrent"],
    "ltDebt": ["LongTermDebt", "LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities"],
    "ltDebtNon": ["LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations"],
    "ltDebtCur": ["LongTermDebtCurrent", "LongTermDebtAndCapitalLeaseObligationsCurrent"],
    "stDebt": ["NotesAndLoansPayable", "ShortTermBorrowings"],
    "debtTotal": ["DebtLongtermAndShorttermCombinedAmount", "NotesPayable"],
    "debtInstr": ["DebtInstrumentCarryingAmount"],
    "leaseLiab": ["OperatingLeaseLiability"],
    "leaseLiabNon": ["OperatingLeaseLiabilityNoncurrent"],
    "leaseLiabCur": ["OperatingLeaseLiabilityCurrent"],
    "leasePayNext": ["LesseeOperatingLeaseLiabilityPaymentsDueNextTwelveMonths"],
    "htmLoss": ["HeldToMaturitySecuritiesAccumulatedUnrecognizedHoldingLoss"],
    "afsLoss": ["AvailableForSaleDebtSecuritiesAccumulatedGrossUnrealizedLossBeforeTax"],
    "cp": ["CommercialPaper"],
    "convDebt": ["ConvertibleLongTermNotesPayable", "ConvertibleNotesPayable"],
    "convDebtCur": ["ConvertibleNotesPayableCurrent"],
    "seniorNotes": ["SeniorNotes"],
    "unsecDebt": ["UnsecuredDebt"],
    "secDebt": ["SecuredDebt"],
    "loansPay": ["LoansPayable"],
    "otherNotes": ["OtherNotesPayable"],
    "otherSt": ["OtherShortTermBorrowings"],
    "equity": ["StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],
    "equityTotal": ["StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],
    "goodwill": ["Goodwill"],
    "intang": ["IntangibleAssetsNetExcludingGoodwill"],
    "intangFinite": ["FiniteLivedIntangibleAssetsNet"],
    "intangIndef": ["IndefiniteLivedIntangibleAssetsExcludingGoodwill", "IndefiniteLivedTrademarks"],
    "assets": ["Assets"],
    "liabilities": ["Liabilities"],
    "liabEq": ["LiabilitiesAndStockholdersEquity"],
    "retained": ["RetainedEarningsAccumulatedDeficit"],
    # industry measures
    "rpo": ["RevenueRemainingPerformanceObligation"],
    "defRev": ["ContractWithCustomerLiability", "DeferredRevenue"],
    "defRevCur": ["ContractWithCustomerLiabilityCurrent", "DeferredRevenueCurrent"],
    "defRevNon": ["ContractWithCustomerLiabilityNoncurrent", "DeferredRevenueNoncurrent"],
    "claimsLiab": ["LiabilityForClaimsAndClaimsAdjustmentExpense"],
    "preferred": ["PreferredStockValue", "PreferredStockIncludingAdditionalPaidInCapitalNetOfDiscount", "PreferredStockValueOutstanding"],
}
# banks, brokers and insurers get bank-style handling; health insurers (6324) are analyzed as operating companies
FIN_SIC = lambda s: (6000 <= s <= 6411 and s != 6324)
REIT_SIC = lambda s: s == 6798
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "sp"))
from gics import industries as _gics_industries, group as _gics_group
GICS = _gics_industries()  # ticker -> (GICS sector, GICS industry), for the industry sections and checks
# companies that moved to a new SEC registrant (e.g. a holding-company reorganization): also read the old filer's history
# (list kept in sp/predecessors.json, which fetch.py also reads so the old registrations get downloaded)
PREDECESSORS = {k: v for k, v in json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "sp", "predecessors.json"))).items() if not k.startswith("_")}


def days(a, b):
    return (dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days


def shift(e, d):
    return (dt.date.fromisoformat(e) + dt.timedelta(days=d)).isoformat()


NON_ADDITIVE = {"dilShares", "basicShares"}
# concepts whose alternative tags mean the same thing, so a quarter may fall back to another tag
LARGEST = ("da", "revenue", "rd", "cogs", "capex", "ar", "divPaid")  # capex: see the 5% rule below
CAPEX_LAST = ("PaymentsForProceedsFromProductiveAssets", "SegmentExpenditureAdditionToLongLivedAssets")
TTM_FALLBACK_OK = {"revenue", "opIncome", "netIncome", "ocf", "capex", "da", "interest", "ltDebt", "debtTotal", "debtInstr", "leaseLiab", "leaseLiabNon", "leaseLiabCur", "leasePayNext", "leaseCost", "htmLoss", "afsLoss", "ltDebtNon", "ltDebtCur", "convDebt", "convDebtCur", "seniorNotes", "unsecDebt", "secDebt", "loansPay", "otherNotes",
                   "stDebt", "cp", "otherSt", "cash", "sti", "equity", "equityTotal", "assets", "liabilities", "liabEq"}  # weighted share counts can't be summed across periods


def collect(g, tag):
    """All 10-K/10-Q facts for a tag: durations {(start,end): val} and instants {end: val}, latest filing wins."""
    dur, inst = {}, {}
    if tag not in g:
        return dur, inst
    for unit, facts in g[tag]["units"].items():
        for f in facts:
            if not f.get("form", "").startswith(("10-K", "10-Q")):
                continue
            tgt, key = (dur, (f["start"], f["end"])) if "start" in f else (inst, f["end"])
            prev = tgt.get(key)
            # a full-year figure from a 10-K beats one from a 10-Q, whatever the filing dates: 10-Qs don't report full
            # years, so one there is a tagging slip (Comfort Systems' Q1 2026 10-Q tagged its quarter as all of 2025)
            yearly = "start" in f and (dt.date.fromisoformat(f["end"]) - dt.date.fromisoformat(f["start"])).days > 300
            k10 = f["form"].startswith("10-K")
            if prev is None:
                tgt[key] = (f["val"], f["filed"], k10)
            elif yearly and k10 != prev[2]:
                if k10:
                    tgt[key] = (f["val"], f["filed"], k10)
            elif f["filed"] > prev[1]:
                tgt[key] = (f["val"], f["filed"], k10)
    return {k: v[:2] for k, v in dur.items()}, {k: v[:2] for k, v in inst.items()}


class NoAnnual(Exception):
    """A company with no 10-K yet (a new spinoff or listing): left out until its first annual report."""


def build(ticker, cik, sub):
    d = json.load(open(f"raw/CIK{cik}.json"))
    g = {k: {"units": {u: list(fs) for u, fs in v["units"].items()}} for k, v in d["facts"].get("us-gaap", {}).items()}
    dei = {k: {"units": {u: list(fs) for u, fs in v["units"].items()}} for k, v in d["facts"].get("dei", {}).items()}
    # backup source: 10-Q/10-K filings the SEC's combined feed is missing, read from each filing's own XBRL file (supplement.py)
    backup = []
    if os.path.exists(f"raw/supp/CIK{cik}.json"):
        sj = json.load(open(f"raw/supp/CIK{cik}.json"))
        backup = sj.get("filings", [])
        for tax, tgt_all in (("us-gaap", g), ("dei", dei)):
            for k, v in sj["facts"].get(tax, {}).items():
                tgt = tgt_all.setdefault(k, {"units": {}})["units"]
                for u, fs in v["units"].items():
                    tgt.setdefault(u, []).extend(fs)
    for pc in PREDECESSORS.get(ticker, []):
        old = json.load(open(f"raw/CIK{pc}.json"))["facts"].get("us-gaap", {})
        for k, v in old.items():
            tgt = g.setdefault(k, {"units": {}})["units"]
            for u, fs in v["units"].items():
                tgt.setdefault(u, []).extend(fs)
    sic = int(sub.get("sic") or 0)
    fin = FIN_SIC(sic)
    reit = REIT_SIC(sic)
    C = {}
    def facts(t):
        if t not in C:
            C[t] = collect(g, t)
        return C[t]

    # fiscal-year ends: ~1-year durations of net income / revenue
    # only 10-K filings define fiscal years (some 10-Qs also report trailing-12-month figures)
    fy_all = set()
    for t in FLOW["netIncome"] + FLOW["revenue"]:
        for u in g.get(t, {}).get("units", {}).values():
            fy_all |= {f["end"] for f in u if f.get("form", "").startswith("10-K") and "start" in f and 350 <= days(f["start"], f["end"]) <= 380}
    fy_all = sorted(fy_all)
    # merge period ends a few days apart (same fiscal year reported with slightly different dates)
    merged = []
    for e in fy_all:
        if merged and days(merged[-1], e) < 300:
            merged[-1] = e
        else:
            merged.append(e)
    fy_all = merged
    if not fy_all:
        raise NoAnnual("no annual report (10-K) filed yet")

    def near(keys, target, tol):
        best = None
        for k in keys:
            dd = abs(days(k, target))
            if dd <= tol and (best is None or dd < best[0]):
                best = (dd, k)
        return best[1] if best else None

    def fy_start(end):
        prior = [e for e in fy_all if days(e, end) > 20]
        return shift(prior[-1], 1) if prior else None

    def annual(t, end):
        for (s_, e), vf in facts(t)[0].items():
            if abs(days(e, end)) <= 3 and 350 <= days(s_, e) <= 380:
                return vf
        return None

    def ytd(t, end):
        fs = fy_start(end)
        if fs is None:
            return None
        for (s_, e), vf in facts(t)[0].items():
            if abs(days(e, end)) <= 3 and abs(days(s_, fs)) <= 7:
                return vf
        return None

    def quarter(t, end):
        for (s_, e), vf in facts(t)[0].items():
            if abs(days(e, end)) <= 3 and 80 <= days(s_, e) <= 100:
                return vf
        return None

    def flow_mixed(concept, tags, end):
        """TTM where each component may come from a different tag of the same concept."""
        prior_fy = [e for e in fy_all if days(e, end) > 20]
        if not prior_fy:
            return None
        first = lambda fn, *a: next((r for r in (fn(t, *a) for t in tags) if r is not None), None)
        a = first(annual, prior_fy[-1]); y = first(ytd, end)
        pend = near({e for t in tags for (_, e) in facts(t)[0]}, shift(end, -364), 10)
        p = first(ytd, pend) if pend else None
        if None in (a, y, p):
            return None
        return (a[0] + y[0] - p[0], min(a[1], y[1], p[1]))

    def flow(concept, t, end, kind):
        if kind == "FY":
            return annual(t, end)
        if concept in NON_ADDITIVE:
            q = quarter(t, end)
            return q if q is not None else ytd(t, end)
        prior_fy = [e for e in fy_all if days(e, end) > 20]
        if not prior_fy:
            return None
        a, y = annual(t, prior_fy[-1]), ytd(t, end)
        pend = near([e for (_, e) in facts(t)[0]], shift(end, -364), 10)
        p = ytd(t, pend) if pend else None
        if None in (a, y, p):
            return None
        return (a[0] + y[0] - p[0], min(a[1], y[1], p[1]))

    def inst(t, end):
        k = near(facts(t)[1].keys(), end, 7)
        return facts(t)[1][k] if k else None

    # periods: last YEARS+1 fiscal years, plus TTM (and the TTM a year earlier, for growth) when a 10-Q is newer
    fy = fy_all[-(YEARS + 1):]
    q_ends = set()
    for t in FLOW["netIncome"] + FLOW["revenue"]:
        q_ends |= {e for (s_, e) in facts(t)[0] if days(s_, e) < 300}
    q_last = max(q_ends) if q_ends else None
    periods = [(e, "FY") for e in fy]
    prev = {fy[i]: fy[i - 1] for i in range(1, len(fy))}
    ttm = None
    if q_last and fy and days(fy[-1], q_last) > 30:
        ttm = q_last
        tprev = near(q_ends, shift(q_last, -364), 7)
        if tprev:
            periods.append((tprev, "TTM"))
            prev[ttm] = tprev
        periods.append((ttm, "TTM"))
    kind_of = dict(periods)
    ends = [e for e, _ in periods]

    raw, src, filed = {}, {}, {}
    for kind, table in (("flow", FLOW), ("inst", INSTANT)):
        for concept, tags in table.items():
            raw[concept], src[concept], filed[concept] = {}, {}, {}
            fy_tag = None
            for e, k in periods:
                # quarterly periods reuse the tag from the latest fiscal year, so definitions stay consistent
                cand = ([fy_tag] + ([t for t in tags if t != fy_tag] if concept in TTM_FALLBACK_OK else [])) if (k == "TTM" and fy_tag) else tags
                hits = []
                for t in cand:
                    vf = flow(concept, t, e, k) if kind == "flow" else inst(t, e)
                    if vf is not None:
                        hits.append((vf, t))
                        if concept not in LARGEST:
                            break
                if not hits and kind == "flow" and k == "TTM" and concept in TTM_FALLBACK_OK and concept not in NON_ADDITIVE:
                    vf = flow_mixed(concept, cand, e)
                    if vf is not None:
                        hits.append((vf, cand[0] + " (combined tags)"))
                if hits:
                    # D&A, R&D and cost of goods sold: companies tag partial amounts under some names (J&J tags only acquired
                    # R&D as R&D expense; Caterpillar tags a small line as CostOfGoodsAndServicesSold), so take the largest total
                    # capital spending (AEP, Entergy tag a small "productive assets" line next to the real total) and
                    # receivables (Duke tags a $16M line as accounts receivable): same rule; capex's last-resort tags only
                    # count when no main tag is reported
                    if concept == "revenue" and len(hits) > 1:
                        # a revenue figure that equals another plus the company's tagged excise taxes is gross of excise
                        # (Philip Morris, Altria, Brown-Forman): keep the net figure, as the companies report it
                        exf = flow("excise", "ExciseAndSalesTaxes", e, k)
                        ex = exf[0] if exf else None
                        if ex:
                            net = [h for h in hits if not any(abs(h[0][0] - o[0][0] - ex) < 0.01 * h[0][0] for o in hits if o is not h)]
                            hits = net or hits
                    if concept == "capex" and any(h[1] not in CAPEX_LAST for h in hits):
                        hits = [h for h in hits if h[1] not in CAPEX_LAST]
                    if concept == "revenue":
                        # companies tag revenue under several labels, and any of them can be the income statement's total
                        # or only part of it (NextEra's total is "regulated and unregulated operating revenue"; NetApp's
                        # "Revenues" is a part, its total is contract revenue; Con Edison's contract revenue is slightly
                        # above its total). Pick the figure that makes the statement add up: revenue − cost of sales =
                        # gross profit, or revenue − total costs = operating income. Failing that, a total label
                        # ("Revenues", or regulated and unregulated operating revenue), then the largest figure.
                        def fv(tag):
                            r = flow("x", tag, e, k)
                            return r[0] if r else None
                        gp_, op_, ce_ = fv("GrossProfit"), fv("OperatingIncomeLoss"), fv("CostsAndExpenses")
                        cg_ = next((x for x in (fv(tg) for tg in ("CostOfGoodsAndServicesSold", "CostOfRevenue", "CostOfGoodsSold")) if x), None)
                        vals = {h[0][0] for h in hits}
                        pick = None
                        if len(vals) > 1:
                            for want, cost in ((gp_, cg_), (op_, ce_)):
                                if want is not None and cost:
                                    fit = [h for h in hits if abs(h[0][0] - cost - want) <= 0.002 * h[0][0]]
                                    if fit:
                                        pick = fit[0]; break
                        sga_ = fv("SellingGeneralAndAdministrativeExpense")
                        if pick is None and len(vals) > 1 and op_ is not None and cg_ and sga_:
                            # no gross profit or total-costs line: revenue − cost of sales − overhead (− depreciation, when
                            # it's a separate line) should land just above operating income, with a small remainder for
                            # other operating items. Used only when the company tags its overhead (without it the costs are
                            # incomplete and a wrong figure can fit, as at Targa Resources) and exactly one figure fits
                            # within −1% to +2.5% of revenue (Republic Services tags $16.6B of revenue, a 0.8% remainder,
                            # and a $19.0B "Revenues" that is gross of intercompany sales, a 13.5% remainder)
                            oh_ = sga_ + (fv("ResearchAndDevelopmentExpense") or 0)
                            da_ = fv("DepreciationDepletionAndAmortization") or fv("DepreciationAndAmortization") or fv("DepreciationAmortizationAndAccretionNet")
                            for cost in ([cg_ + oh_ + da_, cg_ + oh_] if da_ else [cg_ + oh_]):
                                fit = [h for h in hits if -0.01 * h[0][0] <= h[0][0] - cost - op_ <= 0.025 * h[0][0]]
                                if len({h[0][0] for h in fit}) == 1:
                                    pick = fit[0]; break
                        if pick is None:
                            big = max(hits, key=lambda h: h[0][0])
                            # outside financials: regulator-ordered adjustments (Con Edison, NextEra) or hedging losses (Devon)
                            # can push contract revenue above the true total. At financial firms a smaller "Revenues" is a
                            # part (Ares); and a "total" far below the largest is a part anywhere (General Mills)
                            tot = [h for h in hits if h[1] in ("Revenues", "RegulatedAndUnregulatedOperatingRevenue") and h[0][0] >= 0.9 * big[0][0]] \
                                if GICS.get(ticker, ("", ""))[0] != "Financials" else []
                            pick = max(tot, key=lambda h: h[0][0]) if tot else big  # a "total" label far below the largest is a part (General Mills)
                        (val, fd), t = pick
                    elif concept == "divPaid":
                        # common dividends first, unless under 40% of another dividends tag: then it's a slice, not the
                        # year (Humana tagged one quarter, $90M, as 2021's common dividends; its total was $354M)
                        big = max(hits, key=lambda h: h[0][0])
                        (val, fd), t = big if hits[0][0][0] < 0.4 * big[0][0] else hits[0]
                    elif concept == "capex":
                        # keep the first-choice tag unless it is under 5% of another capex tag (a small side line, as at AEP
                        # and Entergy); a bigger tag can include acquisitions or leased equipment (PACCAR, Williams, SBA)
                        big = max(hits, key=lambda h: h[0][0])
                        # utilities report their main capital spending as construction expenditures: when that line is
                        # the largest, it is the total (AEP also tags a smaller "productive assets" line)
                        use_big = hits[0][0][0] < 0.05 * big[0][0] or big[1] == "PaymentsForConstructionInProcess"
                        (val, fd), t = big if use_big else hits[0]
                    else:
                        (val, fd), t = max(hits, key=lambda h: h[0][0]) if concept in LARGEST else hits[0]
                    raw[concept][e], src[concept][e], filed[concept][e] = val, t, fd
                if k == "FY" and e == fy[-1]:
                    fy_tag = src[concept].get(e)

    # a trailing-12-month figure built from a different tag than the annual one can pick up a minor line item
    # (Dow's capex picked up a small oil-and-gas line); drop it when it is far out of line with the latest year
    if ttm:
        for c in ("capex", "da", "interest", "ocf", "opIncome"):
            a, b = raw[c].get(ttm), raw[c].get(fy[-1])
            if a is not None and b and src[c].get(ttm) != src[c].get(fy[-1]) and not 0.3 <= a / b <= 3:
                raw[c][ttm] = None; src[c][ttm] = None

    if ttm and raw["revenue"].get(ttm) is None and raw["netIncome"].get(ttm) is None:
        periods = [(e, k) for e, k in periods if k != "TTM"]
        ends = [e for e, _ in periods]
        prev.pop(ttm, None)
        ttm = None

    # net income must exclude minority (noncontrolling) owners' share; ProfitLoss includes it
    for e, _ in periods:
        if src["netIncome"].get(e) == "ProfitLoss" and raw["nciIncome"].get(e) is not None:
            raw["netIncome"][e] -= raw["nciIncome"][e]
            src["netIncome"][e] = "ProfitLoss − NetIncomeLossAttributableToNoncontrollingInterest"

    # dividends paid are an outflow; a few companies (Crown Castle) tag them as negative numbers
    for e in list(raw["divPaid"]):
        if raw["divPaid"][e] is not None:
            raw["divPaid"][e] = abs(raw["divPaid"][e])

    # banks: revenue is net interest income + noninterest income. Many banks tag only their fee revenue
    # (RevenueFromContractWithCustomer...) or nothing, so build total net revenue when that is larger
    if fin:
        for e, _ in periods:
            ni_, nn = raw["nii"].get(e), raw["nonii"].get(e)
            if ni_ is not None and nn is not None and ni_ + nn > (raw["revenue"].get(e) or 0) * 1.2:
                raw["revenue"][e] = ni_ + nn
                src["revenue"][e] = "InterestIncomeExpenseNet + NoninterestIncome"

    # --- share-count fixes ---
    # 1) scale: some filers tag share counts in millions; infer the true count from net income / EPS
    for e, _ in periods:
        ni, eps, sh = raw["netIncome"].get(e), raw["epsDiluted"].get(e), raw["dilShares"].get(e)
        if ni and eps and sh and abs(eps) > 0.01:
            ratio = abs(ni / eps) / sh
            if ratio > 100:
                f = 10 ** round(__import__("math").log10(ratio))
                for c in ("dilShares", "basicShares"):
                    if raw[c].get(e) is not None:
                        raw[c][e] *= f
    def v(c, e):
        return raw.get(c, {}).get(e)

    # 1b) diluted and basic share counts more than 3x apart can't both be right (diluted is never far from basic): keep the
    # one that fits net income ÷ diluted EPS; if neither does, use basic (Rocket's diluted count was filed ten times too big)
    for e in ends:
        d_, b_ = raw["dilShares"].get(e), raw["basicShares"].get(e)
        if d_ and b_ and (d_ > 3 * b_ or d_ < b_ / 3):
            ni_, ep_ = raw["netIncome"].get(e), raw["epsDiluted"].get(e)
            imp = abs(ni_ / ep_) if ni_ and ep_ and abs(ep_) > 0.01 else None
            if imp and abs(imp / d_ - 1) < 0.15:
                raw["basicShares"][e] = None; src["basicShares"][e] = None
                if raw["epsBasic"].get(e) is not None and ep_ and abs(raw["epsBasic"][e] / ep_) > 2:
                    raw["epsBasic"][e] = None; src["epsBasic"][e] = None
            else:
                raw["dilShares"][e] = b_; src["dilShares"][e] = "Basic weighted shares (the diluted count filed is out of line)"

    # 2) stock splits. Later filings restate earlier years to post-split shares, so a series often mixes restated and
    # unrestated values. A split is found where the data shows it: between neighbouring periods (by date), basic shares
    # jump by the split ratio, or diluted shares and the share count implied by net income ÷ diluted EPS both do. Ratios
    # come from the SEC split tag (any ratio, and products of two for back-to-back splits) or, untagged, a large round ratio
    # (10-for-1 or more; or a common ratio such as 1-for-5 when diluted and implied shares both match within 5%).
    # Each jump dates the split by filing: after the filing of the last old-basis value and by the filing of the first
    # new-basis value. Jumps whose windows overlap are one split (Amcor's 1-for-5 shows at two boundaries), and every value
    # filed before the window is restated once. The split tag's own date isn't used: it is often a report date.
    sd, si = facts("StockholdersEquityNoteStockSplitConversionRatio1")
    tagged = {round(val, 4) for val, fd in [vf for vf in sd.values()] + list(si.values()) if val and val > 0 and val != 1}
    ROUND = [10, 15, 20, 25, 30, 40, 50]
    combos = {round(a * b, 4) for a in tagged for b in tagged}
    tagged = {r for r in tagged | combos if 1 / 60 <= r <= 60}  # split-sized ratios only (no exchange ratios like 0.005)
    cands = [(r, True) for r in sorted(tagged)] + [(n, False) for n in ROUND] + [(1 / n, False) for n in ROUND]
    COMMON = [2, 3, 4, 5, 1.5, 0.5, 1 / 3, 0.25, 0.2, 2 / 3]

    def restated(k):
        """True when some period's share count was filed twice, before and after a restatement, differing by ratio k."""
        for tag in ("WeightedAverageNumberOfDilutedSharesOutstanding", "WeightedAverageNumberOfSharesOutstandingBasic"):
            groups = {}
            for u in g.get(tag, {}).get("units", {}).values():
                for f_ in u:
                    if f_.get("val"):
                        groups.setdefault((f_.get("start"), f_["end"]), []).append((f_["filed"], f_["val"]))
            for rows in groups.values():
                rows.sort()
                for (f0, v0), (f1, v1) in zip(rows, rows[1:]):
                    if abs((v1 / v0) / k - 1) < 0.05:
                        return True
        return False
    fdate = lambda x: filed["dilShares"].get(x) or filed["basicShares"].get(x) or filed["epsDiluted"].get(x)
    order = sorted(ends)
    events = []  # [ratio, last old-basis filing, first new-basis filing, period where it shows]
    for i in range(len(order) - 1, 0, -1):
        e, pe = order[i], order[i - 1]
        d1, d0, b1, b0 = raw["dilShares"].get(e), raw["dilShares"].get(pe), raw["basicShares"].get(e), raw["basicShares"].get(pe)
        if not d1 or not d0:
            continue
        rb = b1 / b0 if b1 and b0 else None
        k = next((r for r, tag in cands if abs((rb or d1 / d0) / r - 1) < 0.12 and (rb or tag)), None)  # diluted alone: tagged only
        if not k:
            n1, n0, p1_, p0_ = raw["netIncome"].get(e), raw["netIncome"].get(pe), raw["epsDiluted"].get(e), raw["epsDiluted"].get(pe)
            if n1 and n0 and p1_ and p0_ and abs(p1_) > 0.01 and abs(p0_) > 0.01:
                ri, rd = (n1 / p1_) / (n0 / p0_), d1 / d0
                k = next((r for r, tag in cands if tag and abs(rd / r - 1) < 0.12 and abs(ri / r - 1) < 0.12), None) or \
                    next((r for r in COMMON if abs(rd / r - 1) < 0.05 and abs(ri / r - 1) < 0.05), None)
        if not k:
            continue
        if round(k, 4) not in tagged and not restated(k):
            # an untagged jump counts only if later filings restated some earlier period by the same ratio, the mark of a
            # split (Booking's 25-for-1). A real change in share count, such as Rocket merging its share classes in 2025, isn't
            continue
        lo, hi = fdate(pe) or "0000", fdate(e) or "9999"
        if lo >= hi:
            continue  # the older value was filed after the newer one, so it's already on the new basis
        same = next((ev for ev in events if abs(ev[0] / k - 1) < 0.01 and max(ev[1], lo) < min(ev[2], hi)), None)
        if same:
            same[1], same[2] = max(same[1], lo), min(same[2], hi)
        else:
            events.append([k, lo, hi, e])
    for k, lo, hi, at in events:
        tag = round(k, 4) in tagged
        for x in ends:
            fx = fdate(x)
            if (fx is not None and fx <= lo) or (fx is None and x < at):
                for c, mult in (("dilShares", k), ("basicShares", k), ("epsDiluted", 1 / k), ("epsBasic", 1 / k), ("divPerShare", 1 / k)):
                    if raw[c].get(x) is not None:
                        raw[c][x] *= mult
                        if c in ("epsDiluted", "dilShares"):
                            src[c][x] = (src[c][x] or "") + (f" (adjusted for a {k:g}-for-1 split)" if tag else f" (adjusted for an untagged {k:g}-for-1 split)")

    # 3) a diluted share count more than 5x off from both neighbouring periods (by date) after the split step is a filing
    # slip, not a change (Amcor's September 2025 quarter was filed as 10 million shares): drop it and its EPS
    srt = sorted(ends)
    for i_ in range(1, len(srt) - 1):
        x, a_, b_ = raw["dilShares"].get(srt[i_]), raw["dilShares"].get(srt[i_ - 1]), raw["dilShares"].get(srt[i_ + 1])
        if x and a_ and b_ and ((x > 5 * a_ and x > 5 * b_) or (x < a_ / 5 and x < b_ / 5)):
            for c in ("dilShares", "basicShares", "epsDiluted", "epsBasic"):
                raw[c][srt[i_]] = None; src[c][srt[i_]] = None

    # 4) trailing-12-month EPS: if the summed quarters don't fit net income ÷ shares (e.g. a split mid-year), recompute
    for e, k in periods:
        if k != "TTM":
            continue
        ni, sh, eps = raw["netIncome"].get(e), raw["dilShares"].get(e), raw["epsDiluted"].get(e)
        if ni is not None and sh:
            calc = ni / sh
            if eps is None or abs(eps - calc) > 0.15 * max(abs(calc), 0.01):
                raw["epsDiluted"][e] = calc
                src["epsDiluted"][e] = "Net income ÷ diluted shares (computed)"

    # inventory: the fallback tags are sometimes only one component (e.g. finished goods), so a company stays on the
    # tag it uses for its latest fiscal year and other years with a different tag are left blank
    inv_tag = (src["inventory"].get(fy[-1]) or "").split(" ")[0] or "InventoryNet"
    if True:
        for e in list(raw["inventory"]):
            if raw["inventory"][e] is not None and (src["inventory"].get(e) or "").split(" ")[0] != inv_tag:
                raw["inventory"][e] = None
    # a single period far out of line with its neighbours on the same tag while revenue barely moved is a filing error
    # (Coherent's 2023 D&A was filed as $682 billion): more than 20x, or under 1/20 of, every neighbouring period
    for c_ in ("da", "capex", "sbc", "ar", "ap", "inventory", "ppe", "cogs", "sga", "rd", "leaseCost"):
        srt = sorted(ends)  # neighbours by date
        for i_, e in enumerate(srt):
            x = raw.get(c_, {}).get(e)
            if not x or x <= 0: continue
            nbs = [raw[c_].get(y) for y in srt[max(0, i_ - 1):i_] + srt[i_ + 1:i_ + 2]]
            nbs = [y for y in nbs if y and y > 0]
            r0, r1 = raw["revenue"].get(e), [raw["revenue"].get(y) for y in srt[max(0, i_ - 1):i_ + 2] if raw["revenue"].get(y)]
            stable = r0 and r1 and max(r1) / min(r1) < 2
            if nbs and stable and (all(x > 20 * y for y in nbs) or all(x < y / 20 for y in nbs)):
                raw[c_][e] = None; src[c_][e] = None
    # cost of goods sold below 5% of revenue is a component line, not the company's cost of sales (health insurers'
    # pharmacy costs, a utility's small product line): leave it blank rather than show a near-100% gross margin
    for e in ends:
        c_, r_ = raw["cogs"].get(e), raw["revenue"].get(e)
        if c_ is not None and r_ and c_ / r_ < 0.05:
            raw["cogs"][e] = None; src["cogs"][e] = None

    # derived inputs
    partial_debt = set()
    no_std_debt = raw["ltDebt"].get(fy[-1]) is None and raw["ltDebtNon"].get(fy[-1]) is None and raw["debtTotal"].get(fy[-1]) is None
    for e in ends:
        if v("pretax", e) is None and v("pretaxDom", e) is not None and v("pretaxFor", e) is not None:
            raw["pretax"][e] = v("pretaxDom", e) + v("pretaxFor", e); src["pretax"][e] = "Domestic + foreign pre-tax income"
        # US-only companies (homebuilders) tag only domestic pre-tax income
        if v("pretax", e) is None and v("pretaxDom", e) is not None and not any(raw["pretaxFor"].values()):
            raw["pretax"][e] = v("pretaxDom", e); src["pretax"][e] = "Domestic pre-tax income (no foreign income reported)"
        # REITs pay almost no income tax, so pre-tax income is net income (before minority owners' share) plus any tax
        if v("pretax", e) is None and reit and v("netIncome", e) is not None:
            raw["pretax"][e] = v("netIncome", e) + (v("nciIncome", e) or 0) + (v("tax", e) or 0); src["pretax"][e] = "Net income + minority interest + income tax (REIT)"
        if v("interest", e) is not None:
            raw["interest"][e] = abs(v("interest", e))  # some filers report interest expense as a negative number
        if v("opIncome", e) is None and v("pretax", e) is not None and v("interest", e) is not None and not fin:
            raw["opIncome"][e] = v("pretax", e) + v("interest", e); src["opIncome"][e] = "Pre-tax income + interest expense (no operating income line reported)"
        if v("dilShares", e) is None and v("basicShares", e) is not None:
            raw["dilShares"][e] = v("basicShares", e); src["dilShares"][e] = "Basic weighted shares (diluted not reported)"
        if v("dilShares", e) is None and v("netIncome", e) and v("epsDiluted", e) and abs(v("epsDiluted", e)) > 0.05:
            raw["dilShares"][e] = abs(v("netIncome", e) / v("epsDiluted", e)); src["dilShares"][e] = "Net income ÷ diluted EPS (share count not reported)"
        if v("grossProfit", e) is None and v("revenue", e) is not None and v("cogs", e) is not None:
            raw["grossProfit"][e] = v("revenue", e) - v("cogs", e); src["grossProfit"][e] = "Revenue − cost of goods sold"
        # D&A tagged in two places: a cost-of-sales line larger than the D&A line can't be part of it, so they're separate
        # (United Rentals: rental fleet depreciation in cost of sales, other D&A on its own line); add them
        if v("da", e) is not None and v("daCogs", e) and v("daCogs", e) >= 1.5 * v("da", e):
            raw["da"][e] = v("da", e) + v("daCogs", e); src["da"][e] = f"{src['da'][e]} + {src['daCogs'][e]}"
        # only a little larger: it's the company's total D&A tagged as cost of sales (Home Depot), so use it as the total
        elif v("da", e) is not None and v("daCogs", e) and v("daCogs", e) > v("da", e):
            raw["da"][e] = v("daCogs", e); src["da"][e] = src["daCogs"][e]
        # amortization larger than "D&A" means that line holds only depreciation (Cisco): add amortization back
        elif v("da", e) is not None and v("amort", e) and v("amort", e) > v("da", e):
            raw["da"][e] = v("da", e) + v("amort", e); src["da"][e] = f"{src['da'][e]} + AmortizationOfIntangibleAssets"
        # equity of zero, or a few dollars, at a company with real revenue is a placeholder (a shell company's pre-merger
        # year: Smurfit Westrock's 2022 equity was filed as $107), not a value
        for c_ in ("equity", "equityTotal"):
            if v(c_, e) is not None and abs(v(c_, e)) < 1e-4 * max(abs(v("revenue", e) or 0), v("assets", e) or 0, 1e6):
                raw[c_][e] = None; src[c_][e] = None
        if v("da", e) is None and v("dep", e) is not None:
            raw["da"][e] = v("dep", e) + (v("amort", e) or 0); src["da"][e] = "Depreciation + AmortizationOfIntangibleAssets"
        if v("ltDebt", e) is None and v("ltDebtNon", e) is not None:
            raw["ltDebt"][e] = v("ltDebtNon", e) + (v("ltDebtCur", e) or 0); src["ltDebt"][e] = "Long-term debt, noncurrent + current"
        if v("stDebt", e) is None and (v("cp", e) is not None or v("otherSt", e) is not None):
            raw["stDebt"][e] = (v("cp", e) or 0) + (v("otherSt", e) or 0); src["stDebt"][e] = "CommercialPaper + OtherShortTermBorrowings"
        if v("intang", e) is None and (v("intangFinite", e) is not None or v("intangIndef", e) is not None):
            raw["intang"][e] = (v("intangFinite", e) or 0) + (v("intangIndef", e) or 0); src["intang"][e] = "Finite-lived + indefinite-lived intangibles (may be partial)"
        if v("liabilities", e) is None and v("liabEq", e) is not None:
            eqt = v("equityTotal", e) if v("equityTotal", e) is not None else v("equity", e)
            if eqt is not None:
                raw["liabilities"][e] = v("liabEq", e) - eqt; src["liabilities"][e] = "Total liabilities & equity − total equity"
        debt = None
        if v("ltDebt", e) is not None or v("stDebt", e) is not None:
            debt = (v("ltDebt", e) or 0) + (v("stDebt", e) or 0)
            # a "notes and loans payable" line within 5% of long-term debt is the same total tagged twice, not extra borrowing
            if v("ltDebt", e) and v("stDebt", e) and abs(v("stDebt", e) - v("ltDebt", e)) / v("ltDebt", e) < 0.05:
                debt = max(v("ltDebt", e), v("stDebt", e))
        elif v("debtTotal", e) is not None:
            debt = v("debtTotal", e)
        # some companies tag only a small piece (a credit line, a current portion) as "long-term debt" and report the full
        # total under another line: when a full-total line is more than twice the first figure, use the full total
        tots = [("Long-term debt, noncurrent + current + short-term borrowings", (v("ltDebtNon", e) + (v("ltDebtCur", e) or 0) + (v("stDebt", e) or 0)) if v("ltDebtNon", e) is not None else None),
                ("Total debt (long- and short-term)", v("debtTotal", e)), ("Total carrying amount of debt instruments", v("debtInstr", e))]
        tots = [t for t in tots if t[1]]
        full_src = None
        if tots and max(t[1] for t in tots) > 2 * (debt or 0):
            full_src, debt = max(tots, key=lambda t: t[1])
        # companies without a standard long-term debt line in their latest annual report (many REITs, homebuilders,
        # convertible-only issuers): add up the separate debt lines they do report, and keep whichever total is larger
        parts = [v(c, e) for c in ("convDebt", "convDebtCur", "seniorNotes", "unsecDebt", "secDebt", "loansPay", "otherNotes")]
        if no_std_debt and any(x is not None for x in parts) and sum(x or 0 for x in parts) > (debt or 0):
            debt = sum(x or 0 for x in parts)
            partial_debt.add(e)
            # secured debt alone is only a slice of a non-REIT's borrowing (Deere tags nothing else): too partial to use
            if not reit and all(x is None for i2, x in enumerate(parts) if i2 != 4):
                debt = None
        raw.setdefault("debt", {})[e] = debt; src.setdefault("debt", {})[e] = "Sum of reported debt lines" if e in partial_debt else (full_src or "Long-term debt incl. current portion + short-term borrowings")
        cash_all = None if v("cash", e) is None else v("cash", e) + (v("sti", e) or 0)
        # when the company's own "cash, cash equivalents and short-term investments" total equals its cash, the cash
        # already includes the investments (or it has none): adding an investments line double-counts (Target) or picks
        # up long-term holdings (Dominion). The own total is used only then; otherwise companies use the label loosely
        # (Carnival tags its liquidity with it, Cisco a figure that matches neither line), so the sum stands
        own_ = v("cashSti", e)
        if own_ is not None and v("cash", e) and abs(own_ - v("cash", e)) <= 0.01 * v("cash", e):
            cash_all = v("cash", e)
        raw.setdefault("cashAll", {})[e] = cash_all; src.setdefault("cashAll", {})[e] = "Cash + short-term investments"
        ebitda = None if v("opIncome", e) is None or v("da", e) is None else v("opIncome", e) + v("da", e)
        raw.setdefault("ebitda", {})[e] = ebitda; src.setdefault("ebitda", {})[e] = "Operating income + D&A"
        fcf = None if v("ocf", e) is None or v("capex", e) is None else v("ocf", e) - v("capex", e)
        raw.setdefault("fcf", {})[e] = fcf; src.setdefault("fcf", {})[e] = "Operating cash flow − capital expenditures"
        # operating lease obligations: the total line, or noncurrent + current
        ll = v("leaseLiab", e)
        if ll is None and v("leaseLiabNon", e) is not None:
            ll = v("leaseLiabNon", e) + (v("leaseLiabCur", e) or 0)
        raw.setdefault("leases", {})[e] = ll; src.setdefault("leases", {})[e] = "Operating lease liabilities"
        if v("leaseCost", e) is None and v("leasePayNext", e) is not None and e in fy:
            raw["leaseCost"][e] = v("leasePayNext", e); src["leaseCost"][e] = "Lease payments due in the next 12 months"

    # a split inside the trailing 12 months mixes old- and new-basis quarters in the trailing dividend per share
    # (Amphenol's 2026 split): leave it blank. The latest annual figure was restated, so its EPS source names the split
    if ttm and "split" in (src["epsDiluted"].get(fy[-1]) or ""):
        raw["divPerShare"][ttm] = None; src["divPerShare"][ttm] = None

    # a liability line can't exceed total liabilities: one that does was filed at the wrong scale (BWX Technologies'
    # $20 million of lease liabilities was filed as $20 billion for three years running) and is left blank
    for e in ends:
        lia = raw["liabilities"].get(e)
        if lia:
            for c_ in ("leaseLiab", "leases", "ap", "claimsLiab", "defRevAll", "liabCur"):
                if raw.get(c_, {}).get(e) and raw[c_][e] > lia * 1.01:
                    raw[c_][e] = None; src.setdefault(c_, {})[e] = None

    # dividend per share: companies tag it as declared and as paid, and either can hold a single quarter (J.B. Hunt), an
    # unrestated pre-split figure (NVIDIA) or a stray value (Mosaic's $440,000). Keep whichever fits dividends paid ÷
    # shares best, within a factor of 2 (room for declared-versus-paid timing); if neither fits, leave it blank
    import math
    for e in ends:
        dps_, dp_, sh_ = raw["divPerShare"].get(e), raw["divPaid"].get(e), raw["basicShares"].get(e) or raw["dilShares"].get(e)
        if dps_ is not None and dps_ < 0:
            raw["divPerShare"][e] = None; src["divPerShare"][e] = None; continue
        if not (dp_ and dp_ > 0 and sh_):
            continue
        cands_ = [(dps_, src["divPerShare"].get(e))] if dps_ else []
        if e in fy:
            for tg in ("CommonStockDividendsPerShareDeclared", "CommonStockDividendsPerShareCashPaid"):
                a_ = annual(tg, e)
                if a_ and a_[0] and a_[0] > 0:
                    cands_.append((a_[0], tg))
        fit = [(abs(math.log(v_ * sh_ / dp_)), v_, t_) for v_, t_ in cands_ if v_ and v_ > 0]
        best = min(fit) if fit else None
        if best and best[0] <= math.log(2):
            raw["divPerShare"][e], src["divPerShare"][e] = best[1], best[2]
        elif dps_ is not None:
            raw["divPerShare"][e] = None; src["divPerShare"][e] = None

    # a trailing-12-month cost built from parts can miss a part (Gilead's D&A): drop one under 30% of the latest year's
    if ttm:
        for c_ in ("da", "capex", "sbc", "rd", "cogs", "sga"):
            a, b = raw.get(c_, {}).get(ttm), raw.get(c_, {}).get(fy[-1])
            ra, rb_ = raw["revenue"].get(ttm), raw["revenue"].get(fy[-1])
            if a is not None and b and b > 0 and a < 0.3 * b and ra and rb_ and ra > 0.7 * rb_:
                raw[c_][ttm] = None; src[c_][ttm] = None

    # a sum of separate debt lines can miss lines a company tagged differently that year; drop sums far below the company's other years
    for e in partial_debt:
        others = [x for e2, x in raw["debt"].items() if e2 != e and x]
        if others and raw["debt"][e] is not None and raw["debt"][e] < 0.3 * max(others):
            raw["debt"][e] = None

    # debt can't exceed total liabilities. When it does, the "short-term borrowings" added on top were really the total
    # of the company's notes, counted twice (Builders FirstSource, Corpay): drop them, or leave debt blank if still too big
    # The line means the same in every year, so once it's shown to repeat the notes, it's left out of every year.
    repeats = any(raw["debt"].get(e) and raw["liabilities"].get(e) and raw["stDebt"].get(e) and raw["debt"][e] > raw["liabilities"][e] * 1.01
                  and raw["debt"][e] - raw["stDebt"][e] <= raw["liabilities"][e] * 1.01 for e in ends)
    for e in ends:
        dbt, lia, st_ = raw["debt"].get(e), raw["liabilities"].get(e), raw["stDebt"].get(e)
        lt_ = raw["ltDebt"].get(e)
        if repeats and dbt and st_ and lt_ and st_ >= 0.5 * lt_ and dbt >= lt_ + 0.9 * st_ and (src["debt"].get(e) or "").startswith("Long-term debt incl.") and dbt - st_ > 0:
            raw["debt"][e] = dbt - st_; src["debt"][e] = "Long-term debt incl. current portion (short-term line left out: it repeated the notes)"
            dbt = raw["debt"][e]
        if dbt and lia and dbt > lia * 1.01:
            raw["debt"][e] = None

    # a quarter-end (or year) missing the long-term debt line the latest annual report uses leaves only short-term
    # borrowings in the total (Con Edison, T-Mobile): drop totals far below the company's other periods
    if raw["ltDebt"].get(fy[-1]) is not None:
        for e in ends:
            if raw["ltDebt"].get(e) is None and raw["debt"].get(e) is not None and src["debt"].get(e, "").startswith("Long-term debt incl."):
                good = sorted(x for x in ends if x != e and raw["ltDebt"].get(x) is not None and raw["debt"].get(x))
                before, after = [x for x in good if x < e], [x for x in good if x > e]
                # nearest periods that do report long-term debt, where that debt is material (over 10% of assets): a company
                # with little debt (GE Vernova in 2024) can genuinely have only short-term borrowings
                nb = [raw["debt"][x] for x in before[-1:] + after[:1] if raw["debt"][x] > 0.1 * (raw["assets"].get(x) or float("inf"))]
                if nb and all(raw["debt"][e] < 0.3 * x for x in nb):  # far below its neighbouring periods, not just its peak year
                    raw["debt"][e] = None

    def div(a, b):
        return None if a is None or b in (None, 0) else a / b

    def avg(c, i):
        cur = v(c, ends[i])
        pe = prev.get(ends[i])
        pv = v(c, pe) if pe else None
        if cur is None:
            return None
        return cur if pv is None else (cur + pv) / 2

    def growth(c, i):
        pe = prev.get(ends[i])
        if not pe:
            return None
        a, b = v(c, ends[i]), v(c, pe)
        return None if a is None or b in (None, 0) else (a - b) / abs(b)

    NA_FIN = {"gross-margin", "op-margin", "current-ratio", "quick-ratio", "working-capital", "debt-equity",
              "net-debt-ebitda", "fcf", "fcf-margin", "cash-conversion", "runway", "roic", "dso", "dio", "dpo",
              "ccc", "asset-turnover", "coverage", "ocf", "lease-leverage"}

    M = {}
    def put(mid, i, val):
        M.setdefault(mid, {})[ends[i]] = None if val is None else round(val, 6)

    for i, e in enumerate(ends):
        rev, ni = v("revenue", e), v("netIncome", e)
        put("rev-growth", i, growth("revenue", i))
        put("gross-margin", i, div(v("grossProfit", e), rev))
        put("op-margin", i, div(v("opIncome", e), rev))
        put("net-margin", i, div(ni, rev))
        put("eps", i, v("epsDiluted", e))
        put("eps-gap", i, None if v("epsBasic", e) is None or abs(v("epsBasic", e)) < 0.10 or v("epsDiluted", e) is None
            or (src["epsDiluted"].get(e) or "").startswith("Net income ÷") else (v("epsBasic", e) - v("epsDiluted", e)) / abs(v("epsBasic", e)))
        tr = div(v("tax", e), v("pretax", e))  # not meaningful on a pre-tax loss, or above 100% when pre-tax income is near zero
        put("tax-rate", i, None if tr is None or (v("pretax", e) or 0) <= 0 or abs(tr) > 1 else tr)
        put("current-ratio", i, div(v("assetsCur", e), v("liabCur", e)))
        quick = None if v("cash", e) is None or v("liabCur", e) is None else (v("cash", e) + (v("sti", e) or 0) + (v("ar", e) or 0)) / v("liabCur", e)
        put("quick-ratio", i, quick)
        put("working-capital", i, None if v("assetsCur", e) is None or v("liabCur", e) is None else v("assetsCur", e) - v("liabCur", e))
        eq = v("equity", e)
        put("debt-equity", i, None if eq is None or eq <= 0 else div(raw["debt"][e], eq))
        nd = None if raw["debt"][e] is None or raw["cashAll"][e] is None else raw["debt"][e] - raw["cashAll"][e]
        put("net-debt", i, nd)
        put("net-debt-ebitda", i, div(nd, raw["ebitda"][e]) if raw["ebitda"][e] and raw["ebitda"][e] > 0 else None)
        # rating-agency style: operating leases counted as debt, and lease cost added back to EBITDA (EBITDAR)
        ls_, lc_ = raw["leases"][e], v("leaseCost", e)
        ebitdar = None if raw["ebitda"][e] is None or lc_ is None else raw["ebitda"][e] + lc_
        put("lease-leverage", i, div(nd + ls_, ebitdar) if nd is not None and ls_ and ebitdar and ebitdar > 0 else None)
        gi = None if v("goodwill", e) is None and v("intang", e) is None else (v("goodwill", e) or 0) + (v("intang", e) or 0)
        put("goodwill", i, div(gi, v("assets", e)))
        ceq = None if eq is None else eq - (v("preferred", e) or 0)  # common equity
        put("bvps", i, div(ceq, v("dilShares", e)))
        put("tbvps", i, None if ceq is None or v("dilShares", e) in (None, 0) else (ceq - (gi or 0)) / v("dilShares", e))
        put("share-count", i, growth("dilShares", i))
        put("ocf", i, v("ocf", e))
        put("fcf", i, raw["fcf"][e])
        put("fcf-margin", i, div(raw["fcf"][e], rev))
        put("cash-conversion", i, div(v("ocf", e), ni) if ni and ni > 0 else None)
        f = raw["fcf"][e]
        put("runway", i, (raw["cashAll"][e] / -f * 12) if f is not None and f < 0 and raw["cashAll"][e] is not None else None)
        put("roe", i, div(ni, avg("equity", i)) if (avg("equity", i) or 0) > 0 else None)
        put("roa", i, div(ni, avg("assets", i)))
        tr = div(v("tax", e), v("pretax", e))
        nopat = None if v("opIncome", e) is None or tr is None else v("opIncome", e) * (1 - tr)
        ic = None if raw["debt"][e] is None or eq is None or raw["cashAll"][e] is None else raw["debt"][e] + eq - raw["cashAll"][e]
        put("roic", i, div(nopat, ic) if ic and ic > 0 else None)
        put("dupont-margin", i, div(ni, rev))
        put("dupont-turnover", i, div(rev, avg("assets", i)))
        put("dupont-multiplier", i, div(avg("assets", i), avg("equity", i)) if (avg("equity", i) or 0) > 0 else None)
        cogs = v("cogs", e) if v("cogs", e) is not None else (None if rev is None or v("grossProfit", e) is None else rev - v("grossProfit", e))
        dso = None if avg("ar", i) is None or not rev else avg("ar", i) / rev * 365
        dio = None if avg("inventory", i) is None or not cogs else avg("inventory", i) / cogs * 365
        dpo = None if avg("ap", i) is None or not cogs else avg("ap", i) / cogs * 365
        put("dso", i, dso); put("dio", i, dio); put("dpo", i, dpo)
        put("ccc", i, None if None in (dso, dio, dpo) else dso + dio - dpo)
        put("asset-turnover", i, div(rev, avg("assets", i)))
        put("coverage", i, div(v("opIncome", e), v("interest", e)))
        put("payout", i, div(v("divPaid", e), ni) if ni and ni > 0 else None)
        put("payout-fcf", i, div(v("divPaid", e), f) if f and f > 0 else None)
        ta = v("assets", e)
        put("altman-A", i, div(None if v("assetsCur", e) is None or v("liabCur", e) is None else v("assetsCur", e) - v("liabCur", e), ta))
        put("altman-B", i, div(v("retained", e), ta))
        put("altman-C", i, div(v("opIncome", e), ta))
        put("altman-E", i, div(rev, ta))
        put("ar-growth", i, growth("ar", i))
        put("inv-growth", i, growth("inventory", i))
        put("opinc-growth", i, growth("opIncome", i))
        pe = prev.get(e)
        put("debt-growth", i, None if not pe or not raw["debt"].get(pe) or raw["debt"][e] is None else (raw["debt"][e] - raw["debt"][pe]) / raw["debt"][pe])

    # ---- bank measures: only for financial companies that take deposits and earn net interest income ----
    # net interest income not tagged on its own (Ally): add the provision back to the after-provision figure
    if fin:
        for e in ends:
            if v("nii", e) is None and v("niiAfterProv", e) is not None and v("provision", e) is not None:
                raw["nii"][e] = v("niiAfterProv", e) + v("provision", e); src["nii"][e] = "Net interest income after provision + provision"
    bank = bool(fin and raw["deposits"].get(fy[-1]) and raw["nii"].get(fy[-1]))
    if bank:
        for e in ends:
            # gross loans: reported directly, or net loans + the allowance for loan losses
            if v("loansGross", e) is None and v("loansNet", e) is not None:
                raw["loansGross"][e] = v("loansNet", e) + (v("allowance", e) or 0); src["loansGross"][e] = "Net loans + allowance for credit losses"
            # net charge-offs: reported directly, or write-offs minus recoveries
            raw.setdefault("nco", {}); src.setdefault("nco", {})
            if v("ncoTag", e) is not None:
                raw["nco"][e] = v("ncoTag", e); src["nco"][e] = src["ncoTag"][e]
            elif v("writeoffs", e) is not None:
                raw["nco"][e] = v("writeoffs", e) - (v("recoveries", e) or 0); src["nco"][e] = "Write-offs − recoveries"
            else:
                raw["nco"][e] = None
            # capital ratio: CET1 as reported, or CET1 capital ÷ risk-weighted assets, or (estimate) the Tier 1 ratio
            raw.setdefault("cet1", {}); src.setdefault("cet1", {})
            if v("cet1Ratio", e) is not None:
                raw["cet1"][e] = v("cet1Ratio", e); src["cet1"][e] = "CommonEquityTierOneCapitalRatio"
            elif v("cet1Cap", e) is not None and v("rwa", e):
                raw["cet1"][e] = v("cet1Cap", e) / v("rwa", e); src["cet1"][e] = "CET1 capital ÷ risk-weighted assets"
            elif v("tier1Ratio", e) is not None:
                raw["cet1"][e] = v("tier1Ratio", e); src["cet1"][e] = "Tier 1 ratio (CET1 not reported)"
            else:
                raw["cet1"][e] = None
            # ratios tagged as percentages (13.5) rather than fractions (0.135)
            if raw["cet1"][e] is not None and raw["cet1"][e] > 1:
                raw["cet1"][e] /= 100
        for i, e in enumerate(ends):
            bankrev = None if v("nii", e) is None else v("nii", e) + (v("nonii", e) or 0)
            put("nim", i, div(v("nii", e), avg("assets", i)))
            put("efficiency", i, div(v("nonintExp", e), v("revenue", e) or bankrev))
            put("cet1", i, raw["cet1"][e])
            put("provision-rate", i, div(v("provision", e), avg("loansGross", i)))
            put("nco-rate", i, div(raw["nco"][e], avg("loansGross", i)))
            put("reserve-ratio", i, div(v("allowance", e), v("loansGross", e)))
            put("loan-deposit", i, div(v("loansGross", e), v("deposits", e)))
            put("deposit-growth", i, growth("deposits", i))
            sl = None if v("htmLoss", e) is None and v("afsLoss", e) is None else (v("htmLoss", e) or 0) + (v("afsLoss", e) or 0)
            put("sec-loss", i, div(sl, v("equity", e)) if (v("equity", e) or 0) > 0 else None)

    # ---- insurance measures: property & casualty insurers (SIC 6331) ----
    # insurance-led conglomerates (Loews, Berkshire) are left out: their costs mix in non-insurance businesses,
    # which would distort the combined ratio; P&C insurers' premiums are about 80% or more of revenue
    pc = bool(fin and sic == 6331 and raw["premiums"].get(fy[-1]) and raw["revenue"].get(fy[-1])
              and raw["premiums"][fy[-1]] >= 0.7 * raw["revenue"][fy[-1]])
    raw["combined"], src["combined"] = {}, {}
    if pc:
        for e in ends:
            pe_ = v("premiums", e)
            cr = None
            if pe_ and v("ble", e) is not None:
                cr = (v("ble", e) - (v("interest", e) or 0)) / pe_; src["combined"][e] = "Total benefits, losses and expenses − interest expense"
            elif pe_ and v("insLoss", e) is not None and v("dacAmort", e) is not None:
                cr = (v("insLoss", e) + v("dacAmort", e) + (v("otherUW", e) or 0) + (v("gaExp", e) or 0)) / pe_
                src["combined"][e] = "Losses + acquisition costs + other underwriting and G&A expenses"
            raw["combined"][e] = cr
        for i, e in enumerate(ends):
            put("combined-ratio", i, raw["combined"][e])
            put("premium-growth", i, growth("premiums", i))

    # ---- REIT measures: funds from operations (FFO), the Nareit way, from tagged lines ----
    raw["ffo"], src["ffo"] = {}, {}
    if reit:
        for e in ends:
            ni_, da_ = v("netIncome", e), v("da", e)
            if ni_ is None or da_ is None:
                raw["ffo"][e] = None; continue
            raw["ffo"][e] = ni_ + da_ + (v("reImpair", e) or 0) - (v("reGain", e) or 0)
            src["ffo"][e] = "Net income + depreciation and amortization + real estate impairments − gains on property sales"
        # untagged one-offs (a big property-sale gain, a goodwill write-down) can swamp the estimate; drop years whose
        # FFO per share is far from the company's typical level (outside 0.6x-1.4x the median of its years)
        ps = {e: div(raw["ffo"][e], v("dilShares", e)) for e in ends}
        good = sorted(x for x in ps.values() if x is not None)
        if len(good) >= 3:
            med = good[len(good) // 2]
            for e in ends:
                if ps[e] is not None and med > 0 and not 0.6 <= ps[e] / med <= 1.4:
                    raw["ffo"][e] = None; src["ffo"][e] = None
        for i, e in enumerate(ends):
            f_ = raw["ffo"][e]
            put("ffo", i, f_)
            put("ffo-ps", i, div(f_, v("dilShares", e)))
            put("ffo-payout", i, div(v("divPaid", e), f_) if f_ and f_ > 0 else None)
            put("debt-assets", i, div(raw["debt"][e], v("assets", e)))
            # bond-covenant style debt service coverage: (FFO + interest expense) ÷ interest expense
            put("ffo-coverage", i, div(f_ + v("interest", e), v("interest", e)) if f_ is not None and v("interest", e) else None)

    # ---- modern measures ----
    for i, e in enumerate(ends):
        put("sbc-pct", i, div(v("sbc", e), v("revenue", e)))
        if not fin:
            f_ = raw["fcf"].get(e)
            put("fcf-sbc", i, None if f_ is None or v("sbc", e) is None else f_ - v("sbc", e))
            # depreciation alone where reported: amortization of acquired intangibles isn't reinvestment in assets
            if not reit:
                da_, dep_, am_ = v("da", e), v("dep", e), v("amort", e)
                if dep_ and da_ and dep_ >= 0.4 * da_:
                    base = dep_
                elif da_ and am_ and da_ - am_ >= 0.25 * da_:  # what's left must be a real share of D&A
                    base = da_ - am_
                else:
                    base = da_
                put("capex-da", i, div(v("capex", e), base))
    # Altman Z'' (non-manufacturers): book equity instead of market value, no sales/assets term. Not for manufacturers
    # (they use the original Z in the valuation panel), utilities, REITs or financial companies
    z2ok = not fin and not reit and not (2000 <= sic <= 3999) and not (4900 <= sic <= 4999)
    if z2ok:
        for i, e in enumerate(ends):
            ta, li = v("assets", e), v("liabilities", e)
            eqb = v("equityTotal", e) if v("equityTotal", e) is not None else v("equity", e)
            wc = None if v("assetsCur", e) is None or v("liabCur", e) is None else v("assetsCur", e) - v("liabCur", e)
            if None in (ta, li, eqb, wc, v("retained", e), v("opIncome", e)) or not ta or not li:
                put("altman-z2", i, None); continue
            put("altman-z2", i, 6.56 * wc / ta + 3.26 * v("retained", e) / ta + 6.72 * v("opIncome", e) / ta + 1.05 * eqb / li)

    # Beneish M-score (1999, 8-variable): annual reports only, not for financial companies
    raw["mscore"], src["mscore"] = {}, {}
    if not fin:
        for k in range(1, len(fy)):
            t_, p_ = fy[k], fy[k - 1]
            need = ["revenue", "ar", "assetsCur", "ppe", "assets", "da", "netIncome", "ocf", "liabCur"]
            if any(v(c, t_) in (None, 0) and c != "ar" for c in need) or any(v(c, p_) in (None, 0) and c not in ("ar", "netIncome", "ocf") for c in need) \
               or v("ar", t_) is None or not v("ar", p_):
                continue
            S, Sp = v("revenue", t_), v("revenue", p_)
            defaulted = []
            if v("ar", p_) / Sp < 0.02 or v("ar", t_) / S < 0.02:
                dsri = 1.0; defaulted.append("receivables (too small to compare)")
            else:
                dsri = (v("ar", t_) / S) / (v("ar", p_) / Sp)
            if v("cogs", t_) is not None and v("cogs", p_) is not None and S - v("cogs", t_) > 0:
                gmi = ((Sp - v("cogs", p_)) / Sp) / ((S - v("cogs", t_)) / S)
            else:
                gmi = 1.0; defaulted.append("gross margin")
            sec = lambda e: (v("sti", e) or 0)
            aq = lambda e: 1 - (v("assetsCur", e) + v("ppe", e) + sec(e)) / v("assets", e)
            aqi = aq(t_) / aq(p_) if aq(p_) else 1.0
            sgi = S / Sp
            dpr = lambda e: v("dep", e) if v("dep", e) else v("da", e)
            dr = lambda e: dpr(e) / (dpr(e) + v("ppe", e))
            depi = dr(p_) / dr(t_) if dr(t_) else 1.0
            if v("sga", t_) and v("sga", p_):
                sgai = (v("sga", t_) / S) / (v("sga", p_) / Sp)
            else:
                sgai = 1.0; defaulted.append("SG&A")
            ltd = lambda e: v("ltDebtNon", e) if v("ltDebtNon", e) is not None else (raw["debt"].get(e) or 0)
            lv = lambda e: (v("liabCur", e) + ltd(e)) / v("assets", e)
            lvgi = lv(t_) / lv(p_) if lv(p_) else 1.0
            tata = (v("netIncome", t_) - v("ocf", t_)) / v("assets", t_)
            ms = -4.84 + 0.920 * dsri + 0.528 * gmi + 0.404 * aqi + 0.892 * sgi + 0.115 * depi - 0.172 * sgai + 4.679 * tata - 0.327 * lvgi
            raw["mscore"][t_] = ms
            src["mscore"][t_] = "Beneish 8-variable model" + (f"; {' and '.join(defaulted)} not reported, so that index is set to 1 (neutral)" if defaulted else "")
        for i, e in enumerate(ends):
            put("mscore", i, raw["mscore"].get(e))

    # every metric exists for every company (blank where it doesn't apply), so the page never meets a missing key
    for mid in ("sbc-pct", "fcf-sbc", "capex-da", "mscore", "nim", "efficiency", "cet1", "provision-rate", "nco-rate",
                "reserve-ratio", "loan-deposit", "deposit-growth", "combined-ratio", "premium-growth", "ffo", "ffo-ps", "ffo-payout",
                "sec-loss", "debt-assets", "ffo-coverage", "altman-z2", "lease-leverage"):
        M.setdefault(mid, {})
        for e in ends:
            M[mid].setdefault(e, None)

    # CAGRs over the shown window
    fy_shown = fy[-YEARS:]
    shown = fy_shown + ([ttm] if ttm else [])
    # ---- industry measures (by GICS industry group; see sp/gics.py) ----
    ind = _gics_group(*GICS.get(ticker, (None, None)))
    raw["defRevAll"] = {}
    for e in ends:  # deferred revenue: current + noncurrent when split, else the reported total
        c_, n_ = v("defRevCur", e), v("defRevNon", e)
        raw["defRevAll"][e] = (c_ + (n_ or 0)) if c_ is not None else v("defRev", e)
    if ind and not fin and not reit:
        for i, e in enumerate(ends):
            rev = v("revenue", e)
            if ind == "hmo":  # medical costs (benefits and claims incurred) vs premiums; claims owed in days of medical costs
                mc = v("insLoss", e)
                # a medical cost ratio under 60% means the cost figure is only part of medical costs (Alignment
                # Healthcare tags only the claims-reserve "incurred claims"); no health insurer runs that low: leave both blank.
                # Over 150% means the cost figure covers more than the insurance business (Clover Health's 2021 claims
                # included its separate Medicare Direct Contracting program, 194% of insurance premiums): blank too
                r_ = div(mc, v("premiums", e))
                if r_ is not None and (r_ < 0.6 or r_ > 1.5):
                    r_, mc = None, None
                put("mcr", i, r_)
                put("dcp", i, div(v("claimsLiab", e), mc / 365) if mc else None)
            elif ind == "aero":  # backlog = remaining performance obligations; orders = revenue + change in backlog
                r1, pe = v("rpo", e), prev.get(e)
                r0 = v("rpo", pe) if pe else None
                put("backlog-cov", i, div(r1, rev))
                put("book-to-bill", i, div(rev + r1 - r0, rev) if None not in (rev, r1, r0) else None)
            elif ind == "soft":
                g_, fm = M.get("rev-growth", {}).get(e), M.get("fcf-margin", {}).get(e)
                put("rule40", i, None if g_ is None or fm is None else g_ + fm)
                put("rpo-growth", i, growth("rpo", i))
                put("defrev-growth", i, growth("defRevAll", i))
            elif ind == "util":
                put("ocf-debt", i, div(v("ocf", e), raw["debt"][e]) if raw["debt"][e] else None)
                ni_ = v("netIncome", e)
                put("afudc-pct", i, div(v("afudcEq", e), ni_) if ni_ and ni_ > 0 else None)
            elif ind == "oilgas":
                o_ = v("ocf", e)
                put("reinvest", i, div(v("capex", e), o_) if o_ and o_ > 0 else None)
            elif ind == "freight":
                om = M.get("op-margin", {}).get(e)
                put("op-ratio", i, None if om is None else 1 - om)
            elif ind == "pharma":
                put("rd-pct", i, div(v("rd", e), rev))
                put("rd-growth", i, growth("rd", i))
            elif ind == "telecom":
                put("capex-intensity", i, div(v("capex", e), rev))
            elif ind == "airline":
                put("fuel-pct", i, div(v("fuel", e), rev))
                put("labor-pct", i, div(v("labor", e), rev))

    def cagr(series):
        a, b = series.get(fy_shown[0]), series.get(fy_shown[-1])
        n = len(fy_shown) - 1
        if a is None or b is None or a <= 0 or b <= 0 or n < 1:
            return None
        return (b / a) ** (1 / n) - 1
    cagrs = {"revenue": cagr(raw["revenue"]), "eps": cagr(raw["epsDiluted"]), "fcf": cagr(raw["fcf"]), "years": len(fy_shown) - 1}

    if fin:
        for mid in NA_FIN:
            if mid in M:
                M[mid] = {e: None for e in M[mid]}

    # ---- red-flag checks (latest year; "na" when the data can't support the check) ----
    L, P, P2 = fy[-1], fy[-2] if len(fy) > 1 else None, fy[-3] if len(fy) > 2 else None
    m = lambda k, e: M.get(k, {}).get(e) if e else None
    checks = []
    def chk(fid, cond, detail, na=False):
        checks.append({"id": fid, "status": "na" if na else ("hit" if cond else "ok"), "detail": detail})
    pct = lambda x: "—" if x is None else f"{x*100:.1f}%"
    num = lambda x, s="": "—" if x is None else f"{x:.2f}{s}"
    money_s = lambda x: "—" if x is None else (f"${x/1e9:.1f}B" if abs(x) >= 1e9 else f"${x/1e6:.0f}M")

    cc, ccp = m("cash-conversion", L), m("cash-conversion", P)
    chk("cash-below-ni", cc is not None and ccp is not None and cc < 1 and ccp < 1,
        f"Operating cash flow ÷ net income: {num(ccp,'×')} last year, {num(cc,'×')} this year", na=fin or cc is None)
    ag, rg = m("ar-growth", L), m("rev-growth", L)
    mat = lambda c: v(c, L) is not None and v("revenue", L) and v(c, L) / v("revenue", L) > 0.03
    chk("receivables", ag is not None and rg is not None and ag - rg > 0.10 and mat("ar"),
        f"Receivables {pct(ag)} vs revenue {pct(rg)}", na=fin or ag is None or rg is None)
    ig = m("inv-growth", L)
    chk("inventory", ig is not None and rg is not None and ig - rg > 0.10 and mat("inventory"),
        f"Inventory {pct(ig)} vs revenue {pct(rg)}", na=fin or ig is None or rg is None)
    dp, dpp = m("dpo", L), m("dpo", P)
    chk("payables", dp is not None and dpp and (dp - dpp) / dpp > 0.20,
        f"Days payables {num(dpp)} → {num(dp)}", na=fin or dp is None or not dpp)
    sc = m("share-count", L)
    chk("dilution", sc is not None and sc > 0.02, f"Diluted shares changed {pct(sc)} this year", na=sc is None)
    nde = m("net-debt-ebitda", L)
    dg, og = m("debt-growth", L), m("opinc-growth", L)
    chk("debt", (nde is not None and nde > 3) or (dg is not None and og is not None and dg > 0.10 and dg > og),
        f"Net debt ÷ EBITDA {num(nde,'×')}; debt {pct(dg)} vs operating income {pct(og)}", na=fin or (nde is None and dg is None))
    gw = m("goodwill", L)
    chk("goodwill", gw is not None and gw > 0.40, f"Goodwill + intangibles = {pct(gw)} of assets", na=gw is None)
    pf = m("payout-fcf", L)
    chk("div-fcf", pf is not None and pf > 1, f"Dividends = {pct(pf)} of free cash flow", na=fin or v("divPaid", L) is None)
    cov = m("coverage", L)
    chk("coverage", cov is not None and cov < 2, f"Interest coverage {num(cov,'×')}", na=fin or cov is None)
    rw = m("runway", L)
    chk("runway", rw is not None and rw < 12, "Cash-burning" if rw is not None else "Free cash flow is positive, so no runway concern",
        na=fin)
    om, omp, omp2 = m("op-margin", L), m("op-margin", P), m("op-margin", P2)
    chk("margin-slide", None not in (om, omp, omp2) and om < omp < omp2,
        f"Operating margin {pct(omp2)} → {pct(omp)} → {pct(om)}", na=fin or None in (om, omp, omp2))
    chk("revenue-decline", rg is not None and rg < 0, f"Revenue growth {pct(rg)}", na=rg is None)
    eqL = v("equity", L)
    chk("neg-equity", eqL is not None and eqL <= 0,
        f"Shareholders' equity is negative (−{money_s(abs(eqL))}); ROE and debt-to-equity are not meaningful" if eqL is not None and eqL <= 0
        else f"Shareholders' equity is positive ({money_s(eqL)})", na=eqL is None)

    sp = m("sbc-pct", L)
    chk("sbc", sp is not None and sp > 0.10, f"Stock-based compensation = {pct(sp)} of revenue", na=sp is None)
    ms = m("mscore", L)
    msd = "—" if ms is None else f"{ms:.2f}".replace("-", "−")
    chk("mscore", ms is not None and ms > -1.78,
        f"Beneish M-score {msd}, above the −1.78 line that fits the pattern of past manipulators" if ms is not None and ms > -1.78
        else f"Beneish M-score {msd}; above −1.78 would fit the pattern of past manipulators", na=fin or ms is None)
    sfo, apv = v("supplierFin", L), v("ap", L)
    sfr = div(sfo, apv) if sfo is not None else None
    if sfo is None:
        chk("supplier-finance", False, "No supplier finance program reported in SEC data", na=fin)
    else:
        chk("supplier-finance", sfr is not None and sfr > 0.25,
            f"Supplier finance obligations {money_s(sfo)}" + (f" = {pct(sfr)} of accounts payable" if sfr is not None else ""), na=fin)

    # industry checks: only for companies of that type, so other companies don't list them as "not applicable"
    if bank:
        nr, nrp = m("nco-rate", L), m("nco-rate", P)
        chk("bank-nco", nr is not None and nrp is not None and nr >= 1.5 * nrp and nr > 0.0055,
            f"Net charge-off rate {pct(nrp)} last year → {pct(nr)} this year (industry average 0.55%)", na=nr is None or nrp is None)
        rr = m("reserve-ratio", L)
        yrs = div(rr, nr) if nr and nr > 0 else None
        chk("bank-reserves", yrs is not None and yrs < 1,
            f"Loan-loss reserves cover {num(yrs)} years of this year's charge-offs" if yrs is not None else "Reserves or charge-offs not reported",
            na=rr is None or not nr or nr <= 0)
        ld = m("loan-deposit", L)
        chk("bank-ldr", ld is not None and ld > 1, f"Loans = {pct(ld)} of deposits", na=ld is None)
        dg_ = m("deposit-growth", L)
        chk("bank-runoff", dg_ is not None and dg_ < -0.10, f"Deposits changed {pct(dg_)} this year", na=dg_ is None)
        sl_ = m("sec-loss", L)
        chk("bank-secloss", sl_ is not None and sl_ > 0.25, f"Unrealized losses on bond holdings = {pct(sl_)} of shareholders' equity", na=sl_ is None)
    if pc:
        cr_ = m("combined-ratio", L)
        chk("ins-combined", cr_ is not None and cr_ > 1, f"Estimated combined ratio {pct(cr_)}", na=cr_ is None)
        pg_ = m("premium-growth", L)
        chk("ins-premium", pg_ is not None and abs(pg_) > 0.33, f"Premiums earned changed {pct(pg_)} this year", na=pg_ is None)
    if reit:
        fp_ = m("ffo-payout", L)
        chk("reit-payout", fp_ is not None and fp_ > 1, f"Dividends = {pct(fp_)} of estimated FFO", na=fp_ is None)
        da_ = m("debt-assets", L)
        chk("reit-debt", da_ is not None and da_ > 0.60, f"Debt = {pct(da_)} of total assets", na=da_ is None)
        fc_ = m("ffo-coverage", L)
        chk("reit-coverage", fc_ is not None and fc_ < 1.5, f"(FFO + interest) ÷ interest = {num(fc_,'×')}", na=fc_ is None)
    # industry checks (only for companies in that industry group)
    if ind and not fin and not reit:
        days_s = lambda x: "—" if x is None else f"{x:.0f} days"
        if ind == "hmo":
            a_, b_ = m("mcr", L), m("mcr", P)
            chk("hmo-mcr", a_ is not None and b_ is not None and a_ - b_ >= 0.02,
                f"Medical cost ratio {pct(b_)} last year → {pct(a_)} this year", na=a_ is None or b_ is None)
        elif ind == "aero":
            b0, b1, b2 = v("rpo", P2), v("rpo", P), v("rpo", L)
            chk("aero-backlog", None not in (b0, b1, b2) and b2 < b1 < b0,
                f"Backlog {money_s(b0)} → {money_s(b1)} → {money_s(b2)} over the last three years", na=None in (b0, b1, b2))
        elif ind == "soft":
            rg_, cg, lab, bal = m("rev-growth", L), m("rpo-growth", L), "Remaining contracted revenue (RPO)", v("rpo", L)
            if cg is None:
                cg, lab, bal = m("defrev-growth", L), "Deferred revenue", v("defRevAll", L)
            material = bal is not None and bool(v("revenue", L)) and bal / v("revenue", L) > 0.10
            chk("soft-contract", cg is not None and rg_ is not None and material and cg < rg_ - 0.10,
                f"{lab} {pct(cg)} vs revenue {pct(rg_)} this year", na=cg is None or rg_ is None or not material)
        elif ind == "util":
            od = m("ocf-debt", L)
            chk("util-cfo-debt", od is not None and od < 0.12, f"Operating cash flow = {pct(od)} of debt", na=od is None)
        elif ind == "oilgas":
            ri = m("reinvest", L)
            chk("oil-reinvest", ri is not None and ri > 1, f"Capital spending = {pct(ri)} of operating cash flow", na=ri is None)
        elif ind == "freight":
            a_, b_ = m("op-ratio", L), m("op-ratio", P)
            chk("freight-or", a_ is not None and b_ is not None and a_ - b_ >= 0.02,
                f"Operating ratio {pct(b_)} last year → {pct(a_)} this year", na=a_ is None or b_ is None)
        elif ind == "semi":
            a_, b_ = m("dio", L), m("dio", P)
            chk("semi-dio", a_ is not None and bool(b_) and (a_ - b_) / b_ >= 0.20,
                f"Days of inventory {days_s(b_)} last year → {days_s(a_)} this year", na=a_ is None or not b_)
        elif ind == "pharma":
            rdg, rg_ = m("rd-growth", L), m("rev-growth", L)
            chk("pharma-rd", rdg is not None and rg_ is not None and rdg < 0 and rg_ < 0,
                f"R&D {pct(rdg)} and revenue {pct(rg_)} this year", na=rdg is None or rg_ is None)
    if z2ok:
        z2 = m("altman-z2", L)
        z2d = "—" if z2 is None else f"{z2:.2f}".replace("-", "−")
        chk("altman-z2", z2 is not None and z2 < 1.1,
            f"Altman Z'' {z2d}, in the distress zone (below 1.1)" if z2 is not None and z2 < 1.1 else f"Altman Z'' {z2d}; below 1.1 is the distress zone", na=z2 is None)

    # late filing: a notice of late filing (Form NT 10-K / NT 10-Q, SEC Rule 12b-25) in the last 3 years
    # companies with thousands of filings spill older ones into extra files (raw/subfiles); predecessor registrations count too
    rows = []
    for sj in [sub] + [json.load(open(f"raw/sub{pk}.json")) for pk in PREDECESSORS.get(ticker, []) if os.path.exists(f"raw/sub{pk}.json")]:
        rf = sj.get("filings", {}).get("recent", {})
        rows += list(zip(rf.get("form", []), rf.get("filingDate", [])))
        for fx in sj.get("filings", {}).get("files", []):
            if os.path.exists("raw/subfiles/" + fx["name"]):
                xf = json.load(open("raw/subfiles/" + fx["name"]))
                rows += list(zip(xf.get("form", []), xf.get("filingDate", [])))
    rows.sort(key=lambda r: r[1], reverse=True)
    cutoff = (dt.date.today() - dt.timedelta(days=3 * 365)).isoformat()
    nts = [(f, d_) for f, d_ in rows if f in ("NT 10-K", "NT 10-Q") and d_ >= cutoff]
    fmt = lambda s: dt.date.fromisoformat(s).strftime("%b %-d, %Y")
    if nts:
        f, d_ = nts[0]  # most recent notice
        want = f[3:]
        done = [d2 for f2, d2 in rows if f2 in (want, want + "/A") and d2 >= d_]
        status = f"the {want} arrived {fmt(min(done))}" if done else f"the {want} has not been filed yet"
        more = f" ({len(nts)} notices in the last 3 years)" if len(nts) > 1 else ""
        chk("late-filing", True, f"Filed a late-filing notice ({f}) on {fmt(d_)}; {status}{more}")
    else:
        chk("late-filing", False, "No late-filing notices in the last 3 years")

    # inputs the tool had to estimate because the company doesn't report them directly (kept as source notes)
    EST_NOTE = {
        "opIncome": lambda t: "Operating income isn't reported; estimated as pre-tax income + interest expense" if t and t.startswith("Pre-tax") else None,
        "interest": lambda t: "Interest expense isn't reported; interest paid in cash is used instead" if t in ("InterestPaidNet", "InterestPaid") else None,
        "mscore": lambda t: "Some inputs aren't reported; those parts of the score are set to neutral" if t and "neutral" in t else None,
        "combined": lambda t: "Insurers report their combined ratio in text tables, not SEC data; estimated from total expenses ÷ premiums earned" if t else None,
        "ffo": lambda t: "REITs report FFO in text tables, not SEC data; estimated from net income, depreciation, impairments and property-sale gains" if t else None,
        "leaseCost": lambda t: ("Operating lease cost isn't reported; total lease cost is used" if t == "LeaseCost" else
                                "Operating lease cost isn't reported; next year's scheduled lease payments are used" if t and t.startswith("Lease payments") else None),
        "cet1": lambda t: "CET1 ratio isn't reported; the Tier 1 capital ratio is shown instead" if t and t.startswith("Tier 1") else None,
        "dilShares": lambda t: ("Diluted share count isn't reported; basic share count is used" if t.startswith("Basic") else
                                "Diluted share count isn't reported; estimated as net income ÷ diluted EPS" if t.startswith("Net income") else None) if t else None,
    }
    est = {}
    for c, fn in EST_NOTE.items():
        for e in shown:
            note = fn(src.get(c, {}).get(e))
            if note:
                est.setdefault(c, {})[e] = note

    shares_out = None
    so = dei.get("EntityCommonStockSharesOutstanding", {}).get("units", {}).get("shares", [])
    if so:
        latest = max(so, key=lambda f: (f["end"], f["filed"]))
        # multi-class companies tag the cover-page count per class, which can leave only a stale total; ignore old ones
        if days(latest["end"], shown[-1]) < 400:
            shares_out = {"val": latest["val"], "asOf": latest["end"]}

    filings = sub.get("filings", {}).get("recent", {})
    last10k = next(({"date": filings["filingDate"][k], "acc": filings["accessionNumber"][k], "doc": filings["primaryDocument"][k], "cik": cik}
                    for k, f in enumerate(filings.get("form", [])) if f == "10-K"), None)
    for pk in PREDECESSORS.get(ticker, []):
        if last10k is None and os.path.exists(f"raw/sub{pk}.json"):
            pf = json.load(open(f"raw/sub{pk}.json")).get("filings", {}).get("recent", {})
            last10k = next(({"date": pf["filingDate"][k], "acc": pf["accessionNumber"][k], "doc": pf["primaryDocument"][k], "cik": pk}
                            for k, f in enumerate(pf.get("form", [])) if f == "10-K"), None)

    # fiscal-year label: the calendar year the period ends in, except years ending in the first week of January
    fylabel = lambda e: str(int(e[:4]) - 1) if (e[5:7] == "01" and int(e[8:10]) <= 7) else e[:4]  # fiscal-year label: year the FY mostly falls in
    out = {
        "ticker": ticker, "name": sub.get("name") or d.get("entityName"), "cik": cik, "sic": sic,
        "industry": sub.get("sicDescription"), "fyEnd": sub.get("fiscalYearEnd"), "backupFilings": backup, "financial": fin, "reit": reit, "bank": bank, "pc": pc, "mfr": 2000 <= sic <= 3999, "z2": z2ok, "ind": ind,
        "fetched": dt.date.fromtimestamp(os.path.getmtime(f"raw/CIK{cik}.json")).isoformat(), "last10k": last10k, "sharesOut": shares_out,  # fetched = when the SEC data was downloaded
        "periods": [{"end": e, "kind": kind_of[e], "label": ("FY" + fylabel(e)) if kind_of[e] == "FY" else "TTM " + dt.date.fromisoformat(e).strftime("%b %Y")} for e in shown],
        "ttmPrev": ({c: raw[c].get(prev[ttm]) for c in raw} if ttm and prev.get(ttm) else None),
        "checksPeriod": "FY" + fylabel(L),
        "raw": {c: {e: raw[c].get(e) for e in shown} for c in raw},
        "src": {c: {e: src.get(c, {}).get(e) for e in shown} for c in src},
        "metrics": {k: {e: val.get(e) for e in shown} for k, val in M.items()},
        "cagr": cagrs, "checks": checks,
        "est": est,
    }
    return out


if __name__ == "__main__":
    tick = json.load(open("raw/tickers.json"))
    # a ticker the SEC no longer lists (acquired, delisted) keeps its last known company ID from sp/ciks.json, so the run
    # carries on and the report asks a person whether to keep the company
    _known = json.load(open("sp/ciks.json")) if os.path.exists("sp/ciks.json") else {}
    tmap = {r["ticker"]: str(r["cik_str"]).zfill(10) for r in tick.values()}
    os.makedirs("out", exist_ok=True)
    idx = json.load(open("out/index.json")) if os.path.exists("out/index.json") else []
    # S&P 500 companies left out for now (no 10-K yet), listed on the Companies tab; kept across partial runs
    pending = {k: v for k, v in (json.load(open("out/pending.json")) if os.path.exists("out/pending.json") else {}).items() if k not in [x.upper() for x in sys.argv[1:]]}
    for t in sys.argv[1:]:
        cik = tmap.get(t.upper()) or tmap.get(t.upper().replace(".", "-")) or _known.get(t.upper())  # SEC writes class shares with a dash (BRK-B)
        if not cik or not os.path.exists(f"raw/sub{cik}.json"):
            print(t, "no SEC data downloaded; keeping its previous figures"); continue
        sub = json.load(open(f"raw/sub{cik}.json"))
        try:
            data = build(t.upper(), cik, sub)
        except NoAnnual as e:
            pending[t.upper()] = {"name": sub.get("name"), "reason": str(e), "firstFiling": min(sub["filings"]["recent"]["filingDate"] or [""])}
            idx = [r for r in idx if r["ticker"] != t.upper()]
            if os.path.exists(f"out/{t.upper()}.json"): os.remove(f"out/{t.upper()}.json")
            print(t.upper(), "skipped:", e); continue
        # newest annual report covers a short transition period (10-KT, or a stub year after a merger): the tool can't turn it
        # into a fiscal year or a trailing-12-month column, so the Analyzer says why its latest figures are older
        rf = sub.get("filings", {}).get("recent", {})
        ann = next(((f, rd, fd) for f, rd, fd in zip(rf.get("form", []), rf.get("reportDate", []), rf.get("filingDate", [])) if f in ("10-K", "10-KT")), None)
        last_fy = max(p["end"] for p in data["periods"] if p["kind"] != "TTM")
        data["shortYear"] = {"form": ann[0], "periodEnd": ann[1], "filed": ann[2]} if ann and ann[1] and (dt.date.fromisoformat(ann[1]) - dt.date.fromisoformat(last_fy)).days > 45 else None
        json.dump(data, open(f"out/{t.upper()}.json", "w"), separators=(",", ":"))
        idx = [r for r in idx if r["ticker"] != t.upper()] + [{"ticker": t.upper(), "name": data["name"], "fetched": data["fetched"], "latest": data["periods"][-1]["label"], "type": ("bank" if data["bank"] else "pc" if data["pc"] else "reit" if data["reit"] else "fin" if data["financial"] else "mfr" if data["mfr"] else "z2" if data["z2"] else "other"), "ind": data.get("ind"),
                                                                     "cet1": any(x is not None for x in data["metrics"].get("cet1", {}).values())}]
        print(t.upper(), "ok", [p["label"] for p in data["periods"]])
    json.dump(sorted(idx, key=lambda r: r["ticker"]), open("out/index.json", "w"), indent=1)
    json.dump(pending, open("out/pending.json", "w"), indent=1)
