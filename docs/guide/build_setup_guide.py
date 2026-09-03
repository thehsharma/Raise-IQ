"""Build the RaiseIQ setup guide PDF for Sanchit.

Design notes:
- Only Latin-1 characters. ReportLab's built-in fonts have no glyphs for
  arrows, ticks or emoji, and they render as solid black boxes.
- Steps are wrapped in KeepTogether so a heading never orphans at a page break.
- Commands sit in a tinted monospace block so they are unmistakable from prose.
"""

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    KeepTogether,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Preformatted,
    Spacer,
    Table,
    TableStyle,
)

OUT = str(Path(__file__).resolve().parents[1] / "RaiseIQ-Setup-Guide.pdf")

# The RaiseIQ palette, matching the application itself.
INK = colors.HexColor("#14243a")
BODY = colors.HexColor("#22334a")
MUTED = colors.HexColor("#5b6b7f")
ACCENT = colors.HexColor("#1e5d8a")
ACCENT_LIGHT = colors.HexColor("#2a76a8")
RULE = colors.HexColor("#c8d2dc")
BAND = colors.HexColor("#eef2f6")
CODE_BG = colors.HexColor("#f4f7fa")
WARN_BG = colors.HexColor("#fffbeb")
WARN_INK = colors.HexColor("#b45309")
WARN_RULE = colors.HexColor("#fde68a")
GOOD_BG = colors.HexColor("#ecfdf5")
GOOD_INK = colors.HexColor("#047857")
GOOD_RULE = colors.HexColor("#a7f3d0")

base = getSampleStyleSheet()

S = {
    "cover_kicker": ParagraphStyle(
        "ck", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=9,
        textColor=ACCENT_LIGHT, alignment=TA_CENTER, leading=12, spaceAfter=10,
    ),
    "cover_title": ParagraphStyle(
        "ct", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=34,
        textColor=colors.white, alignment=TA_CENTER, leading=40,
    ),
    "cover_sub": ParagraphStyle(
        "cs", parent=base["Normal"], fontSize=13, textColor=colors.HexColor("#c3d0dd"),
        alignment=TA_CENTER, leading=19,
    ),
    "cover_small": ParagraphStyle(
        "csm", parent=base["Normal"], fontSize=9.5, textColor=colors.HexColor("#93a5b8"),
        alignment=TA_CENTER, leading=14,
    ),
    "h1": ParagraphStyle(
        "h1", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=17,
        textColor=INK, leading=21, spaceBefore=4, spaceAfter=4,
    ),
    "h2": ParagraphStyle(
        "h2", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=11.5,
        textColor=ACCENT, leading=15, spaceBefore=13, spaceAfter=5,
    ),
    "h3": ParagraphStyle(
        "h3", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=9.5,
        textColor=BODY, leading=13, spaceBefore=9, spaceAfter=3,
    ),
    "body": ParagraphStyle(
        "body", parent=base["Normal"], fontSize=9.7, textColor=BODY,
        leading=14.5, spaceAfter=6,
    ),
    "small": ParagraphStyle(
        "small", parent=base["Normal"], fontSize=8.4, textColor=MUTED, leading=12,
    ),
    "cell": ParagraphStyle("cell", parent=base["Normal"], fontSize=8.7, leading=12,
                           textColor=BODY),
    "cell_b": ParagraphStyle("cellb", parent=base["Normal"], fontSize=8.7, leading=12,
                             fontName="Helvetica-Bold", textColor=INK),
    "cell_mono": ParagraphStyle("cellm", parent=base["Normal"], fontSize=8.2, leading=12,
                                fontName="Courier", textColor=ACCENT),
    "code": ParagraphStyle(
        "code", parent=base["Code"], fontName="Courier", fontSize=8.6, leading=12.6,
        textColor=colors.HexColor("#16364e"), backColor=CODE_BG,
        borderColor=RULE, borderWidth=0.5, borderPadding=(7, 8, 7, 8),
        leftIndent=0, spaceBefore=3, spaceAfter=8,
    ),
    "callout": ParagraphStyle(
        "callout", parent=base["Normal"], fontSize=9, leading=13.5, textColor=WARN_INK,
    ),
    "callout_good": ParagraphStyle(
        "cg", parent=base["Normal"], fontSize=9, leading=13.5, textColor=GOOD_INK,
    ),
    "step_no": ParagraphStyle(
        "sn", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=20,
        textColor=colors.white, alignment=TA_CENTER, leading=24,
    ),
    "step_title": ParagraphStyle(
        "st", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=14,
        textColor=INK, leading=18,
    ),
    "step_sub": ParagraphStyle(
        "ss", parent=base["Normal"], fontSize=9, textColor=MUTED, leading=12,
    ),
}

WIDTH = A4[0] - 40 * mm


def p(text, style="body"):
    return Paragraph(text, S[style])


def code(text):
    return Preformatted(text.strip("\n"), S["code"])


def step_header(number, title, subtitle=""):
    """A numbered step badge beside its title."""
    badge = Table([[Paragraph(str(number), S["step_no"])]], colWidths=[11 * mm],
                  rowHeights=[11 * mm])
    badge.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), ACCENT),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 1),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
    ]))
    right = [Paragraph(title, S["step_title"])]
    if subtitle:
        right.append(Paragraph(subtitle, S["step_sub"]))

    table = Table([[badge, right]], colWidths=[15 * mm, WIDTH - 15 * mm])
    table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LINEBELOW", (0, 0), (-1, -1), 0.8, RULE),
    ]))
    return table


def callout(title, text, tone="warn"):
    bg, ink, rule = (WARN_BG, WARN_INK, WARN_RULE) if tone == "warn" else (GOOD_BG, GOOD_INK, GOOD_RULE)
    style = ParagraphStyle("co", parent=S["callout"], textColor=ink)
    content = [Paragraph(f"<b>{title}</b>", style), Paragraph(text, style)]
    table = Table([[content]], colWidths=[WIDTH])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), bg),
        ("BOX", (0, 0), (-1, -1), 0.7, rule),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    return table


def data_table(header, rows, widths):
    data = [[Paragraph(f"<b>{h}</b>", S["cell"]) for h in header]]
    for row in rows:
        data.append([
            cell if hasattr(cell, "wrap") else Paragraph(str(cell), S["cell"])
            for cell in row
        ])
    table = Table(data, colWidths=widths, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.4, RULE),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, BAND]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
    ]))
    return table


def two_columns(left_title, left_code, right_title, right_code):
    """Windows and Mac instructions side by side."""
    left = [Paragraph(left_title, S["h3"]), code(left_code)]
    right = [Paragraph(right_title, S["h3"]), code(right_code)]
    half = (WIDTH - 6 * mm) / 2
    table = Table([[left, right]], colWidths=[half, half])
    table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (0, -1), 0),
        ("RIGHTPADDING", (1, 0), (1, -1), 0),
        ("LEFTPADDING", (1, 0), (1, -1), 6 * mm),
    ]))
    return table


# ---------------------------------------------------------------- page furniture

def cover_page(canvas, doc):
    canvas.saveState()
    canvas.setFillColor(INK)
    canvas.rect(0, 0, A4[0], A4[1], fill=1, stroke=0)
    canvas.setFillColor(ACCENT_LIGHT)
    canvas.rect(0, A4[1] - 6 * mm, A4[0], 6 * mm, fill=1, stroke=0)
    canvas.restoreState()


def content_page(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(RULE)
    canvas.setLineWidth(0.5)
    canvas.line(20 * mm, A4[1] - 14 * mm, A4[0] - 20 * mm, A4[1] - 14 * mm)
    canvas.setFont("Helvetica-Bold", 7.5)
    canvas.setFillColor(ACCENT)
    canvas.drawString(20 * mm, A4[1] - 12 * mm, "RAISEIQ")
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(MUTED)
    canvas.drawRightString(A4[0] - 20 * mm, A4[1] - 12 * mm, "Setup guide for Sanchit")

    canvas.line(20 * mm, 14 * mm, A4[0] - 20 * mm, 14 * mm)
    canvas.setFont("Helvetica", 7.5)
    canvas.drawString(20 * mm, 10 * mm, "Everything runs offline. No API key or account needed.")
    canvas.drawRightString(A4[0] - 20 * mm, 10 * mm, f"Page {canvas.getPageNumber() - 1}")
    canvas.restoreState()


doc = BaseDocTemplate(
    OUT, pagesize=A4,
    leftMargin=20 * mm, rightMargin=20 * mm, topMargin=20 * mm, bottomMargin=20 * mm,
    title="RaiseIQ - Setup Guide", author="RaiseIQ",
    subject="How to run RaiseIQ on your laptop",
)
frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="normal")
doc.addPageTemplates([
    PageTemplate(id="cover", frames=[frame], onPage=cover_page),
    PageTemplate(id="content", frames=[frame], onPage=content_page),
])

story = []

# ------------------------------------------------------------------- cover
story.append(Spacer(1, 55 * mm))
story.append(Paragraph("RAISEIQ", S["cover_kicker"]))
story.append(Paragraph("Setup Guide", S["cover_title"]))
story.append(Spacer(1, 8 * mm))
story.append(Paragraph(
    "How to run the project on your laptop,<br/>from a machine with nothing installed.",
    S["cover_sub"]))
story.append(Spacer(1, 30 * mm))

box = Table([[[
    Paragraph("PREPARED FOR", ParagraphStyle(
        "pf", parent=S["cover_small"], fontName="Helvetica-Bold", fontSize=7.5,
        textColor=ACCENT_LIGHT)),
    Spacer(1, 3),
    Paragraph("Sanchit Juneja", ParagraphStyle(
        "nm", parent=S["cover_sub"], fontName="Helvetica-Bold", fontSize=15,
        textColor=colors.white)),
]]], colWidths=[70 * mm])
box.setStyle(TableStyle([
    ("BOX", (0, 0), (-1, -1), 0.7, colors.HexColor("#364a5f")),
    ("TOPPADDING", (0, 0), (-1, -1), 12),
    ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
    ("ALIGN", (0, 0), (-1, -1), "CENTER"),
]))
wrapper = Table([[box]], colWidths=[WIDTH])
wrapper.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER"),
                            ("LEFTPADDING", (0, 0), (-1, -1), 0),
                            ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
story.append(wrapper)

story.append(Spacer(1, 32 * mm))
story.append(Paragraph(
    "About 20 minutes, most of it downloading.<br/>"
    "Works on Windows, Mac and Linux.",
    S["cover_small"]))

story.append(NextPageTemplate("content"))
story.append(PageBreak())

# --------------------------------------------------------------- before you start
story.append(p("Before you start", "h1"))
story.append(p(
    "RaiseIQ has two halves that run at the same time. The <b>backend</b> does the "
    "calculations and holds the data; the <b>frontend</b> is the part you click on. "
    "Each gets its own terminal window, and both stay open while you use the app.", "body"))

story.append(p("What you need to install", "h2"))
story.append(data_table(
    ["Tool", "Version", "What it is for"],
    [
        [Paragraph("<b>Python</b>", S["cell_b"]), "3.11 or newer",
         "Runs the backend"],
        [Paragraph("<b>Node.js</b>", S["cell_b"]), "20 or newer",
         "Runs the frontend"],
        [Paragraph("<b>Git</b>", S["cell_b"]), "any",
         "Downloads the code from GitHub"],
    ],
    [32 * mm, 30 * mm, WIDTH - 62 * mm],
))

story.append(Spacer(1, 10))
story.append(callout(
    "What you do NOT need",
    "No database server. No Docker. No OpenAI or Anthropic API key. No Meta or "
    "WhatsApp account. Once it is set up, everything runs offline on your own machine.",
    tone="good",
))

story.append(Spacer(1, 10))

# ------------------------------------------------------------------- step 1
story.append(KeepTogether([
    step_header(1, "Install the three tools", "Do this once. Skip anything you already have."),
    Spacer(1, 8),
    p("<b>On Windows</b>", "h3"),
    p("Download and run each installer, accepting the defaults:", "body"),
]))
story.append(data_table(
    ["Tool", "Where to get it"],
    [
        ["Python", Paragraph("python.org/downloads", S["cell_mono"])],
        ["Node.js", Paragraph("nodejs.org  (click the LTS button)", S["cell_mono"])],
        ["Git", Paragraph("git-scm.com/download/win", S["cell_mono"])],
    ],
    [32 * mm, WIDTH - 32 * mm],
))
story.append(Spacer(1, 8))
story.append(callout(
    "The one thing people get wrong",
    "On Python's very first install screen there is a small tickbox at the bottom: "
    "<b>Add python.exe to PATH</b>. Tick it before clicking Install. If you miss it, "
    "none of the later commands will work and you will have to reinstall Python.",
))
story.append(Spacer(1, 4))
story.append(p("Then open <b>PowerShell</b> (press Start, type <i>powershell</i>, press Enter).", "body"))

story.append(p("<b>On Mac</b>", "h3"))
story.append(p(
    "Open <b>Terminal</b> (Command + Space, type <i>terminal</i>). If you do not have "
    "Homebrew, install it first - the one command to paste is on <b>brew.sh</b>. Then:", "body"))
story.append(code("brew install python@3.11 node git"))

story.append(p("<b>Check it worked</b>", "h3"))
story.append(p("Run these three. Each should print a version number.", "body"))
story.append(code(
    "python --version      # on Mac and Linux, use: python3 --version\n"
    "node --version\n"
    "git --version"
))
story.append(p(
    'If any says <i>"not recognised"</i>, that tool did not install properly. On '
    "Windows that is almost always the PATH tickbox above.", "small"))

story.append(PageBreak())

# ------------------------------------------------------------------- step 2
story.append(step_header(2, "Download the code", "About 30 seconds."))
story.append(Spacer(1, 8))
story.append(code(
    "git clone https://github.com/thehsharma/Raise-IQ.git\n"
    "cd Raise-IQ\n"
    "git checkout claude/raiseiq-audit-stabilize-f42xs8"
))
story.append(callout(
    "Do not skip the third line",
    "The code lives on the branch <font face='Courier'>claude/raiseiq-audit-stabilize-f42xs8</font>, "
    "not on <font face='Courier'>main</font>. If you skip that line you will get an almost "
    "empty folder and nothing will run.",
))

story.append(Spacer(1, 14))

# ------------------------------------------------------------------- step 3
story.append(step_header(3, "Start the backend", "Terminal window 1. Leave it open."))
story.append(Spacer(1, 8))
story.append(p("Move into the backend folder:", "body"))
story.append(code("cd backend"))

story.append(p("<b>Create a virtual environment</b>", "h3"))
story.append(p(
    "This keeps RaiseIQ's Python packages separate from everything else on your "
    "machine, so installing them cannot break another project.", "body"))
story.append(two_columns(
    "Windows",
    "python -m venv .venv\n.venv\\Scripts\\activate",
    "Mac and Linux",
    "python3 -m venv .venv\nsource .venv/bin/activate",
))
story.append(Spacer(1, 8))
story.append(callout(
    "Check this before continuing",
    "Your prompt should now begin with <font face='Courier'>(.venv)</font>. If it does "
    "not, the environment is not active and the next commands will fail with "
    "<i>'uvicorn is not recognised'</i>. Run the activate line again.",
))

story.append(Spacer(1, 8))
story.append(p("<b>Install and set up</b>", "h3"))
story.append(code(
    "pip install -r requirements.txt      # about 2 minutes\n\n"
    "copy .env.example .env               # Windows\n"
    "cp .env.example .env                 # Mac and Linux\n\n"
    "alembic upgrade head                 # creates the database file\n"
    "python -m app.db.seed                # loads demo accounts and sample data"
))

story.append(p("<b>Start it</b>", "h3"))
story.append(code("uvicorn app.main:app --reload"))
story.append(p("You should see a line ending in:", "body"))
story.append(code("INFO:  Uvicorn running on http://127.0.0.1:8000"))
story.append(p(
    "Leave this window open and running. Closing it stops the backend, and the app "
    "will say it cannot reach the server.", "small"))
story.append(Spacer(1, 6))
story.append(callout(
    "Quick check",
    "Open <font face='Courier'>http://127.0.0.1:8000/docs</font> in a browser. You should see a "
    "list of the API endpoints. That means the backend is working.",
    tone="good",
))

story.append(PageBreak())

# ------------------------------------------------------------------- step 4
story.append(step_header(4, "Start the frontend", "Terminal window 2. A NEW window."))
story.append(Spacer(1, 8))
story.append(p(
    "Open a <b>second</b> terminal window. Do not close or reuse the first one - the "
    "backend has to keep running in it.", "body"))
story.append(code(
    "cd Raise-IQ/frontend\n"
    "npm install                          # about 3 minutes the first time\n\n"
    "copy .env.local.example .env.local    # Windows\n"
    "cp .env.local.example .env.local      # Mac and Linux\n\n"
    "npm run dev"
))
story.append(p("Now open <b>http://localhost:3000</b> in your browser.", "body"))

story.append(Spacer(1, 14))

# ------------------------------------------------------------------- step 5
story.append(step_header(5, "Sign in", "Six demo accounts, one per role."))
story.append(Spacer(1, 8))
story.append(p(
    "The password for every account is <font face='Courier'>demo-password-123</font>. "
    "The login page lists them - click one and it fills the form in for you.", "body"))
story.append(data_table(
    ["Email", "Role", "What they can do"],
    [
        [Paragraph("admin@raiseiq.demo", S["cell_mono"]), "Admin", "Everything, plus users and plant settings"],
        [Paragraph("sales@raiseiq.demo", S["cell_mono"]), "Sales", "Create enquiries and customers, review AI extraction"],
        [Paragraph("costing@raiseiq.demo", S["cell_mono"]), "Costing", "Calculate costing, create quotations"],
        [Paragraph("management@raiseiq.demo", S["cell_mono"]), "Management", "Approve or reject quotations"],
        [Paragraph("production@raiseiq.demo", S["cell_mono"]), "Production", "Job cards and stock"],
        [Paragraph("viewer@raiseiq.demo", S["cell_mono"]), "Viewer", "Read only"],
    ],
    [52 * mm, 24 * mm, WIDTH - 76 * mm],
))

story.append(Spacer(1, 16))

# ------------------------------------------------------------------- step 6
story.append(KeepTogether([
    step_header(6, "Walk through the demo", "About 5 minutes. This is the whole product."),
    Spacer(1, 8),
    p("Sign in as <font face='Courier'>costing@raiseiq.demo</font> - that role can do most of the journey.", "body"),
]))

demo_steps = [
    ("New enquiry", "Click <b>New enquiry</b>, then <b>Use the example enquiry</b>, pick a customer, and <b>Create</b>."),
    ("Run AI extraction", "Watch it pull out EN8, 28 mm diameter, 3000 mm, h9, 5 MT - each with a confidence score and the customer's own words beside it."),
    ("Confirm the reading", "Click <b>Confirm all</b>, then <b>Save and send to costing</b>. Nothing was written to the specification until you did this."),
    ("Feasibility", "Open the <b>Feasibility</b> tab and click <b>Run check</b>. It compares the specification against the plant's configured limits."),
    ("Costing", "Open the <b>Costing</b> tab and click <b>Calculate</b>. Look at gross margin and markup shown side by side - they are different numbers for the same job."),
    ("Create the quotation", "Click <b>Create quotation</b>. It will tell you management approval is needed."),
    ("Approve it", "Sign out. Sign in as <font face='Courier'>management@raiseiq.demo</font>, open the quotation, and <b>Approve</b>."),
    ("See the PDF", "Click <b>View PDF</b> - a formatted quotation, stamped as a demonstration document."),
    ("Convert to an order", "Click <b>Convert to order</b> and enter any PO number."),
    ("Make the job card", "Sign in as <font face='Courier'>production@raiseiq.demo</font>, open the order, and create a <b>job card</b>. Open its PDF too."),
]
rows = []
for index, (title, detail) in enumerate(demo_steps, start=1):
    rows.append([
        Paragraph(f"<b>{index}</b>", ParagraphStyle("n", parent=S["cell_b"], textColor=ACCENT)),
        Paragraph(f"<b>{title}</b><br/>{detail}", S["cell"]),
    ])
demo_table = Table(rows, colWidths=[10 * mm, WIDTH - 10 * mm])
demo_table.setStyle(TableStyle([
    ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ("LINEBELOW", (0, 0), (-1, -2), 0.4, RULE),
    ("TOPPADDING", (0, 0), (-1, -1), 6),
    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ("LEFTPADDING", (0, 0), (0, -1), 0),
]))
story.append(demo_table)

story.append(Spacer(1, 10))
story.append(p("Want to see the WhatsApp side too?", "h2"))
story.append(p(
    "Add this line to <font face='Courier'>backend/.env</font>, restart the backend, and a "
    "<b>WhatsApp</b> item appears in the sidebar:", "body"))
story.append(code("RAISEIQ_WHATSAPP_ENABLED=true"))
story.append(p(
    "Then follow <font face='Courier'>docs/whatsapp-setup.md</font> in the project to "
    "send yourself a test message. It works offline - nothing is sent to real WhatsApp.", "small"))

story.append(Spacer(1, 18))

# --------------------------------------------------------------- starting again
story.append(p("Starting it again later", "h1"))
story.append(p(
    "All of the above is a one-time setup. From then on, you only need these two "
    "windows each time you want to use RaiseIQ.", "body"))
story.append(two_columns(
    "Terminal 1 - backend",
    "cd Raise-IQ/backend\n\n"
    "# Windows\n.venv\\Scripts\\activate\n\n"
    "# Mac / Linux\nsource .venv/bin/activate\n\n"
    "uvicorn app.main:app --reload",
    "Terminal 2 - frontend",
    "cd Raise-IQ/frontend\n\nnpm run dev",
))

story.append(Spacer(1, 8))
story.append(p("Checking everything still works", "h2"))
story.append(code(
    "cd backend\n"
    "pytest                  # 381 tests, about 20 seconds\n"
    "python -m evals.run     # AI extraction evaluation\n\n"
    "cd ../frontend\n"
    "npm run build           # production build"
))
story.append(p(
    "If <font face='Courier'>pytest</font> says <b>381 passed</b>, the entire backend is "
    "working correctly.", "body"))

story.append(Spacer(1, 12))
story.append(PageBreak())
story.append(p("If something goes wrong", "h1"))
story.append(data_table(
    ["What you see", "What it means and how to fix it"],
    [
        [Paragraph("<font face='Courier'>python is not recognised</font>", S["cell"]),
         "Python installed without the <b>Add to PATH</b> tickbox. Reinstall Python and tick it on the first screen."],
        [Paragraph("<font face='Courier'>uvicorn is not recognised</font><br/>"
                   "<font face='Courier'>alembic is not recognised</font>", S["cell"]),
         "The virtual environment is not active. Your prompt must start with <font face='Courier'>(.venv)</font>. Run the activate command again."],
        [Paragraph("<b>Cannot reach the RaiseIQ server</b> on the login page", S["cell"]),
         "The backend is not running. Check terminal 1 - it must still show <i>Uvicorn running</i>. If you closed that window, start it again."],
        [Paragraph("<font face='Courier'>Port already in use</font>", S["cell"]),
         "Something else is on that port. Run <font face='Courier'>uvicorn app.main:app --port 8001</font> and change <font face='Courier'>NEXT_PUBLIC_API_URL</font> in <font face='Courier'>frontend/.env.local</font> to match."],
        [Paragraph("PowerShell refuses to run <font face='Courier'>activate</font>", S["cell"]),
         "Run <font face='Courier'>Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned</font>, answer <b>Y</b>, then try again."],
        [Paragraph("<font face='Courier'>npm install</font> fails", S["cell"]),
         "Delete the <font face='Courier'>node_modules</font> folder and <font face='Courier'>package-lock.json</font>, then run <font face='Courier'>npm install</font> again."],
        [Paragraph("You want to start completely fresh", S["cell"]),
         "Delete <font face='Courier'>backend/raiseiq.db</font>, then run <font face='Courier'>alembic upgrade head</font> and <font face='Courier'>python -m app.db.seed</font> again."],
    ],
    [58 * mm, WIDTH - 58 * mm],
))

story.append(PageBreak())

# ------------------------------------------------------------------- closing
story.append(p("One important thing to know", "h1"))
story.append(Spacer(1, 4))
story.append(callout(
    "Everything you see in the app is demonstration data",
    "The material rates, plant capabilities, stock levels and customers are "
    "<b>placeholders</b>, invented so the software is runnable. They are not Raise "
    "Industries' real figures.<br/><br/>"
    "The app labels them <b>DEMO</b>, and generated quotation PDFs are stamped as "
    "demonstration documents. Nothing produced by the software should be sent to a "
    "real customer until the real figures are entered.<br/><br/>"
    "The file <font face='Courier'>docs/FACTORY_DATA_REQUIRED.md</font> lists exactly which "
    "values are still needed - 36 of them, covering bar size limits, "
    "achievable tolerances, conversion rates and standard process yield.",
))

story.append(Spacer(1, 14))
story.append(p("Where to read more", "h2"))
story.append(data_table(
    ["File in the project", "What it covers"],
    [
        [Paragraph("README.md", S["cell_mono"]), "What the product is, how it is built, and what is not built"],
        [Paragraph("QUICKSTART.md", S["cell_mono"]), "A shorter version of this guide"],
        [Paragraph("docs/architecture.md", S["cell_mono"]), "The design decisions and the reasoning behind them"],
        [Paragraph("docs/interview-guide.md", S["cell_mono"]), "How to explain and defend the project in an interview"],
        [Paragraph("docs/whatsapp-setup.md", S["cell_mono"]), "Connecting the WhatsApp channel for real"],
        [Paragraph("docs/FACTORY_DATA_REQUIRED.md", S["cell_mono"]), "The real business values still needed"],
        [Paragraph("docs/deployment.md", S["cell_mono"]), "Taking it to a real server"],
    ],
    [62 * mm, WIDTH - 62 * mm],
))

story.append(Spacer(1, 16))
closing = Table([[[
    Paragraph("<b>The one rule the whole project is built around</b>",
              ParagraphStyle("cl", parent=S["body"], textColor=INK, fontSize=10.5)),
    Spacer(1, 5),
    Paragraph(
        "<b>AI reads. Deterministic code calculates. A human approves.</b><br/><br/>"
        "A language model is good at pulling a specification out of a messy enquiry. "
        "It is the wrong tool for pricing, because it produces a confident, plausible, "
        "unauditable number - and a misread dimension does not look like an error, it "
        "looks like a quotation.<br/><br/>"
        "So the AI reads, a person confirms every field, and tested code does every "
        "calculation. If you remember one thing about this project, remember that.",
        ParagraphStyle("cl2", parent=S["body"], textColor=BODY)),
]]], colWidths=[WIDTH])
closing.setStyle(TableStyle([
    ("BACKGROUND", (0, 0), (-1, -1), BAND),
    ("LINEBEFORE", (0, 0), (0, -1), 2.5, ACCENT),
    ("LEFTPADDING", (0, 0), (-1, -1), 14),
    ("RIGHTPADDING", (0, 0), (-1, -1), 14),
    ("TOPPADDING", (0, 0), (-1, -1), 13),
    ("BOTTOMPADDING", (0, 0), (-1, -1), 13),
]))
story.append(closing)

doc.build(story)
print(f"built: {OUT}")
