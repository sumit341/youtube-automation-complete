from app.control_room_dashboard_v4 import build_html

def test_render_panel_present():
    html = build_html()
    assert 'id="render-intelligence"' in html
    assert 'id="render-kpis"' in html
    assert 'id="render-jobs"' in html

def test_render_renderer_connected():
    html = build_html()
    assert "function renderRender(s)" in html
    assert "renderRender(d.render_intelligence)" in html

def test_render_authorization_panels_present():
    html = build_html()
    assert 'id="render-authorization"' in html
    assert 'id="render-toolchain"' in html
