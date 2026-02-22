#! /usr/bin/python3

import os
import re
import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from pathlib import Path

from providers.base import BaseProvider

load_dotenv()


class SelfhostProvider(BaseProvider):

    @property
    def name(self) -> str:
        return "selfhost"

    def __init__(self):
        output_dir = Path(os.getenv("OUTPUT_DIR"))
        super().__init__(output_dir)

        self.base_url = "https://selfhost.de/cgi-bin/selfhost"
        self.username = os.getenv("SELFHOST_USER")
        self.password = os.getenv("SELFHOST_PASS")

        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0",
        })

        self.cgi_session_id = None

    # -------------------------
    # Session Handling
    # -------------------------

    def _extract_session_id(self, html: str) -> str | None:
        match = re.search(r"CGISESSID=([a-f0-9]+)", html)
        if match:
            return match.group(1)
        return None

    def login(self) -> None:
        print("[selfhost] Logging in...")

        r = self.session.get(f"{self.base_url}?p=account")
        r.raise_for_status()

        self.cgi_session_id = self._extract_session_id(r.text)

        if not self.cgi_session_id:
            print(r.text[:1000])
            raise Exception("No CGISESSID found.")

        login_data = {
            "p": "cms",
            "login_user": self.username,
            "login_pass": self.password,
            "CGISESSID": self.cgi_session_id,
        }

        r = self.session.post(self.base_url, data=login_data)
        r.raise_for_status()

        if "logout" not in r.text.lower():
            print(r.text[:1000])
            raise Exception("Login failed.")

        print("[selfhost] Login successful.")

    # -------------------------
    # Invoice Handling
    # -------------------------

    def get_invoice_list(self) -> list[str]:
        print("[selfhost] Loading invoice overview...")

        invoice_numbers = set()
        page = 1

        while True:
            overview_url = (
                f"{self.base_url}"
                f"?p=account"
                f"&cat=rechnung"
                f"&page={page}"
                f"&CGISESSID={self.cgi_session_id}"
            )

            print(f"[selfhost] Searching page {page}...")
            r = self.session.get(overview_url)
            r.raise_for_status()

            soup = BeautifulSoup(r.text, "html.parser")

            found_on_page = set()

            for link in soup.find_all("a", href=True):
                if "showrechnung" in link["href"]:
                    match = re.search(r"rechnungsnummer=([0-9]+)", link["href"])
                    if match:
                        found_on_page.add(match.group(1))

            if not found_on_page:
                break

            if found_on_page.issubset(invoice_numbers):
                break

            invoice_numbers.update(found_on_page)
            page += 1

        invoice_numbers = sorted(invoice_numbers)
        print(f"[selfhost] Found invoices: {invoice_numbers}")

        return invoice_numbers

    def download_invoice(self, invoice_number: str) -> bytes | None:
        print(f"[selfhost] Download invoice {invoice_number}...")

        url = (
            f"{self.base_url}"
            f"?p=showrechnung"
            f"&rechnungsnummer={invoice_number}"
            f"&CGISESSID={self.cgi_session_id}"
        )

        r = self.session.get(url)
        r.raise_for_status()

        if "application/pdf" not in r.headers.get("Content-Type", ""):
            print(f"[selfhost] Cannot get PDF for invoice {invoice_number}")
            return None

        return r.content
