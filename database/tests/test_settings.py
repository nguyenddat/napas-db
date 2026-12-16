import unittest
from unittest.mock import patch

from sqlalchemy.engine import make_url

from database.settings import DatabaseNotConfiguredError, DatabaseSettings, get_database_url
from database.transactions import lock_key


class DatabaseSettingsTests(unittest.TestCase):
    def url(self, value: str):
        settings = DatabaseSettings(_env_file=None, database_url=value)
        with patch("database.settings.get_database_settings", return_value=settings):
            return get_database_url()

    def test_postgresql_url_uses_psycopg_driver(self) -> None:
        self.assertEqual(
            self.url("postgresql://demo:fake-password@db.example/napas"), make_url("postgresql+psycopg://demo:fake-password@db.example/napas")
        )
        self.assertEqual(self.url("postgresql+psycopg://demo@db.example/napas").drivername, "postgresql+psycopg")

    def test_other_database_systems_are_rejected(self) -> None:
        for value in ["sqlite:///napas-local.db", "sqlite:///:memory:", "mysql://demo@db.example/napas"]:
            with self.subTest(value=value), self.assertRaises(DatabaseNotConfiguredError):
                self.url(value)

    def test_lock_scopes_are_stable_and_distinct(self) -> None:
        self.assertEqual(lock_key("switching"), lock_key("switching"))
        self.assertEqual(len({lock_key(scope) for scope in ["gateway", "participants", "switching", "settlement"]}), 4)
