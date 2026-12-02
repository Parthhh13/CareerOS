"""Render structured resume content to DOCX (doc section 16)."""
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt, RGBColor

INK = RGBColor(0x0F, 0x14, 0x24)
ACCENT = RGBColor(0x0E, 0x74, 0x90)


def render_docx(content: dict, out_path: Path) -> Path:
    """Render tailored resume JSON to a clean ATS-friendly DOCX."""
    doc = Document()

    # margins
    for section in doc.sections:
        section.top_margin = Pt(36)
        section.bottom_margin = Pt(36)
        section.left_margin = Pt(45)
        section.right_margin = Pt(45)

    # header: name + headline + contact
    cand = content.get("candidate") or {}
    name = cand.get("name") or "Candidate"
    p = doc.add_paragraph()
    run = p.add_run(name.upper())
    run.bold = True
    run.font.size = Pt(20)
    run.font.color.rgb = INK
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER

    if cand.get("current_role") or cand.get("headline"):
        p2 = doc.add_paragraph()
        r2 = p2.add_run(cand.get("headline") or cand.get("current_role"))
        r2.font.size = Pt(11)
        r2.font.color.rgb = ACCENT
        p2.alignment = WD_ALIGN_PARAGRAPH.CENTER

    contact = cand.get("contact") or {}
    contact_line = " | ".join(str(v) for v in [contact.get("phone"), contact.get("email"), contact.get("linkedin")] if v)
    if contact_line:
        p3 = doc.add_paragraph()
        r3 = p3.add_run(contact_line)
        r3.font.size = Pt(9)
        p3.alignment = WD_ALIGN_PARAGRAPH.CENTER

    def heading(text: str) -> None:
        hp = doc.add_paragraph()
        hr = hp.add_run(text.upper())
        hr.bold = True
        hr.font.size = Pt(11)
        hr.font.color.rgb = INK
        hp.space_before = Pt(10)

    # summary
    if content.get("summary"):
        heading("Professional Summary")
        sp = doc.add_paragraph(content["summary"])
        sp.runs[0].font.size = Pt(10) if sp.runs else None

    # skills
    skills = content.get("skills") or {}
    if skills:
        heading("Technical Skills")
        for category, items in skills.items():
            if items:
                sk = doc.add_paragraph()
                r = sk.add_run(f"{category}: ")
                r.bold = True
                r.font.size = Pt(9)
                r2 = sk.add_run(", ".join(items))
                r2.font.size = Pt(9)

    # experience
    experience = content.get("experience") or []
    if experience:
        heading("Experience")
        for e in experience:
            ep = doc.add_paragraph()
            r1 = ep.add_run(f"{e.get('title', '')} — {e.get('employer', '')}")
            r1.bold = True
            r1.font.size = Pt(10)
            r2 = ep.add_run(f"   ({e.get('dates', '')})")
            r2.font.size = Pt(9)
            if e.get("location"):
                r3 = ep.add_run(f"   {e['location']}")
                r3.font.size = Pt(9)
            for b in e.get("bullets", []):
                bp = doc.add_paragraph(b, style="List Bullet")
                if bp.runs:
                    bp.runs[0].font.size = Pt(9)

    # projects
    projects = content.get("projects") or []
    if projects:
        heading("Projects")
        for pr in projects:
            pp = doc.add_paragraph()
            r = pp.add_run(pr.get("name", ""))
            r.bold = True
            r.font.size = Pt(10)
            if pr.get("tech"):
                r2 = pp.add_run(f"   |   {', '.join(pr['tech'])}")
                r2.font.size = Pt(8)
            for b in pr.get("bullets", []):
                if b:
                    bp = doc.add_paragraph(b, style="List Bullet")
                    if bp.runs:
                        bp.runs[0].font.size = Pt(9)

    # certifications
    if content.get("certifications"):
        heading("Certifications")
        cp = doc.add_paragraph(", ".join(content["certifications"]))
        if cp.runs:
            cp.runs[0].font.size = Pt(9)

    # education
    education = content.get("education") or []
    if education:
        heading("Education")
        for ed in education:
            edp = doc.add_paragraph()
            r = edp.add_run(f"{ed.get('institution', '')} — {ed.get('degree', '')}")
            r.font.size = Pt(9)
            r2 = edp.add_run(f"   ({ed.get('years', '')})")
            r2.font.size = Pt(8)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_path))
    return out_path
