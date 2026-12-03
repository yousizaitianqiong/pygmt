"""Measure the literal filenames and rendered labels in PyGMT issue #5014."""

import hashlib
import inspect
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

source, destination = (Path(arg).resolve() for arg in sys.argv[1:3])
case = sys.argv[3]
names = {
    "grid_ascii": "cells.nc",
    "grid_quote": "cell's.nc",
    "grid_accent": "café.nc",
    "plot_ascii": "control.png",
    "plot_accent": "café.png",
}
name = names[case]
destination.mkdir(parents=True, exist_ok=False)
os.chdir(destination)
gmt_home = Path(tempfile.mkdtemp(prefix="pygmt5014-"))
(gmt_home / "gmt.conf").write_text("#\n# GMT Defaults\n#\nGMT_DATA_UPDATE_INTERVAL = off\nGMT_DATA_SERVER_LIMIT = 1b\n", encoding="ascii")
os.environ.update(GMT_USERDIR=str(gmt_home), GMT_AUTO_DOWNLOAD="off", GMT_DATA_UPDATE_INTERVAL="off", PYGMT_USE_EXTERNAL_DISPLAY="false")
sys.path.insert(0, str(source))

import numpy as np
from netCDF4 import Dataset
from PIL import Image
import pygmt
from pygmt.clib import Session
from pygmt.helpers import build_arg_list


def digest(data):
    return hashlib.sha256(data).hexdigest()


for obj, rel in ((pygmt.sphdistance, "src/sphdistance.py"), (pygmt.Figure.text, "src/text.py"), (pygmt.Figure.savefig, "figure.py"), (build_arg_list, "helpers/utils.py")):
    if Path(inspect.getfile(inspect.unwrap(obj))).resolve() != source / "pygmt" / rel:
        raise RuntimeError(f"Unexpected import for {rel}")

with Session() as session:
    lib = Path(session.info["library path"]).resolve()
    version = str(session.info["version"])
if version != "6.7.0":
    raise RuntimeError(f"Unexpected GMT {version}")

calls = []
original_call = Session.call_module


def observe(session, module, args):
    if module in {"sphdistance", "basemap", "text", "psconvert"}:
        calls.append({"module": module, "args": list(args) if isinstance(args, (tuple, list)) else args})
    return original_call(session, module, args)


row = {"case": case, "requested": name, "gmt": version, "libgmt_sha256": digest(lib.read_bytes()),
       "ghostscript": subprocess.check_output(["gs", "--version"], text=True).strip(), "calls": calls}
with patch.object(Session, "call_module", observe):
    try:
        if case.startswith("grid_"):
            pygmt.sphdistance(x=[85.5, 82.3, 85.8, 86.5], y=[22.3, 22.6, 22.4, 23.3], region=[82, 87, 22, 24], spacing=1, outgrid=Path(name))
        else:
            fig = pygmt.Figure()
            fig.basemap(region=[0, 4, 0, 2], projection="X6c/3c", frame=True)
            fig.text(position="MC", text="Harbor's `ā`", font="16p,Helvetica,black")
            fig.savefig(name, dpi=144)
    except Exception as exc:
        row["exception"] = f"{type(exc).__name__}: {exc}"
row["requested_exists"] = Path(name).is_file()
row["files"] = sorted(p.name for p in Path.cwd().glob("*" + Path(name).suffix) if p.is_file())
if row["requested_exists"]:
    if case.startswith("grid_"):
        with Dataset(name) as nc:
            row["grid"] = {k: np.asarray(nc.variables[k][:]).tolist() for k in ("lon", "lat", "z")}
    else:
        with Image.open(name) as image:
            rgb = image.convert("RGB")
            row["image"] = {"size": list(rgb.size), "rgb_sha256": digest(rgb.tobytes())}
Path("case.json").write_text(json.dumps(row, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
print(json.dumps({k: row[k] for k in ("case", "requested", "requested_exists", "files")}, ensure_ascii=False))
