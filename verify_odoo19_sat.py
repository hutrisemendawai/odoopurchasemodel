import statistics
import sys
import time
import xml.etree.ElementTree as ET
from itertools import combinations
from pathlib import Path
from pysat.solvers import Glucose4

FEATURES = [
    (1, "Odoo19Purchase"),
    (2, "RFQAndDealManagement"),
    (3, "AskConfirmationReminder"),
    (4, "PurchaseTemplates"),
    (5, "PurchaseAgreements"),
    (6, "BlanketOrders"),
    (7, "CallForTenders"),
    (8, "VendorPricelistsAndUoM"),
    (9, "VendorPricelists"),
    (10, "VendorDiscounts"),
    (11, "UnitsOfMeasureConversion"),
    (12, "ProductClassification"),
    (13, "ServiceProduct"),
    (14, "UntrackedGoods"),
    (15, "TrackedGoods"),
    (16, "TrackByQuantity"),
    (17, "TrackByLots"),
    (18, "TrackBySerialNumbers"),
    (19, "AutomatedReplenishment"),
    (20, "StandardReorderingRules"),
    (21, "TemporaryReorderingRules"),
    (22, "SuggestHistoricalDemand"),
    (23, "WarehouseAndDropshipping"),
    (24, "IncomingShipmentRouting"),
    (25, "OneStepReceipt"),
    (26, "TwoStepReceipt"),
    (27, "ThreeStepReceipt"),
    (28, "MultiStepRoutes"),
    (29, "StorageLocations"),
    (30, "DropshippingRoute"),
    (31, "BillingAndValuation"),
    (32, "BillControlPolicy"),
    (33, "ControlOnOrderedQty"),
    (34, "ControlOnReceivedQty"),
    (35, "ThreeWayMatching"),
    (36, "ValuationMode"),
    (37, "PeriodicValuation"),
    (38, "PerpetualValuation"),
    (39, "CostingMethod"),
    (40, "StandardPriceCosting"),
    (41, "FIFOCosting"),
    (42, "AVCOCosting"),
    (43, "LandedCosts"),
    (44, "ValuationByLotsSerial"),
    (45, "PurchaseAnalytics"),
    (46, "EDIUBLImport"),
    (47, "SalesIntegration"),
]

ID_TO_NAME = dict(FEATURES)
NAME_TO_ID = {name: fid for fid, name in FEATURES}

MANDATORY_EDGES = [
    (1, 2), (1, 8), (1, 12), (23, 24), (1, 31),
    (31, 32), (31, 36), (31, 39), (1, 45),
]

OPTIONAL_EDGES = [
    (2, 3), (2, 4), (2, 5), (8, 9), (8, 10), (8, 11),
    (1, 19), (1, 23), (23, 28), (23, 29), (23, 30),
    (31, 35), (31, 43), (31, 44), (1, 46), (1, 47),
]

OR_GROUPS = [
    (5, [6, 7]),
    (19, [20, 21, 22]),
]

XOR_GROUPS = [
    (12, [13, 14, 15]),
    (15, [16, 17, 18]),
    (24, [25, 26, 27]),
    (32, [33, 34]),
    (36, [37, 38]),
    (39, [40, 41, 42]),
]

CTC_CLAUSES = [
    ("CTC1", "C79", [-6, 9]),
    ("CTC2", "C80", [-11, 23]),
    ("CTC3", "C81", [-19, 15]),
    ("CTC4", "C82", [-19, 9]),
    ("CTC5a", "C83", [-21, 16]),
    ("CTC5b", "C84", [-21, 47]),
    ("CTC6a", "C85", [-22, 16]),
    ("CTC6b", "C86", [-22, 47]),
    ("CTC7", "C87", [-26, 28]),
    ("CTC8", "C88", [-27, 28]),
    ("CTC9", "C89", [-28, 29]),
    ("CTC10", "C90", [-30, 47]),
    ("CTC11a", "C91", [-13, -23]),
    ("CTC11b", "C92", [-13, 40]),
    ("CTC12", "C93", [-15, 23]),
    ("CTC13", "C94", [-34, 23]),
    ("CTC14", "C95", [-35, 34]),
    ("CTC15a", "C96", [-38, 34]),
    ("CTC15b", "C97", [-38, 15]),
    ("CTC16a", "C98", [-43, 38]),
    ("CTC16b", "C99", [-43, -40]),
    ("CTC17a", "C100", [-44, 17, 18]),
    ("CTC17b", "C101", [-44, -40]),
]

SCENARIOS = [
    ("S1", "B2B Professional Service Firm", [4, 7, 13]),
    ("S2", "Wholesale Distribution SME", [6, 11, 20, 22, 25, 30, 35, 38, 42]),
    ("S3", "Global Import & Lot-Tracked Manufacturer", [17, 20, 27, 35, 41, 43, 44, 46]),
    ("S4", "Conflicting Ad-Hoc Consultant Setup", [14, 20, 33, 38, 40, 43]),
]


def build_clauses():
    hierarchy = [[1]]
    for p, c in MANDATORY_EDGES:
        hierarchy.append([-p, c])
        hierarchy.append([-c, p])
    for p, c in OPTIONAL_EDGES:
        hierarchy.append([-c, p])
    for p, children in OR_GROUPS:
        hierarchy.append([-p] + children)
        for c in children:
            hierarchy.append([-c, p])
    for p, children in XOR_GROUPS:
        hierarchy.append([-p] + children)
        for c in children:
            hierarchy.append([-c, p])
        for c1, c2 in combinations(children, 2):
            hierarchy.append([-c1, -c2])
    ctc_only = [cl for _, _, cl in CTC_CLAUSES]
    return hierarchy, ctc_only


def export_dimacs(clauses, path: Path):
    lines = [f"p cnf {len(FEATURES)} {len(clauses)}"]
    for cl in clauses:
        lines.append(" ".join(str(lit) for lit in cl) + " 0")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def simplify_clauses(clauses, assignment):
    new_clauses = []
    for cl in clauses:
        satisfied = False
        reduced = []
        for lit in cl:
            var = abs(lit)
            if var in assignment:
                if (lit > 0) == assignment[var]:
                    satisfied = True
                    break
            else:
                reduced.append(lit)
        if not satisfied:
            if not reduced:
                return None
            new_clauses.append(tuple(reduced))
    return new_clauses


def unit_propagate_exact(clauses, free_vars):
    cur = clauses
    while True:
        units = [cl[0] for cl in cur if len(cl) == 1]
        if not units:
            break
        assignment = {}
        for lit in units:
            var = abs(lit)
            val = lit > 0
            if var in assignment:
                if assignment[var] != val:
                    return None, None
            else:
                assignment[var] = val
        cur = simplify_clauses(cur, assignment)
        if cur is None:
            return None, None
        free_vars = free_vars - assignment.keys()
    return cur, free_vars


def count_models_exact(base_clauses, extra_assumptions=None):
    all_clauses = [tuple(cl) for cl in base_clauses]
    if extra_assumptions:
        for lit in extra_assumptions:
            all_clauses.append((lit,))
    memo = {}

    def solve(clauses, free_vars):
        clauses, free_vars = unit_propagate_exact(clauses, free_vars)
        if clauses is None:
            return 0
        if not clauses:
            return 1 << len(free_vars)
        active_vars = {abs(lit) for cl in clauses for lit in cl}
        unconstrained = len(free_vars - active_vars)
        mult = 1 << unconstrained
        key = frozenset(clauses)
        if key in memo:
            return mult * memo[key]

        adj = {v: set() for v in active_vars}
        for cl in clauses:
            vs = [abs(lit) for lit in cl]
            for v1, v2 in combinations(vs, 2):
                adj[v1].add(v2)
                adj[v2].add(v1)

        visited = set()
        components = []
        for v in active_vars:
            if v not in visited:
                comp = set()
                stack = [v]
                while stack:
                    node = stack.pop()
                    if node not in visited:
                        visited.add(node)
                        comp.add(node)
                        stack.extend(adj[node] - visited)
                components.append(comp)

        if len(components) > 1:
            total = 1
            for comp in components:
                comp_clauses = [cl for cl in clauses if abs(cl[0]) in comp]
                total *= solve(comp_clauses, comp)
                if total == 0:
                    break
            memo[key] = total
            return mult * total

        freq = {v: 0 for v in active_vars}
        for cl in clauses:
            for lit in cl:
                freq[abs(lit)] += 1
        branch_var = max(freq, key=freq.get)
        res = solve(clauses + [(branch_var,)], active_vars) + solve(clauses + [(-branch_var,)], active_vars)
        memo[key] = res
        return mult * res

    return solve(all_clauses, set(range(1, len(FEATURES) + 1)))


def extract_all_ctc_mucs(hierarchy_clauses, assumptions):
    base_id = len(FEATURES) + 1
    selectors = []
    gated_clauses = list(hierarchy_clauses)
    for idx, (ctc_name, clause_id, cl) in enumerate(CTC_CLAUSES):
        sel = base_id + idx
        selectors.append((sel, ctc_name, clause_id, cl))
        gated_clauses.append([-sel] + cl)

    mucs = []
    blocked = set()

    while True:
        active_sels = [sel for sel, _, _, _ in selectors if sel not in blocked]
        with Glucose4(bootstrap_with=gated_clauses) as solver:
            if solver.solve(assumptions=assumptions + active_sels):
                break
            core = set(solver.get_core())
            core_sels = [sel for sel in active_sels if sel in core]
            minimal = list(core_sels)
            for sel in list(minimal):
                candidate = [s for s in minimal if s != sel]
                if not solver.solve(assumptions=assumptions + candidate):
                    minimal = candidate
            mucs.append(minimal)
            for sel in minimal:
                blocked.add(sel)

    sel_map = {sel: (ctc_name, clause_id, cl) for sel, ctc_name, clause_id, cl in selectors}
    return [[sel_map[s] for s in m] for m in mucs]


def verify_featureide_xmls(all_clauses, products_dir: Path):
    xml_files = sorted(products_dir.glob("*.xml"))
    if not xml_files:
        return None
    valid_count = 0
    invalid_files = []
    with Glucose4(bootstrap_with=all_clauses) as solver:
        for xml_file in xml_files:
            root = ET.parse(xml_file).getroot()
            selected = set()
            for elem in root.findall(".//feature"):
                name = elem.attrib.get("name")
                if name and (elem.attrib.get("manual") == "selected" or elem.attrib.get("automatic") == "selected"):
                    selected.add(name)
            assumptions = [fid if name in selected else -fid for fid, name in FEATURES]
            if solver.solve(assumptions=assumptions):
                valid_count += 1
            else:
                invalid_files.append(xml_file.name)
    return len(xml_files), valid_count, invalid_files


def format_lits(lits):
    return ", ".join(f"{'+' if l > 0 else '-'}f{abs(l)} ({ID_TO_NAME[abs(l)]})" for l in lits)


def main():
    products_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("products")
    hierarchy_clauses, ctc_clauses = build_clauses()
    all_clauses = hierarchy_clauses + ctc_clauses

    dimacs_path = Path("odoo19_purchase.cnf")
    export_dimacs(all_clauses, dimacs_path)

    out = []
    out.append("=== 1. DIMACS CNF COMPILATION ===")
    out.append(f"Variables          : {len(FEATURES)}")
    out.append(f"Hierarchy Clauses  : {len(hierarchy_clauses)} (C1-C{len(hierarchy_clauses)})")
    out.append(f"CTC Clauses        : {len(ctc_clauses)} (C{len(hierarchy_clauses)+1}-C{len(all_clauses)})")
    out.append(f"Total CNF Clauses  : {len(all_clauses)} (exported to {dimacs_path})")

    with Glucose4(bootstrap_with=all_clauses) as solver:
        is_non_void = solver.solve()
        core_features = [fid for fid, _ in FEATURES if not solver.solve(assumptions=[-fid])]
        dead_features = [fid for fid, _ in FEATURES if not solver.solve(assumptions=[fid])]
        false_optional = [
            (p, c) for p, c in OPTIONAL_EDGES
            if not solver.solve(assumptions=[p, -c])
        ]

    out.append("\n=== 2. GLOBAL AUTOMATED VERIFICATION (Glucose4) ===")
    out.append(f"Void Model Check   : {'SAT (Non-Void)' if is_non_void else 'UNSAT (Void)'}")
    out.append(f"Core Features ({len(core_features)})  : {', '.join(f'f{i} ({ID_TO_NAME[i]})' for i in core_features)}")
    out.append(f"Dead Features ({len(dead_features)})  : {dead_features}")
    out.append(f"False-Optional ({len(false_optional)}) : {false_optional}")

    total_sat = count_models_exact(all_clauses)
    archetypes = [
        ("ServiceProduct", 13),
        ("UntrackedGoods", 14),
        ("TrackByQuantity", 16),
        ("TrackByLots", 17),
        ("TrackBySerialNumbers", 18),
    ]
    out.append("\n=== 3. EXACT #SAT CONFIGURATION SPACE DECOMPOSITION ===")
    out.append(f"Total Valid Variants (#SAT) : {total_sat:,} / {1 << len(FEATURES):,}")
    sales0_total = 0
    sales1_total = 0
    for name, fid in archetypes:
        c0 = count_models_exact(all_clauses, [fid, -47])
        c1 = count_models_exact(all_clauses, [fid, 47])
        sales0_total += c0
        sales1_total += c1
        out.append(f"  {name:<22} | Sales=0: {c0:>6,} | Sales=1: {c1:>7,} | Total: {c0 + c1:>7,}")
    out.append(f"  {'SUM CHECK':<22} | Sales=0: {sales0_total:>6,} | Sales=1: {sales1_total:>7,} | Total: {sales0_total + sales1_total:>7,}")

    out.append("\n=== 4. ENTERPRISE SCENARIO VALIDATION (S1-S4) ===")
    core_set = set(core_features)
    for sid, label, assumptions in SCENARIOS:
        with Glucose4(bootstrap_with=all_clauses) as solver:
            sat = solver.solve(assumptions=assumptions)
            out.append(f"\n[{sid}] {label}")
            out.append(f"  Input Assumptions : {format_lits(assumptions)}")
            out.append(f"  SAT Verdict       : {'SAT' if sat else 'UNSATISFIABLE'}")
            if sat:
                _, propagated = solver.propagate(assumptions=assumptions)
                input_set = set(assumptions)
                derived = [
                    l for l in propagated
                    if l not in input_set and abs(l) not in core_set
                ]
                out.append(f"  Unit-Propagated   : {format_lits(sorted(derived, key=lambda x: abs(x)))}")
                out.append(f"  f47 (Sales) State : {'Forced True' if 47 in propagated else 'Forced False' if -47 in propagated else 'Unconstrained'}")
            else:
                mucs = extract_all_ctc_mucs(hierarchy_clauses, assumptions)
                out.append(f"  Isolated MUCs ({len(mucs)}) :")
                for idx, muc in enumerate(mucs, 1):
                    desc = "; ".join(f"{cid} ({cname}): {cl}" for cname, cid, cl in muc)
                    out.append(f"    MUC {idx}: {desc}")

    out.append("\n=== 5. CROSS-TOOL VERIFICATION OF FEATUREIDE YASA XMLS ===")
    if products_dir.exists():
        res = verify_featureide_xmls(all_clauses, products_dir)
        if res is not None:
            total_xml, valid_xml, bad_xml = res
            out.append(f"Directory Checked  : {products_dir.resolve()}")
            out.append(f"FeatureIDE XMLs    : {valid_xml}/{total_xml} SAT under Glucose4 (Invalid: {len(bad_xml)})")
            if bad_xml:
                out.append(f"Invalid Files      : {', '.join(bad_xml)}")
        else:
            out.append(f"No XML files found in {products_dir.resolve()}")
    else:
        out.append(f"Products directory not found at {products_dir.resolve()} (pass path as CLI arg)")

    times_global = []
    times_scenarios = []
    for _ in range(100):
        t0 = time.perf_counter()
        with Glucose4(bootstrap_with=all_clauses) as solver:
            solver.solve()
            for fid, _ in FEATURES:
                solver.solve(assumptions=[-fid])
                solver.solve(assumptions=[fid])
            for p, c in OPTIONAL_EDGES:
                solver.solve(assumptions=[p, -c])
        times_global.append((time.perf_counter() - t0) * 1000)

        t1 = time.perf_counter()
        with Glucose4(bootstrap_with=all_clauses) as solver:
            for _, _, assumptions in SCENARIOS:
                solver.solve(assumptions=assumptions)
        times_scenarios.append((time.perf_counter() - t1) * 1000)

    out.append("\n=== 6. 100-ITERATION RUNTIME BENCHMARK (Glucose4) ===")
    out.append(f"Global Suite (111 SAT calls) : mean={statistics.mean(times_global):.3f} ms, median={statistics.median(times_global):.3f} ms, std={statistics.stdev(times_global):.3f} ms")
    out.append(f"Scenarios S1-S4 (4 calls)    : mean={statistics.mean(times_scenarios):.3f} ms, median={statistics.median(times_scenarios):.3f} ms, std={statistics.stdev(times_scenarios):.3f} ms")

    report = "\n".join(out)
    Path("verification_report.txt").write_text(report + "\n", encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()