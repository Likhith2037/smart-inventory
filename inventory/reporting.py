from io import BytesIO
from xml.sax.saxutils import escape
from django.db.models import F, Q
from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, LongTable, TableStyle
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from .access import require_role, location_ids
from .models import StockBalance


def report_rows(user, params):
    rows = StockBalance.objects.filter(location_id__in=location_ids(user), product__is_archived=False).select_related("product","location")
    if params.get("location"):
        rows = rows.filter(location__code=params["location"])
    if params.get("search"):
        rows = rows.filter(Q(product__name__icontains=params["search"]) | Q(product__sku__icontains=params["search"]))
    if params.get("low_stock") == "true":
        rows = rows.filter(quantity__lte=F("reorder_threshold"), product__is_archived=False)
    return rows.order_by("location__code", "product__sku")


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def stock_report(request, filetype):
    require_role(request.user, "Manager")
    header = ["Location", "SKU", "Product", "Available", "Threshold"]
    data = report_rows(request.user, request.query_params)
    output = BytesIO()
    if filetype == "xlsx":
        workbook = Workbook(write_only=True)
        sheet = workbook.create_sheet("Stock")
        sheet.append(["Generated", timezone.now().isoformat()])
        sheet.append(header)
        from openpyxl.cell import WriteOnlyCell
        for row in data.iterator(chunk_size=1000):
            cells = []
            for value in [row.location.code, row.product.sku, row.product.name, row.quantity, row.reorder_threshold]:
                cell = WriteOnlyCell(sheet, value=value)
                if isinstance(value, str):
                    cell.data_type = "s"
                cells.append(cell)
            sheet.append(cells)
        workbook.save(output)
        mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        styles = getSampleStyleSheet()
        document = SimpleDocTemplate(output, pagesize=A4)
        table_rows = [header]
        for row in data.iterator(chunk_size=1000):
            table_rows.append([Paragraph(escape(value), styles["BodyText"]) for value in
                               [row.location.code,row.product.sku,row.product.name]] + [row.quantity,row.reorder_threshold])
        table = LongTable(table_rows, repeatRows=1, colWidths=[70,90,180,70,70])
        table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.lightgrey),("VALIGN",(0,0),(-1,-1),"TOP")]))
        document.build([Paragraph("Stock report",styles["Title"]),
                        Paragraph(escape(timezone.now().isoformat()),styles["BodyText"]),table])
        mime = "application/pdf"
    response = HttpResponse(output.getvalue(), content_type=mime)
    response["Content-Disposition"] = f'attachment; filename="stock-report.{filetype}"'
    response["Cache-Control"] = "private, no-store"
    return response
