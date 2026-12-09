<%inherit file="../${context.get('request').registry.settings.get('clld.app_template', 'app.mako')}"/>
<%namespace name="a" file="util.mako"/>
<%! active_menu_item = "admin" %>
<%block name="title">Admin login</%block>

<div class="row-fluid">
    <div class="span4 offset4">
        <div class="well" style="margin-top: 3em;">
            <h3 style="margin-top: 0;">PHOIBLE admin</h3>
            <p class="muted">Sign in to add or edit languages, inventories and segments.</p>
            % if error:
            <div class="alert alert-error">${error}</div>
            % endif
            <form method="post" action="${request.route_url('admin_login')}">
                ${a.csrf()}
                <input type="hidden" name="came_from" value="${came_from}"/>
                <label for="password">Password</label>
                <input type="password" id="password" name="password" class="input-block-level"
                       autocomplete="current-password" autofocus required/>
                <button type="submit" class="btn btn-primary">Log in</button>
            </form>
        </div>
    </div>
</div>
