import os
import sys
import tempfile

from dynartf import __version__, dynaRTF


def write(path, content):
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content)
    return path


def main():
    results = []

    def check(name, ok, detail=""):
        results.append(bool(ok))
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {detail}")

    check("version", __version__ == "1.0.0", __version__)

    rtf = r"{\rtf1\ansi\ansicpg1252 Hello \b bold\b0{} and \i italic\i0{} text.\par Second line.}"
    with tempfile.TemporaryDirectory() as tmp:
        rtf_path = write(os.path.join(tmp, "sample.rtf"), rtf)
        html = dynaRTF(rtf_path).convert_to_html()
        check("native RTF converts", "Hello" in html and "Second line." in html)
        check("formatting tags", "<b>" in html and "<i>" in html)

        underline_path = write(
            os.path.join(tmp, "underline.rtf"),
            r"{\rtf1\ansi \ul underlined\ulnone{} plain}",
        )
        underline_html = dynaRTF(underline_path).convert_to_html()
        check(
            "underline and reset",
            "<u>underlined</u> plain" in underline_html,
            underline_html[:120],
        )

        unicode_path = write(
            os.path.join(tmp, "unicode.rtf"),
            r"{\rtf1\ansi \u304?stanbul \u8364?}",
        )
        unicode_html = dynaRTF(unicode_path).convert_to_html()
        check(
            "unicode escapes",
            "İstanbul" in unicode_html and "€" in unicode_html,
            unicode_html[:120],
        )

        table_path = write(
            os.path.join(tmp, "table.rtf"),
            r"{\rtf1\ansi \trowd \cellx1000 \cellx2000 \intbl A\cell B\cell \row}",
        )
        table_html = dynaRTF(table_path).convert_to_html()
        check(
            "tables convert",
            "<table" in table_html
            and "<td" in table_html
            and ">A<" in table_html
            and ">B<" in table_html,
            table_html[:160],
        )

        txt_path = write(os.path.join(tmp, "sample.txt"), "plain text\nsecond")
        plain_html = dynaRTF(txt_path).convert_to_html()
        check(
            "plain text fallback",
            "<p>plain text</p>" in plain_html and "<p>second</p>" in plain_html,
        )

        mapped_path = write(os.path.join(tmp, "mapped.txt"), "baº")
        mapped_html = dynaRTF(mapped_path).convert_to_html()
        check(
            "legacy character map",
            "baş" in mapped_html,
            mapped_html[:120],
        )

        empty_path = write(os.path.join(tmp, "empty.txt"), "   \n")
        check("empty file returns empty", dynaRTF(empty_path).convert_to_html() == "")

        missing = os.path.join(tmp, "missing.rtf")
        error_name = ""
        try:
            dynaRTF(missing).convert_to_html()
        except FileNotFoundError as error:
            error_name = type(error).__name__
        check("missing file raises", error_name != "", error_name)

    passed = sum(results)
    print(f"RESULT: {passed}/{len(results)} CHECKS PASSED")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
