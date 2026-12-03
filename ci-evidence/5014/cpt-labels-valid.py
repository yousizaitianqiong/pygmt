"""Compare labels written into CPTs and actually drawn by the colorbar."""

import hashlib
import json
import os
from pathlib import Path
import warnings
from unittest.mock import patch

import numpy as np
from PIL import Image
import xarray as xr
import pygmt
from pygmt.clib import Session


def digest(data):
    return hashlib.sha256(data).hexdigest()


root = Path.cwd()
labels = {"natural": "Low,π", "reference": r"Low,@~\160@~", "changed": "Low,X"}
grid = xr.DataArray(np.linspace(0, 2.0, 25).reshape(5, 5), coords={"y": range(5), "x": range(5)})
original_call = Session.call_module
measurements = {}


def capture(session, module, args):
    if module in {"makecpt", "grd2cpt", "colorbar"}:
        calls.append({"module": module, "args": args})
    return original_call(session, module, args)


for producer in ("makecpt", "grd2cpt"):
    for role, value in labels.items():
        case = f"{producer}-{role}"
        folder = root / case
        folder.mkdir()
        os.chdir(folder)
        calls = []
        row: dict[str, object] = {"calls": calls}
        measurements[case] = row
        try:
            with patch.object(Session, "call_module", capture), warnings.catch_warnings():
                warnings.simplefilter("ignore", SyntaxWarning)
                extra = {"grid": grid} if producer == "grd2cpt" else {}
                # GMT makecpt expects a label for each boundary, while grd2cpt
                # accepts two labels for these two output slices.
                category_labels = value + (",High" if producer == "makecpt" else "")
                getattr(pygmt, producer)(
                    cmap="turbo", series=[0, 2, 1], color_model="R+c" + category_labels,
                    output="classes.cpt", **extra,
                )
                cpt = Path("classes.cpt").read_bytes()
                row["cpt_sha256"] = digest(cpt)
                row["cpt_label_lines"] = [line.decode("utf-8", "backslashreplace") for line in cpt.splitlines() if b";" in line]
                fig = pygmt.Figure()
                fig.basemap(region=[0, 4, 0, 2], projection="X6c/3c", frame="WSen")
                fig.colorbar(cmap="classes.cpt", position="jMC+w3c/0.4c+h")
                fig.savefig("colorbar.png", dpi=150)
            png = folder / "colorbar.png"
            with Image.open(png) as image:
                rgb = image.convert("RGB")
                row["size"] = list(rgb.size)
                row["rgb_sha256"] = digest(rgb.tobytes())
        except Exception as exc:
            row["error"] = f"{type(exc).__name__}: {exc}"
        finally:
            os.chdir(root)
Path("result.json").write_text(json.dumps(measurements, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
