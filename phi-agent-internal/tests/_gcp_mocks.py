"""
GCP/Google Cloud import mocks for tests that import attestation.py or lineage.py.

attestation.py imports lineage.py which requires google-cloud packages that are
not installed in the local development environment (they are only needed for live
BigQuery calls). This module patches sys.modules before those imports occur so
that unit/integration tests can run without the GCP SDK installed.

Usage:
    import tests._gcp_mocks  # noqa: F401  (must be imported before attestation)

Or equivalently at the top of a test file:
    from tests._gcp_mocks import install_gcp_mocks
    install_gcp_mocks()
"""

from __future__ import annotations
import sys
from unittest.mock import MagicMock


def install_gcp_mocks() -> None:
    """Install lightweight MagicMock stubs for GCP dependencies and optional
    packages (yaml, reportlab) that may not be installed locally."""
    _mock_modules = [
        "googleapiclient",
        "googleapiclient.discovery",
        "google",
        "google.auth",
        "google.auth.transport",
        "google.auth.transport.requests",
        "google.cloud",
        "google.cloud.bigquery",
        "google.oauth2",
        "google.oauth2.credentials",
        "requests",
        # yaml — required by guardrail_engine.py; may not be installed in test env
        "yaml",
        # reportlab — required by md_to_pdf.py / op_1.py
        "reportlab",
        "reportlab.lib",
        "reportlab.lib.colors",
        "reportlab.lib.enums",
        "reportlab.lib.pagesizes",
        "reportlab.lib.styles",
        "reportlab.lib.units",
        "reportlab.platypus",
        "reportlab.platypus.flowables",
    ]
    for mod_name in _mock_modules:
        if mod_name not in sys.modules:
            sys.modules[mod_name] = MagicMock()

    # Specific attribute stubs needed by lineage.py and attestation.py
    import sys as _sys
    _sys.modules["google.auth"].default = MagicMock(return_value=(MagicMock(), "test-project"))
    _sys.modules["googleapiclient.discovery"].build = MagicMock()


# Auto-install when this module is imported
install_gcp_mocks()


