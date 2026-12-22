# dynartf

RTF and Microsoft Outlook MSG to HTML converter.

`dynartf` converts rich text interchange documents into an HTML fragment
suitable for `QTextDocument.setHtml` and similar rich-text consumers. It
supports native RTF documents, HTML-encapsulated RTF, and `.msg` files whose
compressed RTF body is extracted before conversion.

## Conversion paths

`dynaRTF.convert_to_html()` selects a path automatically:

1. **Encapsulated HTML RTF** - documents containing `{\rtf1` and `\htmlrtf`
   are parsed with `rtfparse` and decapsulated with its HTML decapsulator. If
   decapsulation yields no content, conversion falls back to the native parser.
2. **Native RTF** - a built-in state machine (`NativeRTFParser`) handles
   character formatting, symbols, unicode and hexadecimal escapes, paragraphs,
   lists, tables, fields, and hexadecimal image blobs.
3. **Plain-text fallback** - non-RTF text is split into paragraphs and passes
   through an extended legacy character map (including Turkish characters).

`.msg` files are opened with `extract_msg`; the compressed RTF body is
decompressed with `compressed_rtf` and then follows the paths above.

## Features

- Bold, italic, and underline toggles with correct tag closing.
- Paragraph and line breaks, tabs, unicode `\uN` escapes, `\'hh` code-page
  escapes, and common RTF symbol commands.
- Tables built from `\trowd`, `\cellx`, `\intbl`, `\cell`, and `\row`.
- Field groups with hyperlink/text extraction.
- Hexadecimal image data embedded as Base64 data URIs; optional Pillow-based
  WMF-to-PNG conversion when the `wmf` extra is installed.
- Output wrapped in `<div style="white-space: pre-wrap;">`.

## Requirements

- Python **3.14+**
- Runtime dependencies:
  - `compressed-rtf>=1.0.7`
  - `extract-msg>=0.55.0`
  - `rtfparse>=0.9.5`
- Optional extras:
  - `wmf`: Pillow, for WMF-to-PNG conversion
  - `profiling`: `memory-profiler`, for optional profiling decorators

## Installation

Once published on PyPI:

```bash
pip install dynartf
# or
uv add dynartf
```

From the package directory:

```bash
pip install .
# optional extras
pip install ".[wmf]"
pip install ".[profiling]"
```

Editable development install from the repository root:

```bash
pip install -e packages/dynartf
```

## Usage

```python
from dynartf import RTFReadError, dynaRTF

try:
    html = dynaRTF("document.rtf").convert_to_html()
except RTFReadError as error:
    print(f"Could not read document: {error}")
```

MSG files use the same call:

```python
html = dynaRTF("message.msg").convert_to_html()
```

## API

| Symbol | Description |
| --- | --- |
| `dynaRTF(file_path)` | Reader for `.rtf`, `.msg`, or fallback text files. |
| `.convert_to_html()` | Convert and return the HTML fragment (empty string for empty input). |
| `RTFReadError` | Raised when an MSG file has no RTF body or decompression fails. |
| `NativeRTFParser` | Native RTF state machine used by the conversion pipeline. |
| `__version__` | Package version (`1.0.0`). |

## Examples

A self-contained example is included in `examples/basic.py`. Run it from the
package directory:

```bash
python examples/basic.py
```

The example writes a small RTF document to a temporary file, converts it with `dynaRTF`, and prints the resulting HTML fragment.

## Building and releasing with uv

The package is self-contained and can be moved to its own repository without
changes. Build distributions with uv from the package directory:

```bash
uv build
```

This writes the 1.0.0 wheel and source distribution (`dist/*.whl` and
`dist/*.tar.gz`). The source distribution includes `src/`, `tests/`,
`examples/`, `README.md`, `LICENSE`, `SECURITY.md`, and `pyproject.toml`.

Upload to PyPI manually when a release is ready. Use an account-scoped API
token for a package's first upload and a project-scoped token afterwards:

```bash
UV_PUBLISH_TOKEN=... uv publish --trusted-publishing never
```

A tag matching `v*`, or a manual workflow run with a tag, triggers the
included `.github/workflows/release.yml`. The workflow tests the package on
Ubuntu and Windows, runs Ruff, runs the tests and example, builds the
distributions, and attaches the wheel and source distribution to the GitHub
release. It does not upload to PyPI.

## Security

Report security issues privately as described in [SECURITY.md](SECURITY.md).

## Tests

From the package directory:

```bash
python tests/run_all.py
```

The suite passes **10/10 checks**: version metadata, native RTF
conversion, formatting tags, underline reset, unicode escapes, tables, plain
text fallback, legacy character mapping, empty input, and missing-file errors.

## Notes and limits

- Missing files raise `FileNotFoundError` from the filesystem read.
- Unsupported file extensions fall through to the plain-text path.
- `memory-profiler` is optional; without it profiling decorators are no-ops.
- Without Pillow, WMF images are preserved as original data URLs.
- The native parser is designed for common word-processor RTF rather than the
  complete RTF specification; complex field/embedded-object constructions may
  be simplified.

## License

Apache License 2.0. See [LICENSE](LICENSE).
