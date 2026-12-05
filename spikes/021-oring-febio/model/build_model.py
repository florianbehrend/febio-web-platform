"""Generate the FEBio 4.0 input for the O-ring mounting reference case (solver spike 1, #21).

Geometry comes from Freudenberg's CAD_oring_assembly.iges (Example Model v2). The parts are
solids of revolution about the y axis; the profiles below were read from the IGES file by
sectioning each sewn solid with the plane z = 0 (see NOTES.md). Units: mm, N, MPa, t, s.

Idealisation: a 3D wedge of the O-ring (angle WEDGE_DEG) with symmetry on both cut planes;
housing and seating are rigid shells on their contact profiles. The total mounting force is
the housing's rigid-body reaction Fy scaled by 360 / WEDGE_DEG.

    python build_model.py                  # writes oring_mu0.01.feb and oring_mu0.05.feb
    python build_model.py --wedge 3 --mu 0.01
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

# ---------------------------------------------------------------- geometry (from the IGES)
# O-ring: circular section, centre radius 8.20 mm, diameter 1.50 mm (ID 14.90, OD 17.90).
ORING_RC = 8.20
ORING_YC = -116.778
ORING_R = 0.75

# Seating contact profile (r, y), traversed so that the outward normal is (-dy, dr):
# outer land above the groove, upper flank, upper fillet, groove bottom (r = 7.57),
# lower fillet, lower flank, outer land below the groove.
SEATING = [
    (8.6097, -115.0000),
    (8.6160, -115.7189),
    (7.8674, -115.7254),
    (7.8390, -115.7270),
    (7.8111, -115.7325),
    (7.7832, -115.7382),
    (7.7326, -115.7588),
    (7.6865, -115.7882),
    (7.6465, -115.8254),
    (7.6139, -115.8693),
    (7.5898, -115.9183),
    (7.5750, -115.9710),
    (7.5700, -116.0254),
    (7.5700, -117.5306),
    (7.5714, -117.5598),
    (7.5890, -117.6354),
    (7.6222, -117.6995),
    (7.6697, -117.7537),
    (7.7287, -117.7951),
    (7.7959, -117.8213),
    (7.8674, -117.8306),
    (8.6345, -117.8373),
    (8.6446, -119.0000),
]

# Housing contact profile (r, y), same normal convention: part of the bottom face,
# 15 deg lead-in chamfer, blend into the bore, bore (slight draft) up to the top.
HOUSING = [
    (9.6000, -115.4818),
    (9.0734, -115.4818),
    (8.9398, -115.0000),
    (8.9261, -114.9506),
    (8.9245, -114.9450),
    (8.8709, -114.7339),
    (8.8265, -114.5202),
    (8.7913, -114.3046),
    (8.7657, -114.0877),
    (8.7495, -113.8701),
    (8.7429, -113.6524),
    (8.7197, -111.0000),
]

# ---------------------------------------------------------------- material (provisional)
# 50 Shore A via Gent's relation, spec 003 research R12: C10 = 0.409 MPa, K = 81.6 MPa.
# Written as uncoupled Mooney-Rivlin with c2 = 0 (= Neo-Hooke) so FEBio uses the 3-field
# hex8 formulation and avoids volumetric locking of the nearly incompressible rubber.
RUBBER_C10 = 0.409
RUBBER_K = 81.6
RUBBER_DENSITY = 1.4e-9  # 1400 kg/m3 in t/mm3
STEEL_E = 210000.0
STEEL_DENSITY = 7.85e-9  # 7850 kg/m3 in t/mm3

HOUSING_TRAVEL = 4.0  # mm in -y

# Interference: the O-ring ID (14.90) is smaller than the groove bottom (15.14), 0.12 mm in
# radius. The seating starts SEAT_PULLBACK further inward (O-ring stress-free and clear of
# it) and moves out to its true position in step 1. In a small wedge, a translation along
# the wedge bisector equals a radial expansion to within cos(wedge / 2).
SEAT_PULLBACK = 0.14

# Seating the O-ring on the lower flank: when the housing chamfer reaches the O-ring it pushes
# the ring down the groove (0.31 mm play to the lower flank after the stretch) against
# friction only. A static solve cannot follow that slide (it failed at mu = 0.05; at
# mu = 0.01 the ring reached the flank before the force rose). So step 1 moves the ring
# core (inner square of the O-grid) down RING_TO_FLANK (displacement-controlled, 5 um overclosure on the flank). In
# step 2 that constraint is released and weak axial springs to ground points that moved
# SPRING_GROUND_TRAVEL down keep the ring on the flank. Their preload, about
# SPRING_K_TOTAL * 0.035 per wedge (0.013 N over the circumference), goes into the flank,
# not into the housing.
RING_TO_FLANK = 0.315  # mm
SPRING_K_TOTAL = 0.003  # N/mm per wedge
SPRING_LENGTH = 5.0  # mm
SPRING_GROUND_TRAVEL = 0.35  # mm


def subdivide(profile: list[tuple[float, float]], hmax: float) -> list[tuple[float, float]]:
    out = [profile[0]]
    for (r0, y0), (r1, y1) in zip(profile, profile[1:]):
        n = max(1, math.ceil(math.hypot(r1 - r0, y1 - y0) / hmax))
        out += [(r0 + (r1 - r0) * k / n, y0 + (y1 - y0) * k / n) for k in range(1, n + 1)]
    return out


def oring_section(n: int, m: int, a_frac: float) -> list[list[tuple[float, float]]]:
    """O-grid quads (r, y) of the circular section: an n x n inner square plus four blocks of
    n x m elements between the square and the circle. Returns quads as 4 corner points."""
    a = a_frac * ORING_R

    def square(u: float, v: float) -> tuple[float, float]:
        return (ORING_RC + a * u, ORING_YC + a * v)

    def grid(f):
        return [[f(i, j) for j in range(n + 1)] for i in range(n + 1)]

    quads = []
    sq = grid(lambda i, j: square(-1 + 2 * i / n, -1 + 2 * j / n))
    for i in range(n):
        for j in range(n):
            quads.append([sq[i][j], sq[i + 1][j], sq[i + 1][j + 1], sq[i][j + 1]])

    # four sides: (start corner, direction along side) in square coordinates
    sides = [((1, -1), (0, 1)), ((1, 1), (-1, 0)), ((-1, 1), (0, -1)), ((-1, -1), (1, 0))]
    for (cu, cv), (du, dv) in sides:
        rows = []
        for k in range(m + 1):
            t = k / m
            row = []
            for i in range(n + 1):
                s = i / n
                u, v = cu + 2 * s * du, cv + 2 * s * dv
                ps = square(u, v)
                ang = math.atan2(v, u)
                pc = (ORING_RC + ORING_R * math.cos(ang), ORING_YC + ORING_R * math.sin(ang))
                row.append((ps[0] + t * (pc[0] - ps[0]), ps[1] + t * (pc[1] - ps[1])))
            rows.append(row)
        for k in range(m):
            for i in range(n):
                quads.append([rows[k][i], rows[k + 1][i], rows[k + 1][i + 1], rows[k][i + 1]])
    return quads


def xyz(r: float, y: float, th: float) -> tuple[float, float, float]:
    return (r * math.cos(th), y, r * math.sin(th))


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


class Mesh:
    def __init__(self) -> None:
        self.nodes: list[tuple[float, float, float]] = []
        self._index: dict[tuple[int, int, int], int] = {}

    def node(self, p: tuple[float, float, float]) -> int:
        key = tuple(round(c * 1e7) for c in p)
        if key not in self._index:
            self.nodes.append(p)
            self._index[key] = len(self.nodes)  # 1-based
        return self._index[key]

    def p(self, nid: int):
        return self.nodes[nid - 1]


def quad_normal(mesh: Mesh, q: list[int]):
    a, b, c = mesh.p(q[0]), mesh.p(q[1]), mesh.p(q[2])
    return cross(sub(b, a), sub(c, a))


def build(wedge_deg: float, mu: float, n: int, m: int, a_frac: float, hmax: float) -> str:
    alpha = math.radians(wedge_deg)
    mesh = Mesh()

    # ---- O-ring hexes: one element through the wedge
    hexes = []
    outer_faces = []
    sym_faces = []
    section = oring_section(n, m, a_frac)
    for quad in section:
        bot = [mesh.node(xyz(r, y, 0.0)) for r, y in quad]
        top = [mesh.node(xyz(r, y, alpha)) for r, y in quad]
        h = bot + top
        # positive Jacobian: (n1-n0) x (n3-n0) must point toward the top layer
        e = cross(sub(mesh.p(h[1]), mesh.p(h[0])), sub(mesh.p(h[3]), mesh.p(h[0])))
        if dot(e, sub(mesh.p(h[4]), mesh.p(h[0]))) < 0:
            h = top + bot
        hexes.append(h)
        # section-boundary edges lie on the circle -> outer contact faces
        for k in range(4):
            (r0, y0), (r1, y1) = quad[k], quad[(k + 1) % 4]
            on = [abs(math.hypot(r - ORING_RC, y - ORING_YC) - ORING_R) < 1e-9 for r, y in ((r0, y0), (r1, y1))]
            if all(on):
                f = [mesh.node(xyz(r0, y0, 0)), mesh.node(xyz(r1, y1, 0)), mesh.node(xyz(r1, y1, alpha)), mesh.node(xyz(r0, y0, alpha))]
                rm, ym = (r0 + r1) / 2, (y0 + y1) / 2
                out = ((rm - ORING_RC) * math.cos(alpha / 2), ym - ORING_YC, (rm - ORING_RC) * math.sin(alpha / 2))
                if dot(quad_normal(mesh, f), out) < 0:
                    f.reverse()
                outer_faces.append(f)
        f = [mesh.node(xyz(r, y, alpha)) for r, y in quad]
        if dot(quad_normal(mesh, f), (-math.sin(alpha), 0.0, math.cos(alpha))) < 0:
            f.reverse()
        sym_faces.append(f)
    n_oring_nodes = len(mesh.nodes)
    z0_nodes = [i + 1 for i, p in enumerate(mesh.nodes) if abs(p[2]) < 1e-9]
    mid_nodes = [i + 1 for i, p in enumerate(mesh.nodes) if abs(p[1] - ORING_YC) < 1e-7]
    # core: nodes of the inner square of the O-grid, moved as a block in step 1
    a_core = a_frac * ORING_R + 1e-9
    core_nodes = [i + 1 for i, p in enumerate(mesh.nodes)
                  if abs(math.hypot(p[0], p[2]) - ORING_RC) <= a_core and abs(p[1] - ORING_YC) <= a_core]

    # ---- rigid shells, extending one wedge angle beyond each symmetry plane
    def shells(profile, hmax_, shift=0.0):
        pts = subdivide(profile, hmax_)
        bis = (math.cos(alpha / 2), 0.0, math.sin(alpha / 2))

        def nd(r, y, th):
            x = xyz(r, y, th)
            return mesh.node((x[0] - shift * bis[0], x[1], x[2] - shift * bis[2]))

        th = [-alpha, 0.0, alpha, 2 * alpha]
        quads = []
        for (r0, y0), (r1, y1) in zip(pts, pts[1:]):
            n2 = (-(y1 - y0), r1 - r0)  # outward (material -> O-ring side) normal in (r, y)
            for j in range(3):
                tm = (th[j] + th[j + 1]) / 2
                want = (n2[0] * math.cos(tm), n2[1], n2[0] * math.sin(tm))
                q = [nd(r0, y0, th[j]), nd(r1, y1, th[j]), nd(r1, y1, th[j + 1]), nd(r0, y0, th[j + 1])]
                if dot(quad_normal(mesh, q), want) < 0:
                    q.reverse()
                quads.append(q)
        return quads

    seat = shells(SEATING, hmax, SEAT_PULLBACK)
    hous = shells(HOUSING, hmax)

    # ---- stabilising springs: midline node -> ground node SPRING_LENGTH below it
    springs = []
    for nid in mid_nodes:
        x, y, z = mesh.p(nid)
        springs.append((nid, mesh.node((x, y - SPRING_LENGTH, z))))
    ground = [g for _, g in springs]
    n_before_probe = len(mesh.nodes)
    probe = [mesh.node(xyz(ORING_RC + dr, ORING_YC + dy, 0.0))
             for dr, dy in ((-ORING_R, 0), (ORING_R, 0), (0, ORING_R), (0, -ORING_R))]
    assert len(mesh.nodes) == n_before_probe, "probe points must be existing O-ring nodes"

    # ---- write XML
    L = []
    w = L.append
    w('<?xml version="1.0" encoding="ISO-8859-1"?>')
    w(f"<!-- generated by build_model.py: wedge {wedge_deg} deg, mu {mu}, {len(hexes)} hex8 -->")
    w('<febio_spec version="4.0">')
    w('\t<Module type="solid"/>')
    w("\t<Material>")
    w('\t\t<material id="1" name="oring" type="Mooney-Rivlin">')
    w(f"\t\t\t<density>{RUBBER_DENSITY}</density><c1>{RUBBER_C10}</c1><c2>0</c2><k>{RUBBER_K}</k>")
    w("\t\t</material>")
    w('\t\t<material id="2" name="seating" type="rigid body">')
    w(f"\t\t\t<density>{STEEL_DENSITY}</density><E>{STEEL_E}</E><v>0.3</v><center_of_mass>0,-117,0</center_of_mass>")
    w("\t\t</material>")
    w('\t\t<material id="3" name="housing" type="rigid body">')
    w(f"\t\t\t<density>{STEEL_DENSITY}</density><E>{STEEL_E}</E><v>0.3</v><center_of_mass>0,-113,0</center_of_mass>")
    w("\t\t</material>")
    w("\t</Material>")

    w("\t<Mesh>")
    w('\t\t<Nodes name="all">')
    for i, (x, y, z) in enumerate(mesh.nodes, 1):
        w(f'\t\t\t<node id="{i}">{x:.9g},{y:.9g},{z:.9g}</node>')
    w("\t\t</Nodes>")
    eid = 0

    def elements(kind, name, conn):
        nonlocal eid
        w(f'\t\t<Elements type="{kind}" name="{name}">')
        for c in conn:
            eid += 1
            w(f'\t\t\t<elem id="{eid}">{",".join(map(str, c))}</elem>')
        w("\t\t</Elements>")

    elements("hex8", "oring", hexes)
    elements("quad4", "seating", seat)
    elements("quad4", "housing", hous)

    def nodeset(name, ids):
        w(f'\t\t<NodeSet name="{name}">{",".join(map(str, ids))}</NodeSet>')

    nodeset("oring_z0", z0_nodes)
    nodeset("oring_mid", mid_nodes)
    nodeset("oring_core", core_nodes)
    nodeset("ground", ground)
    # probes on the theta = 0 plane: inner, outer, top and bottom point of the section
    nodeset("probe", probe)
    w('\t\t<DiscreteSet name="springs">')
    for a, b in springs:
        w(f"\t\t\t<delem>{a},{b}</delem>")
    w("\t\t</DiscreteSet>")

    def surface(name, faces):
        w(f'\t\t<Surface name="{name}">')
        for k, f in enumerate(faces, 1):
            w(f'\t\t\t<quad4 id="{k}">{",".join(map(str, f))}</quad4>')
        w("\t\t</Surface>")

    surface("oring_outer", outer_faces)
    surface("oring_sym", sym_faces)
    surface("seating_surf", seat)
    surface("housing_surf", hous)
    for pair, sec in (("seat_pair", "seating_surf"), ("housing_pair", "housing_surf")):
        w(f'\t\t<SurfacePair name="{pair}"><primary>oring_outer</primary><secondary>{sec}</secondary></SurfacePair>')
    w("\t</Mesh>")

    w("\t<MeshDomains>")
    w('\t\t<SolidDomain name="oring" mat="oring"/>')
    w('\t\t<ShellDomain name="seating" mat="seating"><shell_thickness>0.1</shell_thickness></ShellDomain>')
    w('\t\t<ShellDomain name="housing" mat="housing"><shell_thickness>0.1</shell_thickness></ShellDomain>')
    w("\t</MeshDomains>")

    # symmetry: plane theta = 0 is z = 0; plane theta = alpha via a symmetry-plane constraint
    w("\t<Boundary>")
    w('\t\t<bc name="sym_z0" node_set="oring_z0" type="zero displacement"><x_dof>0</x_dof><y_dof>0</y_dof><z_dof>1</z_dof></bc>')
    w('\t\t<bc name="ground" node_set="ground" type="zero displacement"><x_dof>1</x_dof><y_dof>0</y_dof><z_dof>1</z_dof></bc>')
    w('\t\t<bc name="ground_down" node_set="ground" type="prescribed displacement"><dof>y</dof>'
      f'<value lc="3">{-SPRING_GROUND_TRAVEL}</value><relative>0</relative></bc>')
    w("\t</Boundary>")
    w("\t<Discrete>")
    w(f'\t\t<discrete_material id="1" name="stabiliser" type="linear spring"><E>{SPRING_K_TOTAL / len(springs):.9g}</E></discrete_material>')
    w('\t\t<discrete dmat="1" discrete_set="springs"/>')
    w("\t</Discrete>")
    w("\t<Constraints>")
    w('\t\t<constraint name="sym_alpha" type="symmetry plane" surface="oring_sym"><laugon>0</laugon><penalty>1e4</penalty></constraint>')
    w("\t</Constraints>")
    w("\t<Rigid>")
    w('\t\t<rigid_bc name="seating_fixed" type="rigid_fixed"><rb>2</rb>'
      "<Rx_dof>0</Rx_dof><Ry_dof>1</Ry_dof><Rz_dof>0</Rz_dof><Ru_dof>1</Ru_dof><Rv_dof>1</Rv_dof><Rw_dof>1</Rw_dof></rigid_bc>")
    for dof, comp in (("x", math.cos(alpha / 2)), ("z", math.sin(alpha / 2))):
        w(f'\t\t<rigid_bc name="seating_seat_{dof}" type="rigid_displacement"><rb>2</rb><dof>{dof}</dof>'
          f'<value lc="2">{SEAT_PULLBACK * comp:.9g}</value><relative>0</relative></rigid_bc>')
    w('\t\t<rigid_bc name="housing_guided" type="rigid_fixed"><rb>3</rb>'
      "<Rx_dof>1</Rx_dof><Ry_dof>0</Ry_dof><Rz_dof>1</Rz_dof><Ru_dof>1</Ru_dof><Rv_dof>1</Rv_dof><Rw_dof>1</Rw_dof></rigid_bc>")
    w('\t\t<rigid_bc name="housing_travel" type="rigid_displacement"><rb>3</rb><dof>y</dof>'
      f'<value lc="1">{-HOUSING_TRAVEL}</value><relative>0</relative></rigid_bc>')
    w("\t</Rigid>")

    def contact(name, pair):
        w(f'\t\t<contact name="{name}" type="sliding-elastic" surface_pair="{pair}">')
        w("\t\t\t<laugon>0</laugon><penalty>500</penalty><auto_penalty>0</auto_penalty>"
          "<two_pass>0</two_pass><symmetric_stiffness>1</symmetric_stiffness>"
          "<search_tol>0.01</search_tol><search_radius>1</search_radius>"
          f"<fric_coeff>{mu}</fric_coeff>")
        w("\t\t</contact>")

    w("\t<Contact>")
    contact("seating_contact", "seat_pair")
    contact("housing_contact", "housing_pair")
    w("\t</Contact>")

    def control(steps, dt, plot_stride=1):
        w("\t\t\t<Control>")
        w("\t\t\t\t<analysis>STATIC</analysis>")
        w(f"\t\t\t\t<time_steps>{steps}</time_steps><step_size>{dt}</step_size><plot_stride>{plot_stride}</plot_stride>")
        w('\t\t\t\t<solver type="solid"><max_refs>25</max_refs><diverge_reform>1</diverge_reform>'
          "<dtol>0.001</dtol><etol>0.01</etol><rtol>0</rtol><lstol>0.9</lstol><min_residual>1e-6</min_residual>"
          '<qn_method type="BFGS"><max_ups>0</max_ups></qn_method></solver>')  # max_ups 0 = full Newton
        w('\t\t\t\t<time_stepper type="default"><max_retries>20</max_retries><opt_iter>15</opt_iter>'
          f"<dtmin>1e-7</dtmin><dtmax>{dt}</dtmax><aggressiveness>1</aggressiveness><cutback>0.5</cutback></time_stepper>")
        w("\t\t\t</Control>")

    # step 1 (t 0..1), housing parked: t 0..0.5 the seating moves out and resolves the
    # interference; t 0.5..1 the O-grid core is moved down RING_TO_FLANK (displacement
    # control) onto the lower groove flank. Step 2 (t 1..2): the core constraint is released,
    # the weak springs hold the ring on the flank, and the housing travels 4 mm.
    w("\t<Step>")
    w('\t\t<step id="1" name="interference_and_seat">')
    control(40, 0.025)
    w("\t\t\t<Boundary>")
    w('\t\t\t\t<bc name="ring_to_flank" node_set="oring_core" type="prescribed displacement"><dof>y</dof>'
      f'<value lc="3">{-RING_TO_FLANK}</value><relative>0</relative></bc>')
    w("\t\t\t</Boundary>")
    w("\t\t</step>")
    w('\t\t<step id="2" name="mounting">')
    control(80, 0.0125, plot_stride=10)
    w("\t\t</step>")
    w("\t</Step>")

    def loadcurve(lid, name, pts):
        p = "".join(f"<pt>{t},{v}</pt>" for t, v in pts)
        w(f'\t\t<load_controller id="{lid}" name="{name}" type="loadcurve"><interpolate>LINEAR</interpolate>'
          f"<points>{p}</points></load_controller>")

    w("\t<LoadData>")
    loadcurve(1, "travel", [(0, 0), (1, 0), (2, 1)])
    loadcurve(2, "seat", [(0, 0), (0.5, 1), (2, 1)])
    loadcurve(3, "ground", [(0, 0), (0.5, 0), (1, 1), (2, 1)])
    w("\t</LoadData>")

    w("\t<Output>")
    w('\t\t<plotfile type="febio">')
    for v in ("displacement", "stress", "contact pressure", "contact gap", "rigid force"):
        w(f'\t\t\t<var type="{v}"/>')
    w("\t\t</plotfile>")
    w("\t\t<logfile>")
    w('\t\t\t<rigid_body_data data="y;Fy" file="housing_fy.txt" delim=",">3</rigid_body_data>')
    w('\t\t\t<rigid_body_data data="x;Fx;Fy;Fz" file="seating_f.txt" delim=",">2</rigid_body_data>')
    w('\t\t\t<rigid_body_data data="Fx;Fz" file="housing_fxz.txt" delim=",">3</rigid_body_data>')
    w('\t\t\t<node_data data="x;y;z" node_set="probe" file="probe.txt" delim=","/>')
    w('\t\t\t<node_data data="x;y;z" node_set="oring_z0" file="section.txt" delim=","/>')
    w('\t\t\t<face_data data="contact gap;contact pressure" surface="oring_outer" file="faces.txt" delim=","/>')
    w("\t\t</logfile>")
    w("\t</Output>")
    w("</febio_spec>")

    print(f"wedge {wedge_deg} deg, mu {mu}: {n_oring_nodes} O-ring nodes, {len(hexes)} hex8, "
          f"{len(outer_faces)} contact faces, {len(seat)}+{len(hous)} rigid quads")
    return "\n".join(L) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--wedge", type=float, default=3.0, help="wedge angle in degrees")
    ap.add_argument("--mu", type=float, nargs="*", default=[0.01, 0.05])
    ap.add_argument("--n", type=int, default=12, help="elements per side of the inner square")
    ap.add_argument("--m", type=int, default=6, help="radial layers between square and circle")
    ap.add_argument("--a", type=float, default=0.47, help="inner square half-width / radius")
    ap.add_argument("--hmax", type=float, default=0.2, help="rigid profile segment length")
    ap.add_argument("--out", type=Path, default=Path(__file__).parent)
    args = ap.parse_args()
    for mu in args.mu:
        path = args.out / f"oring_mu{mu:g}.feb"
        path.write_text(build(args.wedge, mu, args.n, args.m, args.a, args.hmax))


if __name__ == "__main__":
    main()
