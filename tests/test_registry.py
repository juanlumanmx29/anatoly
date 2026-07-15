from anatoly.registry import Module, Registry, default_prefix, render_module_block


def write_modules(tmp_path, blocks):
    adir = tmp_path / "anatoly"
    adir.mkdir(parents=True)
    (adir / "modules.toml").write_text("".join(blocks), encoding="utf-8")
    return adir


def test_load_by_slug_prefix(tmp_path):
    adir = write_modules(tmp_path, [
        render_module_block(Module("backend", "BACK", "API", "backend", "backend/")),
        render_module_block(Module("frontend", "FRONT", "UI", "frontend")),
    ])
    reg = Registry.load(adir)
    assert reg.slugs() == ["backend", "frontend"]
    assert reg.by_slug("backend").path == "backend/"
    assert reg.by_prefix("front").slug == "frontend"
    assert reg.module_for_prefix("BACK") == "backend"
    assert reg.prefix_for_module("frontend") == "FRONT"


def test_default_prefix():
    assert default_prefix("backend") == "BACK"
    assert default_prefix("frontend") == "FRONT"
    assert default_prefix("mi-modulo") == "MIMOD"


def test_as_prompt_lines(tmp_path):
    adir = write_modules(tmp_path, [
        render_module_block(Module("backend", "BACK", "API y dominio", "backend")),
    ])
    reg = Registry.load(adir)
    lines = reg.as_prompt_lines()
    assert "backend" in lines and "BACK" in lines and "API y dominio" in lines


def test_render_block_roundtrip(tmp_path):
    m = Module("infra", "INFRA", "CI y despliegue", "other", "ops/")
    adir = write_modules(tmp_path, [render_module_block(m)])
    got = Registry.load(adir).by_slug("infra")
    assert (got.slug, got.prefix, got.responsibility, got.kind, got.path) == \
           ("infra", "INFRA", "CI y despliegue", "other", "ops/")
