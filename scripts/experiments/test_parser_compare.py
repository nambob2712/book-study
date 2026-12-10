"""Focused checks for the comparison's page and citation invariants."""

from pathlib import Path
import socket
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import parser_compare as comparison


class ParserComparisonTests(unittest.TestCase):
    def test_coverage_flags_text_assigned_to_another_physical_page(self) -> None:
        first = "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu"
        second = "one two three four five six seven eight nine ten eleven twelve"
        with (
            patch.object(comparison, "text_layer", return_value=[first, second]),
            patch.object(comparison, "load_pages", return_value={"pages": [second, second]}),
        ):
            result = comparison.coverage("think", "docling")
        self.assertEqual(result["pages_missing_over_10_percent"], 1)
        self.assertEqual(result["pages_with_foreign_text"], 1)
        self.assertEqual(result["foreign_text_pages"][0]["source_page"], 2)

    def test_quote_matching_removes_markdown_emphasis_without_erasing_code(self) -> None:
        self.assertTrue(
            comparison.quote_match("The **variable** stores the value.", "The variable stores the value.")
        )
        self.assertTrue(
            comparison.quote_match("The expression x ** 2 squares x.", "The expression x ** 2 squares x.")
        )
        self.assertTrue(
            comparison.quote_match(
                "** Leading text in a layout fragment.", "Leading text in a layout fragment."
            )
        )
        self.assertFalse(
            comparison.quote_match("An unrelated sentence about loops.", "The variable stores the value.")
        )

    def test_code_line_occurrences_are_not_reused(self) -> None:
        reference = ["    print(value)\n" * 3 for _ in range(40)]
        output = ["    print(value)\n" for _ in range(40)]
        with (
            patch.object(comparison, "text_layer", return_value=reference),
            patch.object(comparison, "load_pages", return_value={"pages": output}),
        ):
            result = comparison.code_quality("think", "docling")
        self.assertEqual(result["standalone_lines"], 40)
        self.assertEqual(result["missing_or_rewritten_lines"], 80)
        self.assertEqual(result["indentation_survived"], 40)

    def test_code_sample_is_fixed_and_spread_across_the_book(self) -> None:
        sample = comparison.fixed_sample(list(range(1, 101)), 40)
        self.assertEqual(len(sample), len(set(sample)))
        self.assertLess(sample[0], 5)
        self.assertGreater(sample[-1], 95)

    def test_offline_guard_blocks_connect_ex_and_udp(self) -> None:
        original = socket.socket.connect_ex
        with comparison.offline():
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as stream:
                with self.assertRaises(RuntimeError):
                    stream.connect_ex(("127.0.0.1", 1))
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as datagram:
                with self.assertRaises(RuntimeError):
                    datagram.sendto(b"probe", ("127.0.0.1", 1))
        self.assertIs(socket.socket.connect_ex, original)


if __name__ == "__main__":
    unittest.main()
