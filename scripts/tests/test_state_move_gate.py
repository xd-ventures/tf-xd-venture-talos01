# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from state_move_gate import check_moves, declared_moves


def plan():
    return {"resource_changes": [{"mode": "managed", "address": target, "previous_address": source,
                                  "change": {"actions": ["no-op"]}} for source, target in declared_moves()]}


class TestProductionMoves(unittest.TestCase):
    def test_exact_address_pairs(self):
        with redirect_stdout(StringIO()) as result:
            check_moves(plan())
        self.assertIn("Verified 11 moves", result.getvalue())

    def test_missing_or_unexpected_move(self):
        missing = plan()
        missing["resource_changes"].pop()
        wrong = plan()
        wrong["resource_changes"][0]["previous_address"] = "module.talos.unexpected"
        for invalid in [missing, wrong]:
            with self.assertRaises(ValueError):
                check_moves(invalid)

    def test_provider_actions_and_output_changes(self):
        for change in [{"actions": ["create", "delete"]}, {"actions": ["no-op"], "importing": {"id": "example"}}]:
            invalid = plan()
            invalid["resource_changes"][0]["change"] = change
            with self.assertRaises(ValueError):
                check_moves(invalid)
        invalid = plan()
        invalid["output_changes"] = {"cluster_health_status": {"actions": ["update"]}}
        with self.assertRaises(ValueError):
            check_moves(invalid)
