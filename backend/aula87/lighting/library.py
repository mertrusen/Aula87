"""Sahne kütüphanesi: hazır sahneler (resources/scenes.json, salt okunur) + kullanıcının sahneleri ve hazır sahnelerde
yaptığı değişiklikler (%APPDATA%\\Aula87\\scenes.json).

Hazır bir sahne düzenlenince değişmiş kopyası kullanıcı dosyasına yazılır ("değiştirildi"); "Sıfırla" kopyayı siler.
Yeni sahneler "u-xxxxxx" kimliğiyle. Her katmanın parametreleri her zaman şemaya göre temiz ve eksiksiz tutulur:
arayüz her ayarın değerini bulur, elle bozulmuş dosya motoru düşürmez. Kaydetme atomik (tmp + replace, .bak).
"""
from __future__ import annotations

import copy
import json
import logging
import os
import secrets
import shutil
from pathlib import Path
from typing import Callable

from . import scenes as presets
from .layers import TYPES
from .params import BLEND_IDS

log = logging.getLogger(__name__)

VERSION = 1
MAX_LAYERS = 16
MAX_SCENES = 200
NAME_LEN = 40


class LibraryError(ValueError):
    """Kullanıcıya gösterilecek hata (Türkçe)."""


def _clean_keys(keys):
    if keys is None or keys == "all":
        return None
    if isinstance(keys, str):
        return keys
    if isinstance(keys, (list, tuple)):
        out = [k for k in keys if isinstance(k, str)]
        return out
    return None


def clean_layer(layer: dict, lid: str | None = None) -> dict | None:
    """Katmanı şemaya göre temizler ve eksik parametreleri varsayılanla doldurur. Bilinmeyen tür: None."""
    cls = TYPES.get(layer.get("type"))
    if cls is None:
        return None
    params = layer.get("params")
    params = cls.migrate(params) if isinstance(params, dict) else {}
    try:
        opacity = min(1.0, max(0.0, float(layer.get("opacity", 1.0))))
    except (TypeError, ValueError):
        opacity = 1.0
    name = layer.get("name")
    return {
        "id": str(lid or layer.get("id") or "l1"),
        "type": cls.TYPE,
        "name": name.strip()[:NAME_LEN] if isinstance(name, str) else "",
        "params": {p.key: p.clean(params.get(p.key, p.default)) for p in cls.PARAMS},
        "keys": _clean_keys(layer.get("keys")),
        "opacity": opacity,
        "blend": layer.get("blend") if layer.get("blend") in BLEND_IDS else "normal",
        "enabled": bool(layer.get("enabled", True)),
    }


def clean_scene(spec: dict) -> dict:
    layers, seen = [], set()
    for i, layer in enumerate(spec.get("layers", [])[:MAX_LAYERS]):
        if not isinstance(layer, dict):
            continue
        lid = str(layer.get("id") or f"l{i + 1}")
        if lid in seen:
            lid = _new_layer_id(layers)
        c = clean_layer(layer, lid)
        if c is not None:
            layers.append(c)
            seen.add(lid)
    name = spec.get("name")
    hint = spec.get("hint")
    return {
        "id": str(spec["id"]),
        "name": name.strip()[:NAME_LEN] if isinstance(name, str) and name.strip() else "Adsız sahne",
        "hint": hint.strip()[:80] if isinstance(hint, str) else "",
        "layers": layers,
    }


def _new_layer_id(layers: list[dict]) -> str:
    n = 0
    for layer in layers:
        lid = layer.get("id", "")
        if lid.startswith("l") and lid[1:].isdigit():
            n = max(n, int(lid[1:]))
    return f"l{n + 1}"


class SceneLibrary:
    def __init__(self, path: Path | None):
        self.path = path
        self._presets = [clean_scene(s) for s in presets.load()]
        self._preset_ids = {s["id"] for s in self._presets}
        self._user: list[dict] = []
        self._overrides: dict[str, dict] = {}
        self._load()

    # ---- okuma ---------------------------------------------------------------------------------
    def all(self) -> list[dict]:
        """Bütün sahneler, gösterim sırasıyla: hazırlar (değişmişse değişmiş hali), sonra kullanıcınınkiler.
        Dönen sözlükler kütüphanenin kendisi: değiştirmeyin (değişiklik metodlarla)."""
        return [self._overrides.get(s["id"], s) for s in self._presets] + self._user

    def get(self, scene_id: str) -> dict | None:
        if scene_id in self._overrides:
            return self._overrides[scene_id]
        return next((s for s in self._presets if s["id"] == scene_id), None) or \
            next((s for s in self._user if s["id"] == scene_id), None)

    def info(self, scene_id: str) -> dict:
        """Arayüz için sahne: kopya + hazır mı, değişti mi."""
        spec = self._require(scene_id)
        out = copy.deepcopy(spec)
        out["builtin"] = scene_id in self._preset_ids
        out["modified"] = scene_id in self._overrides
        return out

    def is_builtin(self, scene_id: str) -> bool:
        return scene_id in self._preset_ids

    def is_modified(self, scene_id: str) -> bool:
        return scene_id in self._overrides

    def layer(self, scene_id: str, layer_id: str) -> dict:
        spec = self._require(scene_id)
        layer = next((x for x in spec["layers"] if x["id"] == layer_id), None)
        if layer is None:
            raise LibraryError("böyle bir katman yok")
        return layer

    def _require(self, scene_id: str) -> dict:
        spec = self.get(scene_id)
        if spec is None:
            raise LibraryError("böyle bir sahne yok")
        return spec

    def _editable(self, scene_id: str) -> dict:
        """Değiştirilecek sahne: hazır sahneyse önce kopyası çıkarılır (asıl dosya hiç değişmez)."""
        spec = self._require(scene_id)
        if scene_id in self._preset_ids and scene_id not in self._overrides:
            spec = self._overrides[scene_id] = copy.deepcopy(spec)
        return spec

    # ---- sahneler ------------------------------------------------------------------------------
    def create(self, name: str | None = None, source: str | None = None,
               tr: Callable[[str], str] = lambda s: s) -> dict:
        """tr: arayüz diline çeviri (ad verilmezse önerilen ad onunla kurulur: "Dalga kopya" / "Wave copy")."""
        if len(self._user) >= MAX_SCENES:
            raise LibraryError(f"en fazla {MAX_SCENES} sahne")
        if source is not None:
            base = copy.deepcopy(self._require(source))
            default_name = tr("{name} kopya").replace("{name}", tr(base["name"]))
        else:
            base = {"layers": [
                {"id": "l1", "type": "solid", "params": {"color": "#0B0F18"}},
                {"id": "l2", "type": "wave", "params": {}},
            ], "hint": ""}
            default_name = tr("Yeni sahne")
        sid = self._new_scene_id()
        spec = clean_scene({"id": sid, "name": (name or "").strip() or self._unique_name(default_name),
                            "hint": base.get("hint", "") if source is None else base.get("hint", ""),
                            "layers": base["layers"]})
        self._user.append(spec)
        return spec

    def rename(self, scene_id: str, name: str) -> dict:
        name = (name or "").strip()[:NAME_LEN]
        if not name:
            raise LibraryError("ad boş olamaz")
        spec = self._editable(scene_id)
        spec["name"] = name
        return spec

    def delete(self, scene_id: str) -> None:
        if scene_id in self._preset_ids:
            raise LibraryError("hazır sahneler silinemez (değişiklikleri sıfırlanabilir)")
        before = len(self._user)
        self._user = [s for s in self._user if s["id"] != scene_id]
        if len(self._user) == before:
            raise LibraryError("böyle bir sahne yok")

    def reset(self, scene_id: str) -> dict:
        if scene_id not in self._preset_ids:
            raise LibraryError("yalnızca hazır sahneler sıfırlanır")
        self._overrides.pop(scene_id, None)
        return self._require(scene_id)

    def move_scene(self, scene_id: str, index: int) -> None:
        """Kullanıcı sahnelerinin sırası (hazırlar sabit)."""
        spec = next((s for s in self._user if s["id"] == scene_id), None)
        if spec is None:
            raise LibraryError("yalnızca kendi sahnelerin taşınabilir")
        self._user.remove(spec)
        self._user.insert(max(0, min(int(index), len(self._user))), spec)

    # ---- katmanlar -----------------------------------------------------------------------------
    def add_layer(self, scene_id: str, type_: str, index: int | None = None, params: dict | None = None,
                  keys=None) -> dict:
        if type_ not in TYPES:
            raise LibraryError(f"böyle bir efekt yok: {type_}")
        spec = self._editable(scene_id)
        if len(spec["layers"]) >= MAX_LAYERS:
            raise LibraryError(f"bir sahnede en fazla {MAX_LAYERS} katman")
        layer = clean_layer({"type": type_, "params": params or {}, "keys": keys}, _new_layer_id(spec["layers"]))
        at = len(spec["layers"]) if index is None else max(0, min(int(index), len(spec["layers"])))
        spec["layers"].insert(at, layer)
        return layer

    def update_layer(self, scene_id: str, layer_id: str, changes: dict) -> tuple[dict, dict]:
        """Katmanın bir kısmını değiştirir. Dönüş: (katmanın yeni hali, motora gidecek temiz değişiklik)."""
        self.layer(scene_id, layer_id)                 # yoksa hata (kopya çıkarmadan önce)
        layer = self.layer(self._editable(scene_id)["id"], layer_id)
        cls = TYPES[layer["type"]]
        applied: dict = {}
        params = changes.get("params")
        if isinstance(params, dict):
            clean = {}
            for key, value in params.items():
                prm = cls.param(key)
                if prm is not None:
                    clean[key] = prm.clean(value)
            layer["params"].update(clean)
            if clean:
                applied["params"] = copy.deepcopy(clean)
        if "keys" in changes:
            layer["keys"] = applied["keys"] = _clean_keys(changes["keys"])
        if "opacity" in changes:
            try:
                layer["opacity"] = applied["opacity"] = min(1.0, max(0.0, float(changes["opacity"])))
            except (TypeError, ValueError):
                pass
        if changes.get("blend") in BLEND_IDS:
            layer["blend"] = applied["blend"] = changes["blend"]
        if "enabled" in changes:
            layer["enabled"] = applied["enabled"] = bool(changes["enabled"])
        if isinstance(changes.get("name"), str):
            layer["name"] = changes["name"].strip()[:NAME_LEN]
        return layer, applied

    def remove_layer(self, scene_id: str, layer_id: str) -> None:
        self.layer(scene_id, layer_id)
        spec = self._editable(scene_id)
        spec["layers"] = [x for x in spec["layers"] if x["id"] != layer_id]

    def move_layer(self, scene_id: str, layer_id: str, index: int) -> None:
        """index: alttan üste sıra (0 = en alt)."""
        self.layer(scene_id, layer_id)
        spec = self._editable(scene_id)
        layer = next(x for x in spec["layers"] if x["id"] == layer_id)
        spec["layers"].remove(layer)
        spec["layers"].insert(max(0, min(int(index), len(spec["layers"]))), layer)

    def duplicate_layer(self, scene_id: str, layer_id: str) -> dict:
        src = self.layer(scene_id, layer_id)
        spec = self._editable(scene_id)
        if len(spec["layers"]) >= MAX_LAYERS:
            raise LibraryError(f"bir sahnede en fazla {MAX_LAYERS} katman")
        src = next(x for x in spec["layers"] if x["id"] == layer_id)
        layer = copy.deepcopy(src)
        layer["id"] = _new_layer_id(spec["layers"])
        spec["layers"].insert(spec["layers"].index(src) + 1, layer)
        return layer

    # ---- dosya ---------------------------------------------------------------------------------
    def _new_scene_id(self) -> str:
        taken = {s["id"] for s in self.all()}
        while True:
            sid = "u-" + secrets.token_hex(3)
            if sid not in taken:
                return sid

    def _unique_name(self, base: str) -> str:
        names = {s["name"] for s in self.all()}
        if base not in names:
            return base
        n = 2
        while f"{base} {n}" in names:
            n += 1
        return f"{base} {n}"

    def _read(self, path: Path) -> dict | None:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else None
        except FileNotFoundError:
            return None
        except (OSError, ValueError):
            log.warning("sahne dosyası okunamadı: %s", path)
            return None

    def _load(self) -> None:
        if self.path is None:
            return
        data = self._read(self.path) or self._read(self.path.with_suffix(".bak"))
        if not data:
            return
        for raw in data.get("scenes", []):
            try:
                spec = clean_scene(raw)
            except (KeyError, TypeError, AttributeError):
                continue
            if spec["id"] in self._preset_ids or any(s["id"] == spec["id"] for s in self._user):
                continue
            self._user.append(spec)
        for sid, raw in (data.get("overrides") or {}).items():
            if sid in self._preset_ids and isinstance(raw, dict):
                try:
                    self._overrides[sid] = clean_scene(dict(raw, id=sid))
                except (KeyError, TypeError, AttributeError):
                    pass

    def save(self) -> None:
        if self.path is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = {"version": VERSION, "scenes": self._user, "overrides": self._overrides}
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        if self.path.exists():
            shutil.copyfile(self.path, self.path.with_suffix(".bak"))
        os.replace(tmp, self.path)
