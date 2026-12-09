<%inherit file="../${context.get('request').registry.settings.get('clld.app_template', 'app.mako')}"/>
<%namespace name="a" file="util.mako"/>
<%! active_menu_item = "admin" %>
<%! import json %>
<%block name="title">${'Edit' if seg else 'Add'} segment</%block>
<% cls = v('segment_class') or 'consonant' %>
<% fresh = not form %>

${a.breadcrumb(('Edit segment ' + seg.name) if seg else 'Add segment')}
<h2>${('Edit segment ' + seg.name) if seg else 'Add a segment'}</h2>
${a.messages()}

<form method="post" class="form-horizontal"
      action="${request.route_url('admin_segment_edit', id=seg.id) if seg else request.route_url('admin_segment_new')}">
    ${a.csrf()}
    <fieldset>
        <legend>Segment</legend>
        % if seg:
        <div class="control-group">
            <label class="control-label">IPA symbol</label>
            <div class="controls"><span class="uneditable-input" style="font-size: 1.3em;">${seg.name}</span>
                <p class="help-block"><small>ID ${seg.id} (the symbol and ID cannot be changed).</small></p></div>
        </div>
        % else:
        ${a.field('name', 'IPA symbol', required=True, placeholder='e.g. t̠ʃʰ', klass='input-medium', help='Stored in Unicode NFD, like the rest of PHOIBLE.')}
        % endif
        ${a.field('description', 'Description', placeholder='filled in from the Unicode character names', klass='input-xxlarge', help='Leave empty to use the Unicode character names. The segment ID is the MD5 hash of this description, as in PHOIBLE.' if not seg else None)}
        <%a:field name="segment_class" label="Segment class" required="${True}">
            <select id="segment_class" name="segment_class">
                % for c in classes:
                <option value="${c}"${' selected' if cls == c else ''}>${c}</option>
                % endfor
            </select>
        </%a:field>
    </fieldset>
    <fieldset>
        <legend>Distinctive features</legend>
        % if 'features' in errors:
        <div class="alert alert-error">${errors['features']}</div>
        % endif
        <div class="control-group">
            <label class="control-label" for="copy_from">Copy values from</label>
            <div class="controls">
                <input type="text" id="copy_from" class="input-small" placeholder="e.g. tʃ"/>
                <button type="button" class="btn" id="copy_btn">Copy features</button>
                <button type="button" class="btn" id="defaults_btn">Reset to class defaults</button>
                <span class="help-inline" id="copy_msg"></span>
                <p class="help-block"><small>Defaults are the most common value of each feature among existing segments of the chosen class.</small></p>
            </div>
        </div>
        <table class="table table-condensed" style="width: auto;">
            <tbody>
            <% rows = [features[i:i + 3] for i in range(0, len(features), 3)] %>
            % for row in rows:
            <tr>
                % for f in row:
                <% cur = v('f_' + f) or defaults[cls][f] %>
                <td style="text-align: right; padding-left: 2em;"><label for="f_${f}" style="margin: 0;">${feature_name(f)}</label></td>
                <td>
                    <select id="f_${f}" name="f_${f}" class="input-mini feature" data-feature="${f}">
                        % for c in (feature_choices if cur in feature_choices else feature_choices + [cur]):
                        <option value="${c}"${' selected' if c == cur else ''}>${c}</option>
                        % endfor
                    </select>
                </td>
                % endfor
            </tr>
            % endfor
            </tbody>
        </table>
    </fieldset>
    <div class="form-actions">
        <button type="submit" class="btn btn-primary">${'Save' if seg else 'Add segment'}</button>
        <a class="btn" href="${request.route_url('admin')}">Cancel</a>
    </div>
</form>
<script>
$(function() {
    var defaults = ${json.dumps(defaults).replace('</', '<\\/')|n};
    var touched = ${'true' if not fresh else 'false'};
    function setValue(sel, val) {
        var $s = $(sel);
        if (!$s.find('option').filter(function() { return this.value === val; }).length) {
            $s.append($('<option>').val(val).text(val));
        }
        $s.val(val);
    }
    function applyDefaults() {
        var d = defaults[$('#segment_class').val()];
        $('select.feature').each(function() { setValue(this, d[$(this).data('feature')]); });
    }
    $('select.feature').on('change', function() { touched = true; });
    $('#segment_class').on('change', function() { if (!touched) { applyDefaults(); } });
    $('#defaults_btn').on('click', function() { applyDefaults(); touched = false; });
    $('#copy_btn').on('click', function() {
        var sym = $('#copy_from').val().trim();
        if (!sym) { return; }
        $.getJSON('${request.route_url('admin_api_segments')}', {symbols: sym}, function(res) {
            if (!res.segments.length) { $('#copy_msg').text('No segment ' + sym + ' found.'); return; }
            $.getJSON('${request.route_url('admin_api_segments')}/' + res.segments[0].id, function(seg) {
                $.each(seg.features, function(k, val) { setValue('#f_' + k, val); });
                $('#segment_class').val(seg.segment_class);
                touched = true;
                $('#copy_msg').text('Copied the features of ' + seg.name + ' (' + seg.description + ')' +
                    (seg.name !== sym ? ', the closest match for ' + sym : '') + '.');
            });
        });
    });
});
</script>
