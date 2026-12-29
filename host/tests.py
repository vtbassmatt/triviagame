from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils.html import escape
from guardian.shortcuts import assign_perm

from game import models

User = get_user_model()


@override_settings(STORAGES={
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
})
class HostTestCase(TestCase):
    pass


class PasswordChangeTests(HostTestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='testhost',
            password='oldpassword123',
        )

    def test_password_change_form_requires_login(self):
        response = self.client.get(reverse('password_change'))
        self.assertEqual(response.status_code, 302)
        self.assertIn('/host/auth/login/', response['Location'])

    def test_password_change_form_accessible_when_logged_in(self):
        self.client.login(username='testhost', password='oldpassword123')
        response = self.client.get(reverse('password_change'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'host/password_change_form.html')

    def test_password_change_success(self):
        self.client.login(username='testhost', password='oldpassword123')
        response = self.client.post(reverse('password_change'), {
            'old_password': 'oldpassword123',
            'new_password1': 'brandnewpassword456!',
            'new_password2': 'brandnewpassword456!',
        })
        self.assertRedirects(response, reverse('password_change_done'))
        # Verify new password works
        self.assertTrue(self.client.login(username='testhost', password='brandnewpassword456!'))

    def test_password_change_wrong_old_password(self):
        self.client.login(username='testhost', password='oldpassword123')
        response = self.client.post(reverse('password_change'), {
            'old_password': 'wrongpassword',
            'new_password1': 'brandnewpassword456!',
            'new_password2': 'brandnewpassword456!',
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn(
            'Your old password was entered incorrectly.',
            response.context['form'].errors['old_password'][0],
        )

    def test_password_change_done_accessible_when_logged_in(self):
        self.client.login(username='testhost', password='oldpassword123')
        response = self.client.get(reverse('password_change_done'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'host/password_change_done.html')

    def test_home_contains_change_password_link(self):
        self.client.login(username='testhost', password='oldpassword123')
        response = self.client.get(reverse('host_home'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, reverse('password_change'))


class EditorTests(HostTestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='editor',
            password='editorpass123',
        )
        add_game_perm = Permission.objects.get(codename='add_game')
        self.user.user_permissions.add(add_game_perm)
        self.client.login(username='editor', password='editorpass123')

    def test_new_game_creates_game_and_assigns_host_permissions(self):
        response = self.client.post(reverse('new_game'), {
            'name': 'Editor Test Game',
        })

        game = models.Game.objects.get(name='Editor Test Game')
        self.assertRedirects(response, reverse('edit_game', args=(game.id,)))
        self.assertTrue(self.user.has_perm('game.change_game', game))
        self.assertTrue(self.user.has_perm('game.host_game', game))
        self.assertTrue(self.user.has_perm('game.view_game', game))

    def test_new_page_sets_next_order_value(self):
        game = models.Game.objects.create(name='Page Order Game')
        assign_perm('change_game', self.user, game)
        models.Page.objects.create(game=game, order=1, title='Round 1')

        response = self.client.post(reverse('new_page', args=(game.id,)), {
            'title': 'Round 2',
            'description': 'Next round',
        })

        page = game.page_set.get(order=2)
        self.assertRedirects(response, reverse('edit_page', args=(page.id,)))
        self.assertEqual(page.title, 'Round 2')

    def test_new_question_sets_next_order_value(self):
        game = models.Game.objects.create(name='Question Order Game')
        assign_perm('change_game', self.user, game)
        page = models.Page.objects.create(game=game, order=1, title='Round 1')
        models.Question.objects.create(page=page, order=1, question='Q1')

        response = self.client.post(reverse('new_question', args=(page.id,)), {
            'question': 'Q2',
            'answer': 'A2',
            'possible_points': 3,
        })

        question = page.question_set.get(order=2)
        self.assertRedirects(response, reverse('edit_page', args=(page.id,)))
        self.assertEqual(question.question, 'Q2')


class NativeEditorTests(HostTestCase):
    description = '# Round\n\nA "quote", <tag>, & caf\u00e9.'
    question_text = '**Question**\n\nWhat is <this> & "that"?'
    answer_text = '*Answer*\n\nA different "quote" & caf\u00e9.'

    def setUp(self):
        self.user = User.objects.create_user(username='native-editor')
        self.client.force_login(self.user)
        self.game = models.Game.objects.create(name='Native Editor Game')
        assign_perm('change_game', self.user, self.game)
        self.page = models.Page.objects.create(
            game=self.game, order=1, title='Round 1', description=self.description,
        )
        self.question = models.Question.objects.create(
            page=self.page, order=1, question=self.question_text, answer=self.answer_text,
        )
        self.page_routes = [
            (reverse('new_page', args=(self.game.id,)), {}),
            (reverse('edit_page_metadata', args=(self.page.id,)), {'HTTP_HX_REQUEST': 'true'}),
        ]
        self.question_routes = [
            (reverse('new_question', args=(self.page.id,)), {}),
            (reverse('edit_question', args=(self.question.id,)), {}),
        ]

    def assert_native_fields(self, response, values):
        self.assertContains(response, '<textarea ', count=len(values))
        for name, value in values.items():
            self.assertContains(response, f'<textarea name="{name}"')
            self.assertContains(response, f'for="id_{name}"')
            if value:
                self.assertContains(response, escape(value))
        self.assertNotContains(response, '<iframe')
        self.assertNotContains(response, '/static/monaco/')
        self.assertNotContains(response, '/host/monaco/')

    def test_create_and_edit_forms_render_native_fields(self):
        cases = [
            (*self.page_routes[0], {'description': ''}),
            (*self.page_routes[1], {'description': self.description}),
            (*self.question_routes[0], {'question': '', 'answer': ''}),
            (*self.question_routes[1], {'question': self.question_text, 'answer': self.answer_text}),
        ]
        for url, headers, values in cases:
            with self.subTest(url=url):
                self.assert_native_fields(self.client.get(url, **headers), values)

    def test_page_create_and_htmx_update_preserve_multiline_markdown(self):
        for url, headers in self.page_routes:
            with self.subTest(url=url):
                response = self.client.post(url, {
                    'title': 'Updated round', 'description': self.description + '\n\n- More',
                    'is_hidden': 'on',
                }, **headers)
                if headers:
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response['HX-Refresh'], 'true')
                    page = self.page
                    page.refresh_from_db()
                else:
                    page = self.game.page_set.get(order=2)
                    self.assertRedirects(response, reverse('edit_page', args=(page.id,)))
                self.assertEqual(page.description, self.description + '\n\n- More')
                self.assertEqual(page.title, 'Updated round')
                self.assertTrue(page.is_hidden)

    def test_question_create_and_update_preserve_independent_markdown_fields(self):
        for url, headers in self.question_routes:
            with self.subTest(url=url):
                response = self.client.post(url, {
                    'question': self.question_text + '\n\n- More',
                    'answer': self.answer_text + '\n\n1. Extra',
                    'possible_points': 3,
                }, **headers)
                self.assertRedirects(response, reverse('edit_page', args=(self.page.id,)))
                question = self.question if url == self.question_routes[1][0] else self.page.question_set.get(order=2)
                question.refresh_from_db()
                self.assertEqual(question.question, self.question_text + '\n\n- More')
                self.assertEqual(question.answer, self.answer_text + '\n\n1. Extra')
                self.assertEqual(question.possible_points, 3)

    def test_invalid_submissions_retain_text_and_show_errors(self):
        for url, headers in self.page_routes:
            with self.subTest(url=url):
                response = self.client.post(url, {
                    'title': '', 'description': self.description + '\n\nUnsaved',
                }, **headers)
                self.assert_native_fields(response, {'description': self.description + '\n\nUnsaved'})
                form_name = 'page_form' if headers else 'form'
                self.assertIn('title', response.context[form_name].errors)
                self.assertContains(response, 'This field is required.')
        for url, headers in self.question_routes:
            with self.subTest(url=url):
                response = self.client.post(url, {
                    'question': self.question_text + '\n\nUnsaved',
                    'answer': self.answer_text + '\n\nUnsaved', 'possible_points': 0,
                }, **headers)
                self.assert_native_fields(response, {
                    'question': self.question_text + '\n\nUnsaved',
                    'answer': self.answer_text + '\n\nUnsaved',
                })
                form_name = 'question_form' if url == self.question_routes[1][0] else 'form'
                self.assertIn('possible_points', response.context[form_name].errors)
                self.assertContains(response, 'Ensure this value is greater than or equal to 1.')
        self.page.refresh_from_db()
        self.question.refresh_from_db()
        self.assertEqual(self.page.description, self.description)
        self.assertEqual(self.question.question, self.question_text)
        self.assertEqual(self.question.answer, self.answer_text)
        self.assertEqual(self.game.page_set.count(), 1)
        self.assertEqual(self.page.question_set.count(), 1)

    def test_optional_description_and_answer_can_be_cleared(self):
        for url, headers in self.page_routes:
            self.client.post(url, {'title': 'Empty description', 'description': ''}, **headers)
        for url, headers in self.question_routes:
            self.client.post(url, {'question': 'Required question', 'answer': '', 'possible_points': 1}, **headers)
        self.assertEqual(list(self.game.page_set.values_list('description', flat=True)), ['', ''])
        self.assertEqual(list(self.page.question_set.values_list('answer', flat=True)), ['', ''])

    def test_editor_requires_game_permission(self):
        self.client.force_login(User.objects.create_user(username='non-editor'))
        for url, headers in self.page_routes + self.question_routes:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url, **headers).status_code, 403)
                self.assertEqual(self.client.post(url, {
                    'title': 'Forbidden', 'description': 'Forbidden',
                    'question': 'Forbidden', 'answer': 'Forbidden', 'possible_points': 1,
                }, **headers).status_code, 403)

    def test_open_game_rejects_editor_submissions(self):
        self.game.state = models.Game.GameState.ACCEPTING_TEAMS
        self.game.save()
        for url, headers in self.page_routes + self.question_routes:
            with self.subTest(url=url):
                response = self.client.post(url, {
                    'title': 'Forbidden', 'description': 'Forbidden',
                    'question': 'Forbidden', 'answer': 'Forbidden', 'possible_points': 1,
                }, **headers)
                self.assertContains(response, 'Cannot edit an open game')
        self.page.refresh_from_db()
        self.question.refresh_from_db()
        self.assertEqual(self.page.description, self.description)
        self.assertEqual(self.question.question, self.question_text)
        self.assertEqual(self.question.answer, self.answer_text)
        self.assertEqual(self.game.page_set.count(), 1)
        self.assertEqual(self.page.question_set.count(), 1)


class HostInterfaceTests(HostTestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='hoster',
            password='hostpass123',
        )
        self.client.login(username='hoster', password='hostpass123')

    def test_host_home_only_lists_games_user_can_view(self):
        visible_game = models.Game.objects.create(name='Visible Game')
        hidden_game = models.Game.objects.create(name='Hidden Game')
        assign_perm('view_game', self.user, visible_game)

        response = self.client.get(reverse('host_home'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Visible Game')
        self.assertNotContains(response, 'Hidden Game')

    def test_update_game_state_htmx_updates_state(self):
        game = models.Game.objects.create(name='Host State Game')
        assign_perm('host_game', self.user, game)

        response = self.client.post(
            reverse('update_game_state', args=(game.id, models.Game.GameState.ACCEPTING_TEAMS)),
            HTTP_HX_REQUEST='true',
        )

        game.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(game.state, models.Game.GameState.ACCEPTING_TEAMS)

    def test_assign_score_grades_response_when_page_is_scoring(self):
        game = models.Game.objects.create(name='Scoring Game')
        page = models.Page.objects.create(
            game=game,
            order=1,
            title='Round 1',
            state=models.Page.PageState.SCORING,
        )
        question = models.Question.objects.create(page=page, order=1, question='Q1')
        team = models.Team.objects.create(game=game, name='Team')
        response_row = models.Response.objects.create(
            question=question,
            team=team,
            value='Answer',
            graded=False,
            score=0,
        )
        assign_perm('host_game', self.user, game)

        response = self.client.post(
            reverse('assign_score', args=(game.id,)),
            {'response': response_row.id, 'score': '2'},
            HTTP_HX_REQUEST='true',
        )

        response_row.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response_row.graded)
        self.assertEqual(response_row.score, 2)


class GameLifecycleIntegrationTests(HostTestCase):
    def setUp(self):
        self.host_user = User.objects.create_user(
            username='integration_host',
            password='hostpass123',
        )
        add_game_perm = Permission.objects.get(codename='add_game')
        self.host_user.user_permissions.add(add_game_perm)
        self.host_client = Client()
        self.player_client = Client()
        self.host_client.login(username='integration_host', password='hostpass123')

    def test_lifecycle_from_host_editor_to_player_scoring_and_leaderboard(self):
        create_game = self.host_client.post(reverse('new_game'), {'name': 'Lifecycle Game'})
        self.assertEqual(create_game.status_code, 302)
        game = models.Game.objects.get(name='Lifecycle Game')

        create_page = self.host_client.post(
            reverse('new_page', args=(game.id,)),
            {'title': 'Round 1', 'description': 'Round details'},
        )
        self.assertEqual(create_page.status_code, 302)
        page = game.page_set.get(order=1)

        create_question = self.host_client.post(
            reverse('new_question', args=(page.id,)),
            {'question': 'Ultimate answer?', 'answer': '42', 'possible_points': 2},
        )
        self.assertEqual(create_question.status_code, 302)
        question = page.question_set.get(order=1)

        open_game = self.host_client.post(
            reverse('update_game_state', args=(game.id, models.Game.GameState.ACCEPTING_TEAMS)),
            HTTP_HX_REQUEST='true',
        )
        self.assertEqual(open_game.status_code, 200)
        open_page = self.host_client.post(
            reverse('set_page_state', args=(game.id,)),
            {'page': page.id, 'state': 'OPEN'},
            HTTP_HX_REQUEST='true',
        )
        self.assertEqual(open_page.status_code, 204)

        join_game = self.player_client.post(reverse('join_game'), {
            'id': game.id,
            'code': game.passcode,
        })
        self.assertRedirects(join_game, reverse('create_team'))
        create_team = self.player_client.post(reverse('create_team'), {
            'name': 'Integration Team',
            'members': 'Alice, Bob',
        })
        self.assertRedirects(create_team, reverse('play'))
        team = game.team_set.get(name='Integration Team')

        answer = self.player_client.post(reverse('respond', args=(question.id,)), {
            'response_value': '42',
        })
        self.assertEqual(answer.status_code, 200)
        response_row = models.Response.objects.get(team=team, question=question)
        self.assertEqual(response_row.value, '42')

        scoring_page = self.host_client.post(
            reverse('set_page_state', args=(game.id,)),
            {'page': page.id, 'state': 'SCORING'},
            HTTP_HX_REQUEST='true',
        )
        self.assertEqual(scoring_page.status_code, 204)
        score_response = self.host_client.post(
            reverse('assign_score', args=(game.id,)),
            {'response': response_row.id, 'score': '2'},
            HTTP_HX_REQUEST='true',
        )
        self.assertEqual(score_response.status_code, 200)

        leaderboard = self.player_client.get(reverse('leaderboard'))
        self.assertEqual(leaderboard.status_code, 200)
        self.assertEqual(len(leaderboard.context['leaderboard']), 1)
        leading_team = leaderboard.context['leaderboard'][0]
        self.assertGreaterEqual(len(leading_team), 3)
        team_name, *scores = leading_team
        self.assertEqual(team_name, 'Integration Team')
        self.assertEqual(scores[0], 2)
        self.assertEqual(scores[-1], 2)
        self.assertEqual(leaderboard.context['gold_medals'], ['Integration Team'])
