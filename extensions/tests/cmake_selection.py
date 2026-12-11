#!/usr/bin/env python3
"""Check explicit CMake inventory, module selection and unavailable requirements."""

import os
from pathlib import Path
import re
import subprocess
import tempfile

source = Path(__file__).resolve().parents[2]
inventory = (source / "src/CMakeSources.cmake").read_text()
variables = {
    name: set(content.split())
    for name, content in re.findall(r"set\(([\w-]+)\s*([^)]*)\)", inventory)
    if name in {"plumed_modules", "plumed_headers"} or name.endswith("_sources")
}
modules = {path.parent.name for path in (source / "src").glob("*/module.yml")}
discovered = {"plumed_modules": modules}
for name in modules:
    directory = source / "src" / name
    discovered[f"plumed_{name}_sources"] = {
        path.relative_to(source / "src").as_posix()
        for path in directory.iterdir()
        if path.suffix in {".cpp", ".c", ".cu"}
    }
# A prior Make build can leave generated headers next to the sources.
generated = {
    "cltools/completion.h",
    "cltools/completion-scripts.h",
    "config/Config.inc",
    "config/ConfigInstall.inc",
    "config/ModuleBuild.inc",
    "config/version.h",
    "core/ActionDescriptions.inc",
    "core/ModuleMap.inc",
}
for name in ("PlumedMain", "CLToolMain", "GREX"):
    generated.update({f"core/{name}Enum.inc", f"core/{name}Map.inc"})
discovered["plumed_headers"] = {
    path.relative_to(source / "src").as_posix()
    for name in [*modules, "config", "wrapper"]
    for path in (source / "src" / name).rglob("*")
    if path.is_file() and path.suffix in {".h", ".hpp", ".cuh", ".inl", ".tpp", ".inc"}
} - generated

errors = []
for name in sorted(discovered.keys() | variables.keys()):
    required = discovered.get(name, set())
    listed = variables.get(name, set())
    if name not in variables:
        errors.append(f"Missing declaration: {name}")
    elif name not in discovered:
        errors.append(f"Extra declaration: {name}")
    for item in sorted(required - listed):
        errors.append(f"Missing from {name}: {item}")
    for item in sorted(listed - required):
        errors.append(f"Extra in {name}: {item}")
if errors:
    raise SystemExit(
        "src/CMakeSources.cmake differs from the source tree:\n" + "\n".join(errors)
    )

with tempfile.TemporaryDirectory(prefix="plumed-cmake-") as directory:
    build = Path(directory) / "build"
    base = [
        os.environ.get("CMAKE", "cmake"),
        "-S",
        str(source),
        "-B",
        str(build),
        "-DBUILD_SHARED_LIBS=ON",
        "-DCMAKE_DISABLE_FIND_PACKAGE_Python3=ON",
        "-DCMAKE_INSTALL_LIBDIR=lib",
        "-DCMAKE_BUILD_TYPE=Release",
        "-DPLUMED_GPU_BACKEND=OFF",
    ]
    base += [
        "-DPLUMED_ENABLE_" + name + "=OFF"
        for name in (
            "MPI",
            "FFTW",
            "BOOST",
            "TORCH",
            "METATOMIC",
            "ITENSOR",
            "KENREF",
            "PYTHON",
        )
    ]
    for expression, expected, absent in (
        ("none:ves", {"ves", "bias", "cltools"}, {"colvar"}),
        (
            "none:dimred",
            {"dimred", "gridtools", "mapping", "function", "colvar"},
            {"bias"},
        ),
        ("none+ves-isdb", {"ves"}, {"isdb", "isdb-pytorch"}),
        ("none:ves:none", {"core", "gemmi"}, {"ves", "cltools"}),
        ("-bias", {"colvar"}, {"bias", "ves"}),
        ("+fourier:reset", {"core", "colvar"}, {"fourier"}),
    ):
        result = subprocess.run(
            [*base, "-DPLUMED_MODULES=" + expression],
            text=True,
            capture_output=True,
            timeout=120,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        config = (build / "lib/plumed/src/config/config.txt").read_text()
        selected = set(re.findall(r"^module (.+) on$", config, re.M))
        assert expected <= selected and not selected & absent, (expression, selected)
    for expression, diagnostic in (
        ("none:ves:-bias", "ves -> bias"),
        ("none:-bias:ves", "ves -> bias"),
        ("none:dimred:-colvar", "dimred -> mapping -> colvar"),
        ("none:fourier", "missing FFTW"),
        ("none:pycv", "missing PYTHON_EMBED"),
        ("none:gpu_cuda_hip", "unavailable cuda compiler"),
    ):
        result = subprocess.run(
            [*base, "-DPLUMED_MODULES=" + expression],
            text=True,
            capture_output=True,
            timeout=120,
        )
        assert result.returncode != 0 and diagnostic in result.stdout + result.stderr, (
            result.stdout + result.stderr
        )
    result = subprocess.run(
        [
            *base,
            "-DPLUMED_MODULES=none:colvar",
            "-DPLUMED_MODULE_PLACEMENT=colvar=extension",
        ],
        text=True,
        capture_output=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    config = (build / "lib/plumed/src/config/config.txt").read_text()
    assert "module colvar off\n" in config
    assert (build / "lib/plumed/plugins/colvar.plumed").is_file()
print("CMake inventory, module selection and placement passed")
