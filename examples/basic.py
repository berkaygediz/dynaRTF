"""Convert a sample RTF document to HTML."""

import tempfile
from pathlib import Path

from dynartf import RTFReadError, dynaRTF

SAMPLE_RTF = (
    r"{\rtf1\ansi\ansicpg1252 "
    r"{\b Segmentillion} converts \i RTF\i0{} and MSG documents to HTML."
    r"\par "
    r"Tables, links, and inline images are handled by the native parser.}"
)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "example.rtf"
        path.write_text(SAMPLE_RTF, encoding="utf-8")
        try:
            html = dynaRTF(path).convert_to_html()
        except (OSError, RTFReadError) as error:
            raise SystemExit(f"Could not convert RTF: {error}") from error
    print(html)


if __name__ == "__main__":
    main()
