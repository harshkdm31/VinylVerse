from vinylverse.lang.catalog import BLOCKS, PALETTES, TEMPLATE_PALETTE, TEMPLATES
from vinylverse.lang.spec import Effect, SceneSpec


def test_every_template_has_a_palette():
    assert set(TEMPLATE_PALETTE) == set(TEMPLATES)
    assert set(TEMPLATE_PALETTE.values()) <= set(PALETTES)


def test_blocks_are_documented():
    for block in BLOCKS.values():
        assert block.doc
        for p in block.params:
            assert p.kind in {"time", "number", "choice", "int"}
            if p.kind in {"number", "int"}:
                assert p.lo is not None and p.hi is not None
            if p.kind == "choice":
                assert p.choices


def test_timed_blocks_take_a_time():
    for block in BLOCKS.values():
        if block.timing in {"event", "range"}:
            assert any(p.kind == "time" for p in block.params), block.name


def test_effect_highlight_window():
    flash = Effect("flash", {"at": 4.0, "strength": 1.0}, line=7)
    assert flash.window(20.0) == (4.0, 5.2)
    cover = Effect("snow_cover", {"start": 1.0, "full": 6.0}, line=8)
    assert cover.window(20.0) == (1.0, 6.0)
    assert Effect("spin", {"rpm": 33.3}, line=3).window(20.0) is None


def test_spec_lookup():
    spec = SceneSpec("bloom", "dusk", [Effect("flash", {"at": 1.0}, 2), Effect("flash", {"at": 3.0}, 3)])
    assert spec.has("flash") and not spec.has("ball")
    assert len(spec.all("flash")) == 2
    assert SceneSpec.resolve_palette("snow_diorama", "auto") == "winter"
    assert SceneSpec.resolve_palette("snow_diorama", "neon") == "neon"
