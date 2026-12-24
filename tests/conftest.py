import os

import pytest
from support import install_test_provider

install_test_provider()


@pytest.fixture(scope="session")
def service_urls():
    """Base DSNs of the two independent PostgreSQL services.

    Without them a test skips, unless YONT_IO_REQUIRE_SERVICES=1 (scripts/check, CI), where a missing
    service is a failure: a skipped database test is not evidence.
    """
    urls = [os.getenv("YONT_IO_DATABASE_URL"), os.getenv("YONT_IO_JOURNAL_URL")]
    if all(urls):
        return urls
    message = "Two independent PostgreSQL test services required"
    if os.getenv("YONT_IO_REQUIRE_SERVICES") == "1":
        pytest.fail(message + " (YONT_IO_DATABASE_URL, YONT_IO_JOURNAL_URL)")
    pytest.skip(message)
