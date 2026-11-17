import importlib


def test_domain_packages_import() -> None:
    for module in ("agent.clients", "db.repository", "game"):
        assert importlib.import_module(module)
