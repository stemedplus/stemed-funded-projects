import unittest

from stemed_projects import plain_list


class PlainListTests(unittest.TestCase):
    def test_fills_the_empty_list_once(self):
        page = '<ol id="list" class="list"></ol><ol id="list"></ol>'
        out = plain_list.fill(page, [{"title": "A & B", "url": "https://x.org/?a=1&b=2", "sponsor": "NSF", "deadline": "2027-01-15"},
                                     {"name": "C"}, {"title": ""}])
        self.assertTrue(out.startswith('<ol id="list" class="list"><li><a href="https://x.org/?a=1&amp;b=2">A &amp; B</a> · NSF · Deadline 2027-01-15</li><li>C</li></ol>'))
        self.assertTrue(out.endswith('<ol id="list"></ol>'))

    def test_page_without_a_list_is_unchanged(self):
        self.assertEqual(plain_list.fill("<main></main>", [{"title": "A"}]), "<main></main>")
