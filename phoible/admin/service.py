"""Validation and database operations for the PHOIBLE admin forms.

All functions operate on the current `DBSession` (managed by pyramid_tm) using the app's
clld/phoible models, and mirror every change into the CLDF dataset via `CldfStore`.
"""
import re
import hashlib
import unicodedata
import colorsys
from collections import Counter

from sqlalchemy import func, text, cast, Integer
from clld.db.meta import DBSession
from clld.db.models import common
from clld.lib.bibtex import Record
from clld_glottologfamily_plugin.models import Family
from clld.web.icon import ORDERED_ICONS

from phoible import models
from phoible.scripts.util import feature_name

FEATURES = [
    'tone', 'stress', 'syllabic', 'short', 'long', 'consonantal', 'sonorant', 'continuant',
    'delayedRelease', 'approximant', 'tap', 'trill', 'nasal', 'lateral', 'labial', 'round',
    'labiodental', 'coronal', 'anterior', 'distributed', 'strident', 'dorsal', 'high', 'low',
    'front', 'back', 'tense', 'retractedTongueRoot', 'advancedTongueRoot',
    'periodicGlottalSource', 'epilaryngealSource', 'spreadGlottis', 'constrictedGlottis',
    'fortis', 'raisedLarynxEjective', 'loweredLarynxImplosive', 'click',
]
FEATURE_CHOICES = ['+', '-', '0', '-,+', '+,-']
FEATURE_VALUE_RE = re.compile(r'^([+\-0])(,[+\-0])*$')
SEGMENT_CLASSES = ['consonant', 'vowel', 'tone']
MACROAREAS = ['Africa', 'Australia', 'Eurasia', 'North America', 'Papunesia', 'South America']
GLOTTOCODE_RE = re.compile(r'^[a-z0-9]{4}[0-9]{4}$')
ISO_RE = re.compile(r'^[a-z]{3}$')
URL_RE = re.compile(r'^https?://\S+$')
SOURCE_KEY_RE = re.compile(r'^[^\s,;{}]+$')


class FormError(Exception):
    def __init__(self, errors):
        self.errors = errors
        super().__init__('; '.join('{0}: {1}'.format(k, v) for k, v in errors.items()))


def _s(form, key):
    v = form.get(key)
    return v.strip() if isinstance(v, str) else ''


def _float(errors, form, key, lo, hi):
    v = _s(form, key)
    if not v:
        return None
    try:
        f = float(v)
    except ValueError:
        errors[key] = 'Must be a number.'
        return None
    if not (lo <= f <= hi):
        errors[key] = 'Must be between {0} and {1}.'.format(lo, hi)
        return None
    return f


def nfd(s):
    return unicodedata.normalize('NFD', s)


def unicode_description(symbol):
    names = []
    for c in symbol:
        try:
            names.append(unicodedata.name(c))
        except ValueError:
            names.append('U+{0:04X}'.format(ord(c)))
    return ' - '.join(names)


def segment_id(description):
    # PHOIBLE segment IDs are the upper-cased MD5 hex digest of the description.
    return hashlib.md5(description.encode('utf8')).hexdigest().upper()


def equivalence_class(symbol):
    return ''.join(
        c for c in symbol
        if unicodedata.name(c, 'X').split()[0] not in ['COMBINING', 'MODIFIER'])


def _color(seed):
    h = int(hashlib.md5(seed.encode('utf8')).hexdigest()[:6], 16) / 0xFFFFFF
    r, g, b = colorsys.hsv_to_rgb(h, 0.65, 0.75)
    return '#{0:02x}{1:02x}{2:02x}'.format(int(r * 255), int(g * 255), int(b * 255))


# ---------------------------------------------------------------------------------------
# lookups for the forms
# ---------------------------------------------------------------------------------------
def families():
    return DBSession.query(Family.id, Family.name).order_by(Family.name).all()


def languages():
    return DBSession.query(models.Variety.id, models.Variety.name)\
        .order_by(models.Variety.name).all()


def contributors():
    # only contributors that actually contributed inventories (i.e. rows of contributors.csv)
    return DBSession.query(common.Contributor.id, common.Contributor.name)\
        .join(common.ContributionContributor)\
        .distinct().order_by(common.Contributor.id).all()


def search_segments(q, limit=40):
    """Segments whose symbol starts with / contains `q`, also ignoring diacritics
    (e.g. "tʃ" finds "t̠ʃ"). Prefix matches and frequent segments first."""
    from sqlalchemy import or_, case
    q = nfd(q.strip())
    query = DBSession.query(models.Segment)
    if q:
        eq = equivalence_class(q) or q
        query = query.filter(or_(
            models.Segment.name.contains(q),
            models.Segment.equivalence_class.startswith(eq)))
        query = query.order_by(
            case((models.Segment.name == q, 0), (models.Segment.name.startswith(q), 1),
                 (models.Segment.equivalence_class == eq, 2), else_=3))
    return query.order_by(models.Segment.in_inventories.desc().nullslast(), models.Segment.name)\
        .limit(limit).all()


def _strip_combining(s):
    return ''.join(c for c in s if not unicodedata.combining(c))


def segments_by_symbols(symbols):
    """Exact lookup of symbols; falls back to the most frequent segment that differs only in
    combining diacritics (e.g. "tʃ" -> "t̠ʃ", "tʃʼ" -> "t̠ʃʼ").
    Returns (segments, missing, substitutions)."""
    symbols = [nfd(s) for s in symbols if s]
    found = {s.name: s for s in DBSession.query(models.Segment)
             .filter(models.Segment.name.in_(symbols))}
    res, missing, subst, loose = [], [], {}, None
    for sym in symbols:
        seg = found.get(sym)
        if not seg:
            if loose is None:
                loose = {}
                for cand in DBSession.query(models.Segment)\
                        .order_by(models.Segment.in_inventories.desc().nullslast()):
                    loose.setdefault(_strip_combining(cand.name), cand)
            seg = loose.get(_strip_combining(sym))
            if seg:
                subst[sym] = seg.name
        if seg:
            res.append(seg)
        else:
            missing.append(sym)
    return res, missing, subst


def segment_features(segment):
    by_key = {d.key: d.value for d in segment.data}
    return {f: by_key.get(feature_name(f), '0') for f in FEATURES}


def class_default_features():
    """Most common value per feature for each segment class (data-driven defaults)."""
    res = {}
    rows = DBSession.query(models.Segment.segment_class, common.Parameter_data.key,
                           common.Parameter_data.value, func.count())\
        .join(common.Parameter_data, common.Parameter_data.object_pk == models.Segment.pk)\
        .group_by(models.Segment.segment_class, common.Parameter_data.key,
                  common.Parameter_data.value).all()
    counts = {}
    for cls, key, value, n in rows:
        counts.setdefault((cls, key), Counter())[value] += n
    for cls in SEGMENT_CLASSES:
        res[cls] = {}
        for f in FEATURES:
            c = counts.get((cls, feature_name(f)))
            res[cls][f] = c.most_common(1)[0][0] if c else '0'
    return res


# ---------------------------------------------------------------------------------------
# derived statistics (normally computed by `clld initdb`'s prime_cache)
# ---------------------------------------------------------------------------------------
def update_stats(language_pks=()):
    DBSession.flush()
    m = DBSession.query(models.Inventory).count()
    n = DBSession.query(common.ValueSet.parameter_pk).distinct().count() or 1
    DBSession.execute(text(
        'UPDATE segment SET in_inventories = 0, frequency = 0, total_inventories = :m'), {'m': m})
    DBSession.execute(text(
        'UPDATE segment SET in_inventories = c.cnt, frequency = c.cnt::float / :n '
        'FROM (SELECT parameter_pk, count(*) AS cnt FROM valueset GROUP BY parameter_pk) AS c '
        'WHERE segment.pk = c.parameter_pk'), {'n': n})
    for pk in set(language_pks):
        DBSession.execute(text(
            'UPDATE variety SET count_inventories = '
            '(SELECT count(*) FROM inventory WHERE language_pk = :pk) WHERE pk = :pk'),
            {'pk': pk})
    DBSession.expire_all()


# ---------------------------------------------------------------------------------------
# languages
# ---------------------------------------------------------------------------------------
def validate_language(form, existing=None):
    errors, d = {}, {}
    d['id'] = existing.id if existing else _s(form, 'id').lower()
    if not existing:
        if not d['id']:
            errors['id'] = 'Required.'
        elif not GLOTTOCODE_RE.match(d['id']):
            errors['id'] = 'Must be a Glottocode: 4 letters/digits followed by 4 digits, e.g. abcd1234.'
        elif DBSession.query(common.Language).filter(common.Language.id == d['id']).count():
            errors['id'] = 'A language with ID {0} already exists.'.format(d['id'])
    d['name'] = _s(form, 'name')
    if not d['name']:
        errors['name'] = 'Required.'
    d['macroarea'] = _s(form, 'macroarea') or None
    if d['macroarea'] and d['macroarea'] not in MACROAREAS:
        errors['macroarea'] = 'Unknown macroarea.'
    d['latitude'] = _float(errors, form, 'latitude', -90, 90)
    d['longitude'] = _float(errors, form, 'longitude', -180, 180)
    if 'latitude' not in errors and 'longitude' not in errors and \
            (d['latitude'] is None) != (d['longitude'] is None):
        errors['latitude' if d['latitude'] is None else 'longitude'] = \
            'Give both latitude and longitude, or neither.'
    d['iso'] = _s(form, 'iso').lower() or None
    if d['iso'] and not ISO_RE.match(d['iso']):
        errors['iso'] = 'ISO 639-3 codes are three lowercase letters.'
    d['family_id'] = _s(form, 'family_id').lower() or None
    d['family_name'] = _s(form, 'family_name') or None
    if d['family_id']:
        if not GLOTTOCODE_RE.match(d['family_id']):
            errors['family_id'] = 'Must be a Glottocode, e.g. abcd1234.'
        else:
            fam = DBSession.query(Family).filter(Family.id == d['family_id']).first()
            if fam:
                d['family_name'] = d['family_name'] or fam.name
            elif not d['family_name']:
                errors['family_name'] = 'Family {0} is new: give its name.'.format(d['family_id'])
    elif d['family_name']:
        errors['family_id'] = 'Give the Glottocode of the family (or leave both empty).'
    if errors:
        raise FormError(errors)
    return d


def _identifier(type_, name):
    prefix = {'iso639-3': 'iso', 'glottolog': 'glottolog'}[type_]
    oid = '{0}:{1}'.format(prefix, name)
    ident = DBSession.query(common.Identifier).filter(common.Identifier.id == oid).first()
    if not ident:
        ident = common.Identifier(id=oid, name=name, type=type_)
        DBSession.add(ident)
    return ident


def _set_identifiers(lang, iso):
    for li in list(lang.languageidentifier):
        DBSession.delete(li)
    DBSession.flush()
    DBSession.add(common.LanguageIdentifier(language=lang, identifier=_identifier('glottolog', lang.id)))
    if iso:
        DBSession.add(common.LanguageIdentifier(language=lang, identifier=_identifier('iso639-3', iso)))


def _family(store, d):
    if not d['family_id']:
        return None
    fam = DBSession.query(Family).filter(Family.id == d['family_id']).first()
    if not fam:
        icons = [getattr(i, 'name', i) for i in ORDERED_ICONS]
        n = DBSession.query(Family).count()
        fam = Family(
            id=d['family_id'], name=d['family_name'],
            description='http://glottolog.org/resource/languoid/id/' + d['family_id'],
            jsondata=dict(icon=icons[n % len(icons)]))
        DBSession.add(fam)
        store.register('families', fam.id)
    return fam


def _language_color(fam, lid):
    if fam:
        for l in DBSession.query(models.Variety).filter(models.Variety.family_pk == fam.pk).limit(1):
            if l.jsondata and l.jsondata.get('color'):
                return l.jsondata['color']
    return _color(fam.id if fam else lid)


def _language_row(d):
    return {
        'ID': d['id'], 'Name': d['name'], 'Macroarea': d['macroarea'],
        'Latitude': d['latitude'], 'Longitude': d['longitude'], 'Glottocode': d['id'],
        'ISO639P3code': d['iso'], 'Family_Glottocode': d['family_id'],
        'Family_Name': d['family_name'],
    }


def create_language(store, form):
    d = validate_language(form)
    fam = _family(store, d)
    DBSession.flush()
    lang = models.Variety(
        id=d['id'], name=d['name'], macroarea=d['macroarea'],
        latitude=d['latitude'], longitude=d['longitude'], family=fam,
        count_inventories=0, jsondata={'color': _language_color(fam, d['id'])})
    DBSession.add(lang)
    DBSession.flush()
    _set_identifiers(lang, d['iso'])
    DBSession.flush()
    store.append('languages', [_language_row(d)])
    store.register('languages', lang.id)
    return lang


def update_language(store, lang, form):
    d = validate_language(form, existing=lang)
    fam = _family(store, d)
    DBSession.flush()
    lang.name, lang.macroarea = d['name'], d['macroarea']
    lang.latitude, lang.longitude = d['latitude'], d['longitude']
    if fam is not lang.family:
        lang.family = fam
        lang.jsondata = dict(lang.jsondata or {}, color=_language_color(fam, lang.id))
    _set_identifiers(lang, d['iso'])
    DBSession.flush()
    store.replace('languages', _language_row(d))
    return lang


def language_form_data(lang):
    iso = [i.name for i in lang.identifiers if i.type == 'iso639-3']
    return {
        'id': lang.id, 'name': lang.name, 'macroarea': lang.macroarea or '',
        'latitude': '' if lang.latitude is None else lang.latitude,
        'longitude': '' if lang.longitude is None else lang.longitude,
        'iso': iso[0] if iso else '',
        'family_id': lang.family.id if lang.family else '',
        'family_name': lang.family.name if lang.family else '',
    }


def delete_language(store, lang):
    if lang.inventories:
        raise FormError({'language': 'Delete the inventories of {0} first ({1}).'.format(
            lang.name, ', '.join(i.id for i in lang.inventories))})
    fam = lang.family
    idents = [li.identifier for li in lang.languageidentifier]
    for li in list(lang.languageidentifier):
        DBSession.delete(li)
    DBSession.flush()
    for ident in idents:
        if not DBSession.query(common.LanguageIdentifier)\
                .filter(common.LanguageIdentifier.identifier_pk == ident.pk).count():
            DBSession.delete(ident)
    DBSession.delete(lang)
    DBSession.flush()
    if fam and store.is_admin_added('families', fam.id) and \
            not DBSession.query(models.Variety).filter(models.Variety.family_pk == fam.pk).count():
        DBSession.delete(fam)
        store.register('families', fam.id, add=False)
    store.remove('languages', ids=[lang.id])
    store.register('languages', lang.id, add=False)


# ---------------------------------------------------------------------------------------
# segments
# ---------------------------------------------------------------------------------------
def validate_segment(form, existing=None):
    errors, d = {}, {}
    if existing:
        d['name'], d['id'] = existing.name, existing.id
        d['description'] = _s(form, 'description') or existing.description
    else:
        d['name'] = nfd(_s(form, 'name'))
        if not d['name']:
            errors['name'] = 'Required.'
        elif DBSession.query(common.Parameter).filter(common.Parameter.name == d['name']).count():
            other = DBSession.query(common.Parameter).filter(common.Parameter.name == d['name']).one()
            errors['name'] = 'Segment {0} already exists (ID {1}).'.format(d['name'], other.id)
        d['description'] = _s(form, 'description') or (unicode_description(d['name']) if d['name'] else '')
        d['id'] = segment_id(d['description']) if d['description'] else ''
        if 'name' not in errors and d['id'] and \
                DBSession.query(common.Parameter).filter(common.Parameter.id == d['id']).count():
            errors['description'] = 'A segment with this description (ID {0}) already exists.'.format(d['id'])
    d['segment_class'] = _s(form, 'segment_class')
    if d['segment_class'] not in SEGMENT_CLASSES:
        errors['segment_class'] = 'Choose consonant, vowel or tone.'
    d['features'] = {}
    bad = []
    for f in FEATURES:
        v = _s(form, 'f_' + f) or '0'
        if not FEATURE_VALUE_RE.match(v):
            bad.append(f)
        d['features'][f] = v
    if bad:
        errors['features'] = 'Invalid value for: {0} (use +, - or 0, or a comma-separated ' \
                             'contour such as -,+).'.format(', '.join(bad))
    if errors:
        raise FormError(errors)
    return d


def _segment_row(d):
    row = {'ID': d['id'], 'Name': d['name'], 'Description': d['description'],
           'SegmentClass': d['segment_class']}
    row.update(d['features'])
    return row


def _set_segment_data(seg, row):
    for pd in list(seg.data):
        DBSession.delete(pd)
    DBSession.flush()
    # same keys and ordering as phoible/scripts/initializedb.py
    for i, (k, v) in enumerate(sorted(row.items())):
        if k not in ['ID', 'Name', 'Description', 'SegmentClass']:
            DBSession.add(common.Parameter_data(key=feature_name(k), value=v, ord=i, object_pk=seg.pk))


def create_segment(store, form):
    d = validate_segment(form)
    seg = models.Segment(
        id=d['id'], name=d['name'], description=d['description'],
        segment_class=d['segment_class'], equivalence_class=equivalence_class(d['name']),
        in_inventories=0, frequency=0,
        total_inventories=DBSession.query(models.Inventory).count(), jsondata={})
    DBSession.add(seg)
    DBSession.flush()
    row = _segment_row(d)
    _set_segment_data(seg, row)
    DBSession.flush()
    store.append('parameters', [row])
    store.register('segments', seg.id)
    return seg


def update_segment(store, seg, form):
    d = validate_segment(form, existing=seg)
    seg.description, seg.segment_class = d['description'], d['segment_class']
    row = _segment_row(d)
    _set_segment_data(seg, row)
    DBSession.flush()
    store.replace('parameters', row)
    # inventory counts depend on segment classes:
    for inv in {vs.contribution for vs in seg.valuesets}:
        _update_inventory_counts(store, inv)
    return seg


def segment_form_data(seg):
    d = {'name': seg.name, 'description': seg.description, 'segment_class': seg.segment_class}
    d.update({'f_' + k: v for k, v in segment_features(seg).items()})
    return d


def delete_segment(store, seg):
    if seg.valuesets:
        raise FormError({'segment': 'Segment {0} is used in {1} inventories; remove it from '
                                    'those first.'.format(seg.name, len(seg.valuesets))})
    for pd in list(seg.data):
        DBSession.delete(pd)
    DBSession.delete(seg)
    DBSession.flush()
    store.remove('parameters', ids=[seg.id])
    store.register('segments', seg.id, add=False)


# ---------------------------------------------------------------------------------------
# inventories
# ---------------------------------------------------------------------------------------
def parse_bibtex(s):
    s = (s or '').strip()
    if not s:
        return []
    chunks = [c for c in re.split(r'(?m)^\s*(?=@\w+\s*\{)', s) if c.strip()]
    recs = []
    for chunk in chunks:
        chunk = chunk.strip()
        if not chunk.startswith('@'):
            raise ValueError('Every BibTeX entry must start with @type{key, ...')
        rec = Record.from_string(chunk, lowercase=True)
        if not rec.id or not SOURCE_KEY_RE.match(rec.id):
            raise ValueError('Could not read the citation key of: {0}'.format(chunk[:60]))
        recs.append((rec, chunk))
    return recs


def validate_inventory(form, existing=None):
    errors, d = {}, {}
    lid = _s(form, 'language_id')
    d['language'] = DBSession.query(models.Variety).filter(models.Variety.id == lid).first() if lid else None
    if not lid:
        errors['language_id'] = 'Required.'
    elif not d['language']:
        errors['language_id'] = 'Unknown language {0}.'.format(lid)
    cid = _s(form, 'contributor_id')
    d['contributor'] = DBSession.query(common.Contributor).filter(common.Contributor.id == cid).first() if cid else None
    if not d['contributor']:
        errors['contributor_id'] = 'Choose a contributor.'
    d['name'] = _s(form, 'name') or (d['language'].name if d['language'] else '')
    d['url'] = _s(form, 'url') or None
    if d['url'] and not URL_RE.match(d['url']):
        errors['url'] = 'Must be an http(s) URL.'

    # sources
    keys = [k for k in re.split(r'[;,\s]+', _s(form, 'source_keys')) if k]
    try:
        new = parse_bibtex(form.get('bibtex'))
    except Exception as e:  # noqa
        new = []
        errors['bibtex'] = 'Could not parse BibTeX: {0}'.format(e)
    new_ids = [r.id for r, _ in new]
    dup_new = [k for k, n in Counter(new_ids).items() if n > 1]
    clash = [k for k in new_ids if DBSession.query(common.Source).filter(common.Source.id == k).count()]
    if dup_new or clash:
        errors['bibtex'] = 'Source key(s) already exist: {0}. Refer to them under "Existing ' \
                           'source keys" instead.'.format(', '.join(dup_new + clash))
    unknown = [k for k in keys if k not in new_ids and
               not DBSession.query(common.Source).filter(common.Source.id == k).count()]
    if unknown:
        errors['source_keys'] = 'Unknown source key(s): {0}.'.format(', '.join(unknown))
    d['source_keys'] = list(dict.fromkeys(keys + new_ids))
    d['new_sources'] = new

    # segments
    ids = form.getall('segment_id') if hasattr(form, 'getall') else form.get('segment_id', [])
    if isinstance(ids, str):
        ids = [ids]
    d['segments'] = []
    seen, missing = set(), []
    for sid in ids:
        if sid in seen:
            continue
        seen.add(sid)
        seg = DBSession.query(models.Segment).filter(models.Segment.id == sid).first()
        if not seg:
            missing.append(sid)
            continue
        allophones = ' '.join(nfd(_s(form, 'allophones_' + sid)).split())
        d['segments'].append((seg, bool(form.get('marginal_' + sid)), allophones))
    if missing:
        errors['segments'] = 'Unknown segment ID(s): {0}.'.format(', '.join(missing))
    elif not d['segments']:
        errors['segments'] = 'Add at least one segment.'
    if errors:
        raise FormError(errors)
    return d


def _next_id(store, table, query):
    db_max = query.scalar() or 0
    csv_max = max([int(i) for i in store.ids(table) if i.isdigit()] or [0])
    return max(db_max, csv_max) + 1


def _counts(segments):
    c = Counter(s.segment_class for s in segments)
    return {'consonant': c['consonant'], 'vowel': c['vowel'], 'tone': c['tone'],
            'total': len(segments)}


def _inventory_row(inv, contributor_id, name, keys, counts):
    return {
        'ID': inv.id, 'Name': name, 'Contributor_ID': contributor_id,
        'Source': ';'.join(keys), 'URL': inv.source_url,
        'count_phonemes': counts['total'], 'count_consonants': counts['consonant'],
        'count_vowels': counts['vowel'], 'count_tones': counts['tone'],
    }


def _add_sources(store, new_sources):
    from phoible.scripts.initializedb import bibtex2source
    for rec, raw in new_sources:
        DBSession.add(bibtex2source(rec))
        store.register('sources', rec.id)
    store.append_bib([raw for _, raw in new_sources])
    DBSession.flush()


def _add_phonemes(store, inv, lang, sources, segments):
    next_vid = _next_id(store, 'values', DBSession.query(func.max(cast(common.Value.id, Integer)))
                        .filter(common.Value.id.op('~')('^[0-9]+$')))
    rows = []
    for seg, marginal, allophones in segments:
        vid = str(next_vid)
        next_vid += 1
        vs = common.ValueSet(id=vid, contribution=inv, language=lang, parameter=seg)
        for src in sources:
            DBSession.add(common.ValueSetReference(source=src, valueset=vs))
        DBSession.add(models.Phoneme(
            id=vid, name='%s %s' % (seg.name, inv.name), allophones=allophones or None,
            marginal=marginal, valueset=vs))
        rows.append({
            'ID': vid, 'Language_ID': lang.id, 'Parameter_ID': seg.id, 'Value': seg.name,
            'Source': ';'.join(s.id for s in sources), 'Marginal': marginal,
            'Allophones': allophones, 'Contribution_ID': inv.id})
    DBSession.flush()
    store.append('values', rows)


def _remove_phonemes(store, inv):
    for vs in list(inv.valuesets):
        for ref in list(vs.references):
            DBSession.delete(ref)
        for v in list(vs.values):
            DBSession.delete(v)
        DBSession.delete(vs)
    DBSession.flush()
    store.remove('values', where=lambda r: r['Contribution_ID'] == inv.id)


def create_inventory(store, form):
    d = validate_inventory(form)
    _add_sources(store, d['new_sources'])
    sources = [DBSession.query(common.Source).filter(common.Source.id == k).one() for k in d['source_keys']]
    lang, contrib = d['language'], d['contributor']
    iid = str(_next_id(store, 'contributions', DBSession.query(func.max(cast(common.Contribution.id, Integer)))
                       .filter(common.Contribution.id.op('~')('^[0-9]+$'))))
    counts = _counts([s for s, _, _ in d['segments']])
    inv = models.Inventory(
        id=iid, name='{0} ({1} {2})'.format(d['name'], contrib.id.upper(), iid),
        source_url=d['url'], language=lang, jsondata={},
        count_tone=counts['tone'], count_vowel=counts['vowel'], count_consonant=counts['consonant'])
    DBSession.add(inv)
    DBSession.add(common.ContributionContributor(contribution=inv, contributor=contrib))
    for src in sources:
        DBSession.add(common.ContributionReference(contribution=inv, source=src))
    DBSession.flush()
    _add_phonemes(store, inv, lang, sources, d['segments'])
    store.append('contributions', [_inventory_row(inv, contrib.id, d['name'], d['source_keys'], counts)])
    store.register('inventories', inv.id)
    update_stats([lang.pk])
    return inv


def _inventory_base_name(inv):
    m = re.match(r'^(.*) \([^()]+ {0}\)$'.format(re.escape(inv.id)), inv.name)
    return m.group(1) if m else inv.name


def _update_inventory_counts(store, inv):
    counts = _counts([vs.parameter for vs in inv.valuesets])
    inv.count_tone, inv.count_vowel, inv.count_consonant = counts['tone'], counts['vowel'], counts['consonant']
    contrib = inv.primary_contributors[0] if inv.primary_contributors else None
    keys = [r.source.id for r in inv.references]
    store.replace('contributions', _inventory_row(
        inv, contrib.id if contrib else '', _inventory_base_name(inv), keys, counts))


def update_inventory(store, inv, form):
    d = validate_inventory(form, existing=inv)
    old_lang_pk = inv.language_pk
    old_sources = [r.source for r in inv.references]
    _add_sources(store, d['new_sources'])
    sources = [DBSession.query(common.Source).filter(common.Source.id == k).one() for k in d['source_keys']]
    lang, contrib = d['language'], d['contributor']
    _remove_phonemes(store, inv)
    for r in list(inv.references):
        DBSession.delete(r)
    for cc in list(inv.contributor_assocs):
        DBSession.delete(cc)
    DBSession.flush()
    counts = _counts([s for s, _, _ in d['segments']])
    inv.name = '{0} ({1} {2})'.format(d['name'], contrib.id.upper(), inv.id)
    inv.source_url, inv.language = d['url'], lang
    inv.count_tone, inv.count_vowel, inv.count_consonant = counts['tone'], counts['vowel'], counts['consonant']
    DBSession.add(common.ContributionContributor(contribution=inv, contributor=contrib))
    for src in sources:
        DBSession.add(common.ContributionReference(contribution=inv, source=src))
    DBSession.flush()
    _add_phonemes(store, inv, lang, sources, d['segments'])
    store.replace('contributions', _inventory_row(inv, contrib.id, d['name'], d['source_keys'], counts))
    _cleanup_sources(store, old_sources)
    update_stats([lang.pk, old_lang_pk])
    return inv


def inventory_form_data(inv):
    contrib = inv.primary_contributors[0] if inv.primary_contributors else None
    return {
        'language_id': inv.language.id if inv.language else '',
        'contributor_id': contrib.id if contrib else '',
        'name': _inventory_base_name(inv), 'url': inv.source_url or '',
        'source_keys': '; '.join(r.source.id for r in inv.references), 'bibtex': '',
    }


def inventory_segments(inv):
    res = []
    for vs in sorted(inv.valuesets, key=lambda v: int(v.id) if v.id.isdigit() else 0):
        v = vs.values[0] if vs.values else None
        res.append((vs.parameter, bool(v and v.marginal), (v.allophones or '') if v else ''))
    return res


def _cleanup_sources(store, sources):
    """Delete admin-added sources that are no longer referenced by anything."""
    DBSession.flush()
    gone = []
    for src in sources:
        if not store.is_admin_added('sources', src.id):
            continue
        used = DBSession.query(common.ContributionReference).filter_by(source_pk=src.pk).count() + \
            DBSession.query(common.ValueSetReference).filter_by(source_pk=src.pk).count() + \
            DBSession.query(models.ContributorReference).filter_by(source_pk=src.pk).count()
        if not used:
            DBSession.delete(src)
            store.register('sources', src.id, add=False)
            gone.append(src.id)
    if gone:
        DBSession.flush()
        store.remove_bib(gone)
    return gone


def delete_inventory(store, inv):
    lang_pk = inv.language_pk
    sources = [r.source for r in inv.references]
    _remove_phonemes(store, inv)
    for r in list(inv.references):
        DBSession.delete(r)
    for cc in list(inv.contributor_assocs):
        DBSession.delete(cc)
    DBSession.flush()
    DBSession.delete(inv)
    DBSession.flush()
    store.remove('contributions', ids=[inv.id])
    store.register('inventories', inv.id, add=False)
    _cleanup_sources(store, sources)
    update_stats([lang_pk] if lang_pk else [])
