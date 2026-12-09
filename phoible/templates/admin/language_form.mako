<%inherit file="../${context.get('request').registry.settings.get('clld.app_template', 'app.mako')}"/>
<%namespace name="a" file="util.mako"/>
<%! active_menu_item = "admin" %>
<%block name="title">${'Edit' if lang else 'Add'} language</%block>

${a.breadcrumb(('Edit language ' + lang.id) if lang else 'Add language')}
<h2>${('Edit language ' + lang.name) if lang else 'Add a language'}</h2>
${a.messages()}

<form method="post" class="form-horizontal"
      action="${request.route_url('admin_language_edit', id=lang.id) if lang else request.route_url('admin_language_new')}">
    ${a.csrf()}
    <fieldset>
        <legend>Language</legend>
        % if lang:
        <div class="control-group">
            <label class="control-label">ID / Glottocode</label>
            <div class="controls"><span class="input-xlarge uneditable-input">${lang.id}</span></div>
        </div>
        % else:
        ${a.field('id', 'ID / Glottocode', required=True, placeholder='abcd1234', help='The Glottocode is used as the language ID and URL (<code>/languages/abcd1234</code>). It cannot be changed later.')}
        % endif
        ${a.field('name', 'Name', required=True, placeholder='e.g. Korean', klass='input-xlarge')}
        ${a.field('iso', 'ISO 639-3', placeholder='kor', klass='input-small')}
        <%a:field name="macroarea" label="Macroarea">
            <select id="macroarea" name="macroarea">
                <option value="">–</option>
                % for m in macroareas:
                <option value="${m}"${' selected' if v('macroarea') == m else ''}>${m}</option>
                % endfor
            </select>
        </%a:field>
    </fieldset>
    <fieldset>
        <legend>Location</legend>
        ${a.field('latitude', 'Latitude', placeholder='-90 … 90', klass='input-small', help='Decimal degrees (WGS84). Languages with coordinates appear on the maps.')}
        ${a.field('longitude', 'Longitude', placeholder='-180 … 180', klass='input-small')}
    </fieldset>
    <fieldset>
        <legend>Family</legend>
        ${a.field('family_id', 'Family Glottocode', placeholder='kore1284', klass='input-medium', help='Pick an existing family from the list or type a new Glottocode. Leave empty for isolates/unclassified.')}
        ${a.field('family_name', 'Family name', placeholder='Koreanic', klass='input-xlarge', help='Required only for a family that is not in the database yet.')}
        <datalist id="families">
            % for fid, fname in families:
            <option value="${fid}">${fname}</option>
            % endfor
        </datalist>
    </fieldset>
    <div class="form-actions">
        <button type="submit" class="btn btn-primary">${'Save' if lang else 'Add language'}</button>
        <a class="btn" href="${request.route_url('admin')}">Cancel</a>
    </div>
</form>
<script>
$(function() {
    var names = {};
    $('#families option').each(function() { names[this.value] = this.textContent; });
    $('#family_id').attr('list', 'families').on('input change', function() {
        var n = names[this.value.trim()];
        if (n) { $('#family_name').val(n); }
    });
});
</script>
