#! /usr/bin/python3

import json
from pathlib import Path


class StateManager:
    def __init__(self, provider_name):
        self.state_dir = Path("state")
        self.state_dir.mkdir(exist_ok=True)

        self.state_file = self.state_dir / f"{provider_name}_downloads.json"

    def load(self):
        if not self.state_file.exists():
            return {"downloaded_invoices": []}

        try:
            with open(self.state_file, "r") as f:
                return json.load(f)
        except:
            return {"downloaded_invoices": []}

    def save(self, state):
        with open(self.state_file, "w") as f:
            json.dump(state, f, indent=2)
