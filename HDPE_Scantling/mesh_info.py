"""Exact topology and nominal cell sizes for the structured PE100 panel grid.

The solver builds one quarter. Reflections share nodes on both symmetry planes.
All dimensions are in the undeformed configuration, in millimetres.
"""
import math

if __package__:
    from . import engine
else:
    import engine


def _nodes(x, y, z):
    """Count corners and midside nodes, also for a single face or edge."""
    corners = (x + 1) * (y + 1) * (z + 1)
    along_x = x * (y + 1) * (z + 1)
    along_y = (x + 1) * y * (z + 1)
    along_z = (x + 1) * (y + 1) * z
    return corners + along_x + along_y + along_z


def describe(length_mm, width_mm, thickness_mm, level, *, custom=None, support='clamped'):
    """Return JSON-ready mesh statistics without forming a stiffness matrix.

    nx, ny and nz refer to the solved quarter. nodes_full is the number of
    distinct nodes in the mirrored volume. free_dof is for the solved quarter
    after fixing both outer faces and the normal component on each symmetry
    plane. With support='simple' only the mid-thickness line of each outer
    face is fixed. element_ratio is the largest nominal edge divided by the smallest.
    """
    nx, ny, nz = map(int, engine.mesh_counts(length_mm, width_mm, level, custom=custom))
    length, width = float(length_mm), float(width_mm)
    thickness = engine._positive(thickness_mm, 'Plate thickness')
    dx, dy, dz = length / (2 * nx), width / (2 * ny), thickness / nz
    smallest, largest = min(dx, dy, dz), max(dx, dy, dz)
    if smallest <= 0 or not math.isfinite(largest / smallest):
        raise ValueError('Element dimensions are outside the numerical range.')
    ratio = largest / smallest

    quarter_nodes = _nodes(nx, ny, nz)
    # The clamped faces intersect on a common edge. The two symmetry planes
    # each meet one clamped face, already constrained in all three directions.
    faces = _nodes(0, ny, nz) + _nodes(nx, 0, nz)
    edge = _nodes(0, 0, nz)
    clamped_nodes = faces - edge
    symmetry_dof = faces - 2 * edge
    free = 3 * (quarter_nodes - clamped_nodes) - symmetry_dof
    if support == 'simple':
        # nz is always even, so the mid-thickness line is a corner-node layer
        # with corner and midside nodes along the edge.
        fixed = (2 * ny + 1) + (2 * nx + 1) - 1
        # Each line meets one symmetry plane in a node that is already fixed.
        sym_x, sym_y = _nodes(0, ny, nz), _nodes(nx, 0, nz)
        free = 3 * (quarter_nodes - fixed) - (sym_x - 1) - (sym_y - 1)
    elif support != 'clamped':
        raise ValueError('Select clamped or simply supported edges.')

    messages = []
    if length / width > 4:
        messages.append('Panel aspect ratio exceeds 4. Check elongated cells by mesh refinement.')
    if ratio > 20:
        messages.append('Element dimension ratio exceeds 20. Check mesh sensitivity.')
    if thickness >= width:
        messages.append('Thickness reaches the short span. Plate formulae may be outside their scope.')

    return dict(level=int(level), mesh=int(level),
                element_type='C3D20R', nodes_per_element=20,
                integration_points_per_element=8,
                nx=nx, ny=ny, nz=nz, nx_full=2*nx, ny_full=2*ny, nz_full=nz,
                quarter_elements=nx*ny*nz, full_elements=4*nx*ny*nz,
                nodes_quarter=quarter_nodes, nodes_full=_nodes(2*nx, 2*ny, nz),
                free_dof=free, constrained_dof=3*quarter_nodes-free,
                dx_mm=dx, dy_mm=dy, dz_mm=dz, element_ratio=ratio,
                warning=' '.join(messages))
