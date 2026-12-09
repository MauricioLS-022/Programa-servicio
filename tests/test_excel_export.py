import unittest

from openpyxl import load_workbook

from utils.excel_export import create_excel_file


class TestExcelExport(unittest.TestCase):
    def test_creates_formatted_filterable_table(self):
        output = create_excel_file(
            ['Nombre', 'Estado'],
            [['Ana Pérez', 'Activo'], ['Luis', 'Inactivo']],
            'Usuarios',
            'UsuariosTable',
        )
        worksheet = load_workbook(output)['Usuarios']

        self.assertEqual(worksheet.freeze_panes, 'A2')
        self.assertEqual(worksheet['A1'].value, 'Nombre')
        self.assertTrue(worksheet['A1'].font.bold)
        self.assertTrue(worksheet['A1'].fill.fgColor.rgb.endswith('390002'))
        self.assertEqual(worksheet['A2'].value, 'Ana Pérez')
        self.assertEqual(worksheet.tables['UsuariosTable'].ref, 'A1:B3')
        self.assertTrue(worksheet.tables['UsuariosTable'].tableStyleInfo.showRowStripes)

    def test_formats_numeric_columns_for_readability(self):
        output = create_excel_file(
            ['Asistencia', 'Ofrendas (USD)'],
            [[1250, 25.5]],
            'Reportes',
            'ReportesTable',
        )
        worksheet = load_workbook(output)['Reportes']

        self.assertEqual(worksheet['A2'].number_format, '#,##0')
        self.assertEqual(worksheet['B2'].number_format, '#,##0.00')

    def test_keeps_header_filter_when_there_are_no_rows(self):
        output = create_excel_file(['Nombre', 'Estado'], [], 'Usuarios', 'UsuariosTable')
        worksheet = load_workbook(output)['Usuarios']

        self.assertEqual(worksheet['A1'].value, 'Nombre')
        self.assertEqual(worksheet.auto_filter.ref, 'A1:B1')
        self.assertFalse(worksheet.tables)


if __name__ == '__main__':
    unittest.main()
