"""Render the Reporting agent's captured work as a downloadable PDF."""
from pathlib import Path

from fpdf import FPDF
from fpdf.enums import XPos, YPos


LOGO = Path(__file__).resolve().parents[2] / "presentation" / "web" / "um6p.png"


def printable(value):
    return str(value).encode("cp1252", errors="replace").decode("cp1252")


class AssessmentPDF(FPDF):
    def header(self):
        self.image(str(LOGO), x=15, y=8, w=76)
        self.set_draw_color(207, 70, 40)
        self.line(15, 26, 195, 26)
        self.set_y(34)

    def footer(self):
        self.set_y(-15)
        self.set_font("Helvetica", size=9)
        self.set_text_color(83, 77, 74)
        self.cell(0, 7, f"Sentinel AI  /  Evidence review                                         Page {self.page_no()}")

    def text(self, message, size=11, *, bold=False):
        self.set_font("Helvetica", style="B" if bold else "", size=size)
        self.set_text_color(40, 35, 32)
        self.multi_cell(0, 5.6 if size <= 11 else 10, printable(message),
                        new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    def section(self, title, body):
        if self.will_page_break(20):
            self.add_page()
        self.ln(4)
        self.text(title, 11, bold=True)
        self.text(body)


def render_pdf(state):
    synthesis = next((card for card in reversed(state["decisions"]) if card["agent"] == "report"), None)
    pdf = AssessmentPDF()
    pdf.set_margins(15, 35, 15)
    pdf.set_auto_page_break(True, 19)
    pdf.core_fonts_encoding = "cp1252"
    pdf.set_title(printable(state["title"]))
    pdf.set_author("Sentinel AI / Reporting")
    pdf.add_page()
    pdf.text("SENTINEL AI  /  ASSESSMENT REPORT", 10, bold=True)
    pdf.text(state["title"], 24, bold=True)
    pdf.text(f"{'Synthetic demonstration' if state['demo'] else 'Imported evidence'}  |  {state['status'].title()}")
    pdf.section("Executive summary", synthesis["observation"] if synthesis else "Reporting review pending.")
    if synthesis and (analysis := synthesis.get("model_analysis")):
        if conclusion := analysis.get("result"):
            pdf.section("Reporting model hypothesis", conclusion["conclusion"] + "\n" + conclusion["limitations"])
        else:
            pdf.section("Reporting model status", analysis["error"])
    services = [entry for entry in state["evidence"] if entry["kind"] == "service" and entry.get("port")]
    if services:
        pdf.section("Reported services", "\n".join(
            f"{entry['asset']}:{entry['port']}/{entry['protocol']} | {entry.get('service_state') or 'unknown'} "
            f"| {entry.get('service') or 'unspecified'} | {entry['source']}" for entry in services))
    pdf.section("Scope and objective", f"Target: {state.get('target') or 'Assets listed in scope-approved records'}\n"
                f"{state['objective']}\nMethod: read-only analysis of supplied records.")
    pdf.section("Candidate findings", f"{len(state['findings'])} candidate observation(s). Independent validation remains required.")
    evidence = {entry["id"]: entry for entry in state["evidence"]}
    for number, finding in enumerate(state["findings"], 1):
        sources = [evidence[key]["source"] for key in finding["evidence_ids"] if key in evidence]
        pdf.section(f"{number:02d}  {finding['title']}", f"{finding['asset']}  |  {finding['verification']}\n"
                    f"{finding['description']}\nEvidence: {', '.join(sources)}\n{finding['remediation']}")
    if state["approvals"]:
        pdf.section("Human governance", "\n".join(
            f"{entry['envelope']['operation']['asset']}  |  {entry['status']}  |  "
            f"{entry['reason'] or entry['envelope']['policy']}" for entry in state["approvals"]))
    pdf.section("Traceability", f"Mission {state['id']}\n"
                "The JSON export contains full task, evidence, approval and decision records.")
    return bytes(pdf.output())
