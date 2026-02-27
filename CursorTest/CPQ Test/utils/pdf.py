from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table,
                                  TableStyle, HRFlowable, KeepTogether)
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT
from io import BytesIO
from datetime import date


BRAND_BLUE = colors.HexColor('#1e40af')
BRAND_DARK = colors.HexColor('#1e293b')
BRAND_GRAY = colors.HexColor('#64748b')
BRAND_LIGHT = colors.HexColor('#f1f5f9')
BRAND_GREEN = colors.HexColor('#16a34a')
WHITE = colors.white


def generate_quote_pdf(quote, company_settings):
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        rightMargin=0.6 * inch,
        leftMargin=0.6 * inch,
        topMargin=0.6 * inch,
        bottomMargin=0.6 * inch,
        title=f"Quote {quote.quote_number}",
    )

    styles = getSampleStyleSheet()
    story = []

    # --- Header ---
    company_name = company_settings.get('company_name', 'Your Company')
    company_address = company_settings.get('company_address', '')
    logo_url = company_settings.get('logo_url', '')

    header_data = [
        [
            Paragraph(f"<font size='20' color='#1e40af'><b>{company_name}</b></font>",
                      ParagraphStyle('co', fontSize=20, textColor=BRAND_BLUE, fontName='Helvetica-Bold')),
            Paragraph(f"<font size='22' color='#1e293b'><b>QUOTE</b></font>",
                      ParagraphStyle('qt', fontSize=22, textColor=BRAND_DARK, fontName='Helvetica-Bold',
                                     alignment=TA_RIGHT)),
        ]
    ]
    header_table = Table(header_data, colWidths=[4 * inch, 3.3 * inch])
    header_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
    ]))
    story.append(header_table)

    if company_address:
        story.append(Paragraph(company_address.replace('\n', '<br/>'),
                                ParagraphStyle('addr', fontSize=9, textColor=BRAND_GRAY)))

    story.append(Spacer(1, 0.15 * inch))
    story.append(HRFlowable(width='100%', thickness=2, color=BRAND_BLUE))
    story.append(Spacer(1, 0.15 * inch))

    # --- Quote Info + Bill To ---
    valid_until_str = quote.valid_until.strftime('%B %d, %Y') if quote.valid_until else 'N/A'
    created_str = quote.created_at.strftime('%B %d, %Y')
    customer = quote.customer
    customer_name = customer.display_name if customer else 'N/A'
    customer_email = customer.email or '' if customer else ''
    customer_address = customer.address or '' if customer else ''

    info_style = ParagraphStyle('info', fontSize=9, leading=14)
    label_style = ParagraphStyle('label', fontSize=8, textColor=BRAND_GRAY, fontName='Helvetica-Bold')

    info_data = [
        [
            Paragraph('<b>BILL TO</b>', label_style),
            '',
            Paragraph('<b>QUOTE DETAILS</b>', label_style),
        ],
        [
            Paragraph(f"<b>{customer_name}</b>", ParagraphStyle('cn', fontSize=10, fontName='Helvetica-Bold')),
            '',
            Table([
                [Paragraph('Quote #', label_style), Paragraph(f'<b>{quote.quote_number}</b>', info_style)],
                [Paragraph('Date', label_style), Paragraph(created_str, info_style)],
                [Paragraph('Valid Until', label_style), Paragraph(valid_until_str, info_style)],
                [Paragraph('Currency', label_style), Paragraph(quote.currency, info_style)],
            ], colWidths=[1 * inch, 1.8 * inch],
               style=[('FONTSIZE', (0, 0), (-1, -1), 9),
                      ('BOTTOMPADDING', (0, 0), (-1, -1), 2)]),
        ],
        [
            Paragraph(customer_email, info_style),
            '',
            '',
        ],
        [
            Paragraph(customer_address.replace('\n', '<br/>') if customer_address else '',
                      ParagraphStyle('caddr', fontSize=9, textColor=BRAND_GRAY)),
            '',
            '',
        ],
    ]
    info_table = Table(info_data, colWidths=[3.3 * inch, 0.3 * inch, 3.7 * inch])
    info_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    story.append(info_table)
    story.append(Spacer(1, 0.2 * inch))

    # --- Line Items ---
    sections = {}
    for item in quote.line_items:
        sec = item.section or 'Main'
        sections.setdefault(sec, []).append(item)

    header_style = ParagraphStyle('th', fontSize=9, textColor=WHITE, fontName='Helvetica-Bold')
    cell_style = ParagraphStyle('td', fontSize=9, leading=12)
    cell_right = ParagraphStyle('tdr', fontSize=9, leading=12, alignment=TA_RIGHT)
    cell_gray = ParagraphStyle('tdg', fontSize=9, leading=12, textColor=BRAND_GRAY)

    for section_name, items in sections.items():
        if len(sections) > 1:
            story.append(Paragraph(f"<b>{section_name}</b>",
                                    ParagraphStyle('sec', fontSize=10, textColor=BRAND_BLUE,
                                                    fontName='Helvetica-Bold', spaceBefore=8)))

        # Table header
        col_widths = [2.8 * inch, 0.5 * inch, 1.1 * inch, 0.9 * inch, 1.0 * inch]
        table_data = [[
            Paragraph('DESCRIPTION', header_style),
            Paragraph('QTY', ParagraphStyle('thc', fontSize=9, textColor=WHITE, fontName='Helvetica-Bold', alignment=TA_CENTER)),
            Paragraph('UNIT PRICE', ParagraphStyle('thr', fontSize=9, textColor=WHITE, fontName='Helvetica-Bold', alignment=TA_RIGHT)),
            Paragraph('DISCOUNT', ParagraphStyle('thr', fontSize=9, textColor=WHITE, fontName='Helvetica-Bold', alignment=TA_RIGHT)),
            Paragraph('TOTAL', ParagraphStyle('thr', fontSize=9, textColor=WHITE, fontName='Helvetica-Bold', alignment=TA_RIGHT)),
        ]]

        row_styles = []
        for i, item in enumerate(items):
            row = i + 1
            name_text = item.description or (item.product.name if item.product else 'Item')
            recurring_tag = ''
            if item.is_recurring:
                recurring_tag = f" <font size='7' color='#1e40af'>[{item.recurring_period.upper()}]</font>"

            if item.manual_discount > 0:
                disc_type = '%' if item.manual_discount_type == 'percentage' else quote.currency
                disc_str = f"{item.manual_discount:.0f}{disc_type}"
            else:
                disc_str = '-'

            table_data.append([
                Paragraph(f"<b>{name_text}</b>{recurring_tag}", cell_style),
                Paragraph(str(int(item.quantity) if item.quantity == int(item.quantity) else item.quantity),
                          ParagraphStyle('qty', fontSize=9, alignment=TA_CENTER)),
                Paragraph(f"${item.unit_price:,.2f}", cell_right),
                Paragraph(disc_str, cell_right),
                Paragraph(f"${item.line_total:,.2f}", cell_right),
            ])
            if i % 2 == 0:
                row_styles.append(('BACKGROUND', (0, row), (-1, row), BRAND_LIGHT))

        items_table = Table(table_data, colWidths=col_widths, repeatRows=1)
        items_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), BRAND_BLUE),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [WHITE, BRAND_LIGHT]),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e2e8f0')),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('LEFTPADDING', (0, 0), (-1, -1), 8),
            ('RIGHTPADDING', (0, 0), (-1, -1), 8),
            *row_styles,
        ]))
        story.append(KeepTogether(items_table))
        story.append(Spacer(1, 0.1 * inch))

    # --- Totals ---
    story.append(Spacer(1, 0.1 * inch))
    totals_data = []
    totals_data.append(['', 'Subtotal:', f"${quote.subtotal:,.2f}"])
    if quote.discount_amount:
        totals_data.append(['', 'Discount:', f"-${quote.discount_amount:,.2f}"])
    if quote.tax_amount:
        tax_label = f"Tax ({quote.tax_rate.rate:.1f}%):" if quote.tax_rate else 'Tax:'
        totals_data.append(['', tax_label, f"${quote.tax_amount:,.2f}"])

    totals_table = Table(totals_data + [['', 'TOTAL:', f"${quote.total:,.2f}"]],
                          colWidths=[4 * inch, 1.5 * inch, 1.8 * inch])
    total_row = len(totals_data)
    totals_table.setStyle(TableStyle([
        ('ALIGN', (1, 0), (-1, -1), 'RIGHT'),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('LINEABOVE', (1, total_row), (-1, total_row), 1.5, BRAND_BLUE),
        ('FONTNAME', (1, total_row), (-1, total_row), 'Helvetica-Bold'),
        ('FONTSIZE', (1, total_row), (-1, total_row), 12),
        ('TEXTCOLOR', (2, total_row), (2, total_row), BRAND_GREEN),
    ]))
    story.append(totals_table)

    # --- Signature ---
    if quote.customer_signature:
        story.append(Spacer(1, 0.2 * inch))
        story.append(HRFlowable(width='100%', thickness=1, color=colors.HexColor('#e2e8f0')))
        signed_str = quote.signed_at.strftime('%B %d, %Y %H:%M') if quote.signed_at else ''
        story.append(Paragraph(
            f"<b>Accepted by:</b> {quote.customer_signature} &nbsp;&nbsp; <b>Date:</b> {signed_str}",
            ParagraphStyle('sig', fontSize=9, textColor=BRAND_GRAY, spaceBefore=8)))

    # --- Notes ---
    if quote.notes:
        story.append(Spacer(1, 0.2 * inch))
        story.append(Paragraph('<b>Notes</b>',
                                ParagraphStyle('nth', fontSize=10, fontName='Helvetica-Bold', spaceBefore=4)))
        story.append(Paragraph(quote.notes.replace('\n', '<br/>'),
                                ParagraphStyle('nt', fontSize=9, textColor=BRAND_GRAY)))

    # --- Terms ---
    terms_text = quote.terms or company_settings.get('default_terms', '')
    if terms_text:
        story.append(Spacer(1, 0.15 * inch))
        story.append(HRFlowable(width='100%', thickness=1, color=colors.HexColor('#e2e8f0')))
        story.append(Paragraph('<b>Terms & Conditions</b>',
                                ParagraphStyle('tth', fontSize=10, fontName='Helvetica-Bold', spaceBefore=6)))
        story.append(Paragraph(terms_text.replace('\n', '<br/>'),
                                ParagraphStyle('tt', fontSize=8, textColor=BRAND_GRAY)))

    doc.build(story)
    buffer.seek(0)
    return buffer
