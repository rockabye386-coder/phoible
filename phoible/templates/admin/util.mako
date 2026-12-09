<%def name="csrf()"><input type="hidden" name="csrf_token" value="${csrf_token}"/></%def>

<%def name="messages()">
    % for msg in flashes:
    <div class="alert ${'alert-error' if msg.startswith('Error') else 'alert-success'}">
        <button type="button" class="close" data-dismiss="alert">&times;</button>${msg}
    </div>
    % endfor
    % if errors:
    <div class="alert alert-error">
        <strong>Please fix the following:</strong>
        <ul style="margin-bottom: 0;">
        % for k, v in errors.items():
            <li>${'' if k == '_' else k.replace('_', ' ') + ': '}${v}</li>
        % endfor
        </ul>
    </div>
    % endif
    % if not store.available and not store.db_only:
    <div class="alert alert-error">
        The CLDF dataset directory <code>${store.dir}</code> was not found, so nothing can be saved.
        Set <code>phoible.cldf_dir</code> in development.ini.
    </div>
    % endif
</%def>

<%def name="field(name, label, help=None, required=False, placeholder='', klass='')">
    <div class="control-group${' error' if name in errors else ''}">
        <label class="control-label" for="${name}">${label}${' *' if required else ''}</label>
        <div class="controls">
            % if caller:
            ${caller.body()}
            % else:
            <input type="text" id="${name}" name="${name}" value="${v(name)}" placeholder="${placeholder}"
                   class="${klass}"${' required' if required else ''}/>
            % endif
            % if name in errors:
            <span class="help-inline">${errors[name]}</span>
            % endif
            % if help:
            <p class="help-block"><small>${help|n}</small></p>
            % endif
        </div>
    </div>
</%def>

<%def name="breadcrumb(title)">
    <ul class="breadcrumb">
        <li><a href="${request.route_url('admin')}">Admin</a> <span class="divider">/</span></li>
        <li class="active">${title}</li>
    </ul>
</%def>
