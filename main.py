#! /usr/bin/python3

import os
import requests
from pathlib import Path
from dotenv import load_dotenv

from providers.selfhost import SelfhostProvider
from providers.santander import SantanderProvider
from state import StateManager

load_dotenv()

TARGET = os.getenv("INVOICE_TARGET", "file")

# -------------------------
# Target: File
# -------------------------

def save_to_file(provider, invoice_number, content):
    filename = provider.output_dir / f"{provider.name}_{invoice_number}.pdf"

    try:
        with open(filename, "wb") as f:
            f.write(content)

        print(f"[{provider.name}] Saved to {filename}")
        return True

    except FileNotFoundError:
        print(f"[{provider.name}] ERROR: Output directory does not exist: {provider.output_dir}")
        return False

    except PermissionError:
        print(f"[{provider.name}] ERROR: No write permission for: {provider.output_dir}")
        return False

    except Exception as e:
        print(f"[{provider.name}] ERROR while saving file: {e}")
        return False

# -------------------------
# Target: Paperless
# -------------------------

def upload_to_paperless(provider, invoice_number, content):
    paperless_url = os.getenv("PAPERLESS_URL")
    paperless_token = os.getenv("PAPERLESS_TOKEN")

    if not paperless_url or not paperless_token:
        print("[paperless] ERROR: PAPERLESS_URL or PAPERLESS_TOKEN not set")
        return False

    headers = {
        "Authorization": f"Token {paperless_token}"
    }

    files = {
        "document": (
            f"{provider.name}_{invoice_number}.pdf",
            content,
            "application/pdf",
        )
    }

    try:
        r = requests.post(
            f"{paperless_url}/api/documents/post_document/",
            headers=headers,
            files=files,
        )

        if r.status_code == 200:
            print(f"[{provider.name}] Uploaded to Paperless")
            return True
        else:
            print(f"[{provider.name}] Paperless upload failed: {r.text}")
            return False

    except Exception as e:
        print(f"[{provider.name}] ERROR uploading to Paperless: {e}")
        return False

# -------------------------
# Core Runner
# -------------------------

def run_provider(provider):
    state_manager = StateManager(provider.name)
    state = state_manager.load()

    downloaded = set(state.get("downloaded_invoices", []))

    provider.login()
    invoices = provider.get_invoice_list()

    new_invoices = [i for i in invoices if i not in downloaded]

    if not new_invoices:
        print(f"[{provider.name}] No new invoices.")
        if hasattr(provider, "close"):
            provider.close()
        return

    print(f"[{provider.name}] New invoices: {new_invoices}")

    for invoice in new_invoices:
        content = provider.download_invoice(invoice)

        if not content:
            continue

        if TARGET == "file":
            success = save_to_file(provider, invoice, content)

        elif TARGET == "paperless":
            success = upload_to_paperless(provider, invoice, content)

        else:
            print(f"Unknown INVOICE_TARGET: {TARGET}")
            break

        if success:
            downloaded.add(invoice)

    state["downloaded_invoices"] = sorted(downloaded)
    state_manager.save(state)

    if hasattr(provider, "close"):
        provider.close()

    print(f"[{provider.name}] Saved download state.")

def main():
    providers = [
        SelfhostProvider(),
        SantanderProvider(),
    ]

    for provider in providers:
        run_provider(provider)


if __name__ == "__main__":
    main()
