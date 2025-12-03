#!/usr/bin/env python3
"""
Minimal static file server for mocksite (for local dev, replaces nginx container)
Serves mocksite/html/ at http://localhost:8081
"""

import http.server
import logging
import os
import socketserver
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="[%(name)s] %(message)s")
logger = logging.getLogger("mocksite")

PORT = 8081
# When this script is located under mocksite/, serve the sibling html/ directory
DOCROOT = Path(__file__).resolve().parent / "html"

os.chdir(DOCROOT)
Handler = http.server.SimpleHTTPRequestHandler

with socketserver.TCPServer(("", PORT), Handler) as httpd:
    logger.info(f"Serving {DOCROOT} at http://localhost:{PORT}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        logger.info("Shutting down...")
        httpd.server_close()
