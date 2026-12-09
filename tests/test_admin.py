import re
import shutil

import pytest
import transaction

from phoible.admin import service
from phoible.admin.store import CldfStore


def _csrf(res):
    return re.search(r'name="csrf_token" value="([^"]+)"', res.text).group(1)


@pytest.fixture
def admin(app, env):
    res = app.get('/admin/login')
    pw = env['registry'].settings['phoible.admin.password']
    res = app.post('/admin/login', {'password': pw, 'csrf_token': _csrf(res)}, status=302)
    res = app.get('/admin')
    yield app, _csrf(res)
    app.reset()


@pytest.fixture
def tmp_store(env, tmp_path, monkeypatch):
    settings = env['registry'].settings
    src = settings['phoible.admin.store'].dir
    dst = tmp_path / 'cldf'
    shutil.copytree(src, dst)
    store = CldfStore(dst)
    monkeypatch.setitem(settings, 'phoible.admin.store', store)
    return store


def test_segment_id_and_description():
    assert service.unicode_description('a') == 'LATIN SMALL LETTER A'
    assert service.segment_id('LATIN SMALL LETTER A') == '72FB536ACFF408163656BBCDAFCAC6F6'
    assert service.equivalence_class('t̠ʃʰ') == 'tʃ'


def test_store_roundtrip(tmp_path):
    d = tmp_path / 'cldf'
    d.mkdir()
    (d / 'StructureDataset-metadata.json').write_text('{}')
    (d / 'languages.csv').write_bytes(b'ID,Name\r\nabcd1234,A\r\n')
    (d / 'sources.bib').write_text('@book{x1,\n title = {X}\n}\n\n@misc{x2,\n title = {Y}\n}\n')
    store = CldfStore(d)
    with transaction.manager:
        store.append('languages', [{'ID': 'efgh1234', 'Name': 'B, "quoted"'}])
        store.append_bib(['@misc{x3, title = {Z}}'])
        store.register('languages', 'efgh1234')
    assert (d / 'languages.csv').read_bytes().endswith(b'efgh1234,"B, ""quoted"""\r\n')
    assert store.is_admin_added('languages', 'efgh1234')
    bib = '@book{x1,\n title = {X}\n}\n\n@misc{x2,\n title = {Y}\n}\n'
    with transaction.manager:
        assert store.remove('languages', ids=['efgh1234']) == 1
        assert store.remove_bib(['x3']) == 1
        store.register('languages', 'efgh1234', add=False)
    assert (d / 'languages.csv').read_bytes() == b'ID,Name\r\nabcd1234,A\r\n'
    assert (d / 'sources.bib').read_text() == bib
    with transaction.manager:
        assert store.remove_bib(['x2']) == 1
    assert (d / 'sources.bib').read_text() == '@book{x1,\n title = {X}\n}\n'
    assert not (d / 'admin-additions.json').exists()
    # changes are rolled back with the transaction:
    txn = transaction.begin()
    store.append('languages', [{'ID': 'zzzz1234', 'Name': 'C'}])
    txn.abort()
    assert b'zzzz1234' not in (d / 'languages.csv').read_bytes()


def test_admin_requires_login(app):
    res = app.get('/admin', status=302)
    assert '/admin/login' in res.location
    app.get('/admin/languages/new', status=302)
    app.get('/admin/api/segments?q=a', status=302)
    assert 'menuitem_admin' not in app.get('/').text


def test_login_rejects_bad_password_and_missing_csrf(app):
    res = app.get('/admin/login')
    res = app.post('/admin/login', {'password': 'nope', 'csrf_token': _csrf(res)})
    assert 'Wrong password' in res.text
    res = app.post('/admin/login', {'password': 'nope'})
    assert 'expired' in res.text


def test_forms_render(admin):
    app, _ = admin
    assert 'menuitem_admin' in app.get('/admin').text
    for path in ['/admin/languages/new', '/admin/segments/new', '/admin/inventories/new']:
        assert 'csrf_token' in app.get(path).text
    res = app.get('/admin/api/segments', {'q': 'tʃ'}).json
    assert res['segments'][0]['name'] == 't̠ʃ'


def test_csrf_and_validation(admin):
    app, tok = admin
    app.post('/admin/languages/new', {'id': 'abcd1234', 'name': 'X'}, status=403)
    res = app.post('/admin/languages/new', {'csrf_token': tok, 'id': 'kore1280', 'latitude': 'x'})
    assert 'already exists' in res.text and 'Must be a number' in res.text
    res = app.post('/admin/segments/new', {'csrf_token': tok, 'name': 'a', 'segment_class': 'vowel'})
    assert 'already exists' in res.text
    res = app.post('/admin/inventories/new', {'csrf_token': tok, 'language_id': 'nope1234'})
    assert 'Unknown language' in res.text and 'Add at least one segment' in res.text
    # original PHOIBLE data cannot be edited or deleted here:
    app.post('/admin/inventories/1/delete', {'csrf_token': tok}, status=403)
    app.get('/admin/languages/kore1280/edit', status=403)


def test_add_and_delete_roundtrip(admin, tmp_store):
    app, tok = admin
    lid = 'zqzq9876'
    res = app.post('/admin/languages/new', {
        'csrf_token': tok, 'id': lid, 'name': 'Pytestish', 'latitude': '10', 'longitude': '10',
        'macroarea': 'Africa'}, status=302)
    try:
        sym = 'ʘ̬ʷʼ'
        app.post('/admin/segments/new', {'csrf_token': tok, 'name': sym, 'segment_class': 'consonant',
                                         'f_click': '+'}, status=302)
        seg = app.get('/admin/api/segments', {'symbols': sym + ' a'}).json['segments']
        assert len(seg) == 2
        res = app.post('/admin/inventories/new', [
            ('csrf_token', tok), ('language_id', lid), ('contributor_id', 'UZ'),
            ('source_keys', 'cho1967'), ('segment_id', seg[0]['id']), ('segment_id', seg[1]['id']),
            ('marginal_' + seg[0]['id'], '1')], status=302)
        res = app.get('/admin')
        inv = re.search(r'Pytestish \(UZ (\d+)\)', res.text).group(1)
        assert 'Pytestish' in app.get('/languages/' + lid).text
        assert 'Pytestish (UZ %s)' % inv in app.get('/inventories/view/' + inv).text
        assert sym in app.get('/parameters/' + seg[0]['id']).text
        rows = [r for r in tmp_store.rows('contributions') if r['ID'] == inv]
        assert rows[0]['count_consonants'] == '1' and rows[0]['count_vowels'] == '1'
        assert len([r for r in tmp_store.rows('values') if r['Contribution_ID'] == inv]) == 2

        app.post('/admin/inventories/%s/delete' % inv, {'csrf_token': tok}, status=302)
        app.post('/admin/segments/%s/delete' % seg[0]['id'], {'csrf_token': tok}, status=302)
        app.get('/inventories/view/' + inv, status=404)
        app.get('/parameters/' + seg[0]['id'], status=404)
        assert not [r for r in tmp_store.rows('values') if r['Contribution_ID'] == inv]
    finally:
        app.post('/admin/languages/%s/delete' % lid, {'csrf_token': tok}, status=302)
    app.get('/languages/' + lid, status=404)
    assert not [r for r in tmp_store.rows('languages') if r['ID'] == lid]
    reg = tmp_store.registry()
    assert lid not in reg['languages'] and seg[0]['id'] not in reg['segments'] and inv not in reg['inventories']


def test_db_only_mode(admin, env, monkeypatch):
    """Without a CLDF directory (e.g. on a host with an ephemeral disk) edits go to the database only."""
    app, tok = admin
    settings = env['registry'].settings
    monkeypatch.setitem(settings, 'phoible.admin.store', CldfStore(None, 'false'))
    lid = 'zqzq9877'
    app.post('/admin/languages/new', {
        'csrf_token': tok, 'id': lid, 'name': 'Dbonlyish', 'latitude': '10', 'longitude': '10',
        'macroarea': 'Africa'}, status=302)
    try:
        assert 'Dbonlyish' in app.get('/languages/' + lid).text
        app.post('/admin/languages/%s/edit' % lid, {
            'csrf_token': tok, 'id': lid, 'name': 'Dbonlyish 2', 'latitude': '10', 'longitude': '10',
            'macroarea': 'Africa'}, status=302)
        assert 'Dbonlyish 2' in app.get('/languages/' + lid).text
        # original data is still protected
        app.get('/admin/languages/kore1280/edit', status=403)
    finally:
        app.post('/admin/languages/%s/delete' % lid, {'csrf_token': tok}, status=302)
    app.get('/languages/' + lid, status=404)
