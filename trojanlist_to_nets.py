import re
from pathlib import Path
import pandas as pd


def _expand_vector(name: str, rng: re.Match | None) -> list[str]:
    if not rng:
        return [name]
    msb, lsb = int(rng.group(1)), int(rng.group(2))
    step = -1 if msb >= lsb else 1
    return [f"{name}[{i}]" for i in range(msb, lsb + step, step)]


def build_net_truth_csv(netlist_path: Path, trojan_list_path: Path, out_csv: Path) -> pd.DataFrame:
    netlist_text = netlist_path.read_text(encoding="utf-8")
    trojan_text = trojan_list_path.read_text(encoding="utf-8")

    # Strip comments before parsing
    cleaned_netlist = re.sub(r"//.*?$", "", netlist_text, flags=re.MULTILINE)
    cleaned_netlist = re.sub(r"/\*.*?\*/", "", cleaned_netlist, flags=re.DOTALL)

    # Extract target top module body (prefer 'top', else largest module)
    modules = re.findall(
        r"\bmodule\s+(\w+)\s*(?:\([^;]*\))?\s*;(.*?)\bendmodule\b",
        cleaned_netlist,
        flags=re.DOTALL | re.IGNORECASE,
    )
    if modules:
        top_body = next((body for name, body in modules if name.lower() == "top"), None)
        if top_body is None:
            top_body = max(modules, key=lambda m: m[1].count(";"))[1]
    else:
        top_body = cleaned_netlist

    # Parse Trojan gate names
    m = re.search(r"TROJAN_GATES\s*(.*?)\s*END_TROJAN_GATES", trojan_text, flags=re.DOTALL | re.IGNORECASE)
    raw_gates = (m.group(1) if m else trojan_text).splitlines()
    trojan_gates = {
        line.strip()
        for line in raw_gates
        if line.strip() and not line.strip().upper().startswith(("TROJANED", "TROJAN_GATES", "END_TROJAN_GATES"))
    }

    trojan_nets: set[str] = set()
    all_nets: set[str] = set()

    statements = [s.strip() for s in re.sub(r"\s+", " ", top_body).split(";") if s.strip()]
    gate_pattern = re.compile(r"^(and|nand|or|nor|not|buf|xor|xnor|dff)\s+(\w+)?\s*\((.*)\)$", re.IGNORECASE)

    for stmt in statements:
        if re.match(r"^(?:input|output|wire)\b", stmt, flags=re.IGNORECASE):
            rng = re.search(r"\[(\d+)\s*:\s*(\d+)\]", stmt)
            body = re.sub(
                r"^(?:input|output|wire)\s+(?:wire\s+|reg\s+)?(?:\[[^\]]+\]\s*)?",
                "",
                stmt,
                flags=re.IGNORECASE,
            )
            for tok in body.split(","):
                name = tok.strip()
                if name:
                    all_nets.update(_expand_vector(name, rng))
            continue

        gm = gate_pattern.match(stmt)
        if gm:
            gtype = gm.group(1).lower()
            inst_name = (gm.group(2) or "").strip()
            args = [a.strip() for a in gm.group(3).split(",") if a.strip()]

            out_net = None
            if gtype == "dff" and any(a.startswith(".") for a in args):
                port_map = {}
                for a in args:
                    pm = re.match(r"^\.(\w+)\s*\(\s*([^)]+?)\s*\)$", a)
                    if pm:
                        port_map[pm.group(1).upper()] = pm.group(2).strip()
                out_net = port_map.get("Q")
                for pin_net in port_map.values():
                    if pin_net and not re.fullmatch(r"(?:1'b0|1'b1|0|1)", pin_net):
                        all_nets.add(pin_net)
            elif args:
                out_net = args[0]
                for pin_net in args:
                    if not pin_net.startswith(".") and not re.fullmatch(r"(?:1'b0|1'b1|0|1)", pin_net):
                        all_nets.add(pin_net)

            if inst_name in trojan_gates and out_net:
                trojan_nets.add(out_net)

    rows = [
        {"net_name": net, "label": "Trojan" if net in trojan_nets else "Normal"}
        for net in sorted(all_nets)
    ]
    df = pd.DataFrame(rows)
    df.to_csv(out_csv, index=False)
    return df