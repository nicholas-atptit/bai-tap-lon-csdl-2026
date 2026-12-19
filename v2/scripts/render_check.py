"""Render every new Office PDF page privately. Geometry checks do not replace visual review."""
import json, sys, zipfile
from pathlib import Path
import pymupdf
pdf, out = map(Path,sys.argv[1:])
out.mkdir(parents=True)
errors = []
with pymupdf.open(pdf) as doc:
    if pdf.with_suffix(".pptx").exists():
        from pptx import Presentation
        slides = Presentation(pdf.with_suffix(".pptx")).slides
        if len(doc)!=len(slides): errors.append("slide/page count mismatch")
    if len(doc)==0: errors.append("empty pdf")
    for i,page in enumerate(doc,1):
        page.get_pixmap(matrix=pymupdf.Matrix(1.6,1.6)).save(out/f"{i:03}.png")
        text = page.get_text()
        if "\ufffd" in text or not text.strip(): errors.append([i,"invalid or missing text"])
        for word in page.get_text("words"):
            if not page.rect.contains(pymupdf.Rect(word[:4])):
                errors.append([i,"word outside page"])
    (out/"check.json").write_text(json.dumps({"pages":len(doc),"issues":errors,"visual_review":"NOT RUN"}))
sys.exit(int(bool(errors)))
