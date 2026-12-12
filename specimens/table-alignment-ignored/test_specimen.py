import unittest

from module import format_table


class TestTableAlignmentIgnored(unittest.TestCase):
    def test_left_center_right_markers(self):
        table = format_table(
            ["Name", "Score", "Note"],
            [["x", "9", "y"]],
            alignments=["left", "center", "right"],
        )
        self.assertEqual(
            table.splitlines()[1], "| :--- | :---: | ---: |"
        )

    def test_default_alignment_is_left(self):
        table = format_table(["A", "B"], [["1", "2"]])
        self.assertEqual(table.splitlines()[1], "| :--- | :--- |")

    def test_header_and_rows_preserved(self):
        table = format_table(
            ["Name", "Score"],
            [["x", "9"]],
            alignments=["right", "center"],
        )
        lines = table.splitlines()
        self.assertEqual(lines[0], "| Name | Score |")
        self.assertEqual(lines[2], "| x | 9 |")


if __name__ == "__main__":
    unittest.main()
