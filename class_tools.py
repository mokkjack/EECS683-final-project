#class_tools.py

# === [Section 01] === #
# Python Library    
# ==================== #

import re
import math
import networkx as nx
import pandas as pd
from pathlib import Path
from time import sleep

# === [Section 02] === #
# Python Classes    
# ==================== #

# Feature Extractor Class
class FeatureExtractor:
    def __init__(self, netListPath):
        self.filepath = netListPath
        self.top_module = None
        self.seq_observ_penalty = 1

        self.graph = nx.DiGraph()
        self.nets = set()
        self.primary_inputs = set()
        self.primary_outputs = set()
        self.flipflops = set()
        self.clock_nets = set()
        self.gates = []

        self.CC0 = {}
        self.CC1 = {}
        self.CO = {}
        self.depth_from_primary_input = {}
        self.dist_to_primary_output = {}

        self._parsenetlist()
        self._build_graph()
        self._compute_scoap()
        self._compute_distances()

    def _extract_top_module_body(self, text):
        """Returns the body of the target top-level module (default: last module in file)."""
        modules = re.findall(
            r'\bmodule\s+(\w+)\s*(?:\([^;]*\))?\s*;(.*?)\bendmodule\b',
            text,
            flags=re.DOTALL | re.IGNORECASE,
        )
        if not modules:
            return text

        if self.top_module:
            for mod_name, _, mod_body in modules:
                if mod_name == self.top_module:
                    return mod_body
        return max(modules, key=lambda m: m[1].count(";"))[1]

    def _expand_net_names(self, raw_name: str, width_map: dict[str, tuple[int, int]]) -> list[str]:
        name = raw_name.strip()
        if not name or re.fullmatch(r"(?:1'b0|1'b1|0|1)", name):
            return [name] if name else []
        # If already bit-indexed like n13[0], keep as-is
        if re.fullmatch(r"\w+\[\d+\]", name):
            return [name]
        # If vector declaration like wire [2:0] n13 -> expand n13[2]..n13[0]
        if name in width_map:
            msb, lsb = width_map[name]
            step = -1 if msb >= lsb else 1
            return [f"{name}[{i}]" for i in range(msb, lsb + step, step)]
        return [name]

    def _parse_range_and_names(self, stmt: str, prefix_pattern: str):
        m_range = re.search(rf"{prefix_pattern}\s+(?:wire\s+|reg\s+)?\[(\d+)\s*:\s*(\d+)\]", stmt, flags=re.IGNORECASE)
        width = (int(m_range.group(1)), int(m_range.group(2))) if m_range else None
        cleaned = re.sub(rf"{prefix_pattern}\s+(?:wire\s+|reg\s+)?(?:\[[^\]]+\]\s*)?", "", stmt, flags=re.IGNORECASE)
        names = [tok.strip() for tok in cleaned.split(",") if tok.strip()]
        return width, names

    
    def _parsenetlist(self):
        with open(self.filepath, "r", encoding="utf-8") as f:
            content = f.read()

        content = re.sub(r"//.*?$", "", content, flags=re.MULTILINE)
        content = re.sub(r"/\*.*?\*/", "", content, flags=re.DOTALL)
        top_body = self._extract_top_module_body(content)

        print("File:", self.filepath, "| Exists:", Path(self.filepath).exists(), "| Chars:", len(content))
        print("Top body preview:", repr(top_body[:200]))

        normalized_body = re.sub(r"\s+", " ", top_body)
        statements = [s.strip() for s in normalized_body.split(";") if s.strip()]
        gate_pattern = re.compile(
            r"^(and|nand|or|nor|not|buf|xor|xnor|dff)\s+(\w+)?\s*\((.*)\)$",
            re.IGNORECASE,
        )

        vec_bounds: dict[str, tuple[int, int]] = {}
        declared_inputs: list[tuple[str, tuple[int, int] | None]] = []
        declared_outputs: list[tuple[str, tuple[int, int] | None]] = []
        declared_wires: list[tuple[str, tuple[int, int] | None]] = []
        raw_gates = []

        for stmt in statements:
            if re.match(r"^(module|endmodule|reg|integer|parameter)\b", stmt, re.IGNORECASE):
                continue

            if re.match(r"^input\b", stmt, re.IGNORECASE):
                width, names = self._parse_range_and_names(stmt, r"input")
                for n in names:
                    if width:
                        vec_bounds[n] = width
                    declared_inputs.append((n, width))

            elif re.match(r"^output\b", stmt, re.IGNORECASE):
                width, names = self._parse_range_and_names(stmt, r"output")
                for n in names:
                    if width:
                        vec_bounds[n] = width
                    declared_outputs.append((n, width))

            elif re.match(r"^wire\b", stmt, re.IGNORECASE):
                width, names = self._parse_range_and_names(stmt, r"wire")
                for n in names:
                    if width:
                        vec_bounds[n] = width
                    declared_wires.append((n, width))

            else:
                match = gate_pattern.match(stmt)
                if match:
                    gatetype = match.group(1).lower()
                    args = [a.strip() for a in match.group(3).split(",") if a.strip()]
                    raw_gates.append((gatetype, args))

        # Register expanded nets
        for n, w in declared_inputs:
            if re.fullmatch(r"(?:ck|clk|clock)", n, re.IGNORECASE):
                self.clock_nets.add(n)
            else:
                expanded = self._expand_net_names(n, {n: w} if w else {})
                self.primary_inputs.update(expanded)
                self.nets.update(expanded)

        for n, w in declared_outputs:
            expanded = self._expand_net_names(n, {n: w} if w else {})
            self.primary_outputs.update(expanded)
            self.nets.update(expanded)

        for n, w in declared_wires:
            expanded = self._expand_net_names(n, {n: w} if w else {})
            self.nets.update(expanded)

        # Register gates (supporting both positional and named-port DFFs)
        for gatetype, args in raw_gates:
            if gatetype == "dff":
                if any(a.startswith(".") for a in args):
                    port_map = {}
                    for a in args:
                        pm = re.match(r"^\.(\w+)\s*\(\s*([^)]+?)\s*\)$", a)
                        if pm:
                            port_map[pm.group(1).upper()] = pm.group(2).strip()
                    ck = port_map.get("CK", "")
                    q = port_map.get("Q", "")
                    d = port_map.get("D", "")
                    if ck and re.fullmatch(r"(?:ck|clk|clock)", ck, re.IGNORECASE):
                        self.clock_nets.add(ck)
                    if q and d:
                        self.gates.append(("dff", q, [d]))
                        self.nets.update([q, d])
                        self.flipflops.add(q)
                elif len(args) == 3:
                    ck, q, d = args[0], args[1], args[2]
                    if re.fullmatch(r"(?:ck|clk|clock)", ck, re.IGNORECASE):
                        self.clock_nets.add(ck)
                    self.gates.append(("dff", q, [d]))
                    self.nets.update([q, d])
                    self.flipflops.add(q)
            elif len(args) >= 2:
                out_net = args[0]
                in_nets = args[1:]
                self.gates.append((gatetype, out_net, in_nets))
                self.nets.add(out_net)
                self.nets.update(in_nets)



    def _build_graph(self):
        for net in self.nets:
            self.graph.add_node(net)

        for gtype, out_net, in_nets in self.gates:
            for in_net in in_nets:
                if in_net in self.nets and out_net in self.nets:
                    self.graph.add_edge(in_net, out_net, gate=gtype)

    def _compute_scoap(self):
        inf = float("inf")
        for net in self.nets:
            if net in ("1'b0", "0"):
                self.CC0[net] = 0
                self.CC1[net] = inf
            elif net in ("1'b1", "1"):
                self.CC0[net] = inf
                self.CC1[net] = 0
            elif net in self.primary_inputs or net in self.flipflops:
                self.CC0[net] = 1
                self.CC1[net] = 1
            else:
                self.CC0[net] = inf
                self.CC1[net] = inf
            self.CO[net] = inf
        # Forward controllability pass
        changed = True
        while changed:
            changed = False
            for gtype, out_net, in_nets in self.gates:
                if gtype == 'dff':
                    c0_new, c1_new = 1, 1
                elif gtype in ('not', 'buf'):
                    src = in_nets[0]
                    c0_new = (self.CC1[src] + 1) if gtype == 'not' else (self.CC0[src] + 1)
                    c1_new = (self.CC0[src] + 1) if gtype == 'not' else (self.CC1[src] + 1)
                elif gtype == 'and':
                    c0_new = min(self.CC0[n] for n in in_nets) + 1
                    c1_new = sum(self.CC1[n] for n in in_nets) + 1
                elif gtype == 'nand':
                    c0_new = sum(self.CC1[n] for n in in_nets) + 1
                    c1_new = min(self.CC0[n] for n in in_nets) + 1
                elif gtype == 'or':
                    c0_new = sum(self.CC0[n] for n in in_nets) + 1
                    c1_new = min(self.CC1[n] for n in in_nets) + 1
                elif gtype == 'nor':
                    c0_new = min(self.CC1[n] for n in in_nets) + 1
                    c1_new = sum(self.CC0[n] for n in in_nets) + 1
                elif gtype in ('xor', 'xnor') and len(in_nets) >= 2:
                    c0_acc, c1_acc = self.CC0[in_nets[0]], self.CC1[in_nets[0]]
                    for n in in_nets[1:]:
                        c0_acc, c1_acc = (min(c0_acc + self.CC0[n], c1_acc + self.CC1[n]), min(c0_acc + self.CC1[n], c1_acc + self.CC0[n]),)
                    if gtype == 'xor':
                        c0_new, c1_new = c0_acc + 1, c1_acc + 1
                    else:
                        c0_new, c1_new = c1_acc + 1, c0_acc + 1
                else:
                    c0_new, c1_new = 1, 1

                if c0_new < self.CC0[out_net] or c1_new < self.CC1[out_net]:
                    self.CC0[out_net] = min(self.CC0[out_net], c0_new)
                    self.CC1[out_net] = min(self.CC1[out_net], c1_new)
                    changed = True

        # Backward observability pass (propagates across combinational gates and DFFs)
        for po in self.primary_outputs:
            self.CO[po] = 0

        changed = True
        while changed:
            changed = False
            for gtype, out_net, in_nets in self.gates:
                out_co = self.CO[out_net]
                if out_co == inf:
                    continue

                if gtype == 'dff':
                    d_net = in_nets[0]
                    co_new = out_co + self.seq_observ_penalty
                    if co_new < self.CO[d_net]:
                        self.CO[d_net] = co_new
                        changed = True
                    continue

                for i, in_net in enumerate(in_nets):
                    other_nets = [n for j, n in enumerate(in_nets) if j != i]
                    if gtype in ('and', 'nand'):
                        side_cost = sum(self.CC1[n] for n in other_nets)
                    elif gtype in ('or', 'nor'):
                        side_cost = sum(self.CC0[n] for n in other_nets)
                    elif gtype in ('xor', 'xnor'):
                        side_cost = sum(min(self.CC0[n], self.CC1[n]) for n in other_nets)
                    else:
                        side_cost = 0

                    co_new = out_co + side_cost + 1
                    if co_new < self.CO[in_net]:
                        self.CO[in_net] = co_new
                        changed = True

    def _compute_distances(self):
        sources = self.primary_inputs.union(self.flipflops)
        sinks = self.primary_outputs

        for net in self.nets:
            min_pi_dist = float('inf')
            for src in sources:
                if nx.has_path(self.graph, src, net):
                    min_pi_dist = min(min_pi_dist, nx.shortest_path_length(self.graph, src, net))
            self.depth_from_primary_input[net] = min_pi_dist if min_pi_dist != float('inf') else 0

            min_po_dist = float('inf')
            for snk in sinks:
                if nx.has_path(self.graph, net, snk):
                    min_po_dist = min(min_po_dist, nx.shortest_path_length(self.graph, net, snk))
            self.dist_to_primary_output[net] = min_po_dist if min_po_dist != float('inf') else 0


    def extract_features(self):
        """Extracts 12 features (plus PI/PO flags) per net into a pandas DataFrame."""
        records = []
        sentinel = 9999

        for net in sorted(self.nets):
            fan_in = self.graph.in_degree(net)
            fan_out = self.graph.out_degree(net)
            logic_depth = self.depth_from_primary_input[net]

            raw_cc0 = self.CC0.get(net, 1)
            raw_cc1 = self.CC1.get(net, 1)
            raw_co = self.CO.get(net, sentinel)

            cc0 = sentinel if math.isinf(raw_cc0) else raw_cc0
            cc1 = sentinel if math.isinf(raw_cc1) else raw_cc1
            co = sentinel if math.isinf(raw_co) else raw_co

            dist_pi = logic_depth
            dist_po = self.dist_to_primary_output[net]
            rarity_score = math.log2(cc0 + cc1 + 1) * math.log2(co + 1) #checks how rare a signal is in general
            coar = (co + 1.0) / (cc0 + cc1 + 1.0) #Controllability-to-Observability Asymmetry Ratio the imabalance between how hard a circuit net is to control versus how hard it is to observe
            fanout_todepth = (fan_out + 1.0) / (logic_depth + 1.0) #a ratio between how many outputs a gate has compared to how deep it is, trojan circuits tend to have a lower val since trojans tend to be a more sequential and have little fanout increasing logic depth and keeping fanout small pulling down the gate.

            records.append({
                'net_name': net,
                'fan_in': fan_in,
                'fan_out': fan_out,
                'logic_depth': logic_depth,
                'scoap_cc0': cc0,
                'scoap_cc1': cc1,
                'scoap_co': co,
                'dist_to_pi': dist_pi,
                'dist_to_po': dist_po,
                'rarity_score': round(rarity_score, 4),
                'coar_asymmetry': round(coar, 4),
                'fanout_to_depth_ratio': round(fanout_todepth, 4),

                'is_pi': 1 if net in self.primary_inputs else 0,
                'is_po': 1 if net in self.primary_outputs else 0,
            })

        return pd.DataFrame(records)
    

# Test Tool Class
class TestTool:
    # Constructor Method
    def __init__(self):
        VerilogFiles = self._load()
        self.run_detail(VerilogFiles) # *Comment* this Line on Actual Test
        # self.run(VerilogFiles)    # *Uncomment* this Line on Actual Test

    # Load Method
    def _load(self):
        # Local Variables
        VerilogFolder = Path("VerilogFiles")
        VerilogList = []

        # Load Verilog into List
        for file in VerilogFolder.iterdir():
            VerilogList.append(file)

        return VerilogList

    
    # Ignore Comments Method
    def _ignore_c(self, line):
        inspect_line = line.split()

        # Empty Line
        if (len(inspect_line) == 0):
            return False

        # Comment Line
        if (inspect_line[0].startswith("//")):
            return False

        return True

    # Run Detail Method
    def run_detail(self, VerilogFolder):
        for file in VerilogFolder:
            current_file = open(file, "r")
            for raw_line in current_file:
                if (self._ignore_c(raw_line.strip())):
                    print(raw_line.strip())
            sleep(100)

            current_file.close()

        return

    # Run Method
    def run(self, VerilogFiles):
        print(f"\033[93mRunning Tests\033[0m\n")

    # String Method
    def __str__(self):
        pass

    # Representation Method
    def __repr__(self):
        pass