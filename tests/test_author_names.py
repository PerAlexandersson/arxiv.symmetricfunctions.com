import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
os.environ.setdefault('DB_PASSWORD', 'test-password')
os.environ.setdefault('FLASK_SECRET_KEY', 'test-secret-key')
os.environ.setdefault('ADMIN_PASSWORD', 'test-admin-password')
os.environ.setdefault('FETCH_SECRET', 'test-fetch-secret')

from utils import clean_author_name, slugify


class CleanAuthorNameTests(unittest.TestCase):
    def test_braces_left_by_arxiv(self):
        # arXiv 2612.15027 lists the author as "Paul M{ü}cksch".
        self.assertEqual(clean_author_name('Paul M{ü}cksch'), 'Paul Mücksch')
        self.assertEqual(slugify(clean_author_name('Paul M{ü}cksch')), 'paul-mucksch')

    def test_tex_accents(self):
        cases = {
            'Paul M{\\"u}cksch': 'Paul Mücksch',
            'Paul M\\"{u}cksch': 'Paul Mücksch',
            'Paul M\\"ucksch': 'Paul Mücksch',
            'Erd{\\H{o}}s': 'Erdős',
            '\\v{S}koda': 'Škoda',
            'Fran\\c cois': 'François',
            "Mar\\'{\\i}a": 'María',
            'Nguy\\~{\\^e}n': 'Nguyễn',
        }
        for raw, want in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(clean_author_name(raw), want)

    def test_tex_letters(self):
        self.assertEqual(clean_author_name('J{\\o}rgen'), 'Jørgen')
        self.assertEqual(clean_author_name('\\L{}ukasz'), 'Łukasz')
        self.assertEqual(clean_author_name('\\AA{}str\\"om'), 'Åström')

    def test_verified_arxiv_metadata_corrections(self):
        cases = {
            r"Â\' Sopena": 'Eric Sopena',
            r"J\''{u}rgen Kritschgau": 'Jürgen Kritschgau',
            r"Octavio A. Agust\'ın Aquino": 'Octavio A. Agustín-Aquino',
            r"Octavio A. Agust\'{\i}n Aquino": 'Octavio A. Agustín-Aquino',
        }
        for raw, want in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(clean_author_name(raw), want)
                self.assertEqual(clean_author_name(want), want)

    def test_plain_names_unchanged(self):
        for name in ('Per Alexandersson', 'Jean-Yves Thibon', "O'Neill", 'Ana Ruiz'):
            with self.subTest(name=name):
                self.assertEqual(clean_author_name(name), name)


if __name__ == '__main__':
    unittest.main()
