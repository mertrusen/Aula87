"""Sahne kütüphanesi: hazır sahneler değişmez, kopyası düzenlenir; kullanıcı sahneleri; katman işlemleri; kayıt."""
import json

import pytest

from aula87.lighting import scenes as presets
from aula87.lighting.layers import TYPES
from aula87.lighting.library import MAX_LAYERS, LibraryError, SceneLibrary


def lib(tmp_path):
    return SceneLibrary(tmp_path / "scenes.json")


def test_presets_are_complete_and_untouched_by_edits(tmp_path):
    lb = lib(tmp_path)
    for spec in lb.all():
        for layer in spec["layers"]:
            keys = {p.key for p in TYPES[layer["type"]].PARAMS}
            assert set(layer["params"]) == keys          # her ayarın değeri var
    lb.update_layer("wave", "l1", {"params": {"speed": 2.5}})
    assert lb.is_modified("wave") and lb.get("wave")["layers"][0]["params"]["speed"] == 2.5
    assert presets.get("wave")["layers"][0]["params"]["speed"] == 0.8     # asıl dosya aynı
    lb.reset("wave")
    assert not lb.is_modified("wave") and lb.get("wave")["layers"][0]["params"]["speed"] == 0.8


def test_create_duplicate_rename_delete(tmp_path):
    lb = lib(tmp_path)
    a = lb.create()
    assert a["id"].startswith("u-") and a["name"] == "Yeni sahne" and len(a["layers"]) == 2
    b = lb.create(source="wave")
    c = lb.create(source="wave")
    assert b["name"] == "Dalga kopya" and c["name"] == "Dalga kopya 2"
    assert b["layers"] == lb.get("wave")["layers"] and b["layers"] is not lb.get("wave")["layers"]
    lb.rename(b["id"], "  Benim dalgam  ")
    assert lb.get(b["id"])["name"] == "Benim dalgam"
    with pytest.raises(LibraryError):
        lb.rename(b["id"], "   ")
    with pytest.raises(LibraryError):
        lb.delete("wave")
    lb.delete(a["id"])
    assert lb.get(a["id"]) is None
    ids = [s["id"] for s in lb.all()]
    assert ids[: len(presets.load())] == [s["id"] for s in presets.load()]   # hazırlar önce, sıra sabit
    lb.move_scene(c["id"], 0)
    assert [s["id"] for s in lb.all()][-2:] == [c["id"], b["id"]]


def test_layer_operations(tmp_path):
    lb = lib(tmp_path)
    sid = lb.create(name="Deneme")["id"]
    added = lb.add_layer(sid, "ripple")
    assert added["id"] == "l3" and lb.get(sid)["layers"][-1]["type"] == "ripple"
    layer, applied = lb.update_layer(sid, "l3", {"params": {"speed": 99, "yok": 1, "colors": ["#ffffff"]},
                                                 "opacity": 0.5, "blend": "add", "keys": "letters",
                                                 "name": "Halkalar"})
    assert layer["params"]["speed"] == 3.0 and "yok" not in layer["params"]
    assert applied == {"params": {"speed": 3.0, "colors": ["#FFFFFF"]}, "opacity": 0.5, "blend": "add",
                       "keys": "letters"}
    assert layer["name"] == "Halkalar"
    dup = lb.duplicate_layer(sid, "l3")
    assert dup["id"] == "l4" and [x["id"] for x in lb.get(sid)["layers"]] == ["l1", "l2", "l3", "l4"]
    lb.move_layer(sid, "l4", 0)
    assert [x["id"] for x in lb.get(sid)["layers"]] == ["l4", "l1", "l2", "l3"]
    lb.remove_layer(sid, "l1")
    assert [x["id"] for x in lb.get(sid)["layers"]] == ["l4", "l2", "l3"]
    with pytest.raises(LibraryError):
        lb.add_layer(sid, "yağmur")
    with pytest.raises(LibraryError):
        lb.update_layer(sid, "l99", {"opacity": 1})
    for _ in range(MAX_LAYERS - 3):
        lb.add_layer(sid, "solid")
    with pytest.raises(LibraryError):
        lb.add_layer(sid, "solid")


def test_save_and_reload(tmp_path):
    lb = lib(tmp_path)
    sid = lb.create(name="Kalıcı")["id"]
    lb.add_layer(sid, "fire")
    lb.update_layer("ocean", "l1", {"params": {"size": 2.0}})
    lb.save()
    again = lib(tmp_path)
    assert again.get(sid)["name"] == "Kalıcı" and again.get(sid)["layers"][-1]["type"] == "fire"
    assert again.is_modified("ocean") and again.get("ocean")["layers"][0]["params"]["size"] == 2.0
    lb.save()                                       # ikinci kayıt .bak bırakır
    (tmp_path / "scenes.json").write_text("{bozuk", encoding="utf-8")
    assert lib(tmp_path).get(sid)["name"] == "Kalıcı"   # bozuk dosya: yedekten


def test_bad_file_content_is_cleaned(tmp_path):
    (tmp_path / "scenes.json").write_text(json.dumps({"scenes": [
        {"id": "u-1", "name": "", "layers": [
            {"id": "a", "type": "wave", "params": {"speed": "hızlı", "colors": "mavi"}, "opacity": 7},
            {"id": "a", "type": "solid"},
            {"type": "yağmur"},
            "çöp",
        ]},
        {"id": "wave", "name": "hazırla çakışan", "layers": []},
    ], "overrides": {"yok": {"layers": []}}}), encoding="utf-8")
    lb = lib(tmp_path)
    spec = lb.get("u-1")
    assert spec["name"] == "Adsız sahne"
    assert [x["type"] for x in spec["layers"]] == ["wave", "solid"]
    assert len({x["id"] for x in spec["layers"]}) == 2
    w = spec["layers"][0]
    assert w["params"]["speed"] == 1.0 and w["params"]["colors"] == ["#0072B2", "#E69F00"] and w["opacity"] == 1.0
    assert lb.get("wave")["name"] == "Dalga"        # hazır sahnenin kimliği kullanıcı dosyasıyla ezilmez
