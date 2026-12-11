#!/usr/bin/env python3
"""Cross-check native header readers and YAML validation without a build."""

import subprocess
import sys
import tempfile
from pathlib import Path

source = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(source / "extensions"))
from metadata import header_field, read_header, read_metadata  # noqa: E402


def check():
    reader = source / "src/maketools/module-header"
    for declaration in sorted(source.glob("src/*/module.yml")):
        header = read_header(declaration)
        data = read_metadata(declaration)
        assert data["type"] == header["type"] and data["use"] == header["use"]
        for key in ("toolchain", "placement", "include", "requires"):
            assert header_field(data, key) == header_field(header, key), declaration
        for key in ("type", "use", "toolchain", "placement", "include", "requires"):
            result = subprocess.check_output(
                [str(reader), key, str(declaration)], text=True
            ).strip()
            expected = header_field(header, key)
            if isinstance(expected, list):
                expected = " ".join(expected)
            assert result == expected, declaration
        # Ordinary Make queries must get the dependency list without configuration.
        result = subprocess.check_output(
            ["make", "-s", "show_used_modules"], cwd=declaration.parent, text=True
        )
        # plumedcheck accepts the headers of the used and of the included modules
        assert result.split() == [
            "used_modules",
            *header["use"],
            *header_field(header, "include"),
        ], declaration

    good = "type: default-off\nuse: [core, tools]\n"
    cases = [
        good,
        "type: always\nuse: []\n",
        good.replace("\n", "\r\n"),
        good + "toolchain: cuda\n",
        good + "toolchain: cxx\nplacement: extension\n",
        good + "toolchain: openacc\nplacement: extension\n",
        "placement: extension\n" + good + "toolchain: openacc\n",
        good + "toolchain: python\nplacement: extension\n",
        "placement: extension\n" + good + "toolchain: python\n",
        good + "toolchain: python\n",
        good + "toolchain: python\nplacement: any\n",
        "placement: any\n" + good,
        good + "include: [gpu_cuda_hip]\n",
        good + "include: []\n",
        good.replace("default-off", "default-on") + "requires: [FFTW, LIBHDF5]\n",
        good + "requires: []\n",
        "include: [a, b-c, d_2]\n" + good,
    ]
    invalid = [
        good + "type: always\n",
        good + "requires: [fftw]\n",
        good + "requires: [FFTW]\nrequires: [LIBHDF5]\n",
        good + "use: []\n",
        good.replace("default-off", "unknown"),
        good.replace("use: [core, tools]", "use:\n  - core"),
        good.replace("use: [core, tools]", "use: [core,tools]"),
        good.replace("use: [core, tools]", 'use: ["core", tools]'),
        good.replace("type:", '"type":'),
        good.replace("core", "$(touch sentinel)"),
        good.replace("type: default-off", "type: default-off # comment"),
        "use: []\n",
        good + "toolchain: hip\n",
        # nvc++ modules are never compiled into the kernel
        good + "toolchain: openacc\n",
        good + "toolchain: openacc\nplacement: any\n",
        good + "toolchain: cuda\ntoolchain: cuda\n",
        good + "placement: kernel\n",
        good + "placement: any\nplacement: any\n",
        good + "toolchain: cuda # comment\n",
        good + "include: [a]\ninclude: [b]\n",
        good + "include: [a,b]\n",
        good + "include: a\n",
        good + 'include: ["a"]\n',
        good + "include: [A]\n",
    ]
    with tempfile.TemporaryDirectory(prefix="plumed-metadata-") as temporary:
        directory = Path(temporary)
        declaration = directory / "module.yml"
        for text in cases + invalid:
            declaration.write_text(text)
            valid = text in cases
            for key in ("type", "toolchain", "placement", "include", "requires"):
                result = subprocess.run(
                    [str(reader), key, str(declaration)], capture_output=True, text=True
                )
                assert (result.returncode == 0) == valid, text
                if valid and key != "type":
                    expected = header_field(read_header(declaration), key)
                    if isinstance(expected, list):
                        expected = " ".join(expected)
                    assert result.stdout.strip() == expected, (text, key)
            try:
                read_header(declaration)
            except ValueError:
                assert not valid, text
            else:
                assert valid, text
        for suffix in (
            "conda:\n  platforms: []\n  platforms: []\n",
            "conda: &x {}\nother: *x\n",
            "conda: !!python/object:os.system {}\n",
        ):
            declaration.write_text(good + suffix)
            try:
                read_metadata(declaration)
            except ValueError:
                pass
            else:
                raise AssertionError(suffix)
        assert not (directory / "sentinel").exists()
        obsolete = directory / "legacy/module.type"
        obsolete.parent.mkdir()
        obsolete.write_text("default-on\n")
        result = subprocess.run(
            [str(reader), "check-obsolete", str(directory)],
            capture_output=True,
            text=True,
        )
        assert result.returncode != 0
        assert "module.type is obsolete, use module.yml" in result.stderr
    print(
        "Module declarations: shell/Python/Make agreement; invalid headers rejected by the shared reader"
    )


if __name__ == "__main__":
    check()
