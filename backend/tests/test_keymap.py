"""Yazılım tuş atama: durum makinesi (Windows'a dokunmaz)."""
import pytest

from aula87.input.keymap import LOCK, NUMLOCK, NUMPAD_LAYER, VK_L, Remapper, clean


def press(r, *seq):
    """seq: ("KeyA", True) ... -> her olayın (yutuldu mu, gönderilenler) listesi"""
    return [r.handle(code, down) for code, down in seq]


def test_no_mapping_passes_everything():
    r = Remapper()
    assert press(r, ("KeyA", True), ("KeyA", False)) == [(False, []), (False, [])]
    assert press(r, ("MetaLeft", True), ("KeyE", True), ("KeyE", False), ("MetaLeft", False)) == [(False, [])] * 4


def test_single_remap_and_disable():
    r = Remapper(remap={"CapsLock": "Escape", "Insert": ""})
    assert r.handle("CapsLock", True) == (True, [("Escape", True)])
    assert r.handle("CapsLock", True) == (True, [("Escape", True)])      # tekrar
    assert r.handle("CapsLock", False) == (True, [("Escape", False)])
    assert r.handle("Insert", True) == (True, [])
    assert r.handle("Insert", False) == (True, [])
    assert r.handle("KeyA", True) == (False, [])


def test_layer_follows_numlock():
    r = Remapper(layer=NUMPAD_LAYER)
    assert not r.layer_active
    assert r.handle("PageDown", True) == (False, [])                      # Num Lock kapalı: normal PgDn
    assert r.handle("PageDown", False) == (False, [])
    r.numlock = True
    assert r.layer_active
    assert r.handle("PageDown", True) == (True, [("Numpad3", True)])
    assert r.handle("PageDown", False) == (True, [("Numpad3", False)])
    assert r.handle("ArrowRight", True) == (True, [("NumpadEnter", True)])
    assert r.handle("ArrowRight", False) == (True, [("NumpadEnter", False)])
    assert r.handle("ShiftLeft", True) == (False, [])                     # Shift ile de numpad
    assert r.handle("End", True) == (True, [("Numpad2", True)])
    assert r.handle("End", False) == (True, [("Numpad2", False)])
    assert r.handle("ShiftLeft", False) == (False, [])
    assert r.handle("KeyA", True) == (False, [])                          # katmanda olmayan tuş geçer


def test_win_end_toggles_numlock_without_win():
    r = Remapper(layer=NUMPAD_LAYER)
    assert r.handle("MetaLeft", True) == (True, [])
    assert r.handle("End", True) == (True, [(NUMLOCK, True)])
    assert r.handle("End", True) == (True, [])                            # basılı tutma tekrarı: bir kez
    assert r.handle("End", False) == (True, [])
    assert r.handle("End", True) == (True, [(NUMLOCK, True)])             # Win bırakılmadan bir daha
    assert r.handle("End", False) == (True, [])
    assert r.handle("MetaLeft", False) == (True, [])                      # Başlat menüsü açılmaz
    r.numlock = True                                                       # (kanca Num Lock'u izler)
    r.handle("MetaLeft", True)
    assert r.handle("End", True) == (True, [(NUMLOCK, True)])             # açıkken de kapatır, Num 2 değil
    r.handle("End", False)
    r.handle("MetaLeft", False)


def test_toggle_without_layer():
    # katman yok ama bir atama Num rakamı gönderiyor: Win+End yine Num Lock
    r = Remapper(remap={"Insert": "Numpad1"}, toggle=True)
    r.handle("MetaLeft", True)
    assert r.handle("End", True) == (True, [(NUMLOCK, True)])
    # hiçbir şey istemiyorsa Win bekletilmez
    r = Remapper(remap={"CapsLock": "Escape"})
    assert r.handle("MetaLeft", True) == (False, [])
    assert r.handle("End", True) == (False, [])


def test_win_arrow_snaps_even_with_numlock_on():
    r = Remapper(layer=NUMPAD_LAYER, numlock=True)
    r.handle("MetaLeft", True)
    # Win+→: Win sonra asıl ok (Num Enter değil), pencere yaslama çalışır
    assert r.handle("ArrowRight", True) == (True, [("MetaLeft", True), ("ArrowRight", True)])
    assert r.handle("ArrowRight", False) == (True, [("ArrowRight", False)])
    assert r.handle("ArrowUp", True) == (False, [])                       # Win basılı: asıl haliyle geçer
    assert r.handle("ArrowUp", False) == (False, [])
    assert r.handle("MetaLeft", False) == (True, [("MetaLeft", False)])
    assert r.handle("ArrowUp", True) == (True, [("Numpad0", True)])       # Win bırakıldı: yine numpad


def test_win_alone_opens_start():
    r = Remapper(layer=NUMPAD_LAYER)
    assert r.handle("MetaLeft", True) == (True, [])
    assert r.handle("MetaLeft", True) == (True, [])                       # Win basılı tutma tekrarı
    assert r.handle("MetaLeft", False) == (True, [("MetaLeft", True), ("MetaLeft", False)])


def test_win_combo_outside_layer_keeps_order():
    r = Remapper(layer=NUMPAD_LAYER)
    r.handle("MetaLeft", True)
    # Win+E: önce Win, sonra E gönderilir (E geçirilseydi bekletilen Win'den önce görünürdü)
    assert r.handle("KeyE", True) == (True, [("MetaLeft", True), ("KeyE", True)])
    assert r.handle("KeyE", False) == (True, [("KeyE", False)])
    # Win artık gerçekten basılı: sonraki tuşlar olduğu gibi geçer, katman da kapanır
    assert r.handle("KeyD", True) == (False, [])
    assert r.handle("PageDown", True) == (False, [])
    assert r.handle("MetaLeft", False) == (True, [("MetaLeft", False)])


def test_win_shift_s():
    r = Remapper(layer=NUMPAD_LAYER)
    r.handle("MetaLeft", True)
    assert r.handle("ShiftLeft", True) == (True, [("MetaLeft", True), ("ShiftLeft", True)])
    assert r.handle("KeyS", True) == (False, [])
    assert r.handle("KeyS", False) == (False, [])
    assert r.handle("ShiftLeft", False) == (True, [("ShiftLeft", False)])
    assert r.handle("MetaLeft", False) == (True, [("MetaLeft", False)])


@pytest.mark.parametrize("numlock", [False, True])
def test_ctrl_win_arrow_is_untouched(numlock):
    r = Remapper(layer=NUMPAD_LAYER, numlock=numlock)
    assert r.handle("ControlLeft", True) == (False, [])
    assert r.handle("MetaLeft", True) == (False, [])                      # katmana girmez
    assert r.handle("ArrowRight", True) == (False, [])                    # masaüstü değiştirme
    assert r.handle("ArrowRight", False) == (False, [])
    assert r.handle("MetaLeft", False) == (False, [])
    assert r.handle("ControlLeft", False) == (False, [])


def test_win_l_locks():
    r = Remapper(layer=NUMPAD_LAYER)
    r.handle("MetaLeft", True)
    assert r.handle("KeyL", True, vk=VK_L) == (True, [(LOCK, True)])
    assert r.handle("KeyL", False) == (True, [])
    assert r.handle("MetaLeft", False) == (True, [])


def test_key_held_across_numlock_change_keeps_target():
    r = Remapper(layer=NUMPAD_LAYER, numlock=True)
    assert r.handle("Home", True) == (True, [("Numpad5", True)])
    r.numlock = False
    assert r.handle("Home", True) == (True, [("Numpad5", True)])          # hâlâ basılı: tekrar aynı hedef
    assert r.handle("Home", False) == (True, [("Numpad5", False)])
    assert r.handle("Home", True) == (False, [])                          # Num Lock kapalı: normal Home


def test_update_while_held_does_not_stick():
    r = Remapper(remap={"CapsLock": "Escape"})
    r.handle("CapsLock", True)
    r.update({}, {})
    assert r.handle("CapsLock", False) == (True, [("Escape", False)])
    assert r.handle("CapsLock", True) == (False, [])


def test_release_all():
    r = Remapper(remap={"CapsLock": "Escape"}, layer=NUMPAD_LAYER)
    r.handle("CapsLock", True)
    r.handle("MetaLeft", True)
    r.handle("KeyE", True)                                                 # Win gönderildi
    out = r.release_all()
    assert sorted(out) == sorted([("Escape", False), ("KeyE", False), ("MetaLeft", False)])
    assert r.held == {} and r.state == "idle"


def test_remapped_win_is_not_a_toggle():
    r = Remapper(remap={"MetaLeft": ""}, layer=NUMPAD_LAYER)
    assert r.handle("MetaLeft", True) == (True, [])
    assert r.handle("End", True) == (False, [])                           # Win+End değil: normal End
    assert r.handle("PageDown", True) == (False, [])
    assert r.handle("MetaLeft", False) == (True, [])


def test_layer_combined_with_remap():
    r = Remapper(remap={"KeyE": "KeyR"}, layer=NUMPAD_LAYER)
    r.handle("MetaLeft", True)
    assert r.handle("KeyE", True) == (True, [("MetaLeft", True), ("KeyR", True)])


def test_clean_validates():
    assert clean({"CapsLock": "Escape", "Insert": "", "KeyA": "KeyA"}) == {"CapsLock": "Escape", "Insert": ""}
    assert clean(NUMPAD_LAYER) == NUMPAD_LAYER
    with pytest.raises(ValueError):
        clean({"Fn": "KeyA"})
    with pytest.raises(ValueError):
        clean({"KeyA": "Nope"})
    with pytest.raises(ValueError):
        clean({"MetaLeft": "Numpad1"}, forbid=("MetaLeft", "MetaRight"))
    with pytest.raises(ValueError):
        clean([])
