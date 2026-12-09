import time
import hmac

from pyramid.view import view_config
from pyramid.httpexceptions import HTTPFound, HTTPNotFound, HTTPBadRequest, HTTPForbidden
from pyramid.csrf import check_csrf_token, get_csrf_token, new_csrf_token
from clld.db.meta import DBSession
from clld.db.models import common

from phoible import models
from phoible.admin import SESSION_KEY, service
from phoible.admin.store import StoreError


def _store(request):
    return request.registry.settings['phoible.admin.store']


def _require_admin(request):
    if not request.is_admin:
        raise HTTPFound(request.route_url('admin_login', _query={'came_from': request.path}))


def _check_post(request):
    _require_admin(request)
    if request.method != 'POST':
        raise HTTPBadRequest('POST required')
    if not check_csrf_token(request, raises=False):
        raise HTTPForbidden('Invalid or missing CSRF token. Reload the form and try again.')


def _ctx(request, **kw):
    kw.setdefault('ctx', None)
    kw.setdefault('errors', {})
    kw.setdefault('form', {})
    kw['csrf_token'] = get_csrf_token(request)
    kw['flashes'] = request.session.pop_flash()
    kw['store'] = _store(request)
    form = kw['form']
    kw['v'] = lambda name, default='': form.get(name, default) if form.get(name) is not None else default
    return kw


def _fail(request, e):
    """Discard any database changes of this request and return the error dict."""
    request.tm.doom()
    if isinstance(e, StoreError):
        return {'_': str(e)}
    return e.errors


def _get(model, oid):
    obj = DBSession.query(model).filter(model.id == oid).first()
    if not obj:
        raise HTTPNotFound()
    return obj


def _admin_only(request, kind, oid):
    if not _store(request).is_admin_added(kind, oid):
        raise HTTPForbidden('Only items added through the admin area can be edited or deleted here.')


# -- login ---------------------------------------------------------------------------------
@view_config(route_name='admin_login', renderer='admin/login.mako')
def login(request):
    came_from = request.params.get('came_from') or request.route_url('admin')
    if not came_from.startswith(request.application_url + '/admin') and \
            not (came_from.startswith('/admin') and not came_from.startswith('//')):
        came_from = request.route_url('admin')
    error = None
    if request.method == 'POST':
        if not check_csrf_token(request, raises=False):
            error = 'Your session expired; please try again.'
        elif hmac.compare_digest(
                request.POST.get('password', '').encode('utf8'),
                request.registry.settings['phoible.admin.password'].encode('utf8')):
            request.session.invalidate()
            request.session[SESSION_KEY] = True
            new_csrf_token(request)
            request.session.flash('Logged in.')
            return HTTPFound(came_from)
        else:
            time.sleep(1)
            error = 'Wrong password.'
    if request.is_admin:
        return HTTPFound(came_from)
    return _ctx(request, error=error, came_from=came_from)


@view_config(route_name='admin_logout', request_method='POST')
def logout(request):
    if not check_csrf_token(request, raises=False):
        raise HTTPForbidden('Invalid CSRF token.')
    request.session.invalidate()
    return HTTPFound(request.route_url('dataset'))


# -- dashboard -----------------------------------------------------------------------------
@view_config(route_name='admin', renderer='admin/dashboard.mako')
def dashboard(request):
    _require_admin(request)
    store = _store(request)
    reg = store.registry()

    def objs(model, ids):
        if not ids:
            return []
        return DBSession.query(model).filter(model.id.in_(ids)).order_by(model.name).all()

    return _ctx(
        request,
        languages=objs(models.Variety, reg['languages']),
        segments=objs(models.Segment, reg['segments']),
        inventories=objs(models.Inventory, reg['inventories']),
        sources=objs(common.Source, reg['sources']),
        counts={
            'languages': DBSession.query(models.Variety).count(),
            'inventories': DBSession.query(models.Inventory).count(),
            'segments': DBSession.query(models.Segment).count(),
        },
    )


# -- languages -----------------------------------------------------------------------------
def _language_page(request, form, errors, lang=None):
    return _ctx(request, form=form, errors=errors, lang=lang,
                families=service.families(), macroareas=service.MACROAREAS)


@view_config(route_name='admin_language_new', renderer='admin/language_form.mako')
def language_new(request):
    _require_admin(request)
    if request.method == 'POST':
        _check_post(request)
        try:
            lang = service.create_language(_store(request), request.POST)
            request.session.flash('Added language {0} ({1}).'.format(lang.name, lang.id))
            return HTTPFound(request.route_url('admin'))
        except (service.FormError, StoreError) as e:
            return _language_page(request, request.POST, _fail(request, e))
    return _language_page(request, {}, {})


@view_config(route_name='admin_language_edit', renderer='admin/language_form.mako')
def language_edit(request):
    _require_admin(request)
    lang = _get(models.Variety, request.matchdict['id'])
    _admin_only(request, 'languages', lang.id)
    if request.method == 'POST':
        _check_post(request)
        try:
            service.update_language(_store(request), lang, request.POST)
            request.session.flash('Saved language {0}.'.format(lang.id))
            return HTTPFound(request.route_url('admin'))
        except (service.FormError, StoreError) as e:
            return _language_page(request, request.POST, _fail(request, e), lang)
    return _language_page(request, service.language_form_data(lang), {}, lang)


@view_config(route_name='admin_language_delete', request_method='POST')
def language_delete(request):
    _check_post(request)
    lang = _get(models.Variety, request.matchdict['id'])
    _admin_only(request, 'languages', lang.id)
    try:
        service.delete_language(_store(request), lang)
        request.session.flash('Deleted language {0}.'.format(lang.id))
    except (service.FormError, StoreError) as e:
        request.session.flash('Error: ' + '; '.join(_fail(request, e).values()))
    return HTTPFound(request.route_url('admin'))


# -- segments ------------------------------------------------------------------------------
def _segment_page(request, form, errors, seg=None):
    return _ctx(request, form=form, errors=errors, seg=seg, features=service.FEATURES,
                feature_choices=service.FEATURE_CHOICES, classes=service.SEGMENT_CLASSES,
                defaults=service.class_default_features(), feature_name=service.feature_name)


@view_config(route_name='admin_segment_new', renderer='admin/segment_form.mako')
def segment_new(request):
    _require_admin(request)
    if request.method == 'POST':
        _check_post(request)
        try:
            seg = service.create_segment(_store(request), request.POST)
            request.session.flash('Added segment {0} ({1}).'.format(seg.name, seg.id))
            return HTTPFound(request.route_url('admin'))
        except (service.FormError, StoreError) as e:
            return _segment_page(request, request.POST, _fail(request, e))
    return _segment_page(request, {}, {})


@view_config(route_name='admin_segment_edit', renderer='admin/segment_form.mako')
def segment_edit(request):
    _require_admin(request)
    seg = _get(models.Segment, request.matchdict['id'])
    _admin_only(request, 'segments', seg.id)
    if request.method == 'POST':
        _check_post(request)
        try:
            service.update_segment(_store(request), seg, request.POST)
            request.session.flash('Saved segment {0}.'.format(seg.name))
            return HTTPFound(request.route_url('admin'))
        except (service.FormError, StoreError) as e:
            return _segment_page(request, request.POST, _fail(request, e), seg)
    return _segment_page(request, service.segment_form_data(seg), {}, seg)


@view_config(route_name='admin_segment_delete', request_method='POST')
def segment_delete(request):
    _check_post(request)
    seg = _get(models.Segment, request.matchdict['id'])
    _admin_only(request, 'segments', seg.id)
    try:
        service.delete_segment(_store(request), seg)
        request.session.flash('Deleted segment {0}.'.format(seg.name))
    except (service.FormError, StoreError) as e:
        request.session.flash('Error: ' + '; '.join(_fail(request, e).values()))
    return HTTPFound(request.route_url('admin'))


# -- inventories ---------------------------------------------------------------------------
def _posted_segments(request):
    res = []
    for sid in request.POST.getall('segment_id'):
        seg = DBSession.query(models.Segment).filter(models.Segment.id == sid).first()
        if seg:
            res.append((seg, bool(request.POST.get('marginal_' + sid)),
                        request.POST.get('allophones_' + sid, '')))
    return res


def _inventory_page(request, form, errors, chosen, inv=None):
    return _ctx(request, form=form, errors=errors, inv=inv, chosen=chosen,
                languages=service.languages(), contributors=service.contributors())


@view_config(route_name='admin_inventory_new', renderer='admin/inventory_form.mako')
def inventory_new(request):
    _require_admin(request)
    if request.method == 'POST':
        _check_post(request)
        try:
            inv = service.create_inventory(_store(request), request.POST)
            request.session.flash('Added inventory {0} with {1} segments.'.format(inv.name, inv.count))
            return HTTPFound(request.route_url('admin'))
        except (service.FormError, StoreError) as e:
            return _inventory_page(request, request.POST, _fail(request, e), _posted_segments(request))
    form = {'language_id': request.params.get('language', '')}
    return _inventory_page(request, form, {}, [])


@view_config(route_name='admin_inventory_edit', renderer='admin/inventory_form.mako')
def inventory_edit(request):
    _require_admin(request)
    inv = _get(models.Inventory, request.matchdict['id'])
    _admin_only(request, 'inventories', inv.id)
    if request.method == 'POST':
        _check_post(request)
        try:
            service.update_inventory(_store(request), inv, request.POST)
            request.session.flash('Saved inventory {0}.'.format(inv.name))
            return HTTPFound(request.route_url('admin'))
        except (service.FormError, StoreError) as e:
            return _inventory_page(request, request.POST, _fail(request, e), _posted_segments(request), inv)
    return _inventory_page(request, service.inventory_form_data(inv), {},
                           service.inventory_segments(inv), inv)


@view_config(route_name='admin_inventory_delete', request_method='POST')
def inventory_delete(request):
    _check_post(request)
    inv = _get(models.Inventory, request.matchdict['id'])
    _admin_only(request, 'inventories', inv.id)
    name = inv.name
    try:
        service.delete_inventory(_store(request), inv)
        request.session.flash('Deleted inventory {0}.'.format(name))
    except (service.FormError, StoreError) as e:
        request.session.flash('Error: ' + '; '.join(_fail(request, e).values()))
    return HTTPFound(request.route_url('admin'))


# -- JSON helpers for the forms ------------------------------------------------------------
def _seg_json(s):
    return {'id': s.id, 'name': s.name, 'description': s.description,
            'segment_class': s.segment_class, 'in_inventories': s.in_inventories or 0}


@view_config(route_name='admin_api_segments', renderer='json')
def api_segments(request):
    _require_admin(request)
    if 'symbols' in request.params:
        found, missing, subst = service.segments_by_symbols(request.params['symbols'].split())
        return {'segments': [_seg_json(s) for s in found], 'missing': missing, 'substituted': subst}
    return {'segments': [_seg_json(s) for s in service.search_segments(request.params.get('q', ''))]}


@view_config(route_name='admin_api_segment', renderer='json')
def api_segment(request):
    _require_admin(request)
    seg = _get(models.Segment, request.matchdict['id'])
    d = _seg_json(seg)
    d['features'] = service.segment_features(seg)
    return d
