"""Small real files for the tests. Every value in them is invented test data."""

import io

PAPER = """Remote Work and Burnout in Software Teams

Abstract
Background: Remote work has grown quickly in software companies and its relation to burnout is debated. We surveyed 214 participants with a cross-sectional questionnaire survey.
Results: Remote days were related to lower burnout, r = -0.31, p < .001. Conclusions: Remote work may protect software staff from burnout, but the direction is not known.

1. Introduction
This study presents a survey of remote work and burnout.

2. Methods
A cross-sectional online survey was sent to 214 participants in one company.

3. Results
We found a significant relation between remote days and burnout, r = -0.31, p < .001.

4. Limitations
The sample was small and limited to one company. Future research should use longitudinal designs and other countries.

References
Doe, J. (2020). Example title. Journal of Examples, 1(2), 3-4.
"""  # noqa: E501


def pdf(text=PAPER, title="Remote Work and Burnout in Software Teams") -> bytes:
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Table

    buf, st = io.BytesIO(), getSampleStyleSheet()
    flow = [Paragraph(line or "&nbsp;", st["Normal"]) for line in text.split("\n")]
    flow += [
        PageBreak(),
        Paragraph("Table 1. Example", st["Normal"]),
        Table(
            [["Group", "Mean"], ["A", "3.1"], ["B", "2.7"]], style=[("GRID", (0, 0), (-1, -1), 1, "black")]
        ),
    ]
    SimpleDocTemplate(buf, title=title).build(flow)
    return buf.getvalue()


def docx(text=PAPER) -> bytes:
    import docx as d

    doc, buf = d.Document(), io.BytesIO()
    for line in text.split("\n"):
        doc.add_paragraph(line)
    t = doc.add_table(2, 2)
    t.cell(0, 0).text, t.cell(0, 1).text, t.cell(1, 0).text, t.cell(1, 1).text = "Group", "Mean", "A", "3.1"
    doc.save(buf)
    return buf.getvalue()


def xlsx(rows) -> bytes:
    import openpyxl

    wb, buf = openpyxl.Workbook(), io.BytesIO()
    for r in rows:
        wb.active.append(r)
    wb.save(buf)
    return buf.getvalue()


def pptx() -> bytes:
    import pptx as p

    deck, buf = p.Presentation(), io.BytesIO()
    s = deck.slides.add_slide(deck.slide_layouts[1])
    s.shapes.title.text, s.placeholders[1].text = "Remote work", "Findings of the survey"
    deck.save(buf)
    return buf.getvalue()


def scan(text="Remote work 2024") -> bytes:
    """A page that is only a picture."""
    from matplotlib import font_manager
    from PIL import Image, ImageDraw, ImageFont

    im, buf = Image.new("RGB", (1400, 400), "white"), io.BytesIO()
    ImageDraw.Draw(im).text(
        (60, 130), text, fill="black", font=ImageFont.truetype(font_manager.findfont("DejaVu Sans"), 90)
    )
    im.save(buf, "PDF", resolution=150)
    return buf.getvalue()


async def upload(client, name, data, project_id=None, **form):
    form |= {"project_id": str(project_id)} if project_id else {}
    r = await client.post("/api/v1/documents", files={"file": (name, data)}, data=form)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def project(session, owner, supervisor=None):
    from app.models import Project, ProjectSupervisor

    p = Project(owner_id=owner.id, title="Test project")
    session.add(p)
    await session.flush()
    if supervisor:
        session.add(
            ProjectSupervisor(
                project_id=p.id, invited_email=supervisor.email, supervisor_id=supervisor.id, status="active"
            )
        )
    await session.commit()
    return p
