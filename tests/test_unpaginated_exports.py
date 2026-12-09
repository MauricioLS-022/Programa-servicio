import unittest

from db_queries import get_lideres, get_reportes, get_usuarios


class FakeCursor:
    def __init__(self, results):
        self.results = iter(results)
        self.executed = []

    def execute(self, query, params=None):
        self.executed.append((query, params))

    def fetchone(self):
        return next(self.results)

    def fetchall(self):
        return next(self.results)

    def close(self):
        pass


class FakeConnection:
    def __init__(self, results):
        self.fake_cursor = FakeCursor(results)

    def cursor(self):
        return self.fake_cursor


class TestUnpaginatedExportQueries(unittest.TestCase):
    def assert_export_query_has_no_pagination(self, connection, query_index):
        query, params = connection.fake_cursor.executed[query_index]
        self.assertNotIn('LIMIT %s OFFSET %s', query)
        self.assertEqual(params, [])

    def test_users_export_query_omits_pagination(self):
        connection = FakeConnection([
            {'total': 1},
            [{'username': 'user'}],
            {'total': 1},
        ])

        usuarios, total, _ = get_usuarios(connection, page=1, per_page=None)

        self.assertEqual(len(usuarios), 1)
        self.assertEqual(total, 1)
        self.assert_export_query_has_no_pagination(connection, 1)

    def test_leaders_export_query_omits_pagination(self):
        connection = FakeConnection([
            {'total': 1},
            [{'nombre': 'Líder'}],
            [],
            [],
        ])

        lideres, total, _, _ = get_lideres(connection, page=1, per_page=None)

        self.assertEqual(len(lideres), 1)
        self.assertEqual(total, 1)
        self.assert_export_query_has_no_pagination(connection, 1)

    def test_reports_export_query_omits_pagination(self):
        connection = FakeConnection([
            {'total': 0},
            [],
            [],
            [],
        ])

        reportes, total, _, _ = get_reportes(connection, page=1, per_page=None)

        self.assertEqual(reportes, [])
        self.assertEqual(total, 0)
        self.assert_export_query_has_no_pagination(connection, 1)


if __name__ == '__main__':
    unittest.main()
