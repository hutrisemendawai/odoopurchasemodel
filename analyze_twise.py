import csv
import statistics
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

FEATURES = [
    ("f_{1}", "Odoo19Purchase", "Root"),
    ("f_{2}", "RFQAndDealManagement", "Mandatory"),
    ("f_{3}", "AskConfirmationReminder", "Optional"),
    ("f_{4}", "PurchaseTemplates", "Optional"),
    ("f_{5}", "PurchaseAgreements", "Optional (OR)"),
    ("f_{6}", "BlanketOrders", "OR Child"),
    ("f_{7}", "CallForTenders", "OR Child"),
    ("f_{8}", "VendorPricelistsAndUoM", "Mandatory"),
    ("f_{9}", "VendorPricelists", "Optional"),
    ("f_{10}", "VendorDiscounts", "Optional"),
    ("f_{11}", "UnitsOfMeasureConversion", "Optional"),
    ("f_{12}", "ProductClassification", "Mandatory (XOR)"),
    ("f_{13}", "ServiceProduct", "XOR Child"),
    ("f_{14}", "UntrackedGoods", "XOR Child"),
    ("f_{15}", "TrackedGoods", "XOR Child"),
    ("f_{16}", "TrackByQuantity", "XOR Child"),
    ("f_{17}", "TrackByLots", "XOR Child"),
    ("f_{18}", "TrackBySerialNumbers", "XOR Child"),
    ("f_{19}", "AutomatedReplenishment", "Optional (OR)"),
    ("f_{20}", "StandardReorderingRules", "OR Child"),
    ("f_{21}", "TemporaryReorderingRules", "OR Child"),
    ("f_{22}", "SuggestHistoricalDemand", "OR Child"),
    ("f_{23}", "WarehouseAndDropshipping", "Optional"),
    ("f_{24}", "IncomingShipmentRouting", "Mandatory (XOR)"),
    ("f_{25}", "OneStepReceipt", "XOR Child"),
    ("f_{26}", "TwoStepReceipt", "XOR Child"),
    ("f_{27}", "ThreeStepReceipt", "XOR Child"),
    ("f_{28}", "MultiStepRoutes", "Optional"),
    ("f_{29}", "StorageLocations", "Optional"),
    ("f_{30}", "DropshippingRoute", "Optional"),
    ("f_{31}", "BillingAndValuation", "Mandatory"),
    ("f_{32}", "BillControlPolicy", "Mandatory (XOR)"),
    ("f_{33}", "ControlOnOrderedQty", "XOR Child"),
    ("f_{34}", "ControlOnReceivedQty", "XOR Child"),
    ("f_{35}", "ThreeWayMatching", "Optional"),
    ("f_{36}", "ValuationMode", "Mandatory (XOR)"),
    ("f_{37}", "PeriodicValuation", "XOR Child"),
    ("f_{38}", "PerpetualValuation", "XOR Child"),
    ("f_{39}", "CostingMethod", "Mandatory (XOR)"),
    ("f_{40}", "StandardPriceCosting", "XOR Child"),
    ("f_{41}", "FIFOCosting", "XOR Child"),
    ("f_{42}", "AVCOCosting", "XOR Child"),
    ("f_{43}", "LandedCosts", "Optional"),
    ("f_{44}", "ValuationByLotsSerial", "Optional"),
    ("f_{45}", "PurchaseAnalytics", "Mandatory"),
    ("f_{46}", "EDIUBLImport", "Optional"),
    ("f_{47}", "SalesIntegration", "Optional"),
]


def parse_config(xml_path: Path) -> set[str]:
    tree = ET.parse(xml_path)
    root = tree.getroot()
    selected = set()
    for elem in root.findall(".//feature"):
        name = elem.attrib.get("name")
        manual = elem.attrib.get("manual", "")
        automatic = elem.attrib.get("automatic", "")
        if name and (manual == "selected" or automatic == "selected"):
            selected.add(name)
    return selected


def check_ctcs(s: set[str]) -> list[str]:
    rules = [
        ("CTC1", ("BlanketOrders" not in s) or ("VendorPricelists" in s)),
        ("CTC2", ("UnitsOfMeasureConversion" not in s) or ("WarehouseAndDropshipping" in s)),
        ("CTC3", ("AutomatedReplenishment" not in s) or ("TrackedGoods" in s)),
        ("CTC4", ("AutomatedReplenishment" not in s) or ("VendorPricelists" in s)),
        ("CTC5", ("TemporaryReorderingRules" not in s) or ("TrackByQuantity" in s and "SalesIntegration" in s)),
        ("CTC6", ("SuggestHistoricalDemand" not in s) or ("TrackByQuantity" in s and "SalesIntegration" in s)),
        ("CTC7", ("TwoStepReceipt" not in s) or ("MultiStepRoutes" in s)),
        ("CTC8", ("ThreeStepReceipt" not in s) or ("MultiStepRoutes" in s)),
        ("CTC9", ("MultiStepRoutes" not in s) or ("StorageLocations" in s)),
        ("CTC10", ("DropshippingRoute" not in s) or ("SalesIntegration" in s)),
        ("CTC11", ("ServiceProduct" not in s) or ("WarehouseAndDropshipping" not in s and "StandardPriceCosting" in s)),
        ("CTC12", ("TrackedGoods" not in s) or ("WarehouseAndDropshipping" in s)),
        ("CTC13", ("ControlOnReceivedQty" not in s) or ("WarehouseAndDropshipping" in s)),
        ("CTC14", ("ThreeWayMatching" not in s) or ("ControlOnReceivedQty" in s)),
        ("CTC15", ("PerpetualValuation" not in s) or ("ControlOnReceivedQty" in s and "TrackedGoods" in s)),
        ("CTC16", ("LandedCosts" not in s) or ("PerpetualValuation" in s and "StandardPriceCosting" not in s)),
        ("CTC17", ("ValuationByLotsSerial" not in s) or (("TrackByLots" in s or "TrackBySerialNumbers" in s) and "StandardPriceCosting" not in s)),
    ]
    return [name for name, ok in rules if not ok]


def pick_label(s: set[str], mapping: list[tuple[str, str]], default: str = "---") -> str:
    for feat, label in mapping:
        if feat in s:
            return label
    return default


def build_frequency_latex(counts: dict[str, int], total_configs: int) -> str:
    half = (len(FEATURES) + 1) // 2
    left = FEATURES[:half]
    right = FEATURES[half:]
    lines = [
        r"\begin{table*}[tb]",
        r"  \renewcommand{\arraystretch}{1.12}",
        r"  \begin{center}",
        r"  \scriptsize",
        r"  \begin{tabularx}{\textwidth}{p{0.55cm} X r r @{\hspace{0.5cm}} p{0.55cm} X r r}",
        r"  \toprule",
        r"  \textbf{ID} & \textbf{Feature Identifier} & \textbf{Freq.} & \textbf{\%} & \textbf{ID} & \textbf{Feature Identifier} & \textbf{Freq.} & \textbf{\%} \\",
        r"  \midrule",
    ]
    for i in range(half):
        lid, lname, _ = left[i]
        lcnt = counts[lname]
        lpct = (lcnt / total_configs) * 100
        lstr = f"${lid}$ & \\texttt{{{lname}}} & {lcnt}/{total_configs} & {lpct:.1f}\\%"
        if i < len(right):
            rid, rname, _ = right[i]
            rcnt = counts[rname]
            rpct = (rcnt / total_configs) * 100
            rstr = f"${rid}$ & \\texttt{{{rname}}} & {rcnt}/{total_configs} & {rpct:.1f}\\%"
        else:
            rstr = " &  &  & "
        lines.append(f"  {lstr} & {rstr} \\\\")
    lines.extend([
        r"  \bottomrule",
        r"  \end{tabularx}",
        r"  \end{center}",
        f"  \\caption{{Feature Selection Frequency Across {total_configs} YASA $T=2$ Pairwise Sampled Configurations}}",
        r"  \label{table_twise_frequency}",
        r"\end{table*}",
    ])
    return "\n".join(lines)


def build_variants_latex(configs: list[tuple[str, set[str]]]) -> str:
    lines = [
        r"\begin{table*}[tb]",
        r"  \renewcommand{\arraystretch}{1.12}",
        r"  \begin{center}",
        r"  \scriptsize",
        r"  \begin{tabularx}{\textwidth}{p{0.85cm} p{2.0cm} p{1.45cm} p{1.45cm} p{1.4cm} p{1.2cm} X r}",
        r"  \toprule",
        r"  \textbf{Cfg.} & \textbf{Product Class} & \textbf{Receipt} & \textbf{Bill Policy} & \textbf{Valuation} & \textbf{Costing} & \textbf{Key Active Optional Capabilities} & \textbf{$|F|$} \\",
        r"  \midrule",
    ]
    opt_tags = [
        ("BlanketOrders", "Blanket"),
        ("CallForTenders", "Tender"),
        ("UnitsOfMeasureConversion", "UoM"),
        ("StandardReorderingRules", "StdReord"),
        ("TemporaryReorderingRules", "TmpReord"),
        ("SuggestHistoricalDemand", "Suggest"),
        ("DropshippingRoute", "Dropship"),
        ("ThreeWayMatching", "3-Way"),
        ("LandedCosts", "Landed"),
        ("ValuationByLotsSerial", "LotVal"),
        ("EDIUBLImport", "EDI"),
        ("SalesIntegration", "Sales"),
    ]
    for cfg_name, s in configs:
        prod = pick_label(s, [
            ("ServiceProduct", "Service"),
            ("UntrackedGoods", "Untracked"),
            ("TrackByQuantity", "Tracked (Qty)"),
            ("TrackByLots", "Tracked (Lot)"),
            ("TrackBySerialNumbers", "Tracked (Serial)"),
        ])
        rcpt = pick_label(s, [
            ("OneStepReceipt", "1-Step"),
            ("TwoStepReceipt", "2-Step"),
            ("ThreeStepReceipt", "3-Step"),
        ])
        bill = pick_label(s, [
            ("ControlOnOrderedQty", "Ordered"),
            ("ControlOnReceivedQty", "Received"),
        ])
        val = pick_label(s, [
            ("PeriodicValuation", "Periodic"),
            ("PerpetualValuation", "Perpetual"),
        ])
        cost = pick_label(s, [
            ("StandardPriceCosting", "Standard"),
            ("FIFOCosting", "FIFO"),
            ("AVCOCosting", "AVCO"),
        ])
        active_opts = [tag for feat, tag in opt_tags if feat in s]
        opts_str = ", ".join(active_opts) if active_opts else "Core only"
        lines.append(
            f"  \\texttt{{{cfg_name}}} & {prod} & {rcpt} & {bill} & {val} & {cost} & {opts_str} & {len(s)} \\\\"
        )
    lines.extend([
        r"  \bottomrule",
        r"  \end{tabularx}",
        r"  \end{center}",
        f"  \\caption{{Summary Profile of the {len(configs)} Valid Odoo 19 Purchase Configurations Derived via YASA ($T=2$)}}",
        r"  \label{table_twise_variants}",
        r"\end{table*}",
    ])
    return "\n".join(lines)


def main() -> None:
    products_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("products")
    xml_files = sorted(products_dir.glob("*.xml"))
    if not xml_files:
        print(f"Tidak ada file XML ditemukan di: {products_dir.resolve()}")
        sys.exit(1)

    configs: list[tuple[str, set[str]]] = []
    counts = {name: 0 for _, name, _ in FEATURES}
    total_violations = 0

    for xml_file in xml_files:
        selected = parse_config(xml_file)
        violations = check_ctcs(selected)
        if violations:
            total_violations += len(violations)
            print(f"[VIOLATION] {xml_file.name}: {', '.join(violations)}")
        configs.append((xml_file.stem, selected))
        for feat in selected:
            if feat in counts:
                counts[feat] += 1

    n = len(configs)
    sizes = [len(s) for _, s in configs]
    core_100 = [name for _, name, _ in FEATURES if counts[name] == n]
    zero_freq = [name for _, name, _ in FEATURES if counts[name] == 0]

    print(f"Total Konfigurasi      : {n}")
    print(f"Pelanggaran 17 CTC     : {total_violations}")
    print(f"Fitur Aktif per Varian : min={min(sizes)}, max={max(sizes)}, mean={statistics.mean(sizes):.2f}, median={statistics.median(sizes):.1f}, std={statistics.stdev(sizes):.2f}")
    print(f"Fitur 100% Muncul      : {len(core_100)} ({', '.join(core_100)})")
    print(f"Fitur 0% Muncul (Dead) : {len(zero_freq)}")

    freq_tex = build_frequency_latex(counts, n)
    var_tex = build_variants_latex(configs)

    Path("table_feature_frequency.tex").write_text(freq_tex, encoding="utf-8")
    Path("table_twise_variants.tex").write_text(var_tex, encoding="utf-8")

    with Path("twise_summary.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["ID", "Feature", "VariabilityType", "SelectedCount", "TotalConfigs", "Percentage"])
        for fid, fname, vtype in FEATURES:
            cnt = counts[fname]
            writer.writerow([fid, fname, vtype, cnt, n, f"{(cnt / n) * 100:.2f}"])

    print("\nFile berhasil dibuat:")
    print("- table_feature_frequency.tex")
    print("- table_twise_variants.tex")
    print("- twise_summary.csv")


if __name__ == "__main__":
    main()