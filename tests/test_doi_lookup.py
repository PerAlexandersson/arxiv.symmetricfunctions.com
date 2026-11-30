import contextlib
import io
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

import doi_lookup as doi_lookup_module
from doi_lookup import (
    filter_rejected_doi_items,
    get_papers_needing_doi,
    query_crossref,
    score_match,
)
from title_matching import (
    author_coverage_similarity,
    author_last_name,
    author_similarity,
    normalize_author_name,
    normalize_title,
    score_title_author_match,
    summarize_author_list_for_display,
    title_similarity,
)


class AutoApprovalTests(unittest.TestCase):
    def test_extended_abstract_exact_match_is_staged_for_review(self):
        cursor = mock.Mock()
        connection = mock.Mock()
        connection.cursor.return_value = cursor
        paper = dict(id=7, arxiv_id='2401.00007', title='A title',
                     published_date='2024-01-02', comment='Extended abstract, FPSAC 2024')
        record = dict(DOI='10.1234/a', title=['A title'], type='journal-article',
                      author=[{'given': 'Jane', 'family': 'Doe'}],
                      **{'container-title': ['Journal'], 'issued': {'date-parts': [[2024]]}})
        with mock.patch.object(doi_lookup_module.pymysql, 'connect', return_value=connection), \
             mock.patch.object(doi_lookup_module, 'get_papers_needing_doi', return_value=[paper]), \
             mock.patch.object(doi_lookup_module, 'get_paper_authors', return_value=['Jane Doe']), \
             mock.patch.object(doi_lookup_module, 'get_rejected_dois', return_value=set()), \
             mock.patch.object(doi_lookup_module, 'query_crossref', return_value=[record]), \
             mock.patch.object(doi_lookup_module, '_mark_index_cache_dirty_after_doi_changes'), \
             mock.patch.object(doi_lookup_module.time, 'sleep'), \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(doi_lookup_module.main(['--batch', '1', '--auto-approve', '.93']), 0)
        statements = cursor.execute.call_args_list
        self.assertFalse(any("doi_status='auto'" in call.args[0] for call in statements))
        insert = next(call for call in statements if 'INSERT INTO doi_candidates' in call.args[0])
        self.assertEqual(insert.args[1][2], 1)

    def test_tied_candidates_are_staged_even_with_a_lower_threshold(self):
        cursor = mock.Mock()
        connection = mock.Mock()
        connection.cursor.return_value = cursor
        paper = dict(id=7, arxiv_id='2401.00007', title='A title', published_date='2024-01-02')
        records = [dict(DOI=doi, title=['A title'],
                        author=[{'given': 'Jane', 'family': 'Doe'}],
                        **{'container-title': ['Journal'], 'issued': {'date-parts': [[2024]]}})
                   for doi in ('10.1234/a', '10.1234/b')]
        with mock.patch.object(doi_lookup_module.pymysql, 'connect', return_value=connection), \
             mock.patch.object(doi_lookup_module, 'get_papers_needing_doi', return_value=[paper]), \
             mock.patch.object(doi_lookup_module, 'get_paper_authors', return_value=['Jane Doe']), \
             mock.patch.object(doi_lookup_module, 'get_rejected_dois', return_value=set()), \
             mock.patch.object(doi_lookup_module, 'query_crossref', return_value=records), \
             mock.patch.object(doi_lookup_module, '_mark_index_cache_dirty_after_doi_changes'), \
             mock.patch.object(doi_lookup_module.time, 'sleep'), \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(doi_lookup_module.main(['--batch', '1', '--auto-approve', '.85']), 0)
        statements = cursor.execute.call_args_list
        self.assertFalse(any("doi_status='auto'" in call.args[0] for call in statements))
        insert = next(call for call in statements if 'INSERT INTO doi_candidates' in call.args[0])
        self.assertEqual(insert.args[1][2], .92)

    def test_threshold_boundary_and_existing_assignments(self):
        for confidence, current, conflict, candidate_state, expected in [
            (.929, {'doi': None, 'doi_status': None}, None, None, False),
            (.93, {'doi': None, 'doi_status': None}, None, None, True),
            (.94, {'doi': None, 'doi_status': None}, None, None, True),
            (.99, {'doi': None, 'doi_status': None}, {'id': 99}, None, False),
            (.99, {'doi': '10.1234/other', 'doi_status': 'verified'}, None, None, False),
            (.99, {'doi': None, 'doi_status': 'skipped'}, None, None, False),
            (.99, {'doi': None, 'doi_status': None}, None, {'status': 'rejected'}, False),
        ]:
            with self.subTest(confidence=confidence, current=current, conflict=conflict):
                cursor = mock.Mock()
                cursor.fetchone.side_effect = [current, conflict, candidate_state]
                connection = mock.Mock()
                connection.cursor.return_value = cursor
                paper = dict(id=7, arxiv_id='2401.00007', title='A title', published_date='2024-01-02')
                with mock.patch.object(doi_lookup_module.pymysql, 'connect', return_value=connection), \
                     mock.patch.object(doi_lookup_module, 'get_papers_needing_doi', return_value=[paper]), \
                     mock.patch.object(doi_lookup_module, 'get_paper_authors', return_value=['Jane Doe']), \
                     mock.patch.object(doi_lookup_module, 'get_rejected_dois', return_value=set()), \
                     mock.patch.object(doi_lookup_module, 'query_crossref', return_value=[{'DOI':'10.1234/test', 'author': [{'family':'Doe','given':'Jane'}]}]), \
                     mock.patch.object(doi_lookup_module, 'score_match', return_value=(confidence, 'A title', 2024)), \
                     mock.patch.object(doi_lookup_module, '_mark_index_cache_dirty_after_doi_changes'), \
                     mock.patch.object(doi_lookup_module.time, 'sleep',
                                       side_effect=lambda _: connection.commit.assert_called()), \
                     contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(doi_lookup_module.main(['--batch', '1', '--auto-approve', '.93']), 0)
                queries = [call.args[0] for call in cursor.execute.call_args_list]
                self.assertEqual(any("doi_status='auto'" in sql for sql in queries), expected)
                self.assertTrue(any('INSERT INTO doi_candidates' in sql for sql in queries))


class NormalizeTests(unittest.TestCase):
    def test_styled_latin_and_greek_survive_compatibility_normalization(self):
        for styled, plain in [('𝑀', 'M'), ('𝐌', 'M'), ('ℳ', 'M'), ('Ｍ', 'M'),
                              ('𝚴', 'nu'), ('𝛎', 'nu'), ('𝚷', 'pi')]:
            with self.subTest(styled=styled):
                self.assertEqual(normalize_title(styled), normalize_title(plain))
        title = 'Enumeration of three quadrant walks with small steps and walks on other M-quadrant cones'
        self.assertEqual(title_similarity(title, title.replace('M-quadrant', '𝑀-quadrant')), 1)
        self.assertNotEqual(normalize_title('𝑀-quadrant'), normalize_title('N-quadrant'))
        self.assertEqual(normalize_title('𝛎 <math><mi>ν</mi></math>'), 'nu')

    def test_crossref_unicode_mathml_matches_arxiv_nu_title(self):
        arxiv = 'Super Stable Tensegrities and the Colin de Verdière Number $ν$'
        crossref = ('Super stable tensegrities and the Colin de Verdière number ν '
                    '&lt;math xmlns="http://www.w3.org/1998/Math/MathML" '
                    'altimg="urn:x-wiley:03649024:media:jgt23188"&gt;'
                    r'&lt;mrow&gt;&lt;mi&gt;\unicode{x003BD}&lt;/mi&gt;&lt;/mrow&gt;'
                    '&lt;/math&gt;')
        self.assertEqual(normalize_title(arxiv), normalize_title(crossref))
        self.assertEqual(title_similarity(arxiv, crossref), 1.0)
        self.assertEqual(author_similarity(['Ryoshun Oba', 'Shin-ichi Tanigawa'],
                                          ['Oba, Ryoshun', 'Tanigawa, Shin‐ichi']), 1.0)

    def test_unicode_escapes_decode_without_erasing_distinct_math(self):
        for escaped in (r'\unicode{x003BD}', r'\unicode{X03BD}', r'\unicode{957}'):
            with self.subTest(escaped=escaped):
                self.assertEqual(normalize_title(escaped), 'nu')
                self.assertEqual(normalize_title('<m:math><m:mi>' + escaped +
                                                 '</m:mi></m:math>'), 'nu')
        self.assertEqual(normalize_title('ν <math><mi>λ</mi></math>'), 'nu lambda')
        self.assertEqual(normalize_title('<math><mi>ν</mi><mi>ν</mi></math>'), 'nu nu')
        self.assertEqual(normalize_title('ν ν'), 'nu nu')
        self.assertEqual(normalize_title('x003bd'), 'x003bd')
        for invalid in (r'\unicode{x110000}', r'\unicode{xD800}', r'\unicode{x0000}'):
            self.assertTrue(normalize_title(invalid))

    def test_doi_queue_uses_explicit_priority_bands(self):
        cursor = mock.Mock()
        cursor.fetchall.return_value = []

        self.assertEqual([], get_papers_needing_doi(cursor, 250, 180))

        sql, params = cursor.execute.call_args.args
        self.assertIn("TRIM(p.journal_ref) <> '' THEN 0", sql)
        self.assertIn('INTERVAL 730 DAY', sql)
        self.assertIn('ORDER BY queue_priority', sql)
        self.assertIn('p.doi_checked_at ASC', sql)
        self.assertEqual([180, 180, 250], params)

    def test_rejected_doi_candidates_are_not_reconsidered(self):
        items = [
            {'DOI': '10.1000/Rejected'},
            {'DOI': '10.1000/alternative'},
        ]
        self.assertEqual(
            [{'DOI': '10.1000/alternative'}],
            filter_rejected_doi_items(items, {' 10.1000/rejected '}),
        )

    def test_crossref_failure_is_distinct_from_successful_empty_result(self):
        response = mock.Mock()
        response.raise_for_status.side_effect = RuntimeError('429 Too Many Requests')
        with mock.patch.object(doi_lookup_module.requests, 'get',
                               return_value=response), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertIsNone(query_crossref('A title', 'Author'))

        response.raise_for_status.side_effect = None
        response.json.return_value = {'message': {'items': []}}
        with mock.patch.object(doi_lookup_module.requests, 'get',
                               return_value=response):
            self.assertEqual([], query_crossref('A title', 'Author'))

    def test_batch_crossref_retries_using_retry_after_and_polite_contact(self):
        limited = mock.Mock(status_code=429, headers={'Retry-After': '12'})
        success = mock.Mock(status_code=200)
        success.json.return_value = {'message': {'items': [{'DOI': '10.1234/example'}]}}
        with mock.patch.object(doi_lookup_module.requests, 'get',
                               side_effect=[limited, success]) as get, \
                mock.patch.object(doi_lookup_module.time, 'sleep') as sleep, \
                contextlib.redirect_stderr(io.StringIO()):
            items = query_crossref('A title', 'Author', retry_rate_limit=True)

        self.assertEqual([{'DOI': '10.1234/example'}], items)
        sleep.assert_called_once_with(12)
        self.assertEqual(2, get.call_count)
        self.assertEqual(doi_lookup_module.CROSSREF_CONTACT,
                         get.call_args.kwargs['params']['mailto'])

    def test_batch_crossref_defers_long_retry_after(self):
        limited = mock.Mock(status_code=429, headers={'Retry-After': '120'})
        with mock.patch.object(doi_lookup_module.requests, 'get',
                               return_value=limited) as get, \
                mock.patch.object(doi_lookup_module.time, 'sleep') as sleep:
            with self.assertRaises(doi_lookup_module.CrossrefRateLimited):
                query_crossref('A title', 'Author', retry_rate_limit=True)

        self.assertEqual(1, get.call_count)
        sleep.assert_not_called()

    def test_persistent_rate_limit_defers_rest_of_batch_without_marking_checked(self):
        cursor = mock.Mock()
        connection = mock.Mock()
        connection.cursor.return_value = cursor
        paper = {'id': 7, 'arxiv_id': '2401.00007v1', 'title': 'First paper',
                 'published_date': '2024-01-02'}
        another_paper = dict(paper, id=8, title='Second paper')
        limited = mock.Mock(status_code=429, headers={})
        with mock.patch.object(doi_lookup_module.pymysql, 'connect',
                               return_value=connection), \
                mock.patch.object(doi_lookup_module, 'get_papers_needing_doi',
                                  return_value=[paper, another_paper]), \
                mock.patch.object(doi_lookup_module, 'get_paper_authors',
                                  return_value=[]), \
                mock.patch.object(doi_lookup_module.requests, 'get',
                                  return_value=limited) as get, \
                mock.patch.object(doi_lookup_module.time, 'sleep') as sleep, \
                contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(1, doi_lookup_module.main(['--batch', '2']))

        self.assertEqual(['First paper', 'First paper'], [
            call.kwargs['params']['query.bibliographic'] for call in get.call_args_list
        ])
        sleep.assert_called_once_with(doi_lookup_module.CROSSREF_BACKOFF)
        cursor.execute.assert_not_called()
        connection.close.assert_called_once()

    def test_failed_crossref_request_leaves_paper_eligible(self):
        cursor = mock.Mock()
        connection = mock.Mock()
        connection.cursor.return_value = cursor
        paper = {
            'id': 7,
            'arxiv_id': '2401.00007v1',
            'title': 'Retry this paper',
            'published_date': '2024-01-02',
        }
        with mock.patch.object(doi_lookup_module.pymysql, 'connect',
                               return_value=connection), \
                mock.patch.object(doi_lookup_module, 'get_papers_needing_doi',
                                  return_value=[paper]), \
                mock.patch.object(doi_lookup_module, 'get_paper_authors',
                                  return_value=['Ada Lovelace']), \
                mock.patch.object(doi_lookup_module, 'query_crossref',
                                  return_value=None), \
                mock.patch.object(doi_lookup_module.time, 'sleep'), \
                contextlib.redirect_stdout(io.StringIO()):
            exit_code = doi_lookup_module.main(['--batch', '1'])

        executed_sql = [call.args[0] for call in cursor.execute.call_args_list]
        self.assertEqual(1, exit_code)
        self.assertFalse(any('doi_checked_at = NOW()' in sql for sql in executed_sql))

    def test_successful_empty_crossref_result_marks_paper_checked(self):
        cursor = mock.Mock()
        connection = mock.Mock()
        connection.cursor.return_value = cursor
        paper = {
            'id': 8,
            'arxiv_id': '2401.00008v1',
            'title': 'No published match yet',
            'published_date': '2024-01-03',
        }
        with mock.patch.object(doi_lookup_module.pymysql, 'connect',
                               return_value=connection), \
                mock.patch.object(doi_lookup_module, 'get_papers_needing_doi',
                                  return_value=[paper]), \
                mock.patch.object(doi_lookup_module, 'get_paper_authors',
                                  return_value=['Ada Lovelace']), \
                mock.patch.object(doi_lookup_module, 'get_rejected_dois',
                                  return_value=set()), \
                mock.patch.object(doi_lookup_module, 'query_crossref',
                                  return_value=[]), \
                mock.patch.object(doi_lookup_module.time, 'sleep'), \
                contextlib.redirect_stdout(io.StringIO()):
            exit_code = doi_lookup_module.main(['--batch', '1'])

        executed_sql = [call.args[0] for call in cursor.execute.call_args_list]
        self.assertEqual(0, exit_code)
        self.assertTrue(any('doi_checked_at = NOW()' in sql for sql in executed_sql))

    def test_tex_math_and_unicode_titles_normalize_together(self):
        tex_title = r"Phase transitions for the minimizers of the $p^{th}$ frame potentials in $\mathbb{R}^2$"
        unicode_title = "Phase Transitions for the Minimizers of the p-Frame Potentials in R^2"
        self.assertEqual(normalize_title(tex_title), normalize_title(unicode_title))

    def test_mathml_and_html_fragments_preserve_inner_text(self):
        html_title = (
            "Counting <math><mi>&lambda;</mi><mo>-</mo><mi>partitions</mi></math> "
            "in <em>Young</em> diagrams"
        )
        plain_title = "Counting lambda partitions in Young diagrams"
        self.assertEqual(normalize_title(html_title), normalize_title(plain_title))

    def test_dash_variants_normalize(self):
        ascii_dash = "e-positivity of chromatic symmetric functions"
        unicode_dash = "e—positivity of chromatic symmetric functions"
        double_dash = "e--positivity of chromatic symmetric functions"
        normalized = normalize_title(ascii_dash)
        self.assertEqual(normalized, normalize_title(unicode_dash))
        self.assertEqual(normalized, normalize_title(double_dash))

    def test_casefold_handles_capitalization(self):
        self.assertEqual(
            normalize_title("Schur Positivity in Macdonald Theory"),
            normalize_title("schur positivity in macdonald theory"),
        )

    def test_british_and_american_spellings_normalize_together(self):
        self.assertEqual(
            normalize_title("coloured graph labelling"),
            normalize_title("colored graph labeling"),
        )

    def test_author_normalization_handles_accents_and_suffixes(self):
        self.assertEqual(
            normalize_author_name("Dvořák-Smith, Jr."),
            normalize_author_name("Dvorak Smith Jr"),
        )
        self.assertEqual("dvorak smith", author_last_name("Dvořák-Smith, Jr."))
        self.assertEqual("ben av", author_last_name("Radel Ben Av"))
        self.assertEqual("cameron", author_last_name("Ben Cameron"))
        self.assertEqual("vu", author_last_name("Van Vu"))
        self.assertEqual("han", author_last_name("Bin Han"))

    def test_author_display_summary_normalizes_name_order(self):
        summary, full_list = summarize_author_list_for_display(
            "Doe, Jane; Ben Av, Radel; Dvořák-Smith, Alice; Jones, Pat"
        )
        self.assertEqual(
            "jane doe, radel ben av, alice dvořák-smith et al.",
            summary,
        )
        self.assertEqual(
            "jane doe, radel ben av, alice dvořák-smith, pat jones",
            full_list,
        )

    def test_title_similarity_treats_spacing_only_differences_as_exact(self):
        self.assertEqual(
            1.0,
            title_similarity("Macdonald polynomial", "MacdonaldPolynomial"),
        )

    def test_exact_titles_allow_compacted_author_surnames(self):
        self.assertEqual(
            1.0,
            score_title_author_match(
                "Total Thue colourings of graphs",
                ["Erika Škrabuláková"],
                "Total Thue colourings of graphs",
                ["Škrabul’áková, Erika"],
            ),
        )

    def test_exact_titles_deduct_for_subset_author_lists(self):
        self.assertEqual(
            1.0 - .20 / 3,
            score_title_author_match(
                "Connectivity for Kite-Linked Graphs",
                ["Runrun Liu", "Martin Rolek", "D. Christopher Stephens"],
                "Connectivity for Kite-Linked Graphs",
                ["Liu, Runrun", "Rolek, Martin"],
            ),
        )

    def test_author_similarity_handles_reordered_multiword_names(self):
        examples = [
            ("Jesse Campion Loth", "Campion Loth, Jesse"),
            ("Nguyen Thi Thanh Tam", "Thi Thanh Tam, Nguyen"),
            ("Zhai Mingqing", "Zhai, Mingqing"),
        ]
        for arxiv_name, crossref_name in examples:
            with self.subTest(arxiv_name=arxiv_name):
                self.assertEqual(
                    1.0,
                    author_similarity([arxiv_name], [crossref_name]),
                )

    def test_author_similarity_allows_one_added_name_part(self):
        self.assertGreaterEqual(
            author_similarity(
                ["Cetin Hakimoglu-Brown"],
                ["Hakimoglu, Cetin"],
            ),
            2 / 3,
        )

    def test_author_similarity_matches_initials_to_full_given_names(self):
        self.assertEqual(
            1.0,
            author_similarity(["Ahmet Batal"], ["Batal, A."]),
        )

    def test_author_similarity_allows_extra_middle_initials(self):
        self.assertEqual(
            1.0,
            author_similarity(["Anton Ayzenberg"], ["Ayzenberg, A. A."]),
        )
        self.assertEqual(
            1.0,
            author_similarity(["Igor Makhlin"], ["Makhlin, I. Yu."]),
        )

    def test_author_coverage_allows_added_publication_authors(self):
        self.assertGreaterEqual(
            author_coverage_similarity(
                ["Vincent E. Coll", "Nicholas W. Mayers"],
                [
                    "Coll, Vincent",
                    "Mayers, Nicholas W.",
                    "Russoniello, Nicholas",
                ],
            ),
            0.8,
        )

    def test_author_similarity_does_not_equate_shared_surname_only(self):
        self.assertLess(
            author_similarity(["Jane Loth"], ["Jesse Campion Loth"]),
            0.65,
        )

    def test_spacing_only_title_match_still_deducts_missing_author(self):
        self.assertEqual(
            .9,
            score_title_author_match(
                "Macdonald polynomial positivity",
                ["Jane Doe", "Alex Smith"],
                "MacdonaldPolynomial positivity",
                ["Doe, Jane"],
            ),
        )

    def test_short_published_suffix_has_proportional_cost(self):
        self.assertAlmostEqual(
            score_title_author_match(
                "Coloured Graphs",
                ["Jane Doe"],
                "Colored Graphs II",
                ["Doe, Jane"],
            ),
            2 / 3,
        )

    def test_dropped_published_suffix_has_proportional_cost(self):
        self.assertAlmostEqual(
            score_title_author_match(
                "Bounding the multiplicities of eigenvalues of graph matrices "
                "in terms of circuit rank using a new approach",
                ["Ahmet Batal"],
                "Bounding the multiplicities of eigenvalues of graph matrices "
                "in terms of circuit rank",
                ["Batal, A."],
            ),
            13 / 17,
        )

    def test_old_tex_font_declarations_do_not_pollute_titles(self):
        self.assertEqual(
            1.0,
            title_similarity(
                r"$q{\rm RS}t$: A probabilistic correspondence",
                "qRSt: A probabilistic correspondence",
            ),
        )


class ScoreMatchTests(unittest.TestCase):
    def test_exact_mcneil_match_has_no_four_year_publication_lag_penalty(self):
        title = 'On a conjecture of McNeil'
        self.assertEqual(title_similarity(title, title), 1.0)
        self.assertEqual(author_similarity(['Sela Fried'], ['Fried, Sela']), 1.0)
        item = {'title': [title], 'author': [{'family': 'Fried', 'given': 'Sela'}],
                'container-title': ['Mathematical communications'],
                'published-online': {'date-parts': [[2026, 4, 2]]}}
        self.assertEqual(score_match(title, ['Sela Fried'], 2022, item)[0], 1.0)

    def test_asymmetric_year_deductions_are_percentage_points(self):
        for lag, expected in [(0, 1), (1, 1), (2, 1), (3, 1), (4, 1),
                              (5, .99), (6, .98), (14, .90), (15, .89),
                              (-1, .98), (-2, .96), (-6, .88),
                              (-50, 0), (-51, 0), (104, 0), (105, 0)]:
            with self.subTest(lag=lag):
                item = {'title': ['Same title'],
                        'author': [{'family': 'Doe', 'given': 'Jane'}],
                        'container-title': ['Journal'],
                        'issued': {'date-parts': [[2022 + lag]]}}
                self.assertEqual(score_match('Same title', ['Jane Doe'], 2022, item)[0],
                                 expected)
        # Deductions are additive, not a percentage of a lower starting score.
        item['issued'] = {'date-parts': [[2027]]}
        item['container-title'] = []
        self.assertEqual(score_match('Same title', ['Jane Doe'], 2022, item)[0], .94)

    def test_missing_year_keeps_existing_unknown_date_deduction(self):
        item = {'title': ['Same title'], 'author': [{'family': 'Doe', 'given': 'Jane'}],
                'container-title': ['Journal']}
        self.assertEqual(score_match('Same title', ['Jane Doe'], 2022, item)[0], .93)
        item['issued'] = {'date-parts': [[2026]]}
        self.assertEqual(score_match('Same title', ['Jane Doe'], None, item)[0], .93)

    def test_year_policy_uses_first_arxiv_submission_date_when_available(self):
        item = {'title': ['Same title'], 'author': [{'family': 'Doe', 'given': 'Jane'}],
                'container-title': ['Journal'], 'issued': {'date-parts': [[2026]]}}
        # A different fallback year must not override the first submission date.
        self.assertEqual(score_match('Same title', ['Jane Doe'], 2025, item,
                                     paper_published_date='2021-08-07')[0], .99)

    def test_allows_journal_publication_before_later_arxiv_upload(self):
        cr_item = {
            'title': ['Same title'],
            'author': [{'family': 'Doe', 'given': 'Jane'}],
            'container-title': ['Journal'],
            'issued': {'date-parts': [[2022, 12, 1]]},
        }
        confidence, _, cr_year = score_match(
            "Same title",
            ["Jane Doe"],
            2022,
            cr_item,
            paper_published_date="2022-12-08",
        )
        self.assertGreater(confidence, 0.9)
        self.assertEqual(2022, cr_year)

    def test_does_not_false_reject_incomplete_crossref_month_precision(self):
        cr_item = {
            'title': ['Same title'],
            'author': [{'family': 'Doe', 'given': 'Jane'}],
            'container-title': ['Journal'],
            'issued': {'date-parts': [[2022, 12]]},
        }
        confidence, _, _ = score_match(
            "Same title",
            ["Jane Doe"],
            2022,
            cr_item,
            paper_published_date="2022-12-31",
        )
        self.assertGreater(confidence, 0.0)

    def test_uses_online_date_when_closer_than_print_date(self):
        cr_item = {
            'title': ['Same title'],
            'author': [{'family': 'Doe', 'given': 'Jane'}],
            'container-title': ['Journal'],
            'published-print': {'date-parts': [[2024, 5]]},
            'published-online': {'date-parts': [[2023, 3, 7]]},
        }
        confidence, _, cr_year = score_match(
            'Same title',
            ['Jane Doe'],
            2022,
            cr_item,
            paper_published_date='2022-02-01',
        )
        self.assertGreater(confidence, 0.95)
        self.assertEqual(2023, cr_year)

    def test_created_date_does_not_override_publication_date(self):
        cr_item = {
            'title': ['Same title'],
            'author': [{'family': 'Doe', 'given': 'Jane'}],
            'container-title': ['Journal'],
            'issued': {'date-parts': [[2024]]},
            'created': {'date-parts': [[2022]]},
        }
        _, _, cr_year = score_match('Same title', ['Jane Doe'], 2022, cr_item)
        self.assertEqual(2024, cr_year)

    def test_uses_earlier_crossref_year_as_proximity_evidence(self):
        cr_item = {
            'title': ['Same title'],
            'author': [{'family': 'Doe', 'given': 'Jane'}],
            'container-title': ['Journal'],
            'issued': {'date-parts': [[2021]]},
        }
        confidence, _, _ = score_match(
            "Same title",
            ["Jane Doe"],
            2022,
            cr_item,
            paper_published_date="2022-01-02",
        )
        self.assertGreater(confidence, 0.9)


if __name__ == '__main__':
    unittest.main()
