import unittest

from module import format_row, format_table


class TestMarkdownPipeBreaksTable(unittest.TestCase):
    def test_pipe_in_cell_is_escaped(self):
        self.assertEqual(
            format_row(["a|b", "c"]), "| a\\|b | c |"
        )

    def test_pipe_in_table_cell_is_escaped(self):
        table = format_table(["Name", "Note"], [["x", "left|right"]])
        self.assertIn("| x | left\\|right |", table.splitlines())

    def test_normal_rows_unchanged(self):
        self.assertEqual(format_row(["a", "b"]), "| a | b |")
        table = format_table(["A", "B"], [["1", "2"]])
        self.assertEqual(
            table.splitlines(),
            ["| A | B |", "| --- | --- |", "| 1 | 2 |"],
        )


if __name__ == "__main__":
    unittest.main()
