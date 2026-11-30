"""Build a compact course-context document (syllabus sequence + module descriptions) for a course profile.

usage: python tools/build_course_context.py <topic_sequence.xlsx> <brochure.docx> <out.md> "<Course name>"
The output is referenced by `syllabus` in config/profiles/<course>.toml and given to the analysis,
planning and review stages so a unit is taught in the context of what came before and after it.
"""
import sys
import docx
import openpyxl


def main(xlsx, brochure, out, course):
    wb = openpyxl.load_workbook(xlsx, read_only=True, data_only=True)
    ws = wb["Module Overview"] if "Module Overview" in wb.sheetnames else wb.worksheets[-1]
    rows = [r for r in ws.iter_rows(values_only=True) if r and r[0] and r[0] != "Module"]
    L = [f"# {course}: course context", "", "## Unit sequence (teaching order)", ""]
    cur = None
    for module, unit, topic in rows:
        if module != cur:
            L += ["", f"**{module}**"]
            cur = module
        L.append(f"- {unit}: {topic}")
    d = docx.Document(brochure)
    paras = [p.text.strip() for p in d.paragraphs if p.text.strip()]
    tables = [" | ".join(dict.fromkeys(c.text.strip() for c in r.cells)) for t in d.tables for r in t.rows]
    L += ["", "## Course description and module outcomes (from the course brochure)", ""] + paras + tables
    open(out, "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("wrote", out, len(L), "lines")


if __name__ == "__main__":
    main(*sys.argv[1:5])
