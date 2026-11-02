"""Два запроса с вымышленными данными к локальному Scoring API."""

import hashlib
import json
from argparse import ArgumentParser
from urllib.request import Request, urlopen

from api import SALT


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8080/method")
    args = parser.parse_args()
    token = hashlib.sha512(("demo" + "user" + SALT).encode()).hexdigest()
    for method, arguments in [
        ("online_score", {"phone": "79990000000", "email": "buyer@example.test"}),
        ("clients_interests", {"client_ids": [1, 2]}),
    ]:
        body = {
            "account": "demo",
            "login": "user",
            "token": token,
            "method": method,
            "arguments": arguments,
        }
        request = Request(
            args.url,
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=5) as response:
            print(
                json.dumps(
                    {"method": method, **json.load(response)}, ensure_ascii=False
                )
            )


if __name__ == "__main__":
    main()
