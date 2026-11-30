import hashlib
import struct

from mkmszr.config import RandomizerConfig
from mkmszr.mips import addiu, jal, lw, sb, sw, words_blob
from mkmszr.patcher import build_pipeline
from mkmszr.patches.global_materialization import GlobalItemMaterializationPatch
from mkmszr.patches.inventory_hud import (
    ARENA_ALLOC_VA,
    COMMON_PACKAGE_CAPACITY,
    COMMON_PACKAGE_ROM,
    CRYSTAL_SOURCE_WORDS,
    FONT_DESCRIPTOR_SIZE,
    GLOBAL_OUTPUT_SIZE,
    HUD_CODE_END_ROM,
    HUD_CODE_K0,
    HUD_CODE_ROM,
    HUD_CODE_SIZE,
    HUD_DATA_END_ROM,
    HUD_DATA_ROM,
    HUD_DATA_SIZE,
    HUD_STATE_DATA_PTR_OFF,
    LIST_FONT_ROM,
    MATERIALIZER_HELPER_END_ROM,
    PORTRAIT_ATLAS_ROM,
    PORTRAIT_ATLAS_SIZE,
    LABELS,
    PORTRAIT_DONORS,
    TOASTY_AUDIO_ROM,
    InventoryHudPatch,
    _append_image_record,
    _build_hud_data,
    _build_runtime,
    _compress_resource_package,
    _ensure_data_code,
    _hud_code,
    _image_records,
    _native_palette,
    _row_code,
)
from mkmszr.patches.progression_presentation import ProgressionPickupPresentationPatch
from mkmszr.patches.required_powers import RequiredPowersPatch
from mkmszr.resource_materialization import GlobalMaterializationPlan
from mkmszr.rom import RomImage


def _font_rom() -> RomImage:
    size = LIST_FONT_ROM + FONT_DESCRIPTOR_SIZE
    data = bytearray(size)
    stock = bytearray(FONT_DESCRIPTOR_SIZE)
    stock[:4] = (0x10).to_bytes(4, "big")
    for index in range(256):
        # 15-bit BGR source ramp; zero remains the transparent entry.
        level = index & 0x1F
        word = 0 if index == 0 else (level << 10) | (level << 5) | level
        stock[4 + index * 2 : 6 + index * 2] = word.to_bytes(2, "big")
    data[LIST_FONT_ROM : LIST_FONT_ROM + FONT_DESCRIPTOR_SIZE] = stock
    return RomImage(data=data, _original=bytes(data))


def test_inventory_hud_fixed_allocations_are_bounded_and_disjoint() -> None:
    assert HUD_CODE_ROM == MATERIALIZER_HELPER_END_ROM
    assert HUD_CODE_SIZE == 0x500
    assert HUD_CODE_END_ROM == TOASTY_AUDIO_ROM
    assert HUD_CODE_K0 == 0x801B28F0
    assert PORTRAIT_ATLAS_ROM == 0x01800000
    assert PORTRAIT_ATLAS_ROM + PORTRAIT_ATLAS_SIZE <= COMMON_PACKAGE_ROM
    assert COMMON_PACKAGE_ROM + COMMON_PACKAGE_CAPACITY == HUD_DATA_ROM
    assert HUD_DATA_END_ROM == HUD_DATA_ROM + HUD_DATA_SIZE
    assert HUD_DATA_END_ROM <= GLOBAL_OUTPUT_SIZE


def test_water_portrait_donor_order_matches_water_labels() -> None:
    # WATER1/2/3 are item IDs 0x14..0x16 and atlas emission preserves tuple order.
    assert PORTRAIT_DONORS[2] == (0x73, (0x3AD, 0x3AE, 0x3AC))


def test_wind_portrait_donor_order_matches_item_ids() -> None:
    # Portraits follow item IDs: 0x0E Circle, 0x0F Three Bars, 0x10 Triangle.
    assert PORTRAIT_DONORS[0] == (0x7E, (0x3AC, 0x3AE, 0x3AD))


def test_wind_labels_follow_progression_order() -> None:
    # Stock Wind callback: parameter 1 (second key location) awards 0x10, parameter 2 (third) 0x0F;
    # 0x10 opens the second door, 0x0F the third. Labels are in item-ID order.
    assert LABELS[:3] == ("WIND1", "WIND3", "WIND2")
    assert LABELS[3:9] == ("EARTH1", "EARTH2", "EARTH3", "WATER1", "WATER2", "WATER3")


def test_native_palette_uses_static_confirmed_15_bit_bgr_source_layout() -> None:
    stock = bytearray(FONT_DESCRIPTOR_SIZE)
    stock[:4] = (0x10).to_bytes(4, "big")
    stock[4:6] = (0x7FFF).to_bytes(2, "big")
    recolored = _native_palette(bytes(stock), (255, 0, 0))
    assert int.from_bytes(recolored[4:6], "big") == 0x001F


def test_hud_data_uses_exact_requirement_semantics() -> None:
    rom = _font_rom()

    exact, exact_layout = _build_hud_data(rom, required_count=8)
    vanilla, vanilla_layout = _build_hud_data(rom, required_count=None)

    assert b"STG CHECKS KEYS\0" in exact
    assert b"TEM 00-05 ---\0" in exact
    assert b"FOR 00-09 0-3\0" in exact
    assert b"REQ. POWERS 0-8\0" in exact
    assert b"CHKS 00-85\0" in exact
    assert exact_layout["requirement_exact"] == 1

    assert b"REQ. XP 5100\0" in vanilla
    assert b"REQ. POWERS" not in vanilla
    assert vanilla_layout["requirement_exact"] == 0
    assert exact_layout["used"] <= HUD_DATA_SIZE
    assert vanilla_layout["used"] <= HUD_DATA_SIZE


def test_status_strings_use_native_font_safe_hyphen_forms() -> None:
    rom = _font_rom()
    _data, layout = _build_hud_data(rom, required_count=8)
    helper = _hud_code(layout)

    assert words_blob([sb("t1", 12, "t3")]) in helper
    assert words_blob([sb("t8", 5, "t6")]) in helper
    assert words_blob([sb("t9", 6, "t6")]) in helper


def test_runtime_helpers_fit_exact_production_tail() -> None:
    rom = _font_rom()
    _data, layout = _build_hud_data(rom, required_count=9)
    module, permanent, runtime = _build_runtime(layout)

    assert len(module) == HUD_CODE_SIZE
    assert runtime["used"] <= HUD_STATE_DATA_PTR_OFF
    assert len(permanent) == 0xF0
    assert module[HUD_STATE_DATA_PTR_OFF : HUD_STATE_DATA_PTR_OFF + 4] == bytes(4)
    assert module[HUD_STATE_DATA_PTR_OFF + 4 : HUD_STATE_DATA_PTR_OFF + 8] == b"\xFF" * 4


def test_first_load_initializes_exact_hud_allocation_size() -> None:
    helper = _ensure_data_code()
    # the size is set in the allocator call's delay slot
    needle = words_blob([jal(ARENA_ALLOC_VA), addiu("a0", "zero", HUD_DATA_SIZE)])
    assert needle in helper


def test_ordinary_row_forwards_native_fifth_font_argument() -> None:
    helper = _row_code(0x80074364, {"label_ptrs": 0x100, "font_ptrs": 0x200})
    # Helper frame is -0x30, so native old-sp+0x10 is helper new-sp+0x40.
    needle = words_blob([
        lw("t1", 0x40, "sp"),
        sw("t1", 0x10, "sp"),
        lw("a0", 0x20, "sp"),
    ])
    assert needle in helper


def test_common_package_append_and_lzw_round_trip() -> None:
    payload = bytes(range(8))
    first = struct.pack(">IHhHH", 0, 4, 2, 0x123, 0) + payload
    raw = (1).to_bytes(4, "big") + bytes(4) + first

    second = bytearray(first)
    second[8:10] = (0x46C).to_bytes(2, "big")
    expanded = _append_image_record(raw, bytes(second))
    records, end = _image_records(expanded)

    assert set(records) == {0x123, 0x46C}
    assert end == len(expanded)
    packed = _compress_resource_package(expanded)
    # The compressor itself performs an exact decoder round-trip guard.
    assert len(packed) > 4


def test_crystal_source_table_shape_is_stable() -> None:
    assert len(CRYSTAL_SOURCE_WORDS) == 16
    assert CRYSTAL_SOURCE_WORDS[0] == 0
    assert hashlib.sha256(
        b"".join(word.to_bytes(2, "big") for word in CRYSTAL_SOURCE_WORDS)
    ).hexdigest() == "70604d5d7e3bb2ab81e844de4f761b3bc1c02f40a253d2d33e5587a6ca3edd6a"


def test_pipeline_places_inventory_hud_after_global_runtime_owners() -> None:
    plan = GlobalMaterializationPlan(
        assignments=(),
        placements=(),
        temple_special_item_key="herbs",
    )
    config = RandomizerConfig(required_powers_mode="custom", custom_required_powers=8)
    patches = build_pipeline(config, materialization_plan=plan).patches
    types = [type(patch) for patch in patches]

    global_index = types.index(GlobalItemMaterializationPatch)
    progression_index = types.index(ProgressionPickupPresentationPatch)
    required_index = types.index(RequiredPowersPatch)
    hud_index = types.index(InventoryHudPatch)

    assert global_index < progression_index < required_index < hud_index


def _run_ensure(ptr: int, cursor: int, footer: int | None) -> tuple[int, list[int]]:
    """Execute the HUD data helper; returns (v0, calls made out of it)."""

    from mips_eval import Machine

    from mkmszr.patches import inventory_hud as ih

    m = Machine(ih._ensure_data_code(), ih.ENSURE_DATA_VA)
    m.store(ih.HUD_STATE_DATA_PTR_K1, ptr)
    m.store(ih.ARENA_CURSOR_VA, cursor)
    if footer is not None:
        m.store(ptr + HUD_DATA_SIZE + 4, footer)
    m.regs[29], m.regs[31] = 0x800FE000, 0x80001000
    calls = []
    stop = m.run(ih.ENSURE_DATA_VA)
    while stop.kind == "call":
        calls.append(stop.target)
        if stop.target == ih.ARENA_ALLOC_VA:
            m.regs[2] = 0x80280008  # the fresh block
        stop = m.run(stop.resume)
    assert stop.kind == "return"
    return m.regs[2], calls


def test_hud_data_reloads_when_its_arena_block_was_reused() -> None:
    """Owner save states (2026-11-30, Bridge after the dinosaur miniboss): the cached block had
    been freed and reused while the cursor climbed past it again; the footer at its end shows
    whether it is still the live allocation."""

    from mkmszr.patches import inventory_hud as ih

    block = 0x802718A0
    end = block + HUD_DATA_SIZE
    fresh = [ih.ARENA_ALLOC_VA, ih.ROM_DMA_VA]
    assert _run_ensure(0, 0x80270000, None) == (0xA0280008, fresh)  # first load
    assert _run_ensure(block, end, block - 8) == (block | 0x20000000, [])  # live: reused as is
    assert _run_ensure(block, 0x80282B40, block - 8) == (block | 0x20000000, [])  # live, more above
    assert _run_ensure(block, block - 0x100, block - 8)[1] == fresh  # freed: cursor below its end
    assert _run_ensure(block, 0x80282B40, 0x32BBF01E)[1] == fresh  # reused (the save state)
