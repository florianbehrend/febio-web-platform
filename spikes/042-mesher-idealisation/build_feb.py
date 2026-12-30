"""Generate the FEBio input of the mounting case from any mesh of the seal (spike 2, #42).

The model is the one of spike 1 (spikes/021-oring-febio/NOTES.md), but nothing in it is
entered by hand: the profiles, the interference pull-back and the move onto the flank come
from ``local/case.json`` (idealise.py), and the seal mesh from ``local/mesh_<name>.json``
(meshers.py). A 2D section mesh is revolved into one layer of hex8 / penta6; a 3D mesh of
the wedge solid is used as it is (tet4 / tet10).

    python build_feb.py --mesh gmsh_quad_h0.1 --mu 0.05 --out runs/gmsh_quad_mu0.05
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

HERE = Path(__file__).parent
TRAVEL = 4.0  # mm, mounting travel of the moving part
MATERIALS = {
    # the project partner's material for the reference case (#75): Yeoh, K = 2/D1
    "yeoh": '<material id="1" name="seal" type="Yeoh"><density>1.4e-9</density>'
            "<c1>0.3901</c1><c2>-0.0048</c2><c3>0.0015</c3><k>{k}</k></material>",
    # provisional Neo-Hooke of spec 003 research R12 (uncoupled Mooney-Rivlin with c2 = 0)
    "neo": '<material id="1" name="seal" type="Mooney-Rivlin"><density>1.4e-9</density>'
           "<c1>0.409</c1><c2>0</c2><k>{k}</k></material>",
}
SPRING_K_TOTAL = 0.003  # N/mm per wedge
SPRING_LENGTH = 5.0
SPRING_PRELOAD_TRAVEL = 0.035
FLANK_OVERCLOSURE = 0.005
TET_FACES = ((0, 2, 1), (0, 1, 3), (1, 2, 3), (0, 3, 2))  # outward for a positive tet


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def subdivide(profile, hmax):
    out = [profile[0]]
    for (r0, y0), (r1, y1) in zip(profile, profile[1:]):
        n = max(1, math.ceil(math.hypot(r1 - r0, y1 - y0) / hmax))
        out += [(r0 + (r1 - r0) * k / n, y0 + (y1 - y0) * k / n) for k in range(1, n + 1)]
    return out


def round_corners(run, radius, min_angle=math.radians(20), steps=6):
    """Replace sharp convex or concave corners of an open polyline by arcs of ``radius``.
    A rigid profile with a sharp corner stops the solver when the seal first touches it."""
    out = [run[0]]
    for a, b, c in zip(run, run[1:], run[2:]):
        u = (b[0] - a[0], b[1] - a[1])
        v = (c[0] - b[0], c[1] - b[1])
        lu, lv = math.hypot(*u), math.hypot(*v)
        turn = math.atan2(u[0] * v[1] - u[1] * v[0], u[0] * v[0] + u[1] * v[1])
        t = radius * math.tan(abs(turn) / 2)
        if abs(turn) < min_angle or t > 0.45 * min(lu, lv):
            out.append(b)
            continue
        p0 = (b[0] - u[0] / lu * t, b[1] - u[1] / lu * t)
        side = 1.0 if turn > 0 else -1.0
        centre = (p0[0] - side * u[1] / lu * radius, p0[1] + side * u[0] / lu * radius)
        start = math.atan2(p0[1] - centre[1], p0[0] - centre[0])
        out += [(centre[0] + radius * math.cos(start + turn * k / steps),
                 centre[1] + radius * math.sin(start + turn * k / steps)) for k in range(steps + 1)]
    out.append(run[-1])
    return out


def reachable_corners(case: dict, min_angle=math.radians(20)) -> list[dict]:
    """Sharp convex corners of the moving part that land on the seal during the travel (#117).

    The seal is taken as stretched over its seat (moved outward by the interference). A
    corner is reachable if it starts ahead of the seal and its radius lies inside the seal's
    radial band. ``overlap`` is the radial distance (mm) from the corner to the nearer edge
    of that band: how much the lead-in is too small. Outlines are clockwise, so a convex
    corner turns right."""
    seal, sign, outline = case["seal"], case["travel_sign"], case["mover"]["outline"]
    centre = seal["rc"] + case["interference"]
    found = []
    for a, b, c in zip(outline[-1:] + outline[:-1], outline, outline[1:] + outline[:1]):
        u, v = (b[0] - a[0], b[1] - a[1]), (c[0] - b[0], c[1] - b[1])
        turn = math.atan2(u[0] * v[1] - u[1] * v[0], u[0] * v[0] + u[1] * v[1])
        overlap = seal["r"] - abs(b[0] - centre)
        ahead = (seal["yc"] - b[1]) * sign
        if turn < -min_angle and overlap > 0 and 0 < ahead < TRAVEL + seal["r"]:
            found.append({"r": b[0], "y": b[1], "turn_deg": -math.degrees(turn), "overlap": overlap})
    return found


def near_runs(outline, centre, reach):
    """The parts of a closed outline within ``reach`` of ``centre``, as open polylines."""
    n = len(outline)
    keep = [math.dist(p, centre) <= reach and p[0] > 1e-6 for p in outline]
    if all(keep):
        return [outline + outline[:1]]
    start = next(i for i in range(n) if keep[i] and not keep[i - 1])
    runs, run = [], []
    for k in range(n + 1):
        i = (start + k) % n
        if keep[i] and k < n:
            run.append(outline[i])
        elif run:
            if len(run) > 1:
                runs.append(run)
            run = []
    return runs


def build(case: dict, mesh: dict, mu: float, material: str, k: float, ramp: bool, hmax: float,
          symmetric: bool = True, fillet: float = 0.0, contact: dict | None = None,
          max_step: float = 0.05, layers: int = 1) -> tuple[str, dict]:
    contact = {"penalty": 500.0, "laugon": 0, "tolerance": 0.2, "two_pass": 0, **(contact or {})}
    alpha = math.radians(case["wedge_deg"])
    dth = alpha / layers  # one layer of elements per dth around the axis (spike 122: layers > 1)
    sign = case["travel_sign"]
    rc, yc, rad = case["seal"]["rc"], case["seal"]["yc"], case["seal"]["r"]
    nodes: list[tuple[float, float, float]] = []
    index: dict[tuple[int, int, int], int] = {}

    def node(p):
        key = tuple(round(c * 1e7) for c in p)
        if key not in index:
            nodes.append(tuple(p))
            index[key] = len(nodes)  # 1-based
        return index[key]

    def xyz(r, y, th):
        return (r * math.cos(th), y, r * math.sin(th))

    def P(i):
        return nodes[i - 1]

    blocks: dict[str, list[list[int]]] = {}
    outer: list[list[int]] = []  # contact facets of the seal
    sym: list[list[int]] = []    # facets on the plane theta = alpha

    def oriented(f, want):
        n = cross(sub(P(f[1]), P(f[0])), sub(P(f[2]), P(f[0])))
        if dot(n, want) < 0:
            k = len(f) // 2 if len(f) == 6 else len(f)
            f = [f[0]] + f[1:k][::-1] + ([f[5], f[4], f[3]] if len(f) == 6 else [])
        return f

    if mesh["dim"] == 2:
        pts = mesh["nodes"]
        edge_count: dict[tuple[int, int], int] = {}
        for kind, conn in mesh["elements"].items():
            for el in conn:
                for a, b in zip(el, el[1:] + el[:1]):
                    edge_count[(min(a, b), max(a, b))] = edge_count.get((min(a, b), max(a, b)), 0) + 1
        for kind, conn in mesh["elements"].items():
            target = {"quad4": "hex8", "tri3": "penta6"}[kind]
            for el, layer in ((el, layer) for el in conn for layer in range(layers)):
                t0, t1 = layer * dth, (layer + 1) * dth
                bot = [node(xyz(pts[i][0], pts[i][1], t0)) for i in el]
                top = [node(xyz(pts[i][0], pts[i][1], t1)) for i in el]
                e = cross(sub(P(bot[1]), P(bot[0])), sub(P(bot[-1]), P(bot[0])))
                blocks.setdefault(target, []).append(bot + top if dot(e, sub(P(top[0]), P(bot[0]))) > 0 else top + bot)
                if layer == layers - 1:
                    sym.append(oriented(top, (-math.sin(alpha), 0.0, math.cos(alpha))))
                cx = sum(pts[i][0] for i in el) / len(el)
                cy = sum(pts[i][1] for i in el) / len(el)
                for a, b in zip(el, el[1:] + el[:1]):
                    if edge_count[(min(a, b), max(a, b))] == 1:
                        pa, pb = pts[a], pts[b]
                        f = [node(xyz(pa[0], pa[1], t0)), node(xyz(pb[0], pb[1], t0)),
                             node(xyz(pb[0], pb[1], t1)), node(xyz(pa[0], pa[1], t1))]
                        rm, ym = (pa[0] + pb[0]) / 2 - cx, (pa[1] + pb[1]) / 2 - cy
                        tm = (t0 + t1) / 2
                        outer.append(oriented(f, (rm * math.cos(tm), ym, rm * math.sin(tm))))
    else:
        ids = [node(p) for p in mesh["nodes"]]
        face_count: dict[tuple[int, ...], list] = {}
        for kind, conn in mesh["elements"].items():
            for el in conn:
                el = [ids[i] for i in el]
                a, b, c, d = (P(i) for i in el[:4])
                if dot(cross(sub(b, a), sub(c, a)), sub(d, a)) < 0:  # make the volume positive
                    el[1], el[2] = el[2], el[1]
                    if len(el) == 10:  # mid-edge nodes 12 23 31 14 24 34 after swapping 2 and 3
                        el[4], el[6] = el[6], el[4]
                        el[8], el[9] = el[9], el[8]
                blocks.setdefault(kind, []).append(el)
                mid = {}
                if len(el) == 10:
                    for (i, j), m in zip(((0, 1), (1, 2), (2, 0), (0, 3), (1, 3), (2, 3)), el[4:]):
                        mid[(min(i, j), max(i, j))] = m
                for f in TET_FACES:
                    corners = [el[i] for i in f]
                    full = corners + ([mid[(min(i, j), max(i, j))] for i, j in zip(f, f[1:] + f[:1])] if mid else [])
                    face_count.setdefault(tuple(sorted(corners)), []).append(full)
        for faces in face_count.values():
            if len(faces) != 1:
                continue
            f = faces[0]
            th = [math.atan2(P(i)[2], P(i)[0]) for i in f[:3]]
            if all(abs(t) < 1e-6 for t in th):
                continue  # on the plane theta = 0
            if all(abs(t - alpha) < 1e-6 for t in th):
                sym.append(f)
            else:
                outer.append(f)

    n_seal = len(nodes)
    theta = [math.atan2(p[2], p[0]) for p in nodes]
    z0 = [i + 1 for i in range(n_seal) if abs(theta[i]) < 1e-7]
    a_core = 0.47 * rad
    core = [i + 1 for i, p in enumerate(nodes)
            if abs(math.hypot(p[0], p[2]) - rc) <= a_core and abs(p[1] - yc) <= a_core]

    # ---- rigid shells on the profiles near the seal, one layer (dth) beyond each cut plane.
    # With one layer that is one wedge angle. The seal's nodes stay between the cut planes
    # (symmetry conditions), so the shells cover them for any number of layers.
    def shells(outline, shift, reach):
        bis = (math.cos(alpha / 2), 0.0, math.sin(alpha / 2))
        th = [j * dth for j in range(-1, layers + 2)]  # one layer beyond each cut plane
        quads = []
        for run in near_runs(outline, (rc, yc), reach):
            pts = subdivide(round_corners(run, fillet) if fillet else run, hmax)
            for (r0, y0), (r1, y1) in zip(pts, pts[1:]):
                n2 = (-(y1 - y0), r1 - r0)
                for j in range(len(th) - 1):
                    def nd(r, y, t):
                        x = xyz(r, y, t)
                        return node((x[0] - shift * bis[0], x[1], x[2] - shift * bis[2]))
                    tm = (th[j] + th[j + 1]) / 2
                    q = [nd(r0, y0, th[j]), nd(r1, y1, th[j]), nd(r1, y1, th[j + 1]), nd(r0, y0, th[j + 1])]
                    quads.append(oriented(q, (n2[0] * math.cos(tm), n2[1], n2[0] * math.sin(tm))))
        return quads

    pullback = case["seat_pullback"]
    to_flank = case["ring_to_flank"] + FLANK_OVERCLOSURE
    seat = shells(case["seat"]["outline"], pullback, 4 * rad)
    mover = shells(case["mover"]["outline"], 0.0, TRAVEL + 4 * rad)

    springs = []
    for nid in core:
        x, y, z = P(nid)
        springs.append((nid, node((x, y + sign * SPRING_LENGTH, z))))
    ground = [g for _, g in springs]

    L: list[str] = []
    w = L.append
    w('<?xml version="1.0" encoding="ISO-8859-1"?>')
    w('<febio_spec version="4.0">')
    w('\t<Module type="solid"/>')
    w("\t<Material>")
    w("\t\t" + MATERIALS[material].format(k=k))
    for mid, name, com in ((2, "seat", case["seat"]["com_y"]), (3, "mover", case["mover"]["com_y"])):
        w(f'\t\t<material id="{mid}" name="{name}" type="rigid body"><density>7.85e-9</density><E>210000</E><v>0.3</v>'
          f"<center_of_mass>0,{com:.6g},0</center_of_mass></material>")
    w("\t</Material>")
    w("\t<Mesh>")
    w('\t\t<Nodes name="all">')
    for i, (x, y, z) in enumerate(nodes, 1):
        w(f'\t\t\t<node id="{i}">{x:.9g},{y:.9g},{z:.9g}</node>')
    w("\t\t</Nodes>")
    eid = 0
    domains = []
    for kind, conn in list(blocks.items()) + [("quad4", seat), ("quad4", mover)]:
        name = {id(seat): "seat", id(mover): "mover"}.get(id(conn), f"seal_{kind}")
        domains.append((name, kind))
        w(f'\t\t<Elements type="{kind}" name="{name}">')
        for c in conn:
            eid += 1
            w(f'\t\t\t<elem id="{eid}">{",".join(map(str, c))}</elem>')
        w("\t\t</Elements>")
    for name, ids_ in (("seal_z0", z0), ("seal_core", core), ("ground", ground)):
        w(f'\t\t<NodeSet name="{name}">{",".join(map(str, ids_))}</NodeSet>')
    w('\t\t<DiscreteSet name="springs">')
    for a, b in springs:
        w(f"\t\t\t<delem>{a},{b}</delem>")
    w("\t\t</DiscreteSet>")
    for name, faces in (("seal_outer", outer), ("seal_sym", sym), ("seat_surf", seat), ("mover_surf", mover)):
        w(f'\t\t<Surface name="{name}">')
        for kk, f in enumerate(faces, 1):
            tag = {3: "tri3", 4: "quad4", 6: "tri6"}[len(f)]
            w(f'\t\t\t<{tag} id="{kk}">{",".join(map(str, f))}</{tag}>')
        w("\t\t</Surface>")
    for pair, sec in (("seat_pair", "seat_surf"), ("mover_pair", "mover_surf")):
        w(f'\t\t<SurfacePair name="{pair}"><primary>seal_outer</primary><secondary>{sec}</secondary></SurfacePair>')
    w("\t</Mesh>")
    w("\t<MeshDomains>")
    for name, kind in domains:
        if name.startswith("seal"):
            w(f'\t\t<SolidDomain name="{name}" mat="seal"/>')
        else:
            w(f'\t\t<ShellDomain name="{name}" mat="{name}"><shell_thickness>0.1</shell_thickness></ShellDomain>')
    w("\t</MeshDomains>")
    w("\t<Boundary>")
    w('\t\t<bc name="sym_z0" node_set="seal_z0" type="zero displacement"><x_dof>0</x_dof><y_dof>0</y_dof><z_dof>1</z_dof></bc>')
    w('\t\t<bc name="ground" node_set="ground" type="zero displacement"><x_dof>1</x_dof><y_dof>0</y_dof><z_dof>1</z_dof></bc>')
    w('\t\t<bc name="ground_move" node_set="ground" type="prescribed displacement"><dof>y</dof>'
      f'<value lc="3">{sign * (to_flank + SPRING_PRELOAD_TRAVEL):.6g}</value><relative>0</relative></bc>')
    w("\t</Boundary>")
    w("\t<Discrete>")
    w(f'\t\t<discrete_material id="1" name="stabiliser" type="linear spring"><E>{SPRING_K_TOTAL / len(springs):.9g}</E></discrete_material>')
    w('\t\t<discrete dmat="1" discrete_set="springs"/>')
    w("\t</Discrete>")
    w("\t<Constraints>")
    w('\t\t<constraint name="sym_alpha" type="symmetry plane" surface="seal_sym"><laugon>0</laugon><penalty>1e4</penalty></constraint>')
    w("\t</Constraints>")
    w("\t<Rigid>")
    w('\t\t<rigid_bc name="seat_fixed" type="rigid_fixed"><rb>2</rb>'
      "<Rx_dof>0</Rx_dof><Ry_dof>1</Ry_dof><Rz_dof>0</Rz_dof><Ru_dof>1</Ru_dof><Rv_dof>1</Rv_dof><Rw_dof>1</Rw_dof></rigid_bc>")
    for dof, comp in (("x", math.cos(alpha / 2)), ("z", math.sin(alpha / 2))):
        w(f'\t\t<rigid_bc name="seat_out_{dof}" type="rigid_displacement"><rb>2</rb><dof>{dof}</dof>'
          f'<value lc="2">{pullback * comp:.9g}</value><relative>0</relative></rigid_bc>')
    w('\t\t<rigid_bc name="mover_guided" type="rigid_fixed"><rb>3</rb>'
      "<Rx_dof>1</Rx_dof><Ry_dof>0</Ry_dof><Rz_dof>1</Rz_dof><Ru_dof>1</Ru_dof><Rv_dof>1</Rv_dof><Rw_dof>1</Rw_dof></rigid_bc>")
    w('\t\t<rigid_bc name="mover_travel" type="rigid_displacement"><rb>3</rb><dof>y</dof>'
      f'<value lc="1">{sign * TRAVEL}</value><relative>0</relative></rigid_bc>')
    w("\t</Rigid>")
    seat_mu = min(mu, 0.01)
    fric = '<fric_coeff lc="4">1</fric_coeff>' if ramp and mu > seat_mu else f"<fric_coeff>{mu}</fric_coeff>"
    w("\t<Contact>")
    for name, pair in (("seat_contact", "seat_pair"), ("mover_contact", "mover_pair")):
        w(f'\t\t<contact name="{name}" type="sliding-elastic" surface_pair="{pair}">')
        laugon = f"<laugon>1</laugon><tolerance>{contact['tolerance']}</tolerance><maxaug>10</maxaug>" \
            if contact["laugon"] else "<laugon>0</laugon>"
        w(f"\t\t\t{laugon}<penalty>{contact['penalty']:g}</penalty><auto_penalty>0</auto_penalty>"
          f"<two_pass>{contact['two_pass']}</two_pass>"
          f"<symmetric_stiffness>{1 if symmetric else 0}</symmetric_stiffness><search_tol>0.01</search_tol>"
          f"<search_radius>1</search_radius>{fric}")
        w("\t\t</contact>")
    w("\t</Contact>")

    def control(steps, dt, stride):
        w("\t\t\t<Control><analysis>STATIC</analysis>"
          f"<time_steps>{steps}</time_steps><step_size>{dt}</step_size><plot_stride>{stride}</plot_stride>"
          f'<solver type="solid"><symmetric_stiffness>{"symmetric" if symmetric else "non-symmetric"}</symmetric_stiffness>'
          "<max_refs>25</max_refs><diverge_reform>1</diverge_reform>"
          "<dtol>0.001</dtol><etol>0.01</etol><rtol>0</rtol><lstol>0.9</lstol><min_residual>1e-6</min_residual>"
          '<qn_method type="BFGS"><max_ups>0</max_ups></qn_method></solver>'
          '<time_stepper type="default"><max_retries>20</max_retries><opt_iter>15</opt_iter>'
          f"<dtmin>1e-7</dtmin><dtmax>{dt}</dtmax><aggressiveness>1</aggressiveness><cutback>0.5</cutback></time_stepper>"
          "</Control>")

    w("\t<Step>")
    w('\t\t<step id="1" name="interference_and_seat">')
    control(40, 0.025, 10)
    w('\t\t\t<Boundary><bc name="seal_to_flank" node_set="seal_core" type="prescribed displacement"><dof>y</dof>'
      f'<value lc="3">{sign * to_flank:.6g}</value><relative>0</relative></bc></Boundary>')
    w("\t\t</step>")
    w('\t\t<step id="2" name="mounting">')
    steps = math.ceil(TRAVEL / max_step - 1e-9)  # equal steps that end exactly at the full travel
    control(steps, 1 / steps, 10)
    w("\t\t</step>")
    w("\t</Step>")
    w("\t<LoadData>")
    for lid, pts in ((1, [(0, 0), (1, 0), (2, 1)]), (2, [(0, 0), (0.5, 1), (2, 1)]),
                     (3, [(0, 0), (0.5, 0), (1, 1), (2, 1)]), (4, [(0, seat_mu), (1, seat_mu), (1.3, mu), (2, mu)])):
        p = "".join(f"<pt>{t},{v}</pt>" for t, v in pts)
        w(f'\t\t<load_controller id="{lid}" type="loadcurve"><interpolate>LINEAR</interpolate><points>{p}</points></load_controller>')
    w("\t</LoadData>")
    w("\t<Output>")
    w('\t\t<plotfile type="febio"><var type="displacement"/><var type="stress"/><var type="contact pressure"/></plotfile>')
    w("\t\t<logfile>")
    w('\t\t\t<rigid_body_data data="y;Fy" file="mover_fy.txt" delim=",">3</rigid_body_data>')
    w('\t\t\t<rigid_body_data data="Fx;Fy;Fz" file="seat_f.txt" delim=",">2</rigid_body_data>')
    # penetration of the seal into the rigid surfaces: the check on a softened contact (#117)
    w('\t\t\t<face_data data="contact gap" file="gap.txt" delim="," surface="seal_outer"/>')
    w("\t\t</logfile>")
    w("\t</Output>")
    w("</febio_spec>")
    info = {"seal_nodes": n_seal, "elements": {k: len(v) for k, v in blocks.items()}, "contact_facets": len(outer),
            "core_nodes": len(core), "rigid_quads": len(seat) + len(mover)}
    return "\n".join(L) + "\n", info


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mesh", required=True, help="name of local/mesh_<name>.json")
    ap.add_argument("--mu", type=float, default=0.01)
    ap.add_argument("--material", choices=sorted(MATERIALS), default="yeoh")
    ap.add_argument("--k", type=float, default=2000.0, help="bulk modulus in MPa")
    ap.add_argument("--no-ramp", action="store_true", help="full friction from the start")
    ap.add_argument("--non-symmetric", action="store_true", help="non-symmetric stiffness (needs Pardiso)")
    ap.add_argument("--wedge", type=float, help="wedge angle in degrees (2D section meshes only)")
    ap.add_argument("--layers", type=int, default=1,
                    help="element layers around the axis (2D section meshes only, spike 122)")
    ap.add_argument("--fillet", type=float, default=0.0, help="round sharp corners of the rigid profiles (mm)")
    ap.add_argument("--hmax", type=float, default=0.2, help="rigid profile segment length")
    ap.add_argument("--penalty", type=float, default=500.0, help="contact penalty")
    ap.add_argument("--laugon", action="store_true", help="augmented-Lagrangian contact")
    ap.add_argument("--two-pass", action="store_true", help="two-pass contact")
    ap.add_argument("--max-step", type=float, default=0.05, help="largest step of the mounting travel (mm)")
    ap.add_argument("--local", type=Path, default=HERE / "local")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    case = json.loads((args.local / "case.json").read_text())
    mesh = json.loads((args.local / f"mesh_{args.mesh}.json").read_text())
    if args.layers < 1:
        ap.error("--layers must be at least 1")
    if args.layers != 1 and mesh["dim"] != 2:
        ap.error("--layers needs a 2D section mesh; a 3D mesh has its layers built in")
    if args.wedge:
        assert mesh["dim"] == 2, "a 3D mesh has its wedge angle built in"
        case["wedge_deg"] = args.wedge
    for corner in reachable_corners(case):
        print(f"WARNING: a sharp corner of the moving part ({corner['turn_deg']:.0f} degrees) lands on the seal, "
              f"{corner['overlap']:.3f} mm inside its radial band: the lead-in is too small for this seal")
    text, info = build(case, mesh, args.mu, args.material, args.k, not args.no_ramp, args.hmax, not args.non_symmetric,
                       args.fillet, {"penalty": args.penalty, "laugon": int(args.laugon), "two_pass": int(args.two_pass)},
                       args.max_step, args.layers)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "model.feb").write_text(text)
    (args.out / "info.json").write_text(json.dumps({"mesh": args.mesh, "mu": args.mu, "material": args.material,
                                                     "k": args.k, "wedge_deg": case["wedge_deg"], "layers": args.layers,
                                                     "mover_com_y": case["mover"]["com_y"], "fillet": args.fillet,
                                                     "hmax": args.hmax, "penalty": args.penalty,
                                                     "laugon": args.laugon, "two_pass": args.two_pass,
                                                     "max_step": args.max_step, "ramp": not args.no_ramp,
                                                     "symmetric": not args.non_symmetric, **info}))
    print(args.out, info)


if __name__ == "__main__":
    main()
