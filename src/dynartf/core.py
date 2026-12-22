import base64
import logging
import re
from io import BytesIO, StringIO
from pathlib import Path
from typing import ClassVar

logger = logging.getLogger(__name__)

import extract_msg
from compressed_rtf import decompress
from rtfparse.parser import Rtf_Parser
from rtfparse.renderers.html_decapsulator import HTML_Decapsulator

try:
    from memory_profiler import profile
except ImportError:

    def profile(func):
        return func


class RTFReadError(Exception):
    """RTF parsing error."""


class dynaRTF:
    TURKISH_CHARACTER_MAP = str.maketrans(
        {"º": "ş", "ý": "ı", "þ": "ğ", "ð": "ğ", "Ý": "İ", "Þ": "Ğ", "Ð": "Ğ", "¢": "ç"}
    )

    def __init__(self, file_path):
        self.file_path = Path(file_path)

    # @profile
    def convert_to_html(self):
        content = self._read_file_content()
        if not content or not content.strip():
            return ""

        if content.strip().startswith("{\\rtf1") and "\\htmlrtf" in content:
            return self._convert_encapsulated_rtf(content)
        elif content.strip().startswith("{\\rtf1"):
            return self._convert_native_rtf(content)
        else:
            return self._convert_plain_text(content)

    def _read_file_content(self):
        extension = self.file_path.suffix.lower()
        try:
            if extension == ".msg":
                message = extract_msg.openMsg(str(self.file_path))
                compressed_rtf = message.compressedRtf
                if not compressed_rtf:
                    raise RTFReadError("No RTF content found in MSG file.")
                return decompress(compressed_rtf).decode("utf-8", errors="ignore")
            elif extension in (".rtf", ".txt"):
                return self.file_path.read_text(encoding="utf-8", errors="ignore")
        except ValueError as e:
            raise RTFReadError(f"File read error: {e!s}")

    def _convert_encapsulated_rtf(self, content):
        try:
            rtf_buffer = BytesIO(content.encode("utf-8", errors="ignore"))
            parser = Rtf_Parser(rtf_file=rtf_buffer)
            parsed_rtf = parser.parse_file()
            decapsulator = HTML_Decapsulator()
            html_buffer = StringIO()
            decapsulator.render(parsed_rtf, html_buffer)

            html = html_buffer.getvalue()
            html = self._clean_raw_html(html)
            html = self._replace_hex_images(html, "pib", "image/jpeg")
            html = self._replace_hex_images(html, "wzDescriptionwzName", "image/png")
            if not html.strip():
                return self._convert_native_rtf(content)
            return f'<div style="white-space: pre-wrap;">{html}</div>'
        except Exception:
            logger.debug("encapsulated RTF skipped", exc_info=True)
            return self._convert_native_rtf(content)

    def _convert_native_rtf(self, content):
        parser = NativeRTFParser(content)
        html = parser.parse()
        return f'<div style="white-space: pre-wrap;">{html}</div>'

    def _convert_plain_text(self, content):
        content = content.translate(self.TURKISH_CHARACTER_MAP)
        lines = [
            f"<p>{line}</p>" if line.strip() else "<br>"
            for line in content.splitlines()
        ]
        return f'<div style="white-space: pre-wrap;">{"".join(lines)}</div>'

    def _clean_raw_html(self, html):
        for pattern in [
            r"Normal;Heading 1;Heading 2;Heading 3;.*?Table Heading;",
            r";+\?;;\?;;.*?;",
            r"Default Style;",
            r"shapeType\d+fillColor\d+",
            r"[^\x20-\x7E\n\r]+",
        ]:
            html = re.sub(pattern, "", html, flags=re.DOTALL)
        return re.sub(r"\n{2,}", "\n", html).strip()

    def _replace_hex_images(self, html, prefix, mime_type):
        def handle_match(match):
            try:
                binary_data = bytes.fromhex(match.group(1))
                base64_data = base64.b64encode(binary_data).decode()
                return f'<img src="data:{mime_type};base64,{base64_data}" style="max-width:600px; height:auto;" />'
            except ValueError:
                return match.group(0)

        return re.compile(rf"{prefix}([0-9a-fA-F]+)").sub(handle_match, html)


class NativeRTFParser:
    IGNORE_KEYWORDS: ClassVar = [
        "\\fonttbl",
        "\\colortbl",
        "\\stylesheet",
        "\\*\\listtable",
        "\\*\\listoverridetable",
        "\\*\\generator",
        "\\info",
        "\\*\\userprops",
        "\\*\\pgdsctbl",
        "\\*\\ftnsep",
        "\\*\\background",
        "\\*\\picprop",
        "\\nonshppict",
        "\\listtext",
        "\\pntext",
        "\\pnseclvl",
        "\\pn",
    ]

    SYMBOL_MAP: ClassVar = {
        "rquote": "\u2019",
        "lquote": "\u2018",
        "rdblquote": "\u201d",
        "ldblquote": "\u201c",
        "endash": "\u2013",
        "emdash": "\u2014",
        "bullet": "\u2022",
        "tab": "\t",
        "par": "\n",
        "line": "\n",
    }

    def __init__(self, text):
        self.text = text
        self.text_length = len(text)
        self.current_position = 0
        self.brace_depth = 0
        self.html_output_parts = []

        self.is_bold_active = False
        self.is_italic_active = False
        self.is_underline_active = False
        self.codepage = "cp1252"

        self.is_inside_table = False
        self.is_inside_table_row = False
        self.is_inside_table_cell = False

    def parse(self):
        codepage_match = re.search(r"\\ansicpg(\d+)", self.text)
        if codepage_match:
            self.codepage = f"cp{codepage_match.group(1)}"

        while self.current_position < self.text_length:
            current_char = self.text[self.current_position]

            if current_char == "{":
                self.brace_depth += 1
                self.current_position += 1
                self.process_special_rtf_groups()
            elif current_char == "}":
                self.brace_depth -= 1
                self.current_position += 1
            elif current_char == "\\":
                self.parse_rtf_command()
            elif current_char not in ("\n", "\r"):
                self.add_character_to_output(current_char)
                self.current_position += 1
            else:
                self.current_position += 1

        self.close_open_tags()
        return self.format_paragraphs("".join(self.html_output_parts))

    def close_open_tags(self):
        if self.is_inside_table_cell:
            self.html_output_parts.append("</td>")
        if self.is_inside_table_row:
            self.html_output_parts.append("</tr>")
        if self.is_inside_table:
            self.html_output_parts.append("</table>")
        if self.is_bold_active:
            self.html_output_parts.append("</b>")
        if self.is_italic_active:
            self.html_output_parts.append("</i>")
        if self.is_underline_active:
            self.html_output_parts.append("</u>")

    def add_character_to_output(self, char):
        if self.is_inside_table and not self.is_inside_table_cell:
            self.html_output_parts.append(
                "<td style='border:1px solid #ccc; padding:5px;'>"
            )
            self.is_inside_table_cell = True
        self.html_output_parts.append(char)

    def parse_rtf_command(self):
        self.current_position += 1
        if self.current_position >= self.text_length:
            return

        command, parameter = self.extract_command_and_parameter()

        if command in ("trowd", "intbl", "cell", "row"):
            self.handle_table_commands(command)
        elif command in self.SYMBOL_MAP:
            self.handle_symbol_commands(command)
        elif command in ("b", "i", "ul", "ulnone", "ul0"):
            self.handle_formatting_commands(command, parameter)
        elif command in ("pard", "plain"):
            self.reset_text_formatting()
        elif command == "'":
            self.handle_hex_escape_sequence()
        elif command == "u":
            self.handle_unicode_character(parameter)
        elif command in ("{", "}", "\\"):
            self.html_output_parts.append(command)

    def extract_command_and_parameter(self):
        command_chars = []
        first_char = self.text[self.current_position]

        if first_char in ("'", "{", "}", "\\"):
            command_chars.append(first_char)
            self.current_position += 1
        else:
            while (
                self.current_position < self.text_length
                and self.text[self.current_position].isalpha()
            ):
                command_chars.append(self.text[self.current_position])
                self.current_position += 1

        command = "".join(command_chars)

        param_chars = []
        while self.current_position < self.text_length and (
            self.text[self.current_position].isdigit()
            or self.text[self.current_position] == "-"
        ):
            param_chars.append(self.text[self.current_position])
            self.current_position += 1
        parameter = "".join(param_chars)

        if (
            self.current_position < self.text_length
            and self.text[self.current_position] == " "
        ):
            self.current_position += 1

        return command, parameter

    def handle_formatting_commands(self, command, parameter):
        if command == "b":
            if parameter == "0" and self.is_bold_active:
                self.html_output_parts.append("</b>")
                self.is_bold_active = False
            elif parameter != "0" and not self.is_bold_active:
                self.html_output_parts.append("<b>")
                self.is_bold_active = True
        elif command == "i":
            if parameter == "0" and self.is_italic_active:
                self.html_output_parts.append("</i>")
                self.is_italic_active = False
            elif parameter != "0" and not self.is_italic_active:
                self.html_output_parts.append("<i>")
                self.is_italic_active = True
        elif command == "ul":
            if parameter == "0" and self.is_underline_active:
                self.html_output_parts.append("</u>")
                self.is_underline_active = False
            elif parameter != "0" and not self.is_underline_active:
                self.html_output_parts.append("<u>")
                self.is_underline_active = True
        elif command in ("ulnone", "ul0") and self.is_underline_active:
            self.html_output_parts.append("</u>")
            self.is_underline_active = False

    def reset_text_formatting(self):
        if self.is_bold_active:
            self.html_output_parts.append("</b>")
            self.is_bold_active = False
        if self.is_italic_active:
            self.html_output_parts.append("</i>")
            self.is_italic_active = False
        if self.is_underline_active:
            self.html_output_parts.append("</u>")
            self.is_underline_active = False

    def handle_symbol_commands(self, command):
        if command in ("par", "line"):
            self.reset_text_formatting()
            self.handle_line_break()
        else:
            self.html_output_parts.append(self.SYMBOL_MAP[command])

    def handle_line_break(self):
        if not self.is_inside_table_row and self.is_inside_table:
            self.html_output_parts.append("</table>")
            self.is_inside_table = self.is_inside_table_cell = False
            self.html_output_parts.append("\n")
        elif self.is_inside_table and self.is_inside_table_cell:
            self.html_output_parts.append("<br>")
        else:
            self.html_output_parts.append("\n")

    def handle_hex_escape_sequence(self):
        if self.current_position < self.text_length:
            hex_char = self.text[self.current_position : self.current_position + 2]
            self.current_position += 2
            try:
                self.html_output_parts.append(
                    bytes.fromhex(hex_char).decode(self.codepage, errors="ignore")
                )
            except Exception:
                logger.debug("hex character skipped", exc_info=True)

    def handle_unicode_character(self, parameter):
        if parameter:
            try:
                unicode_value = int(parameter)
                if unicode_value < 0:
                    unicode_value += 65536
                self.html_output_parts.append(chr(unicode_value))
                if self.current_position < self.text_length:
                    if self.text[self.current_position] == "?":
                        self.current_position += 1
                    elif (
                        self.text[self.current_position] == "\\"
                        and self.current_position + 3 < self.text_length
                        and self.text[self.current_position + 1] == "'"
                    ):
                        self.current_position += 4
            except Exception:
                logger.debug("unicode check skipped", exc_info=True)

    def handle_table_commands(self, command):
        if command == "trowd":
            if not self.is_inside_table:
                self.html_output_parts.append(
                    "<table border='1' style='border-collapse:collapse; width:100%;'>"
                )
                self.is_inside_table = True
            if self.is_inside_table_cell:
                self.html_output_parts.append("</td>")
                self.is_inside_table_cell = False
            if self.is_inside_table_row:
                self.html_output_parts.append("</tr>")
            self.html_output_parts.append("<tr>")
            self.is_inside_table_row = True

        elif command == "intbl":
            if not self.is_inside_table:
                self.html_output_parts.append(
                    "<table border='1' style='border-collapse:collapse; width:100%;'>"
                )
                self.is_inside_table = True
            if not self.is_inside_table_row:
                self.html_output_parts.append("<tr>")
                self.is_inside_table_row = True
            if not self.is_inside_table_cell:
                self.html_output_parts.append(
                    "<td style='border:1px solid #ccc; padding:5px;'>"
                )
                self.is_inside_table_cell = True

        elif command == "cell":
            if self.is_inside_table:
                if self.is_inside_table_cell:
                    self.html_output_parts.append("</td>")
                self.html_output_parts.append(
                    "<td style='border:1px solid #ccc; padding:5px;'>"
                )
                self.is_inside_table_cell = True
            else:
                self.html_output_parts.append(" | ")

        elif command == "row":
            if self.is_inside_table:
                if self.is_inside_table_cell:
                    self.html_output_parts.append("</td>")
                    self.is_inside_table_cell = False
                if self.is_inside_table_row:
                    self.html_output_parts.append("</tr>")
                    self.is_inside_table_row = False
            else:
                self.html_output_parts.append("\n")

    def process_special_rtf_groups(self):
        if self.text.startswith(
            ("\\*\\shppict", "\\pict", "\\shp", "\\object"), self.current_position
        ):
            self.process_image(self.extract_group_content())
            return
        if self.text.startswith("\\field", self.current_position):
            self.process_field(self.extract_group_content())
            return
        for keyword in self.IGNORE_KEYWORDS:
            if self.text.startswith(keyword, self.current_position):
                self.extract_group_content()
                return
        if self.text.startswith("\\*\\", self.current_position):
            self.extract_group_content()

    def extract_group_content(self):
        depth = 1
        start_pos = self.current_position
        while self.current_position < self.text_length and depth > 0:
            current_char = self.text[self.current_position]
            if current_char == "{":
                depth += 1
                self.brace_depth += 1
            elif current_char == "}":
                depth -= 1
                self.brace_depth -= 1
            self.current_position += 1
        return self.text[start_pos : self.current_position - 1]

    def process_image(self, img_str):
        pict_idx = img_str.find("\\pict")
        if pict_idx == -1:
            return
        mime_type = "image/x-wmf"
        if "pngblip" in img_str[:pict_idx]:
            mime_type = "image/png"
        elif "jpegblip" in img_str[:pict_idx]:
            mime_type = "image/jpeg"

        i = pict_idx + 5
        hex_chars = []
        while i < len(img_str) and img_str[i] != "}":
            if img_str[i] in "0123456789abcdefABCDEF":
                hex_chars.append(img_str[i])
            i += 1
        if not hex_chars:
            return

        try:
            binary_data = bytes.fromhex("".join(hex_chars))
            base64_data = base64.b64encode(binary_data).decode()
            if mime_type == "image/x-wmf":
                try:
                    import io

                    from PIL import Image

                    img = Image.open(io.BytesIO(binary_data))
                    png_io = io.BytesIO()
                    img.save(png_io, format="PNG")
                    base64_data = base64.b64encode(png_io.getvalue()).decode()
                    mime_type = "image/png"
                except Exception:
                    logger.debug("PNG conversion skipped", exc_info=True)
            self.html_output_parts.append(
                f'<img src="data:{mime_type};base64,{base64_data}" style="max-width:600px; height:auto;" />'
            )
        except Exception:
            logger.debug("image region skipped", exc_info=True)

    def process_field(self, field_str):
        url_match = re.search(r'HYPERLINK\s+"([^"]+)"', field_str)
        if url_match:
            url = url_match.group(1)
            text_match = re.search(r"\\fldrslt\s+(.*?)(?:\}|$)", field_str, re.DOTALL)
            if text_match:
                text = text_match.group(1).strip()
                text = (
                    re.sub(r"\\[a-z]+\d*\s?", "", text)
                    .replace("{", "")
                    .replace("}", "")
                )
                self.html_output_parts.append(
                    f'<a href="{url}" target="_blank">{text}</a>'
                )
            return
        symbol_match = re.search(r"SYMBOL\s+(\d+)\s+", field_str)
        if symbol_match:
            self.html_output_parts.append(f"&#{int(symbol_match.group(1))};")

    def format_paragraphs(self, text):
        html_lines = []
        for line in text.splitlines():
            stripped_line = line.strip()
            if not stripped_line:
                html_lines.append("<br>")
            elif stripped_line.startswith("<"):
                html_lines.append(stripped_line)
            else:
                html_lines.append(f"<p>{stripped_line}</p>")
        return "\n".join(html_lines)
