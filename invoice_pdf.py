from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

from helpers import amount_in_words, inr, nice_date

ACCENT = colors.HexColor("#7b3fa0")
LIGHT = colors.HexColor("#f3ecf8")


def build_invoice_pdf(inv, items):
    """Returns the invoice as PDF bytes. inv is a sqlite Row / dict."""
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm,
                            title=f"Invoice {inv['invoice_no']}", author=inv["from_name"] or "")
    ss = getSampleStyleSheet()
    normal = ParagraphStyle("n", parent=ss["Normal"], fontSize=9.5, leading=13)
    small = ParagraphStyle("s", parent=normal, fontSize=8.5, leading=11, textColor=colors.HexColor("#555555"))
    label = ParagraphStyle("l", parent=normal, fontName="Helvetica-Bold", fontSize=8.5,
                           textColor=ACCENT, spaceAfter=2)
    big = ParagraphStyle("b", parent=normal, fontName="Helvetica-Bold", fontSize=22, leading=26,
                         textColor=ACCENT, alignment=2)
    name_style = ParagraphStyle("nm", parent=normal, fontName="Helvetica-Bold", fontSize=14, leading=18)

    def lines(*vals):
        return "<br/>".join(v.replace("\n", "<br/>") for v in vals if v)

    story = []

    # top: creator on the left, INVOICE + number on the right
    left = [Paragraph(inv["from_name"] or "", name_style),
            Paragraph(lines(inv["from_address"], inv["from_email"], inv["from_phone"]), small)]
    if inv["from_pan"]:
        left.append(Paragraph("PAN: " + inv["from_pan"], small))
    if inv["from_gstin"]:
        left.append(Paragraph("GSTIN: " + inv["from_gstin"], small))

    meta = [["Invoice No.", inv["invoice_no"]],
            ["Invoice Date", nice_date(inv["invoice_date"])]]
    if inv["due_date"]:
        meta.append(["Due Date", nice_date(inv["due_date"])])
    meta_tbl = Table(meta, colWidths=[28 * mm, 34 * mm])
    meta_tbl.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    right = [Paragraph("INVOICE", big), Spacer(1, 4), meta_tbl]

    top = Table([[left, right]], colWidths=[100 * mm, 74 * mm])
    top.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                             ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    story += [top, Spacer(1, 10)]

    # bill to
    bill = [Paragraph("BILL TO", label),
            Paragraph("<b>%s</b>" % inv["to_name"], normal),
            Paragraph(lines(inv["to_address"], inv["to_email"]), small)]
    if inv["to_gstin"]:
        bill.append(Paragraph("GSTIN: " + inv["to_gstin"], small))
    bill_tbl = Table([[bill]], colWidths=[174 * mm])
    bill_tbl.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), LIGHT),
                                  ("BOX", (0, 0), (-1, -1), 0.5, ACCENT),
                                  ("LEFTPADDING", (0, 0), (-1, -1), 8),
                                  ("TOPPADDING", (0, 0), (-1, -1), 6),
                                  ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
    story += [bill_tbl, Spacer(1, 12)]

    # line items
    rows = [["#", "Description", "Qty", "Rate (Rs.)", "Amount (Rs.)"]]
    for i, it in enumerate(items, 1):
        qty = it["qty"]
        qty_txt = str(int(qty)) if float(qty).is_integer() else str(qty)
        rows.append([str(i), Paragraph(it["description"], normal), qty_txt, inr(it["rate"]), inr(it["amount"])])
    item_tbl = Table(rows, colWidths=[10 * mm, 88 * mm, 16 * mm, 28 * mm, 32 * mm], repeatRows=1)
    item_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LINEBELOW", (0, 1), (-1, -1), 0.3, colors.HexColor("#dddddd")),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story += [item_tbl, Spacer(1, 6)]

    # totals
    totals = [["Subtotal", inr(inv["subtotal"])]]
    if inv["tax_rate"]:
        rate = inv["tax_rate"]
        rate_txt = str(int(rate)) if float(rate).is_integer() else str(rate)
        totals.append([f"GST @ {rate_txt}%", inr(inv["tax_amount"])])
    totals.append(["Total (Rs.)", inr(inv["total"])])
    tot_tbl = Table(totals, colWidths=[40 * mm, 32 * mm], hAlign="RIGHT")
    tot_tbl.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 9.5),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("LINEABOVE", (0, -1), (-1, -1), 0.8, ACCENT),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
    ]))
    story += [tot_tbl, Spacer(1, 8),
              Paragraph("<b>Amount in words:</b> " + amount_in_words(inv["total"]), normal),
              Spacer(1, 14)]

    # payment details
    bank_lines = []
    for lbl, key in [("Account Name", "account_name"), ("Bank", "bank_name"),
                     ("Account No.", "account_no"), ("IFSC", "ifsc"), ("UPI", "upi_id")]:
        if inv[key]:
            bank_lines.append(f"{lbl}: {inv[key]}")
    if bank_lines:
        story += [Paragraph("PAYMENT DETAILS", label), Paragraph("<br/>".join(bank_lines), normal),
                  Spacer(1, 10)]
    if inv["notes"]:
        story += [Paragraph("NOTES", label), Paragraph(inv["notes"].replace("\n", "<br/>"), small),
                  Spacer(1, 10)]

    story += [Spacer(1, 20),
              Paragraph("This is a computer generated invoice.", small)]

    doc.build(story)
    return buf.getvalue()
