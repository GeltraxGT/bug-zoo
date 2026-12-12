import unittest

from module import chunk_text


class TestChunkerMidWord(unittest.TestCase):
    def test_no_word_is_split(self):
        text = "the quick brown fox jumps"
        chunks = chunk_text(text, 10)
        self.assertEqual(" ".join(chunks), text)

    def test_chunks_fit_size_and_keep_all_words_in_order(self):
        text = "alpha beta gamma delta epsilon"
        chunks = chunk_text(text, 12)
        for chunk in chunks:
            self.assertLessEqual(len(chunk), 12)
        self.assertEqual(" ".join(chunks).split(), text.split())

    def test_empty_text_gives_no_chunks(self):
        self.assertEqual(chunk_text("", 10), [])


if __name__ == "__main__":
    unittest.main()
