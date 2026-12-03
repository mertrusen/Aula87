from aula87.layout import Layout
from aula87.lighting import scenes
from aula87.lighting.engine import compose
from aula87.lighting.layers import Ctx


def ctx():
    return Ctx.from_layout(Layout.load())


def test_all_scenes_build_render_and_describe():
    c = ctx()
    for spec in scenes.load():
        scene = scenes.build(spec)
        for layer in scene.layers:
            layer.bind(c)
        assert compose(c, scene, 0.5).shape == (87, 3)
        info = scenes.describe(spec)
        assert len(info) == len(spec["layers"])
        assert all(i["colors"] and i["name"] for i in info)


def test_scene_ids_unique_and_first_is_default():
    ids = [s["id"] for s in scenes.load()]
    assert len(ids) == len(set(ids))
    assert ids[0] == "wave"


def test_describe_puts_top_layer_first():
    info = scenes.describe(scenes.get("edit"))
    assert [i["type"] for i in info] == ["groupColors", "solid"]
    assert info[0]["keys"] == "3 grup" and info[1]["keys"] == "Tümü"


def test_thumbnail_covers_every_key():
    c = ctx()
    thumb = scenes.thumbnail(scenes.get("wave"), c)
    assert len(thumb) == 87 * 6
    assert scenes.thumbnail(scenes.get("dark"), c) == "0" * 87 * 6
