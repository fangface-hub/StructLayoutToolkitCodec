# StructLayoutToolkitCodec Development

This repository contains `sltcodec`, a Python package for encoding and
decoding bytearrays according to structured layout definitions.

The package description and user-facing API examples used for PyPI are in
[README_pypi.md](README_pypi.md).

## Development Setup

This project requires Python 3.12 or newer and uses `uv` for dependency and
environment management.

```bash
uv sync --all-extras
```

The project also keeps a local virtual environment at `.venv` when using the
standard `uv` workflow.

## Run Tests

Run the complete test suite:

```bash
uv run pytest
```

Run a focused test module:

```bash
uv run pytest tests/test_codec.py -q
uv run pytest tests/test_types.py -q
uv run pytest tests/test_persistence.py -q
```

Tests are organized by responsibility:

- `tests/test_codec.py`: encoding, decoding, padding, repetition, and byte swapping
- `tests/test_types.py`: field, enum, structure, and instance behavior
- `tests/test_persistence.py`: `StructLayout` JSON persistence

## API Documentation

The [API documentation](https://fangface-hub.github.io/StructLayoutToolkitCodec/)
is generated from the package docstrings with Sphinx and published to GitHub
Pages as HTML, with a PDF download. The `API documentation` workflow runs when
a GitHub Release is published and can also be started manually. Configure
GitHub Pages to use **GitHub Actions** as its source before the first
deployment.

To build the documentation locally, install `uv`, `make`, `latexmk`, and the
LaTeX packages needed by Sphinx. On Ubuntu, install them with:

```bash
sudo apt-get update
sudo apt-get install -y make latexmk texlive-latex-recommended texlive-latex-extra texlive-fonts-recommended texlive-plain-generic
```

Then run the build script from the repository root. It uses the `docs` uv
dependency group to create both HTML and PDF output:

```bash
bash docs/build.sh
```

On Windows, install a LaTeX distribution that provides `latexmk` and run:

```powershell
./docs/build.ps1
```

The generated site is in `docs/_build/html/`; the PDF is
`docs/_build/html/sltcodec-api.pdf`.

## Source Layout

```text
src/sltcodec/
    __init__.py    Public package exports
    codec.py       Encoding, decoding, and layout persistence
    types.py       Field, enum, structure, and layout types
docs/                  Sphinx API documentation source and build scripts
tests/                 Pytest test modules
```

## Public API Changes

`encode` and `decode` receive one `StructLayout` object. The structure
definition is resolved by `struct_layout.struct_def_name` from
`struct_layout.type_dict.struct_dict`; enum definitions are resolved from the
same `TypeDict`.

`encode` and `decode` accept an optional `progress_callback` argument typed as
`ProgressCallback`. The callback receives a `float` progress value calculated
from the top-level field extent: `(offset + size) / total_size`. Recursive
nested structure calls pass `None`, so callers receive progress updates only
for the top-level encode or decode operation.

`encode` and `decode` also accept an optional `env` dictionary for evaluating
expression-based field definitions. The default is `None`, which uses an empty
environment. The same environment is passed to recursive nested structure
encode and decode calls.

```python
from sltcodec import ProgressCallback, decode

def update_progress(progress: float) -> None:
    progress_bar.value = progress

progress_callback: ProgressCallback = update_progress
decoded = decode(layout, data, progress_callback=progress_callback)
```

Layout persistence uses the explicit names `save_struct_layout` and
`load_struct_layout`. The former `save_type_dict` and `load_type_dict` API is
not part of the current public interface.

`FieldInstance` stays frozen. To change a decoded value, use
`FieldInstance.with_value(value, type_dict=None)`, which returns a new
instance instead of mutating the original. It keeps `field_def` and
`is_padding`, and recomputes `enum_item` from the new value and `type_dict`
by delegating to `FieldInstance.from_value`.

```python
updated_field = field_instance.with_value(
    new_value,
    struct_layout.type_dict,
)
```

Decoded sizes reflect the actual data consumed. `decode` sets
`StructInstance.size` to the end of the decoded layout, and `decode_field`
stores the actual size in `FieldInstance.field_def.size`. For nested structures,
the nested `StructInstance.size` is used; repeated fields advance each next
offset by the preceding element's actual size.

`FieldDef.repeat` also supports the special string value `"end"`.
When `repeat="end"`, decoding repeats until the input bytearray ends.
The decoder stops when the next element offset is out of range or when the
next element size would exceed the remaining input.

`StructDef` and `StructInstance` provide indexed accessors:

- `get_field(name)`: return the first matching item, or `None`.
- `get_fields(name)`: return all matching items as a list.

For `StructDef`, these accessors resolve by referenced structure name in
`FieldDef.type` (non-primitive types only). For `StructInstance`, they resolve
by `FieldInstance.field_def.name`.

## Versioning And Release

Version bump scripts are provided for patch, minor, and major releases:

```powershell
.\bump_patch.ps1
.\bump_minor.ps1
.\bump_major.ps1
```

Review the generated version change and run the full test suite before
building or publishing a package. The manually triggered PyPI and TestPyPI
workflows use Trusted Publishing with the `pypi` and `testpypi` GitHub
environments, respectively; no API token secrets are required. The PyPI
workflow creates a GitHub release after publishing.

## Build

The package uses Hatchling as its build backend. The package metadata points
to `README_pypi.md` so the PyPI project page contains the consumer-facing
documentation rather than repository development notes.

```bash
uv build
```
