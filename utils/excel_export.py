"""Helpers for building formatted Excel files."""
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.table import Table, TableStyleInfo
from openpyxl.utils import get_column_letter


def create_excel_file(headers, rows, sheet_name, table_name):
    """Create an .xlsx workbook with a styled, filterable table."""
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = sheet_name
    worksheet.append(headers)

    header_fill = PatternFill(fill_type="solid", fgColor="390002")
    for cell in worksheet[1]:
        cell.font = Font(color="FFFFFF", bold=True)
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for row in rows:
        worksheet.append(row)

    worksheet.freeze_panes = "A2"
    worksheet.sheet_view.showGridLines = False
    worksheet.row_dimensions[1].height = 24

    for column_index, header in enumerate(headers, start=1):
        column_letter = get_column_letter(column_index)
        values = [str(worksheet.cell(row=row_index, column=column_index).value or "")
                  for row_index in range(1, worksheet.max_row + 1)]
        worksheet.column_dimensions[column_letter].width = min(
            max(max((len(value) for value in values), default=len(header)) + 2, 12),
            48,
        )
        for row_index in range(2, worksheet.max_row + 1):
            cell = worksheet.cell(row=row_index, column=column_index)
            cell.alignment = Alignment(
                vertical="top",
                wrap_text=True,
            )
            if isinstance(cell.value, float):
                cell.number_format = '#,##0.00'
                cell.alignment = Alignment(horizontal="right", vertical="top")
            elif isinstance(cell.value, int):
                cell.number_format = '#,##0'
                cell.alignment = Alignment(horizontal="right", vertical="top")

    if rows:
        reference = f"A1:{get_column_letter(len(headers))}{worksheet.max_row}"
        table = Table(displayName=table_name, ref=reference)
        table.tableStyleInfo = TableStyleInfo(
            name="TableStyleMedium2",
            showFirstColumn=False,
            showLastColumn=False,
            showRowStripes=True,
            showColumnStripes=False,
        )
        worksheet.add_table(table)
    elif headers:
        worksheet.auto_filter.ref = f"A1:{get_column_letter(len(headers))}1"

    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return output
