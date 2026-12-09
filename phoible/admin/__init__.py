"""Password-protected admin area for adding/editing PHOIBLE data (/admin)."""
import os
import hmac
import hashlib
import secrets
import logging
from pathlib import Path

from pyramid.session import SignedCookieSessionFactory
from pyramid.settings import asbool

log = logging.getLogger(__name__)
SESSION_KEY = 'phoible_admin'
COOKIE_NAME = 'phoible_admin'
DEFAULT_PASSWORD_FILE = Path(__file__).resolve().parent.parent.parent / '.admin_password'


def get_password(settings):
    """Setting `phoible.admin_password`, then $PHOIBLE_ADMIN_PASSWORD, then the password file
    (`phoible.admin_password_file`, default .admin_password in the repo root), which is
    generated with a random password if it does not exist."""
    pw = (settings.get('phoible.admin_password') or '').strip()
    if pw:
        return pw, 'setting phoible.admin_password'
    pw = os.environ.get('PHOIBLE_ADMIN_PASSWORD', '').strip()
    if pw:
        return pw, 'environment variable PHOIBLE_ADMIN_PASSWORD'
    path = Path(settings.get('phoible.admin_password_file') or DEFAULT_PASSWORD_FILE)
    if not path.exists():
        old = os.umask(0o077)
        try:
            path.write_text(secrets.token_urlsafe(18) + '\n', encoding='utf8')
        finally:
            os.umask(old)
        os.chmod(path, 0o600)
        log.warning('Generated admin password in %s', path)
    return path.read_text(encoding='utf8').strip(), 'file {0}'.format(path)


def is_admin(request):
    if COOKIE_NAME not in request.cookies:
        return False
    try:
        return request.session.get(SESSION_KEY) is True
    except Exception:  # pragma: no cover
        return False


def includeme(config):
    from phoible.admin.store import CldfStore

    settings = config.registry.settings
    password, origin = get_password(settings)
    settings['phoible.admin.password'] = password
    settings['phoible.admin.password_origin'] = origin
    # the signing secret is derived from the password, so changing it logs everybody out
    secret = hmac.new(password.encode('utf8'), b'phoible-admin-session', hashlib.sha256).hexdigest()
    config.set_session_factory(SignedCookieSessionFactory(
        secret, cookie_name=COOKIE_NAME, httponly=True, samesite='Lax',
        secure=asbool(settings.get('phoible.cookie_secure', False)), timeout=8 * 3600,
        reissue_time=600))
    cldf_dir = settings.get('phoible.cldf_dir') or os.environ.get('PHOIBLE_CLDF_DIR') or str(
        Path(__file__).resolve().parent.parent.parent.parent / 'phoible-data' / 'phoible-cldf' / 'cldf')
    settings['phoible.admin.store'] = CldfStore(
        cldf_dir, settings.get('phoible.cldf_sync') or os.environ.get('PHOIBLE_CLDF_SYNC') or 'auto')
    if settings['phoible.admin.store'].db_only:
        log.info('Admin edits are saved to the database only (no CLDF files are written)')
    config.add_request_method(is_admin, 'is_admin', reify=True)

    for name, pattern in [
        ('admin', '/admin'),
        ('admin_login', '/admin/login'),
        ('admin_logout', '/admin/logout'),
        ('admin_language_new', '/admin/languages/new'),
        ('admin_language_edit', '/admin/languages/{id}/edit'),
        ('admin_language_delete', '/admin/languages/{id}/delete'),
        ('admin_segment_new', '/admin/segments/new'),
        ('admin_segment_edit', '/admin/segments/{id}/edit'),
        ('admin_segment_delete', '/admin/segments/{id}/delete'),
        ('admin_inventory_new', '/admin/inventories/new'),
        ('admin_inventory_edit', '/admin/inventories/{id}/edit'),
        ('admin_inventory_delete', '/admin/inventories/{id}/delete'),
        ('admin_api_segments', '/admin/api/segments'),
        ('admin_api_segment', '/admin/api/segments/{id}'),
    ]:
        config.add_route(name, pattern)
    config.scan('phoible.admin.views')
