<%inherit file="../${context.get('request').registry.settings.get('clld.app_template', 'app.mako')}"/>
<%namespace name="a" file="util.mako"/>
<%! active_menu_item = "admin" %>
<%block name="title">Admin</%block>

<%def name="delete_button(route, oid, what)">
    <form method="post" action="${request.route_url(route, id=oid)}" style="display: inline; margin: 0;"
          onsubmit="return confirm('Delete ${what}? This removes it from the database and the CLDF files.');">
        ${a.csrf()}<button type="submit" class="btn btn-mini btn-danger">Delete</button>
    </form>
</%def>

<div class="pull-right">
    <form method="post" action="${request.route_url('admin_logout')}" style="margin: 0;">
        ${a.csrf()}<button type="submit" class="btn btn-small">Log out</button>
    </form>
</div>
<h2>Admin</h2>
${a.messages()}

<p>
    The database currently holds <strong>${counts['languages']}</strong> languages,
    <strong>${counts['inventories']}</strong> inventories and <strong>${counts['segments']}</strong> segments.
    Everything added here is written to the database (visible on the public pages immediately) and
    appended to the CLDF dataset in <code>${store.dir}</code>, so it survives <code>./run-locally.sh initdb</code>.
</p>

<div class="row-fluid">
    <div class="span4">
        <div class="well">
            <h4>Language</h4>
            <p>A language/doculect with Glottocode, coordinates and family.</p>
            <a class="btn btn-primary" href="${request.route_url('admin_language_new')}">Add language</a>
        </div>
    </div>
    <div class="span4">
        <div class="well">
            <h4>Segment</h4>
            <p>A new IPA segment with its distinctive feature values.</p>
            <a class="btn btn-primary" href="${request.route_url('admin_segment_new')}">Add segment</a>
        </div>
    </div>
    <div class="span4">
        <div class="well">
            <h4>Inventory</h4>
            <p>A phoneme inventory for an existing language, built from existing segments.</p>
            <a class="btn btn-primary" href="${request.route_url('admin_inventory_new')}">Add inventory</a>
        </div>
    </div>
</div>

<h3>Added through the admin</h3>
% if not (languages or segments or inventories or sources):
<p class="muted">Nothing yet.</p>
% endif

% if inventories:
<h4>Inventories</h4>
<table class="table table-condensed table-striped">
    <thead><tr><th>ID</th><th>Name</th><th>Language</th><th class="right">Consonants</th><th class="right">Vowels</th><th class="right">Tones</th><th class="right">Total</th><th></th></tr></thead>
    <tbody>
    % for inv in inventories:
    <tr>
        <td>${inv.id}</td>
        <td>${h.link(request, inv)}</td>
        <td>${h.link(request, inv.language) if inv.language else ''}</td>
        <td class="right">${inv.count_consonant}</td><td class="right">${inv.count_vowel}</td>
        <td class="right">${inv.count_tone}</td><td class="right">${inv.count}</td>
        <td class="right" style="white-space: nowrap;">
            <a class="btn btn-mini" href="${request.route_url('admin_inventory_edit', id=inv.id)}">Edit</a>
            ${delete_button('admin_inventory_delete', inv.id, 'inventory ' + inv.name)}
        </td>
    </tr>
    % endfor
    </tbody>
</table>
% endif

% if languages:
<h4>Languages</h4>
<table class="table table-condensed table-striped">
    <thead><tr><th>ID</th><th>Name</th><th>Family</th><th>Macroarea</th><th>Coordinates</th><th>Inventories</th><th></th></tr></thead>
    <tbody>
    % for lang in languages:
    <tr>
        <td>${lang.id}</td>
        <td>${h.link(request, lang)}</td>
        <td>${lang.family.name if lang.family else 'isolate / unknown'}</td>
        <td>${lang.macroarea or ''}</td>
        <td>${'%s, %s' % (lang.latitude, lang.longitude) if lang.latitude is not None else '–'}</td>
        <td>${len(lang.inventories)}
            <a href="${request.route_url('admin_inventory_new', _query={'language': lang.id})}">(add)</a></td>
        <td class="right" style="white-space: nowrap;">
            <a class="btn btn-mini" href="${request.route_url('admin_language_edit', id=lang.id)}">Edit</a>
            ${delete_button('admin_language_delete', lang.id, 'language ' + lang.name)}
        </td>
    </tr>
    % endfor
    </tbody>
</table>
% endif

% if segments:
<h4>Segments</h4>
<table class="table table-condensed table-striped">
    <thead><tr><th>Segment</th><th>Description</th><th>Class</th><th>Inventories</th><th>ID</th><th></th></tr></thead>
    <tbody>
    % for seg in segments:
    <tr>
        <td>${h.link(request, seg)}</td>
        <td>${seg.description}</td>
        <td>${seg.segment_class}</td>
        <td>${seg.in_inventories or 0}</td>
        <td><small class="muted">${seg.id}</small></td>
        <td class="right" style="white-space: nowrap;">
            <a class="btn btn-mini" href="${request.route_url('admin_segment_edit', id=seg.id)}">Edit</a>
            ${delete_button('admin_segment_delete', seg.id, 'segment ' + seg.name)}
        </td>
    </tr>
    % endfor
    </tbody>
</table>
% endif

% if sources:
<h4>Sources</h4>
<p class="muted">Sources added with an inventory are removed automatically when no inventory uses them any more.</p>
<ul>
    % for src in sources:
    <li>${h.link(request, src)} <small class="muted">(${src.id})</small></li>
    % endfor
</ul>
% endif
