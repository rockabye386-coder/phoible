"""Print the Neon host and the DATABASE_URL rewritten to go through the local WebSocket bridge.

usage: python rewrite_db_url.py host|url <port>   (reads $DATABASE_URL; prints nothing secret for `host`)
"""
import os
import sys
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

url = os.environ['DATABASE_URL'].strip()
for old in ('postgres://', 'postgresql+psycopg2://'):
    if url.startswith(old):
        url = 'postgresql://' + url[len(old):]
parts = urlsplit(url)
if sys.argv[1] == 'host':
    print(parts.hostname)
else:
    netloc = ''
    if parts.username is not None:
        netloc = parts.netloc.rsplit('@', 1)[0] + '@'
    netloc += '127.0.0.1:%s' % sys.argv[2]
    query = [(k, v) for k, v in parse_qsl(parts.query) if k not in ('sslmode', 'channel_binding', 'options')]
    query.append(('sslmode', 'disable'))
    print(urlunsplit((parts.scheme, netloc, parts.path, urlencode(query), '')))
