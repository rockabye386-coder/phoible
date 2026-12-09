"""Vercel entry point: exposes the PHOIBLE Pyramid application as the WSGI callable `app`.

Settings are read from production.ini ([app:main]); $DATABASE_URL overrides sqlalchemy.url and
$PHOIBLE_ADMIN_PASSWORD sets the admin password (see phoible/__init__.py and phoible/admin).
"""
import configparser
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from phoible import main  # noqa: E402


def make_app():
    cp = configparser.ConfigParser(interpolation=None)
    cp.read(str(HERE / 'production.ini'), encoding='utf8')
    settings = dict(cp['app:main'])
    settings.pop('use', None)
    settings['here'] = str(HERE)
    # no CLDF files on a serverless host: admin edits go to the database only
    settings['phoible.cldf_sync'] = 'false'
    settings['phoible.cookie_secure'] = 'true'
    # small connection pool per function instance (Neon's pooler handles the rest)
    settings.setdefault('sqlalchemy.pool_size', '1')
    settings.setdefault('sqlalchemy.max_overflow', '2')
    settings.setdefault('sqlalchemy.pool_pre_ping', 'true')
    settings.setdefault('sqlalchemy.pool_recycle', '300')
    return main({'__file__': str(HERE / 'production.ini'), 'here': str(HERE)}, **settings)


app = make_app()
application = app
