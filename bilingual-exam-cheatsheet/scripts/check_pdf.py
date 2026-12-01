#!/usr/bin/env python3
"""Check an exam PDF's actual geometry/fonts and render it for visual review.

Requires: pdfplumber, pypdf, Pillow, and pdftoppm on PATH.
This checks print/layout invariants, not mathematical correctness or readability.
"""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

try:
    import pdfplumber
    from pypdf import PdfReader
    from PIL import Image, ImageChops
except ImportError as exc:
    raise SystemExit("Install missing dependencies: python -m pip install pdfplumber pypdf Pillow") from exc

PT_PER_MM = 72 / 25.4


def white(color):
    if color is None:
        return False  # The PDF default is black.
    values = list(color) if isinstance(color, (tuple, list)) else [color]
    if len(values) == 4:  # CMYK white
        return all(abs(v) < 1e-6 for v in values)
    return all(abs(v - 1) < 1e-6 for v in values)


def marked(obj):
    kind = obj["object_type"]
    if kind == "char":
        return bool(obj.get("text", "").strip()) and not white(obj.get("non_stroking_color"))
    if kind == "image":
        return True
    return ((obj.get("fill", False) and not white(obj.get("non_stroking_color"))) or
            (obj.get("stroke", kind == "line") and not white(obj.get("stroking_color"))))


def font_inventory(reader):
    fonts, seen = {}, set()

    def visit(resources):
        if not resources:
            return
        resources = resources.get_object()
        for value in resources.get("/Font", {}).get_object().values() if "/Font" in resources else []:
            font = value.get_object()
            name = str(font.get("/BaseFont", "unnamed"))
            subtype = str(font.get("/Subtype", ""))
            descendants = font.get("/DescendantFonts", [])
            base = descendants[0].get_object() if descendants else font
            descriptor = base.get("/FontDescriptor")
            descriptor = descriptor.get_object() if descriptor else {}
            embedded = (bool(font.get("/CharProcs")) if subtype == "/Type3" else
                        any(key in descriptor for key in ("/FontFile", "/FontFile2", "/FontFile3")))
            fonts[(name, subtype, embedded)] = {"name": name, "subtype": subtype, "embedded": embedded}
        for value in resources.get("/XObject", {}).get_object().values() if "/XObject" in resources else []:
            obj = value.get_object()
            identity = (getattr(value, "idnum", None), getattr(value, "generation", None))
            if identity in seen:
                continue
            seen.add(identity)
            if obj.get("/Subtype") == "/Form":
                visit(obj.get("/Resources"))

    for page in reader.pages:
        visit(page.get("/Resources"))
    return list(fonts.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--output-dir", type=Path, help="PNG and report directory; default: <PDF stem>-verification")
    parser.add_argument("--pages", type=int, default=2, help="Expected page count (default: 2)")
    parser.add_argument("--columns", type=int, default=4, help="Columns for approximate activity report (default: 4)")
    parser.add_argument("--margin-mm", type=float, default=5, help="Minimum safe margin (default: 5 mm)")
    parser.add_argument("--dpi", type=int, default=150, help="Preview resolution (default: 150 dpi)")
    args = parser.parse_args()
    if args.pages < 1 or args.columns < 1 or args.margin_mm < 0 or args.dpi < 72:
        parser.error("Pages/columns must be positive, margin nonnegative, and DPI at least 72.")
    destination = args.output_dir or args.pdf.parent / (args.pdf.stem + "-verification")
    destination.mkdir(parents=True, exist_ok=True)
    report = {
        "pdf": str(args.pdf.resolve()), "expected_pages": args.pages,
        "expected_columns_for_visual_review": args.columns, "minimum_margin_mm": args.margin_mm,
        "pages": [], "errors": [], "manual_review": [
            "Open every PNG: check actual columns, balance, glyphs, collisions and legible formulas.",
            "Validate important calculations and source coverage separately.",
            "Automated geometry/font checks do not establish physical printer or every viewer compatibility.",
        ],
    }
    reader = PdfReader(args.pdf)
    report["actual_pages"] = len(reader.pages)
    if len(reader.pages) != args.pages:
        report["errors"].append(f"Expected {args.pages} pages; found {len(reader.pages)}.")
    report["fonts"] = font_inventory(reader)
    for font in report["fonts"]:
        if not font["embedded"]:
            report["errors"].append(f"Font is not embedded: {font['name']}")
    report["fontless_outline_or_image_pdf"] = not report["fonts"]
    safe = args.margin_mm * PT_PER_MM
    tolerance_pt = .02  # Numerical tolerance, not an extra printable area.
    with pdfplumber.open(args.pdf) as pdf:
        for number, page in enumerate(pdf.pages, 1):
            info = {"page": number, "size_mm": [page.width / PT_PER_MM, page.height / PT_PER_MM]}
            if abs(page.width - 297 * PT_PER_MM) > .3 or abs(page.height - 210 * PT_PER_MM) > .3:
                report["errors"].append(f"Page {number}: expected A4 landscape (297 × 210 mm).")
            objects = [o for o in page.chars + page.rects + page.lines + page.curves + page.images if marked(o)]
            boxes = []
            for obj in objects:
                padding = obj.get("linewidth", 0) / 2 if obj.get("stroke", obj["object_type"] == "line") else 0
                boxes.append((obj["x0"] - padding, obj["top"] - padding,
                              obj["x1"] + padding, obj["bottom"] + padding))
            if not boxes:
                report["errors"].append(f"Page {number}: no visible content detected.")
            else:
                margins = [min(b[0] for b in boxes), page.width - max(b[2] for b in boxes),
                           min(b[1] for b in boxes), page.height - max(b[3] for b in boxes)]
                info["actual_margin_mm"] = dict(zip(("left", "right", "top", "bottom"),
                                                     [round(m / PT_PER_MM, 4) for m in margins]))
                if min(margins) < safe - tolerance_pt:
                    report["errors"].append(f"Page {number}: content crosses the {args.margin_mm:g} mm safe boundary.")
            text = "".join(c.get("text", "") for c in page.chars)
            if "\ufffd" in text or "\x00" in text:
                report["errors"].append(f"Page {number}: replacement/null characters in extracted text.")
            info["text_characters"] = len(page.chars)
            info["column_activity_approximate"] = []
            cell = (page.width - 2 * safe) / args.columns
            for column in range(args.columns):
                chars = [c for c in page.chars if safe + column*cell <= (c["x0"] + c["x1"])/2 < safe + (column+1)*cell]
                info["column_activity_approximate"].append({
                    "column": column+1, "characters": len(chars),
                    "last_text_bottom_mm": round(max(c["bottom"] for c in chars)/PT_PER_MM, 2) if chars else None,
                })
            report["pages"].append(info)
    renderer = shutil.which("pdftoppm")
    if not renderer:
        report["errors"].append("pdftoppm unavailable; rendering and grayscale checks were not completed.")
    else:
        for info in report["pages"]:
            number = info["page"]
            prefix = destination / f"page-{number:02}"
            result = subprocess.run([renderer, "-f", str(number), "-l", str(number), "-singlefile",
                                     "-r", str(args.dpi), "-png", str(args.pdf), str(prefix)],
                                    capture_output=True, text=True, errors="replace")
            if result.returncode:
                report["errors"].append(f"Page {number}: render failed: {result.stderr.strip()}")
                continue
            png = prefix.with_suffix(".png")
            with Image.open(png) as im:
                red, green, blue = im.convert("RGB").split()
                maximum = max(ImageChops.difference(red, green).getextrema()[1],
                              ImageChops.difference(green, blue).getextrema()[1],
                              ImageChops.difference(red, blue).getextrema()[1])
            info["render"] = str(png.resolve())
            info["maximum_rgb_channel_difference"] = maximum
            if maximum > 2:
                report["errors"].append(f"Page {number}: rendered content is not grayscale.")
    report["automated_pass"] = not report["errors"]
    (destination / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{'PASS' if report['automated_pass'] else 'FAIL'}: {args.pdf.name}; {len(reader.pages)} pages")
    for info in report["pages"]:
        print(f"Page {info['page']} margins (mm): {info.get('actual_margin_mm', 'unavailable')}")
    for error in report["errors"]:
        print("- " + error)
    print(f"Report and previews: {destination.resolve()}")
    print("Visual review and content/math checks remain required.")
    return 0 if report["automated_pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
