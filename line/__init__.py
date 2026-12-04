import os

import certifi

# Python from python.org ships without root certificates, so every secure socket would fail on a Mac.
os.environ.setdefault("SSL_CERT_FILE", certifi.where())
