"""Verified HTTPS for public evidence lookups on Python installs without OS roots."""
from __future__ import annotations

import os
import ssl

import certifi


def public_ssl_context() -> ssl.SSLContext:
    context = ssl.create_default_context()
    paths = ssl.get_default_verify_paths()
    # OpenSSL can load a CA directory lazily. Respect it and any operator
    # configuration, even when the in-memory store initially appears empty.
    if (not paths.cafile and not paths.capath and not context.cert_store_stats()["x509_ca"]
            and paths.openssl_cafile_env not in os.environ and paths.openssl_capath_env not in os.environ):
        context.load_verify_locations(cafile=certifi.where())
    return context
