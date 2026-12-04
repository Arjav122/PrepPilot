"""Small resumes and job descriptions, and real PDF and DOCX files made from them."""

import io

import docx

RESUME = """Asha Rao
Backend developer, final-year student

Skills
Python, FastAPI, PostgreSQL, Docker, Git, Machine Learning

Projects
Campus Cart - a marketplace for students with FastAPI and PostgreSQL
Designed the API and the database, added full-text search and deployed it with Docker.

Education
B.Tech Computer Science, 2027
"""

JOB = """Backend Engineer
We are looking for someone who enjoys building reliable services.
Requirements: Python, SQL, REST APIs, Kubernetes and Docker.
Nice to have: Kafka, Machine Learning.
"""


def pdf(text: str, pages: int = 1) -> bytes:
    """The smallest PDF that shows `text`, the same on every page."""
    escaped = text.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")
    shown = " ".join(f"({line}) Tj T*" for line in escaped.splitlines())
    stream = f"BT /F1 10 Tf 12 TL 50 780 Td {shown} ET".encode("latin-1")
    kids = " ".join(f"{4 + i} 0 R" for i in range(pages))
    page = b"<< /Type /Page /Parent 2 0 R /Contents 3 0 R /Resources << /Font << /F1 "
    page += b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >> >> >>"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids}] /Count {pages} /MediaBox [0 0 595 842] >>".encode(),
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
        *[page] * pages,
    ]
    out = b"%PDF-1.4\n"
    offsets = []
    for number, content in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, content)
    start = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    size = len(objects) + 1
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (size, start)
    return out


def word(text: str, table: list[list[str]] | None = None) -> bytes:
    document = docx.Document()
    for line in text.splitlines():
        document.add_paragraph(line)
    if table:
        grid = document.add_table(rows=len(table), cols=len(table[0]))
        for row, values in zip(grid.rows, table, strict=True):
            for cell, value in zip(row.cells, values, strict=True):
                cell.text = value
    file = io.BytesIO()
    document.save(file)
    return file.getvalue()
