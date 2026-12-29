from io import StringIO
import platform
import re
from tempfile import TemporaryDirectory
from urllib.parse import urljoin

import brotli
from django import get_version
from django.contrib.staticfiles.storage import staticfiles_storage
from django.core.management import call_command
from django.test import Client, SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from game import models
from game.views import compute_leaderboard_data


class StaticServingTests(SimpleTestCase):
    def test_collected_static_files_are_served_with_brotli(self):
        with TemporaryDirectory() as static_dir:
            with override_settings(DEBUG=False, STATIC_ROOT=static_dir):
                call_command('collectstatic', interactive=False, verbosity=0, stdout=StringIO())
                client = Client()
                css_url = staticfiles_storage.url('bootstrap/bootstrap.min.css')
                self.assertRegex(css_url, r'/static/bootstrap/bootstrap\.min\.[0-9a-f]{12}\.css$')
                self.assertContains(client.get('/'), css_url)
                response = client.get(css_url, HTTP_ACCEPT_ENCODING='br')
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response['Content-Encoding'], 'br')
                css = brotli.decompress(b''.join(response.streaming_content))
                self.assertIn(b'bootstrap', css)
                response.close()
                source_map = re.search(rb'sourceMappingURL=([^\s*]+)', css)
                self.assertIsNotNone(source_map)
                map_url = urljoin(css_url, source_map.group(1).decode())
                self.assertRegex(map_url, r'bootstrap\.min\.css\.[0-9a-f]{12}\.map$')
                map_response = client.get(map_url)
                self.assertEqual(map_response.status_code, 200)
                map_response.close()
                iframe = client.get('/host/monaco/iframe/')
                self.assertEqual(iframe.status_code, 200)
                for asset in ('index-576d4b0e.js', 'markdown-07c3fa1e.js',
                              'javascript-d763fa04.js', 'typescript-354e3a82.js',
                              'tsMode-7732dea4.js', 'editor.worker.bundle.js'):
                    url = staticfiles_storage.url(f'monaco/{asset}')
                    self.assertContains(iframe, url)
                    resource = client.get(url)
                    self.assertEqual(resource.status_code, 200)
                    if asset == 'index-576d4b0e.js':
                        self.assertIn(b'window.triviaMonacoAssets[o]', b''.join(resource.streaming_content))
                    resource.close()
                self.assertEqual(client.get('/static/not-present.css').status_code, 404)


@override_settings(STORAGES={
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
})
class HomeViewTests(TestCase):
    @override_settings(COMMIT_HASH='abc123', DEPLOY_REF='main')
    def test_footer_shows_deployment_details_and_runtime_versions(self):
        response = self.client.get(reverse('home'))

        self.assertContains(
            response,
            '<small>(git:<span class="font-monospace">abc123</span> '
            'ref:<span class="font-monospace">main</span> '
            f'python:<span class="font-monospace">{platform.python_version()}</span> '
            f'django:<span class="font-monospace">{get_version()}</span>)</small>',
            html=True,
        )

    def test_home_accepts_forwarded_headers_without_remote_address(self):
        response = self.client.get(
            reverse('home'),
            REMOTE_ADDR='',
            HTTP_X_FORWARDED_FOR='192.0.2.1, 192.0.2.2',
            HTTP_X_FORWARDED_HOST='first.example, last.example',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.wsgi_request.META['REMOTE_ADDR'], '')
        self.assertEqual(response.wsgi_request.META['HTTP_X_FORWARDED_FOR'], '192.0.2.2')
        self.assertEqual(response.wsgi_request.META['HTTP_X_FORWARDED_HOST'], 'last.example')

    def test_home_clears_team_when_team_and_game_do_not_match(self):
        game_one = models.Game.objects.create(name='Game 1', state=models.Game.GameState.ACCEPTING_TEAMS)
        game_two = models.Game.objects.create(name='Game 2', state=models.Game.GameState.ACCEPTING_TEAMS)
        team = models.Team.objects.create(game=game_two, name='Team 2')

        session = self.client.session
        session['game'] = game_one.id
        session['team'] = team.id
        session.save()

        response = self.client.get(reverse('home'))

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.context['team'])
        self.assertEqual(response.context['game'], game_one)
        self.assertNotIn('team', self.client.session)


class ModelPropertyTests(TestCase):
    def test_page_total_points_sums_question_points(self):
        game = models.Game.objects.create(name='Trivia', state=models.Game.GameState.ACCEPTING_TEAMS)
        page = models.Page.objects.create(game=game, order=1, title='Round 1')

        models.Question.objects.create(page=page, order=1, question='Q1', possible_points=2)
        models.Question.objects.create(page=page, order=2, question='Q2', possible_points=3)

        self.assertEqual(page.total_points, 5)


class ComputeLeaderboardDataTests(TestCase):
    def test_compute_leaderboard_sorts_scores_and_ignores_hidden_relocked_pages(self):
        game = models.Game.objects.create(name='Trivia', state=models.Game.GameState.ACCEPTING_TEAMS)
        team_alpha = models.Team.objects.create(game=game, name='Alpha')
        team_beta = models.Team.objects.create(game=game, name='Beta')

        visible_page = models.Page.objects.create(
            game=game,
            order=1,
            title='Visible',
            state=models.Page.PageState.OPEN,
        )
        hidden_relocked_page = models.Page.objects.create(
            game=game,
            order=2,
            title='Hidden',
            is_hidden=True,
            state=models.Page.PageState.LOCKED,
        )

        visible_question = models.Question.objects.create(page=visible_page, order=1, question='Visible Q')
        hidden_question = models.Question.objects.create(page=hidden_relocked_page, order=1, question='Hidden Q')

        models.Response.objects.create(team=team_alpha, question=visible_question, value='a', graded=True, score=5)
        models.Response.objects.create(team=team_beta, question=visible_question, value='b', graded=True, score=3)
        models.Response.objects.create(team=team_alpha, question=hidden_question, value='h', graded=True, score=9)

        rounds, leaderboard, gold_medals = compute_leaderboard_data(game)

        self.assertEqual(rounds, [1, 'total'])
        self.assertEqual(leaderboard, [['Alpha', 5, 5], ['Beta', 3, 3]])
        self.assertEqual(gold_medals, ['Alpha'])

    def test_compute_leaderboard_returns_all_first_place_teams_when_tied(self):
        game = models.Game.objects.create(name='Trivia', state=models.Game.GameState.ACCEPTING_TEAMS)
        team_alpha = models.Team.objects.create(game=game, name='Alpha')
        team_beta = models.Team.objects.create(game=game, name='Beta')
        page = models.Page.objects.create(game=game, order=1, title='Round 1', state=models.Page.PageState.OPEN)
        question = models.Question.objects.create(page=page, order=1, question='Q1')

        models.Response.objects.create(team=team_alpha, question=question, value='a', graded=True, score=4)
        models.Response.objects.create(team=team_beta, question=question, value='b', graded=True, score=4)

        _, _, gold_medals = compute_leaderboard_data(game)

        self.assertEqual(gold_medals, ['Alpha', 'Beta'])
