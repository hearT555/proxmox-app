"""Fetch an encrypted Portal password and write it only to the caller's pipe."""

import json
import os
import sys
from urllib.request import Request, urlopen

from cryptography.fernet import Fernet


def main() -> None:
    url = os.environ["PORTAL_API_URL"].rstrip("/") + "/api/internal/requests/" + os.environ["REQUEST_ID"] + "/password"
    request = Request(url, headers={"X-Provision-Token": os.environ["CALLBACK_TOKEN"]})
    with urlopen(request, timeout=15) as response:
        ciphertext = json.load(response)["ciphertext"]
    password = Fernet(os.environ["PORTAL_PASSWORD_KEY"].encode()).decrypt(ciphertext.encode()).decode()
    if not 12 <= len(password) <= 128 or any(c in password for c in "\r\n\x00"):
        raise ValueError("Invalid VM password")
    sys.stdout.write(password)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit("Could not retrieve or decrypt the VM password. Check Portal and Jenkins configuration.")
