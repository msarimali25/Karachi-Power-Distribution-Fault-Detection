import sys

try:
    import tkinter as tk
    from tkinter import ttk, simpledialog, messagebox
except ImportError:          # lets the tests run on machines without Tk
    tk = None

INF = float("inf")



#  CUSTOM LINEAR DATA STRUCTURES

class _Node:
    """Single node of a singly linked list."""
    __slots__ = ("value", "next")

    def __init__(self, value, nxt=None):
        self.value = value
        self.next = nxt


class Stack:
    """LIFO stack built on a linked list.  push/pop/peek are all O(1).
    Used for: (1) undo history of faults/repairs, (2) rebuilding a route
    from destination back to source."""

    def __init__(self):
        self._top = None
        self._size = 0

    def push(self, value):
        self._top = _Node(value, self._top)
        self._size += 1

    def pop(self):
        if self._top is None:
            raise IndexError("pop from empty stack")
        node = self._top
        self._top = node.next
        self._size -= 1
        return node.value

    def peek(self):
        if self._top is None:
            raise IndexError("peek at empty stack")
        return self._top.value

    def is_empty(self):
        return self._top is None

    def __len__(self):
        return self._size


class Queue:
    """FIFO queue built on a linked list with head and tail pointers.
    enqueue/dequeue are O(1).  Used for BFS (finding energized areas)."""

    def __init__(self):
        self._head = None
        self._tail = None
        self._size = 0

    def enqueue(self, value):
        node = _Node(value)
        if self._tail is None:
            self._head = self._tail = node
        else:
            self._tail.next = node
            self._tail = node
        self._size += 1

    def dequeue(self):
        if self._head is None:
            raise IndexError("dequeue from empty queue")
        node = self._head
        self._head = node.next
        if self._head is None:
            self._tail = None
        self._size -= 1
        return node.value

    def is_empty(self):
        return self._head is None

    def __len__(self):
        return self._size


# =============================================================================
#  CUSTOM NON-LINEAR DATA STRUCTURE : GRAPH
# =============================================================================
class Graph:
    """Weighted, undirected graph stored as an adjacency list of tuples.

        nodes[i] = (name, kind, voltage, x, y)      one tuple per substation
        edges[k] = (i, j, km)                       one tuple per line
        adj[i]   = [(j, km, k), ...]                neighbours of substation i

    i, j are substation numbers (positions in `nodes`); k is a line number
    (position in `edges`).  A power grid is sparse (few lines per
    substation), so an adjacency list needs O(V + E) memory instead of the
    O(V^2) of a matrix."""

    def __init__(self):
        self.nodes = []
        self.edges = []
        self.adj = []

    def size(self):
        return len(self.nodes)

    def index_of(self, name):
        """Linear search for a substation by name.  O(V).  -1 if missing."""
        for i in range(len(self.nodes)):
            if self.nodes[i][0] == name:
                return i
        return -1

    def add_node(self, name, kind, voltage, x, y):
        if self.index_of(name) != -1:
            raise ValueError(f"Substation '{name}' already exists.")
        self.nodes.append((name, kind, voltage, x, y))
        self.adj.append([])
        return len(self.nodes) - 1

    def find_edge(self, i, j):
        """Line number of the line between i and j, or -1.  O(degree)."""
        for (v, km, k) in self.adj[i]:
            if v == j:
                return k
        return -1

    def add_edge(self, i, j, km):
        if i == j:
            raise ValueError("A line must connect two different substations.")
        if km <= 0:
            raise ValueError("Line length must be greater than zero.")
        if self.find_edge(i, j) != -1:
            raise ValueError(f"A line between {self.nodes[i][0]} and "
                             f"{self.nodes[j][0]} already exists.")
        k = len(self.edges)
        self.edges.append((i, j, km))
        self.adj[i].append((j, km, k))
        self.adj[j].append((i, km, k))
        return k


# =============================================================================
#  POWER NETWORK LOGIC (no GUI code in here)
# =============================================================================
class GridNetwork:
    def __init__(self):
        self.graph = Graph()
        self.node_down = []         # list of bool, one per substation
        self.line_down = []         # list of bool, one per line
        self.history = Stack()      # stack of (action, number) tuples

    # ---------------- building the network ----------------
    def add_substation(self, name, kind="Grid", voltage="132 kV", x=0, y=0):
        name = name.strip()
        if not name:
            raise ValueError("Substation name cannot be empty.")
        self.graph.add_node(name, kind, voltage, x, y)
        self.node_down.append(False)

    def add_line(self, a, b, km):
        i, j = self._idx(a), self._idx(b)
        self.graph.add_edge(i, j, km)
        self.line_down.append(False)

    # ---------------- traversal helpers ----------------
    def neighbors(self, u, respect_faults=True):
        """List of (neighbor, km) tuples reachable from u over healthy lines."""
        result = []
        for (v, km, k) in self.graph.adj[u]:
            if respect_faults and (self.node_down[v] or self.line_down[k]):
                continue
            result.append((v, km))
        return result

    def energized(self):
        """BFS with the custom Queue from every healthy generation point.
        Returns a list of bool (one per substation).  O(V + E)."""
        live = [False] * self.graph.size()
        q = Queue()
        for i in range(self.graph.size()):
            if self.graph.nodes[i][1] == "Generation" and not self.node_down[i]:
                live[i] = True
                q.enqueue(i)
        while not q.is_empty():
            u = q.dequeue()
            for (v, km) in self.neighbors(u):
                if not live[v]:
                    live[v] = True
                    q.enqueue(v)
        return live

    def status_of(self, i, live=None):
        if self.node_down[i]:
            return "faulted"
        if live is None:
            live = self.energized()
        return "energized" if live[i] else "disconnected"

    def is_energized(self, name):
        return self.energized()[self._idx(name)]

    def areas(self):
        """Returns (energized, disconnected, faulted) as sorted name lists."""
        live = self.energized()
        on, off, bad = [], [], []
        for i in range(self.graph.size()):
            name = self.graph.nodes[i][0]
            if self.node_down[i]:
                bad.append(name)
            elif live[i]:
                on.append(name)
            else:
                off.append(name)
        return sorted(on), sorted(off), sorted(bad)

    def faulted_line_names(self):
        out = []
        for k in range(len(self.graph.edges)):
            if self.line_down[k]:
                i, j, km = self.graph.edges[k]
                out.append(f"{self.graph.nodes[i][0]} - {self.graph.nodes[j][0]}")
        return sorted(out)

    # ---------------- shortest route (Dijkstra, array scan) ----------------
    def shortest_path(self, src, dst, respect_faults=True):
        """Dijkstra's algorithm.  Instead of a heap, the closest unvisited
        substation is found by scanning the distance list: O(V^2).
        Returns (path_of_names, total_km) or (None, INF) if unreachable."""
        s, t = self._idx(src), self._idx(dst)
        if respect_faults and (self.node_down[s] or self.node_down[t]):
            return None, INF

        n = self.graph.size()
        dist = [INF] * n
        parent = [-1] * n
        done = [False] * n
        dist[s] = 0.0
        for _ in range(n):
            u, best = -1, INF
            for i in range(n):               # pick closest unvisited
                if not done[i] and dist[i] < best:
                    u, best = i, dist[i]
            if u == -1:                      # nothing reachable is left
                break
            done[u] = True
            if u == t:
                break
            for (v, km) in self.neighbors(u, respect_faults):
                if dist[u] + km < dist[v]:
                    dist[v] = dist[u] + km
                    parent[v] = u
        if not done[t]:
            return None, INF

        # walk back dst -> src pushing on a Stack, then pop to get src -> dst
        st = Stack()
        cur = t
        while cur != s:
            st.push(cur)
            cur = parent[cur]
        st.push(s)
        path = []
        while not st.is_empty():
            path.append(self.graph.nodes[st.pop()][0])
        return path, dist[t]

    # ---------------- faults, repairs, undo ----------------
    def fault_node(self, name):
        i = self._idx(name)
        if self.node_down[i]:
            raise ValueError(f"{name} is already faulted.")
        self.node_down[i] = True
        self.history.push(("fault_node", i))

    def repair_node(self, name):
        i = self._idx(name)
        if not self.node_down[i]:
            raise ValueError(f"{name} is not faulted.")
        self.node_down[i] = False
        self.history.push(("repair_node", i))

    def fault_line(self, a, b):
        k = self._edge_id(a, b)
        if self.line_down[k]:
            raise ValueError(f"Line {a} - {b} is already faulted.")
        self.line_down[k] = True
        self.history.push(("fault_line", k))

    def repair_line(self, a, b):
        k = self._edge_id(a, b)
        if not self.line_down[k]:
            raise ValueError(f"Line {a} - {b} is not faulted.")
        self.line_down[k] = False
        self.history.push(("repair_line", k))

    def undo(self):
        """Reverse the most recent fault/repair.  O(1).
        Returns (action, readable_target)."""
        if self.history.is_empty():
            raise ValueError("Nothing to undo.")
        action, number = self.history.pop()
        if action == "fault_node":
            self.node_down[number] = False
        elif action == "repair_node":
            self.node_down[number] = True
        elif action == "fault_line":
            self.line_down[number] = False
        elif action == "repair_line":
            self.line_down[number] = True
        if action.endswith("node"):
            target = self.graph.nodes[number][0]
        else:
            i, j, km = self.graph.edges[number]
            target = f"{self.graph.nodes[i][0]} - {self.graph.nodes[j][0]}"
        return action, target

    def line_report(self, a, b):
        """Text status of one line section."""
        k = self._edge_id(a, b)
        i, j, km = self.graph.edges[k]
        if self.line_down[k]:
            return f"Line {a} - {b}: FAULTED."
        if self.node_down[i] or self.node_down[j]:
            return f"Line {a} - {b}: healthy, but an end substation is faulted."
        live = self.energized()
        if live[i] and live[j]:
            return f"Line {a} - {b}: healthy and energized."
        return f"Line {a} - {b}: healthy but CUT OFF from supply."

    # ---------------- validation ----------------
    def _idx(self, name):
        i = self.graph.index_of(name)
        if i == -1:
            raise ValueError(f"Unknown substation: '{name}'")
        return i

    def _edge_id(self, a, b):
        i, j = self._idx(a), self._idx(b)
        k = self.graph.find_edge(i, j)
        if k == -1:
            raise ValueError(f"No line between {a} and {b}.")
        return k


# =============================================================================
#  SAMPLE NETWORK  (illustrative Karachi model; x, y are canvas pixels)
# =============================================================================
def build_karachi_network():
    net = GridNetwork()
    # Generation / supply points
    gen = [
        ("NTDC Dhabeji",  "220 kV", 770, 70),
        ("Bin Qasim PS",  "220 kV", 730, 440),
        ("Korangi CCPP",  "220 kV", 610, 490),
    ]
    for name, v, x, y in gen:
        net.add_substation(name, "Generation", v, x, y)
    # Grid stations / distribution substations
    grids = [
        ("North Karachi",   "132 kV", 330,  80),
        ("Orangi",          "132 kV", 140, 150),
        ("SITE",            "132 kV", 230, 210),
        ("Nazimabad",       "132 kV", 335, 200),
        ("Gulshan-e-Iqbal", "132 kV", 450, 240),
        ("NED University",  "66 kV",  530, 175),
        ("Gulistan-e-Johar", "132 kV", 550, 290),
        ("Airport",         "132 kV", 640, 195),
        ("Malir",           "132 kV", 705, 250),
        ("Landhi",          "132 kV", 690, 340),
        ("Korangi",         "132 kV", 595, 400),
        ("Saddar",          "132 kV", 355, 370),
        ("Clifton",         "132 kV", 320, 480),
        ("DHA",             "132 kV", 440, 480),
    ]
    for name, v, x, y in grids:
        net.add_substation(name, "Grid", v, x, y)

    lines = [   # (from, to, approx km)
        ("NTDC Dhabeji", "Malir", 28), ("NTDC Dhabeji", "Bin Qasim PS", 22),
        ("Bin Qasim PS", "Landhi", 14), ("Bin Qasim PS", "Korangi CCPP", 16),
        ("Korangi CCPP", "Korangi", 5), ("Korangi", "Landhi", 8),
        ("Korangi", "DHA", 10), ("Korangi", "Saddar", 14),
        ("Landhi", "Malir", 9), ("Malir", "Airport", 8),
        ("Malir", "Gulistan-e-Johar", 9), ("Airport", "Gulistan-e-Johar", 7),
        ("Airport", "Gulshan-e-Iqbal", 10), ("Gulistan-e-Johar", "Gulshan-e-Iqbal", 6),
        ("Gulshan-e-Iqbal", "NED University", 3), ("NED University", "Gulistan-e-Johar", 4),
        ("Gulshan-e-Iqbal", "Nazimabad", 8), ("Gulshan-e-Iqbal", "North Karachi", 10),
        ("North Karachi", "Nazimabad", 7), ("North Karachi", "Orangi", 12),
        ("Nazimabad", "SITE", 6), ("SITE", "Orangi", 7),
        ("SITE", "Saddar", 11), ("Nazimabad", "Saddar", 9),
        ("Saddar", "Clifton", 7), ("Clifton", "DHA", 6), ("DHA", "Saddar", 9),
    ]
    for a, b, km in lines:
        net.add_line(a, b, km)
    return net


# =============================================================================
#  GUI
# =============================================================================
if tk is not None:

    class App(tk.Tk):
        R = 15  # node radius

        COLORS = {"energized": "#4CAF50", "faulted": "#E53935",
                  "disconnected": "#9E9E9E"}

        def __init__(self, net):
            super().__init__()
            self.title("Karachi Power Distribution & Fault Detection")
            self.net = net
            self.route_normal = None
            self.route_actual = None
            self.pending = None          # substation waiting to be placed
            self.click_turn = 0          # alternates A / B on canvas clicks
            self.var_a = tk.StringVar()
            self.var_b = tk.StringVar()

            self.canvas = tk.Canvas(self, width=840, height=560, bg="white",
                                    highlightthickness=1,
                                    highlightbackground="#888")
            self.canvas.grid(row=0, column=0, padx=6, pady=6)
            self.canvas.bind("<Button-1>", self.on_click)

            panel = ttk.Frame(self)
            panel.grid(row=0, column=1, sticky="ns", padx=6, pady=6)
            self.build_panel(panel)
            self.refresh()
            self.say("Click two substations on the map (or use the dropdowns) "
                     "to choose A and B.")

        # ---------- layout ----------
        def build_panel(self, p):
            ttk.Label(p, text="Selected substations", font=("Arial", 11, "bold")
                      ).pack(anchor="w")
            ttk.Label(p, text="A:").pack(anchor="w")
            self.cb_a = ttk.Combobox(p, textvariable=self.var_a, width=26,
                                     state="readonly")
            self.cb_a.pack(anchor="w")
            ttk.Label(p, text="B:").pack(anchor="w")
            self.cb_b = ttk.Combobox(p, textvariable=self.var_b, width=26,
                                     state="readonly")
            self.cb_b.pack(anchor="w", pady=(0, 6))

            buttons = [
                ("Add Substation", self.do_add_substation),
                ("Add Line (A - B)", self.do_add_line),
                ("Fault Line (A - B)", self.do_fault_line),
                ("Fault Substation (A)", self.do_fault_node),
                ("Repair Line (A - B)", self.do_repair_line),
                ("Repair Substation (A)", self.do_repair_node),
                ("Check Line (A - B)", self.do_check_line),
                ("Shortest Route (A to B)", self.do_shortest),
                ("Find Alternate Route", self.do_alternate),
                ("Undo Last Fault/Repair", self.do_undo),
                ("Clear Route Highlight", self.do_clear_route),
            ]
            for text, cmd in buttons:
                ttk.Button(p, text=text, command=cmd, width=28).pack(pady=1)

            ttk.Label(p, text="Network status", font=("Arial", 11, "bold")
                      ).pack(anchor="w", pady=(8, 0))
            self.txt = tk.Text(p, width=34, height=14, wrap="word",
                               state="disabled", font=("Arial", 9))
            self.txt.pack()
            self.msg = ttk.Label(p, text="", wraplength=250, foreground="#0D47A1")
            self.msg.pack(anchor="w", pady=4)

        # ---------- helpers ----------
        def say(self, text):
            self.msg.config(text=text)

        def warn(self, text):
            messagebox.showwarning("Cannot do that", text)
            self.say(text)

        def attempt(self, func, *args):
            """Run a network operation.  Returns (True, result) on success,
            or shows the error and returns (False, None)."""
            try:
                return True, func(*args)
            except (ValueError, IndexError) as e:
                self.warn(str(e))
                return False, None

        def need_a(self):
            if not self.var_a.get():
                self.warn("Select substation A first.")
                return None
            return self.var_a.get()

        def need_ab(self):
            if not self.var_a.get() or not self.var_b.get():
                self.warn("Select both substation A and B first.")
                return None
            return self.var_a.get(), self.var_b.get()

        def node_at(self, x, y):
            for (name, kind, voltage, nx, ny) in self.net.graph.nodes:
                if (nx - x) ** 2 + (ny - y) ** 2 <= (self.R + 4) ** 2:
                    return name
            return None

        def point_of(self, name):
            node = self.net.graph.nodes[self.net.graph.index_of(name)]
            return node[3], node[4]

        # ---------- canvas click ----------
        def on_click(self, event):
            if self.pending:
                name, voltage = self.pending
                self.pending = None
                ok, _ = self.attempt(self.net.add_substation, name, "Grid",
                                     voltage, event.x, event.y)
                if ok:
                    self.say(f"Added substation '{name}'. "
                             "Now connect it with Add Line.")
                self.refresh()
                return
            name = self.node_at(event.x, event.y)
            if name:
                (self.var_a if self.click_turn == 0 else self.var_b).set(name)
                self.click_turn = 1 - self.click_turn
                self.redraw()

        # ---------- button actions ----------
        def do_add_substation(self):
            name = simpledialog.askstring("Add Substation", "Substation name:",
                                          parent=self)
            if not name:
                return
            if self.net.graph.index_of(name.strip()) != -1:
                self.warn(f"Substation '{name.strip()}' already exists.")
                return
            volt = simpledialog.askstring("Add Substation", "Voltage level:",
                                          initialvalue="132 kV", parent=self) or "132 kV"
            self.pending = (name.strip(), volt)
            self.say(f"Click an empty spot on the map to place '{name.strip()}'.")

        def do_add_line(self):
            ab = self.need_ab()
            if not ab:
                return
            km = simpledialog.askfloat("Add Line", f"Length of {ab[0]} - {ab[1]} (km):",
                                       minvalue=0.1, parent=self)
            if km is None:
                return
            ok, _ = self.attempt(self.net.add_line, ab[0], ab[1], km)
            if ok:
                self.say(f"Added line {ab[0]} - {ab[1]} ({km:g} km).")
                self.after_change()

        def do_fault_line(self):
            ab = self.need_ab()
            if ab:
                ok, _ = self.attempt(self.net.fault_line, *ab)
                if ok:
                    self.say(f"Fault injected on line {ab[0]} - {ab[1]}.")
                    self.after_change()

        def do_fault_node(self):
            a = self.need_a()
            if a:
                ok, _ = self.attempt(self.net.fault_node, a)
                if ok:
                    self.say(f"Fault injected at {a}.")
                    self.after_change()

        def do_repair_line(self):
            ab = self.need_ab()
            if ab:
                ok, _ = self.attempt(self.net.repair_line, *ab)
                if ok:
                    self.say(f"Line {ab[0]} - {ab[1]} repaired.")
                    self.after_change()

        def do_repair_node(self):
            a = self.need_a()
            if a:
                ok, _ = self.attempt(self.net.repair_node, a)
                if ok:
                    self.say(f"{a} repaired.")
                    self.after_change()

        def do_check_line(self):
            ab = self.need_ab()
            if ab:
                ok, result = self.attempt(self.net.line_report, *ab)
                if ok:
                    self.say(result)

        def do_shortest(self):
            ab = self.need_ab()
            if not ab:
                return
            ok, res = self.attempt(self.net.shortest_path, ab[0], ab[1])
            if not ok:
                return
            path, km = res
            self.route_normal = None
            self.route_actual = path
            if path is None:
                self.say(f"No working route from {ab[0]} to {ab[1]}.")
            else:
                self.say(f"Shortest route ({km:g} km): " + " > ".join(path))
            self.redraw()

        def do_alternate(self):
            ab = self.need_ab()
            if not ab:
                return
            ok1, normal = self.attempt(self.net.shortest_path, ab[0], ab[1], False)
            ok2, actual = self.attempt(self.net.shortest_path, ab[0], ab[1], True)
            if not (ok1 and ok2):
                return
            (p_norm, d_norm), (p_act, d_act) = normal, actual
            self.route_normal = p_norm
            self.route_actual = p_act
            if p_act is None:
                self.say("No alternate route exists: the destination is cut off.")
            elif p_act == p_norm:
                self.say(f"Normal route is still healthy ({d_norm:g} km). "
                         "No detour needed.")
            else:
                self.say(f"Detour found: {d_act:g} km instead of {d_norm:g} km "
                         f"(+{d_act - d_norm:g} km).  Orange dashed = normal, "
                         "blue = alternate.")
            self.redraw()

        def do_undo(self):
            ok, res = self.attempt(self.net.undo)
            if ok:
                action, target = res
                self.say(f"Undid: {action.replace('_', ' ')} {target}")
                self.after_change()

        def do_clear_route(self):
            self.route_normal = self.route_actual = None
            self.redraw()

        def after_change(self):
            self.route_normal = self.route_actual = None
            self.refresh()

        # ---------- drawing ----------
        def refresh(self):
            names = sorted(node[0] for node in self.net.graph.nodes)
            self.cb_a["values"] = names
            self.cb_b["values"] = names
            self.redraw()
            self.update_status_text()

        def update_status_text(self):
            on, off, bad = self.net.areas()
            bad_lines = self.net.faulted_line_names()
            lines = [f"Energized ({len(on)}):", ", ".join(on) or "none", "",
                     f"Disconnected ({len(off)}):", ", ".join(off) or "none", "",
                     f"Faulted substations ({len(bad)}):", ", ".join(bad) or "none", "",
                     f"Faulted lines ({len(bad_lines)}):",
                     "; ".join(bad_lines) or "none"]
            self.txt.config(state="normal")
            self.txt.delete("1.0", "end")
            self.txt.insert("1.0", "\n".join(lines))
            self.txt.config(state="disabled")

        def redraw(self):
            c, net = self.canvas, self.net
            g = net.graph
            c.delete("all")
            live = net.energized()

            # lines
            for k in range(len(g.edges)):
                i, j, w = g.edges[k]
                xa, ya = g.nodes[i][3], g.nodes[i][4]
                xb, yb = g.nodes[j][3], g.nodes[j][4]
                if net.line_down[k]:
                    c.create_line(xa, ya, xb, yb, fill="#E53935", width=3, dash=(5, 3))
                elif live[i] and live[j]:
                    c.create_line(xa, ya, xb, yb, fill="#2E7D32", width=2)
                else:
                    c.create_line(xa, ya, xb, yb, fill="#BDBDBD", width=2)
                c.create_text((xa + xb) / 2, (ya + yb) / 2, text=f"{w:g}",
                              fill="#555", font=("Arial", 8), tags="lbl")

            # route overlays
            self.draw_route(self.route_normal, "#FB8C00", 6, (6, 4))
            self.draw_route(self.route_actual, "#1E88E5", 4, None)

            # substations
            for i in range(g.size()):
                name, kind, voltage, x, y = g.nodes[i]
                fill = self.COLORS[net.status_of(i, live)]
                outline = "black"
                width = 1
                if name in (self.var_a.get(), self.var_b.get()):
                    outline, width = "#1E88E5", 4
                if kind == "Generation":
                    c.create_rectangle(x - 16, y - 16, x + 16, y + 16, fill=fill,
                                       outline=outline, width=width)
                    c.create_text(x, y, text="G", fill="white", font=("Arial", 10, "bold"))
                else:
                    c.create_oval(x - self.R, y - self.R, x + self.R, y + self.R,
                                  fill=fill, outline=outline, width=width)
                c.create_text(x, y + 28, text=name, font=("Arial", 8, "bold"))

            # legend
            c.create_text(10, 540, anchor="w", font=("Arial", 8),
                          text="Green = energized | Grey = disconnected | Red = faulted | "
                               "Square (G) = generation/supply | Numbers = line length (km)")

        def draw_route(self, path, color, width, dash):
            if not path or len(path) < 2:
                return
            for idx in range(len(path) - 1):
                xa, ya = self.point_of(path[idx])
                xb, yb = self.point_of(path[idx + 1])
                opts = {"fill": color, "width": width}
                if dash:
                    opts["dash"] = dash
                self.canvas.create_line(xa, ya, xb, yb, **opts)


# =============================================================================
#  TEST CASES  (python karachi_grid.py --test)
# =============================================================================
def run_tests():
    results = []

    def check(name, condition):
        results.append((name, bool(condition)))
        print(("PASS  " if condition else "FAIL  ") + name)

    def raises(exc, func, *args):
        try:
            func(*args)
        except exc:
            return True
        except Exception:
            return False
        return False

    # --- custom linear structures ---
    s = Stack()
    for i in (1, 2, 3):
        s.push(i)
    check("Stack: LIFO order", [s.pop(), s.pop(), s.pop()] == [3, 2, 1])
    check("Stack: pop on empty raises IndexError", raises(IndexError, s.pop))

    q = Queue()
    for i in (1, 2, 3):
        q.enqueue(i)
    check("Queue: FIFO order", [q.dequeue(), q.dequeue(), q.dequeue()] == [1, 2, 3])
    check("Queue: dequeue on empty raises IndexError", raises(IndexError, q.dequeue))

    # --- full Karachi network ---
    net = build_karachi_network()
    result = net.shortest_path("Saddar", "Clifton")

    def change_result():
        result[1] = 0            # tuples cannot be modified

    check("Tuple: a route result is an immutable (path, km) pair",
          isinstance(result, tuple) and len(result) == 2
          and raises(TypeError, change_result))

    on, off, bad = net.areas()
    check("Healthy network: every substation energized",
          len(on) == net.graph.size() and not off and not bad)

    path, km = net.shortest_path("Bin Qasim PS", "Clifton")
    check("Shortest route: starts/ends correctly and has positive length",
          path and path[0] == "Bin Qasim PS" and path[-1] == "Clifton" and km > 0)

    p, k = net.shortest_path("Saddar", "Saddar")
    check("Boundary: route from a substation to itself is 0 km", p == ["Saddar"] and k == 0)

    # fault on a line that has a backup (Clifton is also fed through DHA)
    before_p, before_km = net.shortest_path("Saddar", "Clifton")
    net.fault_line("Saddar", "Clifton")
    after_p, after_km = net.shortest_path("Saddar", "Clifton")
    check("Fault with backup: Clifton still energized", net.is_energized("Clifton"))
    check("Fault with backup: detour found, longer than normal route",
          after_p and after_p != before_p and after_km > before_km)
    check("Fault with backup: detour avoids the faulted line",
          after_p == ["Saddar", "DHA", "Clifton"] and after_km == 15)

    # fault on a substation
    net.fault_node("Gulshan-e-Iqbal")
    on, off, bad = net.areas()
    check("Faulted substation is reported faulted, not disconnected",
          "Gulshan-e-Iqbal" in bad and "Gulshan-e-Iqbal" not in off)
    check("Network heals around a faulted node (NED still fed via Johar)",
          "NED University" in on)
    check("Route to a faulted substation is impossible",
          net.shortest_path("Saddar", "Gulshan-e-Iqbal")[0] is None)

    # undo
    net.undo()
    net.undo()
    check("Undo restores the original healthy state",
          not any(net.line_down) and not any(net.node_down)
          and all(net.energized()))
    check("Undo on empty history raises error", raises(ValueError, net.undo))

    # --- small network: sole link and source failure ---
    tiny = GridNetwork()
    tiny.add_substation("Gen", "Generation", x=0, y=0)
    tiny.add_substation("A", x=1, y=1)
    tiny.add_substation("B", x=2, y=2)
    tiny.add_line("Gen", "A", 5)
    tiny.add_line("A", "B", 4)
    tiny.fault_line("A", "B")
    check("Sole link fault: B becomes disconnected", "B" in tiny.areas()[1])
    check("Sole link fault: route to B is unreachable (None, inf)",
          tiny.shortest_path("Gen", "B") == (None, INF))
    tiny.undo()
    tiny.fault_node("Gen")
    check("Source fault: whole network disconnected",
          tiny.areas()[1] == ["A", "B"] and not tiny.areas()[0])

    # --- invalid input ---
    check("Duplicate substation rejected",
          raises(ValueError, tiny.add_substation, "A"))
    check("Line to a non-existent substation rejected",
          raises(ValueError, tiny.add_line, "A", "Ghost", 3))
    check("Duplicate line rejected", raises(ValueError, tiny.add_line, "Gen", "A", 3))
    check("Zero/negative line length rejected",
          raises(ValueError, tiny.add_line, "Gen", "B", 0))
    check("Faulting a non-existent line rejected",
          raises(ValueError, tiny.fault_line, "Gen", "B"))
    check("Route with unknown substation rejected",
          raises(ValueError, tiny.shortest_path, "Gen", "Ghost"))

    passed = sum(1 for _, ok in results if ok)
    print(f"\n{passed}/{len(results)} tests passed")
    return passed == len(results)


# =============================================================================
if __name__ == "__main__":
    if "--test" in sys.argv:
        sys.exit(0 if run_tests() else 1)
    if tk is None:
        print("Tkinter is not available on this Python installation.")
        sys.exit(1)
    App(build_karachi_network()).mainloop()
