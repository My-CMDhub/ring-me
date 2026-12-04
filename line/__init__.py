import logging
import os

import certifi

# Python from python.org ships without root certificates, so every secure socket would fail on a Mac.
os.environ.setdefault("SSL_CERT_FILE", certifi.where())

# At debug level this library logs the headers it sends, and ours carry the keys.
for _name in ("websockets", "httpcore", "openai"):
    logging.getLogger(_name).setLevel(logging.INFO)
