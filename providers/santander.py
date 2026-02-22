#! /usr/bin/python3

import os
import asyncio
from pathlib import Path
from dotenv import load_dotenv
from playwright.async_api import async_playwright

from providers.base import BaseProvider

load_dotenv()


class SantanderProvider(BaseProvider):

    @property
    def name(self) -> str:
        return "santander"

    def __init__(self):
        output_dir = Path(os.getenv("OUTPUT_DIR"))
        super().__init__(output_dir)

        self.username = os.getenv("SANTANDER_USER")
        self.password = os.getenv("SANTANDER_PASS")

        self.login_url = "https://meine.santander.de/olb/"

        self.state_dir = Path("state")
        self.state_dir.mkdir(exist_ok=True)
        self.storage_file = self.state_dir / "santander_browser_state.json"

        self.loop = None
        self.playwright = None
        self.browser = None
        self.context = None
        self.page = None

    # --------------------------------------------------
    # Public API
    # --------------------------------------------------

    def login(self):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        self.loop.run_until_complete(self._login())

    def get_invoice_list(self) -> list[str]:
        return self.loop.run_until_complete(self._get_documents())

    def download_invoice(self, invoice_identifier: str) -> bytes | None:
        return self.loop.run_until_complete(
            self._download_document(invoice_identifier)
        )

    def close(self):
        if self.browser:
            self.loop.run_until_complete(self.browser.close())
        if self.playwright:
            self.loop.run_until_complete(self.playwright.stop())
        if self.loop:
            self.loop.close()

    # --------------------------------------------------
    # Internal async logic
    # --------------------------------------------------

    async def _accept_cookies_if_present(self):
        try:
            consent_button = self.page.locator(
                "button[data-testid='uc-accept-all-button']"
            )

            if await consent_button.is_visible(timeout=5000):
                print("[santander] Accepting cookie banner...")
                await consent_button.click()
                await self.page.wait_for_timeout(2000)
        except:
            pass

    async def _login(self):
        print("[santander] Starting browser...")

        self.playwright = await async_playwright().start()
        self.browser = await self.playwright.chromium.launch(
            headless=True,
            args=["--disable-blink-features=AutomationControlled"]
        )

        if self.storage_file.exists():
            print("[santander] Using saved session.")
            self.context = await self.browser.new_context(
                storage_state=str(self.storage_file),
                accept_downloads=True,
            )
        else:
            print("[santander] No session found. Fresh login required.")
            self.context = await self.browser.new_context(
                accept_downloads=True
            )

        self.page = await self.context.new_page()

        await self.page.goto(self.login_url)
        await self.page.wait_for_load_state("networkidle")

        print("[santander] After initial load URL:", self.page.url)

        # Cookie Banner behandeln
        await self._accept_cookies_if_present()

        login_form_visible = await self.page.locator("#alias").is_visible()

        if login_form_visible:
            print("[santander] Performing login...")

            await self.page.fill("#alias", self.username)
            await self.page.fill("#password2", self.password)
            await self.page.get_by_role("button", name="Einloggen").click()

            # OAuth / 2FA Redirect-Kette sauber abwarten
            try:
                await self.page.wait_for_url(
                    lambda url: "/olb/" in url and "login" not in url,
                    timeout=120000  # genug Zeit für SMART_SIGN
                )
            except:
                raise RuntimeError("Login failed (redirect to /olb/ did not complete).")

            print("[santander] Final URL after login:", self.page.url)

            # Session speichern
            await self.context.storage_state(path=str(self.storage_file))
            print("[santander] Login successful. Session updated.")

        else:
            print("[santander] Session already valid.")

    async def _get_documents(self) -> list[str]:
        print("[santander] Navigating to postbox...")

        if await self.page.locator("#alias").is_visible():
            raise RuntimeError("Still on login page — login not completed.")

        await self.page.wait_for_load_state("networkidle")

        print("[santander] Initial URL:", self.page.url)

        await self.page.evaluate(
            "window.location.hash = '#/communications/postbox'"
        )

        try:
            await self.page.wait_for_selector(
                "p[class*='postboxItem__title']",
                timeout=20000
            )
        except:
            print("[santander] No postbox items appeared.")
            return []

        print("[santander] Final URL:", self.page.url)

        items = self.page.locator("div[class^='postboxItem__wrapper']")
        count = await items.count()

        print(f"[santander] Found {count} postbox items")

        documents = []

        for i in range(count):
            item = items.nth(i)

            title = await item.locator(
                "p[class*='postboxItem__title']"
            ).inner_text()

            title = title.strip().replace("\n", " ")
            identifier = f"{i}__{title}"

            print(f"[santander] Found item: {identifier}")
            documents.append(identifier)

        return documents

    async def _download_document(self, doc_identifier: str) -> bytes | None:
        print(f"[santander] Downloading {doc_identifier}...")

        try:
            index, _ = doc_identifier.split("__", 1)
            index = int(index)

            items = self.page.locator("div[class^='postboxItem__wrapper']")
            item = items.nth(index)

            download_button = item.locator(
                "div[class*='postboxItem__downloadIcon'] button"
            )

            async with self.page.expect_download(timeout=30000) as download_info:
                await download_button.click()

            download = await download_info.value

            temp_path = self.output_dir / download.suggested_filename
            await download.save_as(str(temp_path))

            print(f"[santander] Saved: {temp_path}")

            return temp_path.read_bytes()

        except Exception as e:
            print(f"[santander] Download failed: {e}")
            return None