from aula87.layout import Layout


def test_layout_basics():
    L = Layout.load()
    assert len(L.keys) == 87
    assert len({k.led for k in L.keys}) == 87
    assert L.model_id == 0x0B


def test_leds_verified_on_hardware():
    L = Layout.load()
    # ESC ve WASD tuş tuş renk testinde doğru yandı
    assert L.by_id["Escape"].led == 0
    assert [L.by_id[i].led for i in ("KeyW", "KeyA", "KeyS", "KeyD")] == [14, 9, 15, 21]


def test_geometry():
    L = Layout.load()
    assert all(0 < k.cx < 1 and 0 < k.cy < 1 for k in L.keys)
    esc, pause = L.by_id["Escape"], L.by_id["Pause"]
    assert esc.cx < pause.cx
    assert L.by_id["Space"].cy > L.by_id["KeyQ"].cy


def test_unit_grid_is_standard_ansi_tkl():
    """Arayüz klavyeyi birim ızgarasından çizer; KB.ini'nin oynak kutularından çıkan ızgara standart TKL olmalı."""
    L = Layout.load()
    expected = {
        "Escape": (0, 0, 1), "F1": (2, 0, 1), "F5": (6.5, 0, 1), "F9": (11, 0, 1), "F12": (14, 0, 1),
        "PrintScreen": (15.25, 0, 1), "Pause": (17.25, 0, 1),
        "Backquote": (0, 1.25, 1), "Backspace": (13, 1.25, 2), "Insert": (15.25, 1.25, 1), "PageUp": (17.25, 1.25, 1),
        "Tab": (0, 2.25, 1.5), "Backslash": (13.5, 2.25, 1.5), "PageDown": (17.25, 2.25, 1),
        "CapsLock": (0, 3.25, 1.75), "Enter": (12.75, 3.25, 2.25),
        "ShiftLeft": (0, 4.25, 2.25), "ShiftRight": (12.25, 4.25, 2.75), "ArrowUp": (16.25, 4.25, 1),
        "ControlLeft": (0, 5.25, 1.25), "Space": (3.75, 5.25, 6.25), "ControlRight": (13.75, 5.25, 1.25),
        "ArrowLeft": (15.25, 5.25, 1), "ArrowRight": (17.25, 5.25, 1),
    }
    for key_id, (x, y, w) in expected.items():
        assert L.by_id[key_id].u[:3] == (x, y, w), key_id
    # aynı sıradaki tuşlar üst üste binmez
    rows: dict[float, list] = {}
    for k in L.keys:
        rows.setdefault(k.u[1], []).append(k.u)
    for row in rows.values():
        row.sort()
        assert all(a[0] + a[2] <= b[0] for a, b in zip(row, row[1:]))


def test_fn_not_remappable_and_groups():
    L = Layout.load()
    assert not L.by_id["Fn"].remappable
    assert len(L.group("frow")) == 12
    assert len(L.group("letters")) == 26
    assert len(L.group("nav")) == 9
