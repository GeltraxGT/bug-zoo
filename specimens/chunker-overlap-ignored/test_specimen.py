import unittest

from module import chunk_text


class TestChunkerOverlapIgnored(unittest.TestCase):
    def test_overlap_is_honoured(self):
        self.assertEqual(
            chunk_text("abcdefghij", 4, 1),
            ["abcd", "defg", "ghij", "j"],
        )

    def test_larger_overlap(self):
        self.assertEqual(
            chunk_text("abcdefghij", 5, 2),
            ["abcde", "defgh", "ghij", "j"],
        )

    def test_zero_overlap_unchanged(self):
        self.assertEqual(
            chunk_text("abcdefghij", 4, 0), ["abcd", "efgh", "ij"]
        )
        self.assertEqual(
            chunk_text("abcdefghij", 4), ["abcd", "efgh", "ij"]
        )


if __name__ == "__main__":
    unittest.main()
