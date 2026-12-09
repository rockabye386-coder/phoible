<%inherit file="../${context.get('request').registry.settings.get('clld.app_template', 'app.mako')}"/>
<%namespace name="a" file="util.mako"/>
<%! active_menu_item = "admin" %>
<%block name="title">${'Edit' if inv else 'Add'} inventory</%block>

<%def name="segrow(seg, marginal, allophones)">
    <tr data-id="${seg.id}" data-class="${seg.segment_class}">
        <td style="font-size: 1.3em;">${seg.name}<input type="hidden" name="segment_id" value="${seg.id}"/></td>
        <td>${seg.segment_class}</td>
        <td><small>${seg.description}</small></td>
        <td style="text-align: center;"><input type="checkbox" name="marginal_${seg.id}" value="1"${' checked' if marginal else ''}/></td>
        <td><input type="text" class="input-medium" name="allophones_${seg.id}" value="${allophones}" placeholder="space-separated"/></td>
        <td><button type="button" class="btn btn-mini remove-seg" title="Remove">&times;</button></td>
    </tr>
</%def>

${a.breadcrumb(('Edit inventory ' + inv.id) if inv else 'Add inventory')}
<h2>${('Edit inventory ' + inv.name) if inv else 'Add an inventory'}</h2>
${a.messages()}

<form method="post" class="form-horizontal" id="inventory-form"
      action="${request.route_url('admin_inventory_edit', id=inv.id) if inv else request.route_url('admin_inventory_new')}">
    ${a.csrf()}
    <fieldset>
        <legend>Inventory</legend>
        ${a.field('language_id', 'Language', required=True, placeholder='Glottocode, e.g. kore1280', klass='input-xlarge', help='Start typing a name or Glottocode. <a href="' + request.route_url('admin_language_new') + '">Add a new language</a> first if it is missing.')}
        <datalist id="languages">
            % for lid, lname in languages:
            <option value="${lid}">${lname}</option>
            % endfor
        </datalist>
        <%a:field name="contributor_id" label="Contributor" required="${True}">
            <select id="contributor_id" name="contributor_id" class="input-xxlarge">
                <option value="">–</option>
                % for cid, cname in contributors:
                <option value="${cid}"${' selected' if v('contributor_id') == cid else ''}>${cid}: ${cname}</option>
                % endfor
            </select>
        </%a:field>
        ${a.field('name', 'Inventory name', placeholder='defaults to the language name', klass='input-xlarge', help='Shown as <i>Name (CONTRIBUTOR ID)</i>, e.g. <i>Korean (SPA 1)</i>. The inventory ID is assigned automatically.')}
        ${a.field('url', 'URL', placeholder='https://…', klass='input-xxlarge')}
    </fieldset>
    <fieldset>
        <legend>Sources</legend>
        ${a.field('source_keys', 'Existing source keys', placeholder='e.g. cho1967; martin1951', klass='input-xxlarge', help='Citation keys of sources already in PHOIBLE, separated by ; or spaces.')}
        <%a:field name="bibtex" label="New sources (BibTeX)" help="Paste one or more BibTeX entries for sources that are not in PHOIBLE yet; they are added to sources.bib.">
            <textarea id="bibtex" name="bibtex" rows="5" class="input-xxlarge" style="font-family: monospace;"
                      placeholder="@book{doe2020, author = {Doe, Jane}, title = {A grammar of …}, year = {2020}}">${v('bibtex')}</textarea>
        </%a:field>
    </fieldset>
    <fieldset>
        <legend>Segments</legend>
        % if 'segments' in errors:
        <div class="alert alert-error">${errors['segments']}</div>
        % endif
        <div class="control-group">
            <label class="control-label" for="seg_search">Search segments</label>
            <div class="controls" style="position: relative;">
                <input type="text" id="seg_search" class="input-medium" autocomplete="off" placeholder="IPA, e.g. tʃ"/>
                <span class="help-inline"><a href="${request.route_url('admin_segment_new')}">Add a new segment</a></span>
                <ul id="seg_results" class="dropdown-menu" style="max-height: 300px; overflow-y: auto;"></ul>
            </div>
        </div>
        <div class="control-group">
            <label class="control-label" for="seg_bulk">Add several</label>
            <div class="controls">
                <input type="text" id="seg_bulk" class="input-xxlarge" placeholder="space-separated symbols, e.g. p t k a i u"/>
                <button type="button" class="btn" id="seg_bulk_btn">Add</button>
                <span class="help-inline" id="seg_bulk_msg"></span>
            </div>
        </div>
        <p id="seg_counts" class="lead" style="font-size: 1em;"></p>
        <table class="table table-condensed table-striped" id="chosen">
            <thead><tr><th>Segment</th><th>Class</th><th>Description</th><th>Marginal</th><th>Allophones</th><th></th></tr></thead>
            <tbody>
            % for seg, marginal, allophones in chosen:
            ${segrow(seg, marginal, allophones)}
            % endfor
            </tbody>
        </table>
    </fieldset>
    <div class="form-actions">
        <button type="submit" class="btn btn-primary">${'Save' if inv else 'Add inventory'}</button>
        <a class="btn" href="${request.route_url('admin')}">Cancel</a>
    </div>
</form>
<script>
$(function() {
    var api = '${request.route_url('admin_api_segments')}';
    $('#language_id').attr('list', 'languages');
    function esc(s) { return $('<div>').text(s).html(); }
    function updateCounts() {
        var c = {consonant: 0, vowel: 0, tone: 0}, n = 0;
        $('#chosen tbody tr').each(function() { c[$(this).data('class')] = (c[$(this).data('class')] || 0) + 1; n++; });
        $('#seg_counts').html('<strong>' + n + '</strong> segments: ' + c.consonant + ' consonants, ' +
            c.vowel + ' vowels, ' + c.tone + ' tones <small class="muted">(computed automatically)</small>');
    }
    function addSeg(s) {
        if ($('#chosen tbody tr[data-id="' + s.id + '"]').length) { return false; }
        var row = $('<tr>').attr('data-id', s.id).attr('data-class', s.segment_class);
        row.append($('<td style="font-size: 1.3em;">').text(s.name)
            .append($('<input type="hidden" name="segment_id">').val(s.id)));
        row.append($('<td>').text(s.segment_class));
        row.append($('<td>').append($('<small>').text(s.description)));
        row.append($('<td style="text-align: center;">').append($('<input type="checkbox" value="1">').attr('name', 'marginal_' + s.id)));
        row.append($('<td>').append($('<input type="text" class="input-medium" placeholder="space-separated">')
            .attr('name', 'allophones_' + s.id).val(s.name)));
        row.append($('<td><button type="button" class="btn btn-mini remove-seg" title="Remove">&times;</button></td>'));
        $('#chosen tbody').append(row);
        updateCounts();
        return true;
    }
    $('#chosen').on('click', '.remove-seg', function() { $(this).closest('tr').remove(); updateCounts(); });
    var timer;
    $('#seg_search').on('input', function() {
        clearTimeout(timer);
        var q = this.value.trim();
        if (!q) { $('#seg_results').hide(); return; }
        timer = setTimeout(function() {
            $.getJSON(api, {q: q}, function(res) {
                var ul = $('#seg_results').empty();
                if (!res.segments.length) { ul.append('<li class="disabled"><a href="#">No match</a></li>'); }
                $.each(res.segments, function(i, s) {
                    $('<li>').append($('<a href="#">').html('<span style="font-size: 1.3em;">' + esc(s.name) +
                        '</span> <small class="muted">' + esc(s.segment_class) + ', in ' + s.in_inventories +
                        ' inventories — ' + esc(s.description) + '</small>').data('seg', s)).appendTo(ul);
                });
                ul.show();
            });
        }, 200);
    }).on('keydown', function(e) {
        if (e.keyCode === 13) { e.preventDefault(); $('#seg_results li a').first().click(); }
    });
    $('#seg_results').on('click', 'a', function(e) {
        e.preventDefault();
        var s = $(this).data('seg');
        if (s) { addSeg(s); $('#seg_search').val('').focus(); $('#seg_results').hide(); }
    });
    $(document).on('click', function(e) { if (!$(e.target).closest('#seg_results, #seg_search').length) { $('#seg_results').hide(); } });
    $('#seg_bulk_btn').on('click', function() {
        var syms = $('#seg_bulk').val().trim();
        if (!syms) { return; }
        $.getJSON(api, {symbols: syms}, function(res) {
            var added = 0;
            $.each(res.segments, function(i, s) { if (addSeg(s)) { added++; } });
            var sub = $.map(res.substituted, function(v, k) { return k + ' → ' + v; });
            $('#seg_bulk_msg').text('Added ' + added + '.' + (sub.length ? ' Matched with PHOIBLE diacritics: ' + sub.join(', ') + '.' : '') +
                (res.missing.length ? ' Not found: ' + res.missing.join(' ') : ''));
            if (!res.missing.length) { $('#seg_bulk').val(''); }
        });
    });
    $('#seg_bulk').on('keydown', function(e) { if (e.keyCode === 13) { e.preventDefault(); $('#seg_bulk_btn').click(); } });
    updateCounts();
});
</script>
