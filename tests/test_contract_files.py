"""The class contract files are kept byte-identical to the upstream standard."""
import hashlib
import os
import re
import unittest

CONTRACT_DIR = os.path.join(os.path.dirname(__file__), "..", "contract")


def recorded_checksums():
    with open(os.path.join(CONTRACT_DIR, "SOURCE.md"), encoding="utf-8") as f:
        return dict(re.findall(r"\|\s*`([^`]+)`\s*\|\s*`([0-9a-f]{64})`\s*\|", f.read()))


class ContractFilesTest(unittest.TestCase):
    def test_every_contract_file_matches_its_recorded_checksum(self):
        recorded = recorded_checksums()
        self.assertEqual(
            sorted(recorded),
            ["CONTRACT.md", "elevator-contract.schema.json", "example.config.json"],
        )
        for name, expected in recorded.items():
            with open(os.path.join(CONTRACT_DIR, name), "rb") as f:
                self.assertEqual(hashlib.sha256(f.read()).hexdigest(), expected, name)


if __name__ == "__main__":
    unittest.main()
