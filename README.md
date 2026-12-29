# Tr¿via

This was built as a little project to host live trivia over video chat.
It was recently named "Tr¿via" because I couldn't think of a better name.

## To get started

Tested locally with Python 3.15 and Django 6.1.4 on macOS.
Copy `triviagame/settings/template.env` to `triviagame/settings/.env` and set
a development secret before starting.
The local database is stored at `db/db.sqlite3`; back up and move an existing
root-level `db.sqlite3` there before starting.

```
uv sync
uv run ./manage.py migrate
uv run ./manage.py createsuperuser
uv run ./manage.py runserver
```

- Open your browser and head to http://127.0.0.1:8000/backstage
- Login with the superuser you created
- You're now in the Django admin, so:
  - Add a Game
  - Create some pages for the game
  - Create some questions for the pages

On the Game entry in the admin, you can click "View on site" to open the "join as host" flow.
From there, click "Manage game" and you can find the "Player join" link.

See [container deployment](container.md) for build and deployment instructions.

## Editing a game

Use **Manage game** to create pages and questions. Page descriptions, questions,
and answers use plain multiline textareas and accept Markdown. Markdown is
rendered when viewing the content, not while editing it. Close the game before
changing its pages or questions.

## Running a game

`TODO`!

## Thanks

Thanks to:
- the Git Fundamentals team at GitHub for playtesting early versions of this app
- https://favicon.io/favicon-generator/ for the favicon generator
