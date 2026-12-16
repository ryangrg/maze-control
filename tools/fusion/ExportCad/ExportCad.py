"""Fusion script: export the active design as CAD files for a repository.

Read-only with respect to the design: nothing is modified and nothing is saved.
From the design that is open and active, it writes under out_dir:

  cad/<document>.step           the whole design as one STEP file
  cad/<document>.f3d            the Fusion archive, when the API allows it. A design
                                with linked components usually has to be exported by
                                hand (File > Export, type "Fusion archive", .f3z);
                                the closing message and the manifest say which.
  cad/parts/<component>.step    one STEP per component selected by part_include
  print/<component>.3mf, .stl   one mesh per component selected by mesh_include, in
                                the component's own frame. STL is in millimetres;
                                3MF is in the design's unit, which the file declares.
  drawings/<drawing>.pdf        every drawing that references the design or one of
                                its linked documents, all sheets
  manifest.json                 document and version, linked documents, every
                                component (count on the assembly, source document,
                                Fusion's bounding box in mm, which can be up to
                                about a millimetre larger than the solid, material,
                                part number), every
                                file written (size, SHA-256) and every failure
  export_log.txt                progress, appended, so it can be tailed from a shell
                                while Fusion's UI is blocked

Configuration: an optional export_config.json next to this script, see
export_config.example.json. Without one, everything goes to
<script_dir>/export_out, every component that has bodies gets a STEP file, and
no meshes are written. part_include, part_exclude and mesh_include are lists of
regular expressions matched (case-insensitively) against component names.

Install: copy this folder into Fusion's Scripts folder
(~/Library/Application Support/Autodesk/Autodesk Fusion 360/API/Scripts on
macOS), or add it from Utilities > Add-Ins > Scripts and Add-Ins. Open the
design, make it the active tab, and run ExportCad.
"""
import adsk.core
import adsk.fusion
import hashlib
import json
import os
import re
import time
import traceback

ALL_PHASES = ["assembly_step", "archive", "parts", "meshes", "drawings"]
MM_PER_CM = 10.0  # Fusion's internal length unit is the centimetre

DEFAULTS = {
    "out_dir": None,
    "phases": ALL_PHASES,
    "part_include": [],
    "part_exclude": [],
    "mesh_include": [],
    "mesh_formats": ["3mf", "stl"],
    "refinement": "high",
    "skip_existing": False,
}

ARCHIVE_BY_HAND = (
    "Export the Fusion archive by hand: File > Export, type 'Fusion archive' "
    "(.f3z for a design with linked components), into the cad/ folder."
)


def _cfg(script_dir):
    cfg = dict(DEFAULTS)
    cfg["out_dir"] = os.path.join(script_dir, "export_out")
    p = os.path.join(script_dir, "export_config.json")
    if os.path.exists(p):
        with open(p, "r", encoding="utf-8") as f:
            cfg.update(json.load(f))
    unknown = [ph for ph in cfg["phases"] if ph not in ALL_PHASES]
    if unknown:
        raise ValueError(f"unknown phases {unknown}; valid phases are {ALL_PHASES}")
    bad = [m for m in cfg["mesh_formats"] if m not in ("3mf", "stl")]
    if bad:
        raise ValueError(f"unknown mesh formats {bad}; valid formats are 3mf and stl")
    if cfg["refinement"] not in ("high", "medium", "low"):
        raise ValueError("refinement must be high, medium or low")
    return cfg


def _sanitize(s, n=80):
    s = re.sub(r"[^A-Za-z0-9]+", "_", s or "").strip("_")
    return s[:n] if s else "x"


def _matches(name, patterns):
    return any(re.search(p, name, re.I) for p in patterns)


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _try(fn, default=None):
    try:
        return fn()
    except Exception:
        return default


def _bbox_mm(comp):
    try:
        bb = comp.boundingBox
        lo = [bb.minPoint.x * MM_PER_CM, bb.minPoint.y * MM_PER_CM, bb.minPoint.z * MM_PER_CM]
        hi = [bb.maxPoint.x * MM_PER_CM, bb.maxPoint.y * MM_PER_CM, bb.maxPoint.z * MM_PER_CM]
        return {
            "min": [round(v, 3) for v in lo],
            "max": [round(v, 3) for v in hi],
            "size": [round(b - a, 3) for a, b in zip(lo, hi)],
        }
    except Exception:
        return None


def _source_document(comp):
    return _try(lambda: comp.parentDesign.parentDocument.name)


def _collect_components(design, doc_name):
    """One record per distinct component: the root, then every component placed in it."""
    records = {}
    order = []

    def add(comp, occ):
        src = _source_document(comp) or doc_name
        key = (comp.name, src)
        rec = records.get(key)
        if rec is None:
            rec = {
                "component": comp,
                "name": comp.name,
                "source_document": src,
                "linked": False,
                "linked_version": None,
                "count": 0,
                "first_path": occ.fullPathName if occ is not None else "(root)",
            }
            records[key] = rec
            order.append(key)
        rec["count"] += 1
        if occ is not None and _try(lambda: bool(occ.isReferencedComponent), False):
            rec["linked"] = True
            if rec["linked_version"] is None:
                rec["linked_version"] = _try(lambda: int(occ.documentReference.version))

    root = design.rootComponent
    add(root, None)
    occs = root.allOccurrences
    for i in range(occs.count):
        occ = occs.item(i)
        try:
            add(occ.component, occ)
        except Exception:
            continue
    return [records[k] for k in order]


def _export(managers, make_opts, path):
    """Try each export manager in turn. Returns (True, None) when a fresh file is on disk."""
    reason = "no export manager"
    for em in managers:
        started = time.time()
        try:
            ok = em.execute(make_opts(em))
            if ok and os.path.exists(path) and os.path.getsize(path) > 0 and os.path.getmtime(path) >= started - 2:
                return True, None
            reason = "execute returned False or wrote no file"
        except Exception:
            reason = traceback.format_exc().strip().splitlines()[-1]
    return False, reason


def run(context):
    app = adsk.core.Application.get()
    ui = app.userInterface
    try:
        design = adsk.fusion.Design.cast(app.activeProduct)
        if not design:
            ui.messageBox("No active design. Open the design to export and make it the active tab.")
            return
        doc = app.activeDocument
        doc_name = doc.name
        script_dir = os.path.dirname(os.path.realpath(__file__))
        cfg = _cfg(script_dir)
        phases = cfg["phases"]
        out_dir = cfg["out_dir"]
        cad_dir = os.path.join(out_dir, "cad")
        parts_dir = os.path.join(cad_dir, "parts")
        print_dir = os.path.join(out_dir, "print")
        drawings_dir = os.path.join(out_dir, "drawings")
        os.makedirs(out_dir, exist_ok=True)
        log_path = os.path.join(out_dir, "export_log.txt")

        def log(msg):
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(time.strftime("%H:%M:%S ") + msg + "\n")

        refinement = {
            "high": adsk.fusion.MeshRefinementSettings.MeshRefinementHigh,
            "medium": adsk.fusion.MeshRefinementSettings.MeshRefinementMedium,
            "low": adsk.fusion.MeshRefinementSettings.MeshRefinementLow,
        }[cfg["refinement"]]

        em = design.exportManager
        t0 = time.time()
        manifest = {
            "tool": "ExportCad",
            "schema": 1,
            "exported_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "fusion_version": _try(lambda: app.version),
            "document": doc_name,
            "document_version": _try(lambda: int(doc.dataFile.versionNumber)),
            "design_units": _try(lambda: design.unitsManager.defaultLengthUnits),
            "phases": list(phases),
            "mesh_refinement": cfg["refinement"],
            "note": (
                "bbox_mm is Fusion's bounding box of each component in its own frame, in millimetres; "
                "it can be up to about a millimetre larger than the solid. STL meshes are in millimetres; "
                "3MF meshes are in the design's unit, which each file declares."
            ),
            "linked_documents": [],
            "components": [],
            "files": [],
            "failures": [],
            "manual_steps": [],
        }
        log(f"=== export start: {doc_name} (phases: {', '.join(phases)})")

        def rel(path):
            return os.path.relpath(path, out_dir).replace(os.sep, "/")

        def record(kind, path, component=None):
            manifest["files"].append({
                "path": rel(path),
                "kind": kind,
                "component": component,
                "bytes": os.path.getsize(path),
                "sha256": _sha256(path),
            })
            log(f"wrote {rel(path)}")

        def fail(phase, item, reason):
            manifest["failures"].append({"phase": phase, "item": item, "reason": reason})
            log(f"FAILED [{phase}] {item}: {reason}")

        def export(phase, kind, managers, make_opts, path, component=None):
            """One export, recorded in the manifest. Returns True when the file is there."""
            os.makedirs(os.path.dirname(path), exist_ok=True)
            if cfg["skip_existing"] and os.path.exists(path) and os.path.getsize(path) > 0:
                record(kind, path, component)
                return True
            ok, reason = _export(managers, make_opts, path)
            if ok:
                record(kind, path, component)
            else:
                fail(phase, component or doc_name, reason)
            adsk.doEvents()
            return ok

        # Linked documents (every level), with the version this design uses.
        refs = _try(lambda: doc.allDocumentReferences)
        n_refs = _try(lambda: refs.count, 0) or 0
        for i in range(n_refs):
            ref = refs.item(i)
            manifest["linked_documents"].append({
                "name": _try(lambda: ref.dataFile.name),
                "version": _try(lambda: int(ref.version)),
                "is_out_of_date": _try(lambda: bool(ref.isOutOfDate)),
            })

        # Every component, whether or not it is exported.
        records = _collect_components(design, doc_name)
        used_names = {}
        for rec in records:
            comp = rec["component"]
            base = _sanitize(rec["name"])
            used_names[base] = used_names.get(base, 0) + 1
            rec["file_stem"] = base if used_names[base] == 1 else f"{base}_{used_names[base]}"
            rec["entry"] = {
                "name": rec["name"],
                "source_document": rec["source_document"],
                "linked": rec["linked"],
                "linked_version": rec["linked_version"],
                "count": rec["count"],
                "bodies": _try(lambda: int(comp.bRepBodies.count), 0),
                "children": _try(lambda: int(comp.occurrences.count), 0),
                "bbox_mm": _bbox_mm(comp),
                "material": _try(lambda: comp.material.name),
                "part_number": _try(lambda: comp.partNumber),
                "description": _try(lambda: comp.description),
                "first_path": rec["first_path"],
                "files": [],
            }
            manifest["components"].append(rec["entry"])
        log(f"{len(records)} distinct components, {n_refs} linked documents")

        def managers_for(rec):
            """The active design's export manager, then the owning design's for a linked component."""
            out = [em]
            if rec["source_document"] != doc_name:
                own = _try(lambda: rec["component"].parentDesign.exportManager)
                if own is not None:
                    out.append(own)
            return out

        doc_stem = _sanitize(doc_name)

        if "assembly_step" in phases:
            path = os.path.join(cad_dir, doc_stem + ".step")
            export("assembly_step", "assembly_step", [em], lambda m: m.createSTEPExportOptions(path), path)

        if "archive" in phases:
            path = os.path.join(cad_dir, doc_stem + ".f3d")
            ok = export("archive", "fusion_archive", [em], lambda m: m.createFusionArchiveExportOptions(path), path)
            if not ok:
                manifest["manual_steps"].append(ARCHIVE_BY_HAND)
            elif n_refs:
                manifest["manual_steps"].append(
                    "The design has linked components: open the exported .f3d once to confirm they are inside it. "
                    "If they are not, " + ARCHIVE_BY_HAND[0].lower() + ARCHIVE_BY_HAND[1:]
                )

        part_recs = []
        for rec in records[1:]:  # the root is the assembly STEP
            name = rec["name"]
            if cfg["part_include"]:
                wanted = _matches(name, cfg["part_include"])
            else:
                wanted = rec["entry"]["bodies"] > 0
            if wanted and not _matches(name, cfg["part_exclude"]):
                part_recs.append(rec)

        if "parts" in phases:
            for rec in part_recs:
                comp = rec["component"]
                path = os.path.join(parts_dir, rec["file_stem"] + ".step")
                if export("parts", "part_step", managers_for(rec),
                          lambda m, comp=comp, path=path: m.createSTEPExportOptions(path, comp),
                          path, rec["name"]):
                    rec["entry"]["files"].append(rel(path))
            for pattern in cfg["part_include"]:
                if not any(re.search(pattern, r["name"], re.I) for r in records[1:]):
                    fail("parts", pattern, "part_include pattern matched no component")

        if "meshes" in phases:
            def stl_opts(m, comp, path):
                o = m.createSTLExportOptions(comp, path)
                o.isBinaryFormat = True
                o.isOneFilePerBody = False
                o.meshRefinement = refinement
                o.unitType = adsk.fusion.DistanceUnits.MillimeterDistanceUnits
                o.sendToPrintUtility = False
                return o

            def c3mf_opts(m, comp, path):
                o = m.createC3MFExportOptions(comp, path)
                o.isOneFilePerBody = False
                o.meshRefinement = refinement
                o.sendToPrintUtility = False
                return o

            makers = {"stl": stl_opts, "3mf": c3mf_opts}
            for rec in records[1:]:
                if not _matches(rec["name"], cfg["mesh_include"]) or _matches(rec["name"], cfg["part_exclude"]):
                    continue
                comp = rec["component"]
                for fmt in cfg["mesh_formats"]:
                    path = os.path.join(print_dir, rec["file_stem"] + "." + fmt)
                    if export("meshes", "mesh_" + fmt, managers_for(rec),
                              lambda m, comp=comp, path=path, fmt=fmt: makers[fmt](m, comp, path),
                              path, rec["name"]):
                        rec["entry"]["files"].append(rel(path))
            for pattern in cfg["mesh_include"]:
                if not any(re.search(pattern, r["name"], re.I) for r in records[1:]):
                    fail("meshes", pattern, "mesh_include pattern matched no component")

        if "drawings" in phases:
            _export_drawings(app, doc, refs, n_refs, drawings_dir, manifest, record, fail, log)

        for rec in records:
            rec.pop("component", None)

        manifest["summary"] = {
            "components": len(manifest["components"]),
            "files_written": len(manifest["files"]),
            "failures": len(manifest["failures"]),
            "manual_steps": len(manifest["manual_steps"]),
            "seconds": round(time.time() - t0, 1),
        }
        with open(os.path.join(out_dir, "manifest.json"), "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=1)
        log(f"=== export done: {manifest['summary']}")

        lines = [
            f"ExportCad finished: {doc_name}",
            f"{manifest['summary']['files_written']} files written, {manifest['summary']['failures']} failures.",
        ]
        if manifest["failures"]:
            lines.append("Failures are listed in manifest.json and export_log.txt.")
        for step in manifest["manual_steps"]:
            lines.append("")
            lines.append(step)
        lines.append("")
        lines.append(out_dir)
        ui.messageBox("\n".join(lines))
    except Exception:
        if ui:
            ui.messageBox("ExportCad failed:\n{}".format(traceback.format_exc()))


def _export_drawings(app, doc, refs, n_refs, drawings_dir, manifest, record, fail, log):
    """PDF of every drawing that references the active design or one of its linked documents.

    Each drawing is opened, exported and closed without saving; the design is made
    active again afterwards.
    """
    try:
        import adsk.drawing
    except Exception:
        fail("drawings", "adsk.drawing", "this Fusion build has no drawing API; export drawings by hand")
        return

    drawings = {}

    def consider(data_file, label):
        if data_file is None:
            return
        try:
            parents = data_file.parentReferences
            for i in range(parents.count):
                parent = parents.item(i)
                if (parent.fileExtension or "").lower() == "f2d":
                    drawings[parent.id] = parent
        except Exception:
            fail("drawings", label, traceback.format_exc().strip().splitlines()[-1])

    consider(_try(lambda: doc.dataFile), doc.name)
    for i in range(n_refs):
        ref = refs.item(i)
        consider(_try(lambda: ref.dataFile), _try(lambda: ref.dataFile.name, "linked document"))
    log(f"{len(drawings)} drawings reference this design or its linked documents")

    used = {}
    for data_file in drawings.values():
        label = _try(lambda: f"{data_file.name} v{data_file.versionNumber}", "drawing")
        stem = _sanitize(label)
        used[stem] = used.get(stem, 0) + 1
        if used[stem] > 1:
            stem = f"{stem}_{used[stem]}"
        path = os.path.join(drawings_dir, stem + ".pdf")
        drawing_doc = None
        try:
            os.makedirs(drawings_dir, exist_ok=True)
            started = time.time()
            drawing_doc = app.documents.open(data_file, True)
            cast = adsk.drawing.DrawingDocument.cast(drawing_doc)
            drawing = cast.drawing if cast else adsk.drawing.Drawing.cast(app.activeProduct)
            manager = drawing.exportManager
            opts = manager.createPDFExportOptions(path)
            opts.openPDF = False
            opts.sheetsToExport = adsk.drawing.PDFSheetsExport.AllPDFSheetsExport
            ok = manager.execute(opts)
            if ok and os.path.exists(path) and os.path.getsize(path) > 0 and os.path.getmtime(path) >= started - 2:
                record("drawing_pdf", path, label)
            else:
                fail("drawings", label, "execute returned False or wrote no file")
        except Exception:
            fail("drawings", label, traceback.format_exc().strip().splitlines()[-1])
        finally:
            if drawing_doc is not None:
                _try(lambda: drawing_doc.close(False))
            adsk.doEvents()
    _try(lambda: doc.activate())
