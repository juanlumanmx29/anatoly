from anatoly import coordinator as C


def test_parse_response_plano():
    raw = '[{"dest":"backend","title":"x"}]'
    assert C.parse_response(raw) == [{"dest": "backend", "title": "x"}]


def test_parse_response_con_fences():
    raw = "```json\n[{\"dest\":\"frontend\"}]\n```"
    assert C.parse_response(raw) == [{"dest": "frontend"}]


def test_parse_response_embebido_en_texto():
    raw = 'Claro, aquí tienes:\n[{"dest":"backend"}]\nEso es todo.'
    assert C.parse_response(raw) == [{"dest": "backend"}]


def test_build_prompt_incluye_todo():
    p = C.build_prompt("hazme un botón", "- backend (BACK): API", "plan")
    assert "hazme un botón" in p
    assert "backend (BACK)" in p
    assert "plan" in p


def test_decompose_con_monkeypatch(monkeypatch):
    monkeypatch.setattr(C, "run_claude", lambda cmd, prompt, **kw: '[{"dest":"backend","title":"t"}]')
    out = C.decompose("algo", "- backend (BACK): API", "plan", "claude")
    assert out == [{"dest": "backend", "title": "t"}]
