"""Full-plate field maps from a doubly symmetric, clamped panel solution.

The structured maps use undeformed x and y coordinates in mm, measured from
the plate centre. Rows progress from -y to +y and columns from -x to +x.
The pressure acts on z = t. The full VTK file retains all quadratic nodes.
"""
from pathlib import Path
import itertools
import json
import numpy as np

if __package__:
    from .rule_export import NOTICE, _CREDIT, _Pressure, _WARNING_RED, _notice_segments
else:
    from rule_export import NOTICE, _CREDIT, _Pressure, _WARNING_RED, _notice_segments


def _mirror_axis(v, shared):
    """Only a nodal grid has a sample exactly on a symmetry axis."""
    return np.r_[-v[::-1], v[int(shared):]]


def _mirror(a, shared=False, odd_x=False, odd_y=False):
    """Quarter array in [x, y] order to full field in [y, x] order."""
    skip = int(shared)
    x = np.concatenate(((-1 if odd_x else 1) * a[::-1, :], a[skip:, :]), axis=0)
    return np.concatenate(((-1 if odd_y else 1) * x[:, ::-1], x[:, skip:]), axis=1).T


def _maps(d, meta):
    ids = d["mid"]
    nx, ny, nz = (int(meta[k]) for k in ("nx", "ny", "nz"))
    order = d["gp_order"]
    if (ids.shape != (nx+1, ny+1) or ids.dtype.kind not in "iu" or ids.min() < 0
            or ids.max() >= len(d["X"]) or d["X"].shape != d["U"].shape
            or order.shape != (nx*2, ny*2, nz*2) or order.dtype.kind not in "iu"):
        raise ValueError("Midplane or Gauss grid dimensions disagree with the FE mesh.")
    # Negative NumPy indices and duplicated samples otherwise produce
    # plausible but misplaced stresses. Check actual sample positions too.
    if (d["gp"].shape != (order.size, 3) or
            not np.array_equal(np.sort(order.ravel()), np.arange(order.size))):
        raise ValueError("Expected one index for each Gauss point.")
    gp = d["gp"][order]
    for axis, key in enumerate(("x_gp", "y_gp", "z_gp")):
        shape = [1, 1, 1]
        shape[axis] = order.shape[axis]
        positions = d[key].reshape(shape)
        if not (np.all(np.diff(positions.ravel()) > 0) and
                np.allclose(gp[..., axis], positions, rtol=1e-10, atol=1e-10)):
            raise ValueError("Gauss coordinates do not match the saved field ordering.")
    xyz = d["X"][ids]
    u = d["U"][ids]
    x, y = xyz[:, 0, 0], xyz[0, :, 1]
    if not (np.allclose(xyz[:, :, 2], meta["t_mm"]/2)
            and np.allclose(xyz[:, :, 0], x[:, None]) and np.allclose(xyz[:, :, 1], y[None, :])
            and np.allclose([x[0], y[0]], 0)
            and np.isclose(-u[0, 0, 2], meta["w_mid_mm"], rtol=1e-10, atol=0)
            and np.isclose(x[-1]*2, meta["length_mm"])
            and np.isclose(y[-1]*2, meta["spacing_mm"])
            and np.allclose(u[0, :, 0], 0) and np.allclose(u[:, 0, 1], 0)):
        raise ValueError("Geometry, symmetry planes or centre deflection do not match the saved job.")

    grids, fields = {}, {}
    for name, a, b in (("nodes", x, y), ("gauss", d["x_gp"], d["y_gp"])):
        xx, yy = _mirror_axis(a, name == "nodes"), _mirror_axis(b, name == "nodes")
        if not (np.all(np.diff(xx) > 0) and np.all(np.diff(yy) > 0)):
            raise ValueError("Expected strictly increasing mesh coordinates.")
        grids[name] = dict(x=xx.tolist(), y=yy.tolist())

    def add(key, label, unit, a, note, grid="gauss", signed=True, odd_x=False, odd_y=False):
        values = _mirror(a, grid == "nodes", odd_x, odd_y)
        coords = grids[grid]
        if values.shape != (len(coords["y"]), len(coords["x"])) or not np.isfinite(values).all():
            raise ValueError("Invalid output samples for " + key)
        fields[key] = dict(label=label, unit=unit, grid=grid, signed=signed, note=note,
                           min=float(values.min()), max=float(values.max()), values=values.tolist())

    mid = "Midplane corner nodes. "
    add("w", "Downward deflection", "mm", -u[:, :, 2], mid + "Positive down, w = −Uz.", "nodes", False)
    add("uz", "Displacement Z", "mm", u[:, :, 2], mid + "Positive towards the pressure face.", "nodes")
    add("u_mag", "Total displacement", "mm", np.linalg.norm(u, axis=-1),
        mid + "Magnitude of the displacement vector.", "nodes", False)
    add("ux", "Displacement X", "mm", u[:, :, 0], mid + "In-plane motion along the long edge.",
        "nodes", odd_x=True)
    add("uy", "Displacement Y", "mm", u[:, :, 1], mid + "In-plane motion along the short edge.",
        "nodes", odd_y=True)
    add("vm", "Von Mises stress", "MPa", d["von_mises"][order].max(axis=2),
        "Maximum 3D von Mises stress through the thickness at sampled Gauss points.", signed=False)
    for ax in ("x", "y"):
        add("b"+ax, "Bending stress " + ax.upper(), "MPa", d["b"+ax],
            "Through-thickness stress moment scaled by 6/t². Positive for tension on the loaded face.")
    for key, index, desc in (("s1", 2, "Maximum"), ("s3", 0, "Minimum")):
        vals = d["principal_stress"][:, index][order]
        add(key, desc + " principal stress", "MPa",
            vals.max(axis=2) if index == 2 else vals.min(axis=2),
            desc + " principal stress over all sampled depths. Tension is positive.")

    sigma = d["sigma"][order]
    for layer, side, suffix in ((-1, "loaded", ""), (0, "opposite", "_bottom")):
        for i, ax in enumerate(("X", "Y")):
            key = "s" + ax.lower()*2 + suffix
            add(key, "Stress " + ax*2 + " · " + side, "MPa", sigma[:, :, layer, i, i],
                f"Normal stress at Gauss points nearest the {side} face. No surface extrapolation.")
    add("txy", "Shear XY · loaded", "MPa", sigma[:, :, -1, 0, 1],
        "Signed in-plane shear at Gauss points nearest the loaded face.", odd_x=True, odd_y=True)

    measure = {"NL": "Green–Lagrange", "QLV": "Biot", "LIN": "infinitesimal"}[meta["model"]]
    add("r", "Effective strain", "%", 100*d["r"][order].max(axis=2),
        f"Maximum through-depth elastic energy norm of {measure} strain at the final load.", signed=False)
    measure = "infinitesimal strain" if meta["model"] == "LIN" else "stretch minus one"
    for key, index, desc in (("e1", 2, "Maximum"), ("e3", 0, "Minimum")):
        vals = d["principal_strain"][:, index][order]
        add(key, desc + " principal strain", "%",
            100*(vals.max(axis=2) if index == 2 else vals.min(axis=2)),
            desc + " principal " + measure + " over the sampled depths.")
    # Catch mismatched NPZ/summary pairs before writing any downstream file.
    peaks = {"max_von_mises_MPa": fields["vm"]["max"],
             "max_principal_MPa": fields["s1"]["max"],
             "min_principal_MPa": fields["s3"]["min"],
             "max_principal_strain_pct": fields["e1"]["max"],
             "min_principal_strain_pct": fields["e3"]["min"],
             "final_max_r_pct": fields["r"]["max"]}
    for key in ("bx", "by"):
        peaks["max_abs_"+key+"_MPa"] = max(abs(fields[key][v]) for v in ("min", "max"))
    for key, value in peaks.items():
        if key in meta and not np.isclose(value, meta[key], rtol=1e-10, atol=0):
            raise ValueError("Saved field disagrees with the solver summary for "+key)
    return dict(grids=grids, fields=fields)


def _csv(path, maps):
    for name, coords in maps["grids"].items():
        x, y = np.meshgrid(np.asarray(coords["x"]), np.asarray(coords["y"]))
        labels = ["x_mm", "y_mm"]
        cols = [x.ravel(), y.ravel()]
        for key, field in maps["fields"].items():
            if field["grid"] == name:
                labels.append(key+"_"+field["unit"].replace("%", "pct"))
                cols.append(np.asarray(field["values"]).ravel())
        np.savetxt(path/f"fields_{name}.csv", np.column_stack(cols), delimiter=",",
                   header=",".join(labels), comments="", fmt="%.12g")


def _vtk(path, d):
    """Write all 4 quadrants. Reverse local axes under reflection to preserve positive Jacobians."""
    native = [p for p in itertools.product((-1, 0, 1), repeat=3) if p.count(0) <= 1]
    corners = np.array([[-1,-1,-1],[1,-1,-1],[1,1,-1],[-1,1,-1],
                        [-1,-1,1],[1,-1,1],[1,1,1],[-1,1,1]])
    edges = np.array([(0,1),(1,2),(2,3),(3,0),(4,5),(5,6),(6,7),(7,4),(0,4),(1,5),(2,6),(3,7)])
    loc = np.vstack([corners, corners[edges].sum(axis=1)//2])
    X, U, con = d["X"], d["U"], d["conn"]
    if (con.ndim != 2 or con.shape[1] != 20 or not len(con)
            or con.dtype.kind not in "iu" or con.min() < 0 or con.max() >= len(X)
            or X.ndim != 2 or X.shape[1] != 3 or U.shape != X.shape
            or not np.isfinite(X).all() or not np.isfinite(U).all()):
        raise ValueError("Invalid solid nodes, displacements or element connectivity.")
    # A row permutation can preserve cell Jacobians while assigning stresses
    # to entirely different cells. The stored quadrature is element-major.
    n = 8*len(con)
    if d["gp"].shape != (n, 3) or not np.allclose(
            d["gp"].reshape(-1, 8, 3).mean(axis=1), X[con].mean(axis=1),
            rtol=1e-10, atol=1e-10):
        raise ValueError("Gauss stress samples disagree with the solid element ordering.")
    sigma = d["sigma"]
    if (sigma.shape != (n, 3, 3) or not np.isfinite(sigma).all()
            or not np.allclose(sigma, sigma.swapaxes(1, 2), rtol=0, atol=1e-7)
            or not np.allclose(np.linalg.eigvalsh(sigma), d["principal_stress"],
                               rtol=1e-9, atol=1e-10)):
        raise ValueError("Invalid solid stress tensor or inconsistent principal stresses.")
    sig = sigma.reshape(len(con), 8, 3, 3).mean(axis=1)
    coords, vectors, elements, tensors = [], [], [], []
    for sx, sy in itertools.product((-1, 1), repeat=2):
        sign = np.array([sx, sy, 1])
        perm = [native.index(tuple(v)) for v in loc*sign]
        coords.append(X*sign)
        vectors.append(U*sign)
        elements.append(con[:,perm] + (len(coords)-1)*len(X))
        tensors.append(sig * np.outer(sign,sign))
    nodes, first, rev = np.unique(np.vstack(coords), axis=0, return_index=True, return_inverse=True)
    rev = rev.ravel()
    displacement = np.vstack(vectors)[first]
    cells = rev[np.vstack(elements)]
    if not np.allclose(displacement[rev], np.vstack(vectors), atol=1e-10):
        raise ValueError("Nonmatching displacement along a reflection plane.")
    c = nodes[cells[:, :8]]
    if not (np.allclose(c[:,edges].mean(axis=2), nodes[cells[:,8:]]) and
            np.all(np.linalg.det(c[:,[1,3,4]] - c[:,0:1]) > 0)):
        raise ValueError("Invalid element ordering in the reflected VTK grid.")
    # Legacy VTK binary encoding is big endian. Cell averages and peaks are
    # kept separate from point displacements and the 2-D thickness moments.
    with (path/"panel_fields.vtk").open("wb") as stream:
        def line(s):
            stream.write((s+"\n").encode("ascii"))
        def data(a, kind=">f8"):
            stream.write(np.asarray(a, dtype=kind).tobytes(order="C"))
            stream.write(b"\n")
        line("# vtk DataFile Version 3.0")
        line("PE100 panel, complete reflected solid / mm MPa. " + NOTICE)
        line("BINARY")
        line("DATASET UNSTRUCTURED_GRID")
        line(f"POINTS {len(nodes)} double")
        data(nodes)
        line(f"CELLS {len(cells)} {len(cells)*21}")
        data(np.column_stack((np.full(len(cells),20),cells)), ">i4")
        line(f"CELL_TYPES {len(cells)}")
        data(np.full(len(cells),25), ">i4")
        line(f"POINT_DATA {len(nodes)}")
        line("VECTORS U_mm double")
        data(displacement)
        line("SCALARS downward_mm double 1")
        line("LOOKUP_TABLE default")
        data(-displacement[:,2])
        line(f"CELL_DATA {len(cells)}")
        for label, src, scale in (("peak_von_Mises_MPa","von_mises",1.),("peak_r_pct","r",100.)):
            line(f"SCALARS {label} double 1")
            line("LOOKUP_TABLE default")
            data(np.tile(d[src].reshape(len(con),-1).max(axis=1)*scale,4))
        line("TENSORS mean_sigma_MPa double")
        data(np.vstack(tensors))


def _plots(path, meta, maps):
    """Undeformed plots without boundary extrapolation, using true aspect when legible."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap, Normalize
    from matplotlib.cm import ScalarMappable
    from matplotlib.lines import Line2D
    from matplotlib.ticker import MaxNLocator, ScalarFormatter

    ink, tone, teal = "#122e45", "#486176", "#06746b"
    cmap = LinearSegmentedColormap.from_list("marine", [
        "#142e55","#165287","#137e9d","#17a396","#89c868","#edd949","#f68937","#c63731"])
    x, y = (np.array(maps["grids"]["nodes"][i]) for i in ("x","y"))
    span, width = 2*x[-1], 2*y[-1]
    # A shorter page keeps long narrow panels from being lost in empty space.
    ratio = max(.3, min(1.,width/span))
    fig_h = 5.56 + 7.9*ratio
    model = {"NL":"Nonlinear elastic","LIN":"Linear elastic","QLV":"Viscoelastic"}[meta["model"]]
    with plt.rc_context({"font.family":"DejaVu Sans", "font.size":9,
                         "text.color":ink,"axes.labelcolor":tone, "axes.edgecolor":"#9db3bd",
                         "axes.linewidth":.75,"xtick.color":tone,"ytick.color":tone,
                         "pdf.fonttype":42,"figure.facecolor":"white"}):
        fig = plt.figure(figsize=(12.4,fig_h))
        try:
            def txt(x0, y0, s, sz=10, color=ink, bold=False, align="left"):
                fig.text(x0,1-y0/fig_h,s,fontsize=sz,color=color,
                         weight="bold" if bold else "normal",ha=align,va="top")
            def line(y0):
                fig.lines.append(Line2D([.052,.948],[1-y0/fig_h]*2,
                                        transform=fig.transFigure,lw=.85,color="#c8d8e0"))
            txt(.052,.23,f"PE100    /    MONOHULL PANEL STUDY    /    {_CREDIT}",10,teal,True)
            txt(.948,.23,f"{model}    /    M{meta['mesh']}",10,teal,True,"right")
            txt(.052,.54,"Panel mesh and response fields",20,ink,True)
            txt(.052,1.02, f"{span:g} × {width:g} × {meta['t_mm']:g} mm    /    "
                f"{_Pressure(meta).label(meta['p_kPa'])}    /    All edges clamped    /    Centre deflection {meta['w_mid_mm']:.5g} mm",11,tone)
            line(1.38)
            nominal_height=3.95*ratio
            # Very slender user inputs would collapse both the contours and
            # the y ticks. Mark any transverse magnification in the figure.
            plot_height=max(.55,min(nominal_height,3.95*width/span))
            y_scale=plot_height*span/(3.95*width)
            if y_scale>1.001:
                txt(.948,.655,f"Displayed y scale ×{y_scale:.3g}",9.5,tone,True,"right")
            for i,(name,key) in enumerate((("Finite element mesh",None),("Downward deflection","w"),
                                            ("Von Mises stress","vm"),("Effective strain","r"))):
                left=.077+.467*(i%2)
                top=1.61+(1.33+nominal_height)*(i//2)
                txt(left,top,name,12.5,ink,True)
                if key:
                    f=maps["fields"][key]
                    label=f"Peak {f['max']:.5g} {f['unit']}"
                else:
                    label=f"{2*meta['nx']} × {2*meta['ny']} × {meta['nz']} elements"
                txt(left,top+.262,label,10.3,teal,True)
                bottom=1-(top+.61+.5*(nominal_height+plot_height))/fig_h
                ax=fig.add_axes([left,bottom,3.95/12.4,plot_height/fig_h])
                if key:
                    axis=maps["grids"][f["grid"]]
                    z=np.asarray(f["values"])
                    lo=min(0.,float(z.min()))
                    hi=max(1e-12,float(z.max()))
                    norm=Normalize(vmin=lo,vmax=hi)
                    ax.contourf(axis["x"],axis["y"],z,levels=np.linspace(lo,hi,80),norm=norm,cmap=cmap)
                    if hi-lo>1e-12:
                        ax.contour(axis["x"],axis["y"],z,levels=np.linspace(lo,hi,8)[1:-1],
                                   linewidths=.48,colors="white",alpha=.72)
                    cax=fig.add_axes([left+3.95/12.4+.014,bottom,.011,plot_height/fig_h])
                    cb=fig.colorbar(ScalarMappable(norm=norm,cmap=cmap),cax=cax)
                    cb.locator=MaxNLocator(nbins=max(2,min(6,int(plot_height*2))))
                    cb.formatter=ScalarFormatter(useMathText=True)
                    cb.formatter.set_powerlimits((-3,4))
                    cb.update_ticks()
                    cb.ax.tick_params(labelsize=8.3,length=2.5)
                    cb.ax.yaxis.get_offset_text().set_fontsize(7)
                    cb.set_label(f["unit"],size=9.4)
                else:
                    ax.set_facecolor("#edf6f6")
                    ax.vlines(x,y[0],y[-1],color="#246b77",lw=.64)
                    ax.hlines(y,x[0],x[-1],color="#246b77",lw=.64)
                    ax.axvline(0,color=ink,lw=1.)
                    ax.axhline(0,color=ink,lw=1.)
                    ax.scatter([0],[0],s=24,c="#ec8a30",edgecolors=ink,lw=.5,zorder=4)
                ax.set(xlim=(x[0],x[-1]),ylim=(y[0],y[-1]),xlabel="x (mm)",ylabel="y (mm)")
                ax.xaxis.set_major_locator(MaxNLocator(5))
                ax.yaxis.set_major_locator(MaxNLocator(max(2,min(4,int(plot_height*2)))))
                ax.tick_params(labelsize=8.5,length=2.8)
            line(fig_h-1.19)
            txt(.052,fig_h-1.04,"Symmetry reconstruction on the undeformed panel. Deflections use midplane corner nodes. "
                "Stress and strain use peaks along each thickness line.",9.2,tone)
            txt(.052,fig_h-.785,"Gauss samples stop short of the edges. This research model excludes impact loading, joint flexibility and stiffener deformation.",9.2,teal,True)
            width_pt=fig.get_figwidth()*72
            for x0, text, bold in _notice_segments(width_pt/2, 10.4):
                fig.text(x0/width_pt,.32/fig_h,text,ha="left",va="center",fontsize=10.4,
                         color=_WARNING_RED,weight="bold" if bold else "normal")
            for ext in (".pdf",".png"):
                fig.savefig(path/("panel_maps"+ext),dpi=185)
        finally:
            plt.close(fig)


def export(path: Path, *, pressure_unit=None):
    """Create JSON, two CSVs, a complete solid VTK and printable views for one job."""
    path = Path(path)
    meta = json.loads((path/"summary.json").read_text(encoding="utf-8"))
    if pressure_unit is not None:
        meta["pressure_unit"] = pressure_unit
    display = _Pressure(meta)
    with np.load(path/"field.npz",allow_pickle=False) as archive:
        d = {k:archive[k] for k in archive.files}
    maps = _maps(d,meta)
    maps["pressure_unit"] = display.code
    maps["p_kPa"] = meta["p_kPa"]
    _vtk(path,d)
    _csv(path,maps)
    _plots(path,meta,maps)
    (path/"NOTICE.txt").write_text(NOTICE+"\n",encoding="utf-8")
    (path/"field_maps.json").write_text(json.dumps(maps,allow_nan=False,ensure_ascii=False,
                                                  separators=(",",":")),encoding="utf-8")
    return maps
