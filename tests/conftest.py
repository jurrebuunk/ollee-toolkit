import pytest


def pytest_addoption(parser):
    parser.addoption("--hw", action="store_true", help="run tests/hardware against the real watch")


def pytest_configure(config):
    config.addinivalue_line("markers", "hardware: needs the real watch (run with --hw)")


def pytest_collection_modifyitems(config, items):
    if config.getoption("--hw"):
        return
    skip = pytest.mark.skip(reason="real-watch test: run with --hw")
    for item in items:
        if "hardware" in item.keywords:
            item.add_marker(skip)
