"""Tests for the sltcodec module."""
from enum import Enum

import pytest
from sltcore import InfoSize

from sltcodec import (PRIMITIVE_TYPES, EnumDef, FieldDef, FieldInstance,
                      ProgressCallback, StructDef, StructInstance, StructLayout,
                      TypeDict, decode, encode)
from sltcodec import codec as codec_module
from sltcodec.codec import (_notify_progress, _resolve_info_size,
                           decode_field)


def layout_for(struct_def):
    """Wrap a structure definition in a StructLayout bundle."""
    if isinstance(struct_def, StructLayout):
        return struct_def
    if isinstance(struct_def, StructDef):
        struct_def_obj = struct_def
    else:
        struct_def_obj = StructDef(fields=struct_def)
    name = struct_def_obj.name or "StructLayout"
    return StructLayout(struct_def_name=name,
                        type_dict=TypeDict(struct_dict={name: struct_def_obj}))


class ValueKind(Enum):
    """Enum used for EnumDef metadata tests."""
    A = 1
    B = 2


def test_primitive_types_are_exposed_at_package_root():
    """Test that primitive types are exposed for external consumers."""
    assert PRIMITIVE_TYPES == {
        "bool",
        "signed int",
        "int",
        "unsigned int",
        "float",
        "bytearray",
        "bytes",
    }


def test_progress_callback_type_is_exposed_at_package_root():
    """Test that ProgressCallback is exposed for external consumers."""
    progress_callback: ProgressCallback = lambda progress: None

    assert callable(progress_callback)


def test_encode_and_decode_round_trip():
    """Test that encoding and then decoding returns the original data."""
    struct_def = [
        FieldDef(name="flag",
                 offset=InfoSize(0, 0),
                 size=InfoSize(0, 1),
                 type="bool"),
        FieldDef(name="value",
                 offset=InfoSize(0, 1),
                 size=InfoSize(1, 0),
                 type="unsigned int"),
    ]

    instance = StructInstance(
        struct_def=StructDef(fields=struct_def),
        field_instances=[
            FieldInstance(struct_def[0], True),
            FieldInstance(struct_def[1], 0xA5),
        ],
    )
    encoded = encode(layout_for(struct_def), instance, bytearray())

    assert encoded == bytearray(b"\xd2\x80")
    decoded = decode(layout_for(struct_def), encoded)
    assert isinstance(decoded, StructInstance)
    assert decoded.field_instances == [
        FieldInstance(struct_def[0], True),
        FieldInstance(struct_def[1], 165),
    ]
    assert encode(layout_for(decoded.struct_def), decoded,
                  bytearray()) == encoded


def test_encode_and_decode_progress_callbacks_use_top_level_progress():
    """Test progress callbacks report top-level encoded/decoded progress."""
    fields = [
        FieldDef(name="head",
                 offset=InfoSize(0, 0),
                 size=InfoSize(1, 0),
                 type="unsigned int"),
        FieldDef(name="tail",
                 offset=InfoSize(1, 0),
                 size=InfoSize(1, 0),
                 type="unsigned int"),
    ]
    struct_def = StructDef(fields=fields)
    struct_instance = StructInstance(
        struct_def=struct_def,
        field_instances=[
            FieldInstance(fields[0], 0x12),
            FieldInstance(fields[1], 0x34),
        ],
    )
    encode_progress = []
    decode_progress = []

    encoded = encode(layout_for(struct_def),
                     struct_instance,
                     bytearray(),
                     progress_callback=encode_progress.append)
    decoded = decode(layout_for(struct_def),
                     encoded,
                     progress_callback=decode_progress.append)

    assert encoded == bytearray(b"\x12\x34")
    assert [field_instance.value
            for field_instance in decoded.field_instances] == [0x12, 0x34]
    assert encode_progress == [0.5, 1.0]
    assert decode_progress == [0.5, 1.0]


def test_decode_accepts_struct_layout():
    """Decode a legacy field list via a StructLayout bundle."""
    struct_def = StructDef(
        name="Packet",
        fields=[
            FieldDef(name="flag",
                     offset=InfoSize(0, 0),
                     size=InfoSize(0, 1),
                     type="bool"),
            FieldDef(name="value",
                     offset=InfoSize(0, 1),
                     size=InfoSize(1, 0),
                     type="unsigned int"),
        ],
    )
    layout = StructLayout(
        struct_def_name="Packet",
        type_dict=TypeDict(struct_dict={"Packet": struct_def}))

    encoded = bytearray(b"\xd2\x80")
    decoded = decode(layout, encoded)

    assert isinstance(decoded, StructInstance)
    assert decoded.field_instances == [
        FieldInstance(struct_def.fields[0], True),
        FieldInstance(struct_def.fields[1], 165),
    ]


def test_encode_uses_struct_layout_type_dict():
    """Encode can resolve enum metadata from StructLayout.type_dict."""
    struct_def = StructDef(
        name="Packet",
        fields=[
            FieldDef(name="status",
                     offset=InfoSize(0, 0),
                     size=InfoSize(1, 0),
                     type="unsigned int",
                     enum_def_name="Status"),
        ],
    )
    enum_def = EnumDef(name="Status", values={"OK": 0, "NG": 1})
    layout = StructLayout(
        struct_def_name="Packet",
        type_dict=TypeDict(struct_dict={"Packet": struct_def},
                           enum_dict={"Status": enum_def}),
    )
    instance = StructInstance(
        struct_def=struct_def,
        field_instances=[FieldInstance(struct_def.fields[0], 1)],
    )

    encoded = encode(layout, instance, bytearray())

    assert encoded == bytearray(b"\x01")


def test_encode_layout_handles_repeat():
    """Test that encoding a layout with a repeated field works correctly."""
    struct_def = [
        FieldDef(name="value",
                 offset=InfoSize(0, 0),
                 size=InfoSize(1, 0),
                 type="unsigned int",
                 repeat=2),
    ]

    encoded = encode(
        layout_for(StructDef(fields=struct_def)),
        StructInstance(struct_def=StructDef(fields=struct_def),
                       field_instances=[FieldInstance(struct_def[0], [1, 2])]),
        bytearray(),
    )

    assert encoded == bytearray(b"\x01\x02")
    decoded = decode(layout_for(struct_def), encoded)
    assert isinstance(decoded, StructInstance)
    assert decoded.field_instances == [
        FieldInstance(
            FieldDef(name="value[0]",
                     offset=InfoSize(0, 0),
                     size=InfoSize(1, 0),
                     type="unsigned int"), 1),
        FieldInstance(
            FieldDef(name="value[1]",
                     offset=InfoSize(1, 0),
                     size=InfoSize(1, 0),
                     type="unsigned int"), 2),
    ]


def test_progress_callbacks_use_repeated_top_level_field_extent():
    """Test repeated fields report progress against the encoded extent."""
    field_def = FieldDef(name="value",
                         offset=InfoSize(0, 0),
                         size=InfoSize(1, 0),
                         type="unsigned int",
                         repeat=2)
    struct_def = StructDef(fields=[field_def])
    struct_instance = StructInstance(
        struct_def=struct_def,
        field_instances=[FieldInstance(field_def, [1, 2])],
    )
    encode_progress = []
    decode_progress = []

    encoded = encode(layout_for(struct_def),
                     struct_instance,
                     bytearray(),
                     progress_callback=encode_progress.append)
    decode(layout_for([field_def]),
           encoded,
           progress_callback=decode_progress.append)

    assert encode_progress == [0.5, 1.0]
    assert decode_progress == [0.5, 1.0]


def test_expression_repeat_uses_previous_field_value():
    """Test that repeat expressions are evaluated against the field env."""
    seed_field = FieldDef(name="count",
                          offset=InfoSize(0, 0),
                          size=InfoSize(1, 0),
                          type="unsigned int")
    repeated_field = FieldDef(name="value",
                              offset=InfoSize(1, 0),
                              size=InfoSize(1, 0),
                              type="unsigned int",
                              repeat="count + 1")
    struct_def = StructDef(fields=[seed_field, repeated_field])

    encoded = encode(
        layout_for(struct_def),
        StructInstance(
            struct_def=struct_def,
            field_instances=[
                FieldInstance(seed_field, 2),
                FieldInstance(repeated_field, [5, 6, 7]),
            ],
        ),
        bytearray(),
    )

    assert encoded == bytearray(b"\x02\x05\x06\x07")
    decoded = decode(layout_for(struct_def), encoded)

    assert [instance.value
            for instance in decoded.field_instances] == [2, 5, 6, 7]


def test_repeat_end_decodes_until_bytearray_end():
    """Test repeat='end' decodes values until the input bytearray ends."""
    field_def = FieldDef(name="value",
                         offset=InfoSize(0, 0),
                         size=InfoSize(1, 0),
                         type="unsigned int",
                         repeat="end")

    decoded = decode(layout_for([field_def]), bytearray(b"\x01\x02\x03"))

    assert [instance.field_def.name
            for instance in decoded.field_instances] == [
                "value[0]",
                "value[1]",
                "value[2]",
            ]
    assert [instance.value for instance in decoded.field_instances] == [1, 2, 3]


def test_repeat_end_stops_when_offset_is_out_of_range():
    """Test repeat='end' stops when next element offset is out of range."""
    field_def = FieldDef(name="value",
                         offset=InfoSize(4, 0),
                         size=InfoSize(1, 0),
                         type="unsigned int",
                         repeat="end")

    decoded = decode(layout_for([field_def]), bytearray(b"\x01\x02\x03"))

    assert [instance.field_def.name
            for instance in decoded.field_instances] == ["value[0]"]
    assert [instance.value for instance in decoded.field_instances] == [None]


def test_info_size_expression_resolves_constructor():
    """Test that serialized InfoSize constructors work in expressions."""
    resolved = _resolve_info_size("InfoSize(1, 0) * count", {"count": 3})

    assert resolved == InfoSize(3, 0)


def test_repeat_end_uses_dynamic_nested_struct_size():
    """Test repeat='end' advances by a variable-size nested structure."""
    length_field = FieldDef(name="length",
                            offset=InfoSize(0, 0),
                            size=InfoSize(1, 0),
                            type="unsigned int")
    payload_field = FieldDef(name="payload",
                             offset=InfoSize(1, 0),
                             size="InfoSize(1, 0) * length",
                             type="bytearray")
    record_field = FieldDef(
        name="record",
        offset=InfoSize(0, 0),
        size=InfoSize(1, 0),
        type=StructDef(fields=[length_field, payload_field]),
        repeat="end")

    decoded = decode(layout_for([record_field]), bytearray(b"\x02ab\x01c"))

    assert [instance.field_def.name for instance in decoded.field_instances
            ] == ["record[0]", "record[1]"]
    assert [instance.value.size for instance in decoded.field_instances
            ] == [InfoSize(3, 0), InfoSize(2, 0)]


def test_dynamic_nested_decode_uses_zero_copy_tail_views():
    """Dynamic nested fields must not copy the remaining input bytes."""
    class SliceTrackingBytearray(bytearray):
        def __init__(self, value):
            super().__init__(value)
            self.tail_slice_bytes = 0

        def __getitem__(self, key):
            if isinstance(key, slice) and key.stop is None:
                self.tail_slice_bytes += len(self) - (key.start or 0)
            return super().__getitem__(key)

    length_field = FieldDef(name="length",
                            offset=InfoSize(0, 0),
                            size=InfoSize(1, 0),
                            type="unsigned int")
    payload_field = FieldDef(name="payload",
                             offset=InfoSize(1, 0),
                             size="InfoSize(1, 0) * length",
                             type="bytearray")
    record_field = FieldDef(
        name="record",
        offset=InfoSize(0, 0),
        size=InfoSize(1, 0),
        type=StructDef(fields=[length_field, payload_field]),
        repeat="end")
    data = SliceTrackingBytearray(b"\x02ab\x01c")

    decoded = decode(layout_for([record_field]), data)

    assert [field.value.get_field("payload").value
            for field in decoded.field_instances] == [b"ab", b"c"]
    assert data.tail_slice_bytes == 0


def test_repeat_end_batches_instance_padding_rebuilds(monkeypatch):
    """Repeated decoding rebuilds instance indexes once, not per field."""
    record_count = 40
    length_field = FieldDef(name="length",
                            offset=InfoSize(0, 0),
                            size=InfoSize(1, 0),
                            type="unsigned int")
    payload_field = FieldDef(name="payload",
                             offset=InfoSize(1, 0),
                             size="InfoSize(1, 0) * length",
                             type="bytearray")
    record_field = FieldDef(
        name="record",
        offset=InfoSize(0, 0),
        size=InfoSize(1, 0),
        type=StructDef(fields=[length_field, payload_field]),
        repeat="end")
    original_rebuild = StructInstance._rebuild_padding_field_instances
    rebuild_count = 0

    def count_rebuilds(instance):
        nonlocal rebuild_count
        rebuild_count += 1
        original_rebuild(instance)

    monkeypatch.setattr(StructInstance, "_rebuild_padding_field_instances",
                        count_rebuilds)
    decoded = decode(layout_for([record_field]),
                     bytearray((2, 65, 66)) * record_count)

    assert len(decoded.field_instances) == record_count
    assert rebuild_count <= record_count * 2 + 2


def test_decode_out_of_range_sets_current_and_tail_values_to_none():
    """Test out-of-range decode fills current/tail field values with None."""
    fields = [
        FieldDef(name="head",
                 offset=InfoSize(0, 0),
                 size=InfoSize(1, 0),
                 type="unsigned int"),
        FieldDef(name="far",
                 offset=InfoSize(10, 0),
                 size=InfoSize(1, 0),
                 type="unsigned int"),
        FieldDef(name="tail",
                 offset=InfoSize(11, 0),
                 size=InfoSize(1, 0),
                 type="unsigned int"),
    ]

    decoded = decode(layout_for(fields), bytearray(b"\x11"))

    assert [instance.field_def.name
            for instance in decoded.field_instances] == ["head", "far", "tail"]
    assert [instance.value
            for instance in decoded.field_instances] == [17, None, None]


def test_decode_out_of_range_skips_following_field_expression_evaluation():
    """Test out-of-range decode skips evaluating following expressions."""
    fields = [
        FieldDef(name="head",
                 offset=InfoSize(0, 0),
                 size=InfoSize(1, 0),
                 type="unsigned int"),
        FieldDef(name="far",
                 offset=InfoSize(10, 0),
                 size=InfoSize(1, 0),
                 type="unsigned int"),
        FieldDef(name="tail",
                 offset="1 / 0",
                 size=InfoSize(1, 0),
                 type="unsigned int"),
    ]

    decoded = decode(layout_for(fields), bytearray(b"\x11"))

    assert [instance.field_def.name
            for instance in decoded.field_instances] == ["head", "far", "tail"]
    assert [instance.value
            for instance in decoded.field_instances] == [17, None, None]


def test_encode_recurses_for_nested_field_types():
    """Test that encoding a field with a nested field type works correctly."""
    child_field_defs = [
        FieldDef(name="left",
                 offset=InfoSize(0, 0),
                 size=InfoSize(1, 0),
                 type="unsigned int"),
        FieldDef(name="right",
                 offset=InfoSize(1, 0),
                 size=InfoSize(1, 0),
                 type="unsigned int"),
    ]
    parent_field_def = FieldDef(name="pair",
                                offset=InfoSize(0, 0),
                                size=InfoSize(2, 0),
                                type=StructDef(fields=child_field_defs))
    child_values = [
        FieldInstance(child_field_defs[0], 3),
        FieldInstance(child_field_defs[1], 4),
    ]

    encoded = encode(
        layout_for(StructDef(fields=[parent_field_def])),
        StructInstance(
            struct_def=StructDef(fields=[parent_field_def]),
            field_instances=[
                FieldInstance(
                    parent_field_def,
                    StructInstance(
                        struct_def=StructDef(fields=child_field_defs),
                        field_instances=child_values,
                    ),
                )
            ]),
        bytearray(),
    )

    assert encoded == bytearray(b"\x03\x04")
    decoded = decode(layout_for([parent_field_def]), encoded)

    assert decoded.field_instances[0].field_def == parent_field_def
    nested_decoded = decoded.field_instances[0].value
    assert [(field_value.field_def.name, field_value.value)
            for field_value in nested_decoded.field_instances] == [
                ("left", 3),
                ("right", 4),
            ]


def test_env_is_used_and_inherited_by_nested_encode_and_decode():
    """Test that the supplied env is available to recursive calls."""
    child_field = FieldDef(name="value",
                           offset=InfoSize(0, 0),
                           size="payload_size",
                           type="unsigned int")
    parent_field = FieldDef(name="payload",
                            offset=InfoSize(0, 0),
                            size="payload_size",
                            type=StructDef(fields=[child_field]))
    child_def = StructDef(fields=[child_field])
    parent_def = StructDef(fields=[parent_field])
    instance = StructInstance(
        struct_def=child_def,
        field_instances=[FieldInstance(child_field, 0x1234)],
    )
    parent_instance = StructInstance(
        struct_def=parent_def,
        field_instances=[FieldInstance(parent_field, instance)],
    )

    encoded = encode(layout_for(parent_def),
                     parent_instance,
                     bytearray(),
                     env={"payload_size": 2})
    decoded = decode(layout_for(parent_def), encoded, env={"payload_size": 2})

    assert encoded == bytearray(b"\x12\x34")
    assert decoded.field_instances[0].value.field_instances[0].value == 0x1234


def test_progress_callbacks_skip_nested_recursive_fields():
    """Test nested recursive encode/decode calls do not report progress."""
    child_field_defs = [
        FieldDef(name="left",
                 offset=InfoSize(0, 0),
                 size=InfoSize(1, 0),
                 type="unsigned int"),
        FieldDef(name="right",
                 offset=InfoSize(1, 0),
                 size=InfoSize(1, 0),
                 type="unsigned int"),
    ]
    parent_field_def = FieldDef(name="pair",
                                offset=InfoSize(0, 0),
                                size=InfoSize(2, 0),
                                type=StructDef(fields=child_field_defs))
    child_instance = StructInstance(
        struct_def=StructDef(fields=child_field_defs),
        field_instances=[
            FieldInstance(child_field_defs[0], 3),
            FieldInstance(child_field_defs[1], 4),
        ],
    )
    parent_struct_def = StructDef(fields=[parent_field_def])
    parent_instance = StructInstance(
        struct_def=parent_struct_def,
        field_instances=[FieldInstance(parent_field_def, child_instance)],
    )
    encode_progress = []
    decode_progress = []

    encoded = encode(layout_for(parent_struct_def),
                     parent_instance,
                     bytearray(),
                     progress_callback=encode_progress.append)
    decode(layout_for(parent_struct_def),
           encoded,
           progress_callback=decode_progress.append)

    assert encode_progress == [1.0]
    assert decode_progress == [1.0]


def test_decode_field_uses_nested_struct_instance_size():
    """Test that nested decoding determines the field's actual size."""
    child_field_def = FieldDef(name="value",
                               offset=InfoSize(0, 0),
                               size=InfoSize(1, 0),
                               type="unsigned int")
    parent_field_def = FieldDef(name="nested",
                                offset=InfoSize(0, 0),
                                size=InfoSize(4, 0),
                                type=StructDef(fields=[child_field_def]))

    decoded = decode_field(parent_field_def, bytearray(b"\x7f"))

    assert decoded is not None
    assert decoded.field_def.size == InfoSize(1, 0)
    assert decoded.value.size == InfoSize(1, 0)


def test_repeated_field_preserves_description():
    """Test that repeated fields keep their description on decoded entries."""
    field_def = FieldDef(name="value",
                         offset=InfoSize(0, 0),
                         size=InfoSize(1, 0),
                         type="unsigned int",
                         repeat=2,
                         description="A repeated value")

    encoded = encode(
        layout_for(StructDef(fields=[field_def])),
        StructInstance(struct_def=StructDef(fields=[field_def]),
                       field_instances=[FieldInstance(field_def, [1, 2])]),
        bytearray(),
    )
    decoded = decode(layout_for([field_def]), encoded)

    assert encoded == bytearray(b"\x01\x02")
    assert (
        decoded.field_instances[0].field_def.description == "A repeated value")
    assert (
        decoded.field_instances[1].field_def.description == "A repeated value")


def test_repeated_field_preserves_range_and_enum_metadata():
    """Test repeated fields preserve range/enum metadata on decoded entries."""
    enum_def = EnumDef(
        name="ValueKind",
        values={member.name: member.value
                for member in ValueKind})
    field_def = FieldDef(name="value",
                         offset=InfoSize(0, 0),
                         size=InfoSize(1, 0),
                         type="unsigned int",
                         repeat=2,
                         range_expression="0 <= value <= 255",
                         enum_def_name=enum_def.name)

    encoded = encode(
        layout_for(StructDef(fields=[field_def])),
        StructInstance(struct_def=StructDef(fields=[field_def]),
                       field_instances=[FieldInstance(field_def, [1, 2])]),
        bytearray(),
    )
    decoded = decode(layout_for([field_def]), encoded)

    assert decoded.field_instances[0].field_def.range_expression == (
        "0 <= value[0] <= 255")
    assert decoded.field_instances[1].field_def.range_expression == (
        "0 <= value[1] <= 255")
    assert decoded.field_instances[0].field_def.enum_def_name == enum_def.name
    assert decoded.field_instances[1].field_def.enum_def_name == enum_def.name


def test_byte_swap_reverses_bytearray_input_and_output():
    """Test byte_swap reverses bytearray values symmetrically."""
    field_def = FieldDef(name="payload",
                         offset=InfoSize(0, 0),
                         size=InfoSize(3, 0),
                         type="bytearray",
                         byte_swap=True)

    encoded = encode(
        layout_for(StructDef(fields=[field_def])),
        StructInstance(struct_def=StructDef(fields=[field_def]),
                       field_instances=[
                           FieldInstance(field_def, bytearray(b"\x01\x02\x03"))
                       ]),
        bytearray(),
    )
    decoded = decode(layout_for([field_def]), encoded)

    assert encoded == bytearray(b"\x03\x02\x01")
    assert decoded.field_instances == [
        FieldInstance(field_def, bytearray(b"\x01\x02\x03"))
    ]


def test_byte_swap_expression_uses_previous_field_value():
    """Test byte_swap expressions use values decoded or encoded before it."""
    kind_field = FieldDef(name="kind",
                          offset=InfoSize(0, 0),
                          size=InfoSize(1, 0),
                          type="unsigned int")
    value_field = FieldDef(name="value",
                           offset=InfoSize(1, 0),
                           size=InfoSize(2, 0),
                           type="unsigned int",
                           byte_swap="kind == 1")

    encoded = encode(
        layout_for(StructDef(fields=[kind_field, value_field])),
        StructInstance(struct_def=StructDef(fields=[kind_field, value_field]),
                       field_instances=[
                           FieldInstance(kind_field, 1),
                           FieldInstance(value_field, 0x1234),
                       ]),
        bytearray(),
    )
    decoded = decode(layout_for([kind_field, value_field]), encoded)

    assert encoded == bytearray(b"\x01\x34\x12")
    assert decoded.field_instances == [
        FieldInstance(kind_field, 1),
        FieldInstance(
            FieldDef(name="value",
                     offset=InfoSize(1, 0),
                     size=InfoSize(2, 0),
                     type="unsigned int",
                     byte_swap=True), 0x1234),
    ]


def test_decode_uses_enum_def_dict_to_set_enum_item():
    """Test decode uses enum_def_dict to resolve FieldInstance enum_item."""
    enum_def = EnumDef(name="Status", values={"OK": 1, "NG": 2})
    field_def = FieldDef(name="status",
                         offset=InfoSize(0, 0),
                         size=InfoSize(1, 0),
                         type="unsigned int")
    layout = StructLayout(
        struct_def_name="status",
        type_dict=TypeDict(
            struct_dict={"status": StructDef(fields=[field_def])},
            enum_dict={"status": enum_def},
        ),
    )
    decoded = decode(layout, bytearray(b"\x02"))

    assert decoded.field_instances[0].value == 2
    assert decoded.field_instances[0].enum_item == ("NG", 2)


def test_env_dependent_repeated_fields_decode_sequentially():
    """Test that env-dependent repeated fields decode in order."""
    seed_field = FieldDef(name="seed",
                          offset=InfoSize(0, 0),
                          size=InfoSize(1, 0),
                          type="unsigned int")
    repeated_field = FieldDef(name="value",
                              offset="{1: 0, 2: 1}[seed]",
                              size=InfoSize(1, 0),
                              type="unsigned int",
                              repeat=2)

    encoded = encode(
        layout_for(StructDef(fields=[
            seed_field,
            repeated_field,
        ])),
        StructInstance(struct_def=StructDef(fields=[
            seed_field,
            repeated_field,
        ]),
                       field_instances=[
                           FieldInstance(seed_field, 2),
                           FieldInstance(repeated_field, [5, 6]),
                       ]),
        bytearray(),
    )
    decoded = decode(layout_for([seed_field, repeated_field]), encoded)

    assert encoded == bytearray(b"\x02\x05\x06")
    assert decoded.field_instances[0] == FieldInstance(seed_field, 2)
    assert decoded.field_instances[1].field_def.name == "value[0]"
    assert decoded.field_instances[1].field_def.offset == InfoSize(1, 0)
    assert decoded.field_instances[1].value == 5
    assert decoded.field_instances[2].field_def.name == "value[1]"
    assert decoded.field_instances[2].field_def.offset == InfoSize(2, 0)
    assert decoded.field_instances[2].value == 6


def test_type_expression_uses_previous_field_value():
    """Test that a type expression can depend on a previously decoded field."""
    struct_def = [
        FieldDef(name="kind",
                 offset=InfoSize(0, 0),
                 size=InfoSize(1, 0),
                 type="unsigned int"),
        FieldDef(name="payload",
                 offset=InfoSize(1, 0),
                 size="{1: 1, 2: 4}[kind]",
                 type="{1: 'int', 2: 'float'}[kind]"),
    ]

    encoded_int = encode(
        layout_for(StructDef(fields=struct_def)),
        StructInstance(struct_def=StructDef(fields=struct_def),
                       field_instances=[
                           FieldInstance(struct_def[0], 1),
                           FieldInstance(struct_def[1], 7),
                       ]),
        bytearray(),
    )
    decoded_int = decode(layout_for(struct_def), encoded_int)
    assert decoded_int.field_instances[0] == FieldInstance(struct_def[0], 1)
    assert decoded_int.field_instances[1].field_def.offset == InfoSize(1, 0)
    assert decoded_int.field_instances[1].field_def.size == InfoSize(1, 0)
    assert decoded_int.field_instances[1].field_def.type == "int"
    assert decoded_int.field_instances[1].value == 7

    encoded_float = encode(
        layout_for(StructDef(fields=struct_def)),
        StructInstance(struct_def=StructDef(fields=struct_def),
                       field_instances=[
                           FieldInstance(struct_def[0], 2),
                           FieldInstance(struct_def[1], 1.5),
                       ]),
        bytearray(),
    )
    decoded_float = decode(layout_for(struct_def), encoded_float)
    assert decoded_float.field_instances[0] == FieldInstance(struct_def[0], 2)
    assert decoded_float.field_instances[1].field_def.offset == InfoSize(1, 0)
    assert decoded_float.field_instances[1].field_def.size == InfoSize(4, 0)
    assert decoded_float.field_instances[1].field_def.type == "float"
    assert decoded_float.field_instances[1].value == 1.5


def test_decode_inserts_padding_fields_for_gaps_and_trailing_space():
    """Test that decode inserts padding fields split by 4-byte boundaries."""
    struct_def = StructDef(fields=[
        FieldDef(name="head",
                 offset=InfoSize(0, 0),
                 size=InfoSize(1, 0),
                 type="unsigned int"),
        FieldDef(name="tail",
                 offset=InfoSize(6, 0),
                 size=InfoSize(1, 0),
                 type="unsigned int"),
    ])
    data = bytearray(b"\x11\xaa\xbb\xcc\xdd\xee\x22\x99\x88\x77")

    decoded = decode(layout_for(struct_def), data)

    assert [
        field_instance.field_def.name
        for field_instance in decoded.field_instances
    ] == [
        "head",
        "padding[0]",
        "padding[1]",
        "tail",
    ]
    assert decoded.field_instances[1].field_def.offset == InfoSize(1, 0)
    assert decoded.field_instances[1].field_def.size == InfoSize(3, 0)
    assert decoded.field_instances[1].value == b"\xaa\xbb\xcc"
    assert decoded.field_instances[2].field_def.offset == InfoSize(4, 0)
    assert decoded.field_instances[2].field_def.size == InfoSize(2, 0)
    assert decoded.field_instances[2].value == b"\xdd\xee"


def test_decode_splits_padding_at_32_bit_boundaries():
    """Test split into 32-bit chunks when a gap crosses a boundary."""
    struct_def = StructDef(fields=[
        FieldDef(name="head",
                 offset=InfoSize(0, 0),
                 size=InfoSize(1, 0),
                 type="unsigned int"),
        FieldDef(name="tail",
                 offset=InfoSize(5, 0),
                 size=InfoSize(1, 0),
                 type="unsigned int"),
    ])
    decoded = decode(layout_for(struct_def), bytearray(8))

    assert [
        field_instance.field_def.name
        for field_instance in decoded.field_instances
    ] == [
        "head",
        "padding[0]",
        "padding[1]",
        "tail",
    ]


def test_decode_splits_padding_with_custom_alignment_bits():
    """Test that decode can split padding by a custom bit alignment."""
    struct_def = StructDef(fields=[
        FieldDef(name="head",
                 offset=InfoSize(0, 0),
                 size=InfoSize(1, 0),
                 type="unsigned int"),
        FieldDef(name="tail",
                 offset=InfoSize(4, 0),
                 size=InfoSize(1, 0),
                 type="unsigned int"),
    ])
    data = bytearray(b"\x11\xaa\xbb\xcc\x22")

    decoded = decode(layout_for(struct_def), data, padding_alignment_bits=16)

    assert [
        field_instance.field_def.name
        for field_instance in decoded.field_instances
    ] == [
        "head",
        "padding[0]",
        "padding[1]",
        "tail",
    ]
    assert decoded.field_instances[1].field_def.offset == InfoSize(1, 0)
    assert decoded.field_instances[1].field_def.size == InfoSize(1, 0)
    assert decoded.field_instances[1].value == b"\xaa"
    assert decoded.field_instances[2].field_def.offset == InfoSize(2, 0)
    assert decoded.field_instances[2].field_def.size == InfoSize(2, 0)
    assert decoded.field_instances[2].value == b"\xbb\xcc"


def test_decode_rejects_invalid_padding_alignment_bits():
    """Test that decode validates padding alignment bit size."""
    struct_def = StructDef(fields=[])

    with pytest.raises(
            ValueError,
            match=r"padding_alignment_bits must be a positive power of two"):
        decode(layout_for(struct_def), bytearray(), padding_alignment_bits=24)


def test_encode_rejects_invalid_padding_alignment_bits():
    """Test that encode validates padding alignment bit size."""
    struct_instance = StructInstance(struct_def=StructDef(fields=[]))

    with pytest.raises(
            ValueError,
            match=r"padding_alignment_bits must be a positive power of two"):
        encode(layout_for(struct_instance.struct_def),
               struct_instance,
               bytearray(),
               padding_alignment_bits=0)


def test_encode_rejects_tuple_input():
    """Test that encode only accepts StructInstance input."""
    field_def = FieldDef(name="value",
                         offset=InfoSize(0, 0),
                         size=InfoSize(1, 0),
                         type="unsigned int")

    with pytest.raises(TypeError, match=r"expects StructInstance"):
        encode(layout_for(StructDef(fields=[field_def])), [(field_def, 1)],
               bytearray())


def test_decode_field_returns_field_instance():
    """Test that decode_field returns FieldInstance."""
    field_def = FieldDef(name="value",
                         offset=InfoSize(0, 0),
                         size=InfoSize(1, 0),
                         type="unsigned int")
    data = bytearray(b"\x7f")

    decoded = decode_field(field_def, data)

    assert decoded == FieldInstance(field_def=field_def, value=127)


def test_decode_field_sets_actual_size_on_field_instance():
    """Test that decode_field stores the resolved Info size."""
    field_def = FieldDef(name="value",
                         offset="offset",
                         size="field_size",
                         type="unsigned int")

    decoded = decode_field(field_def,
                           bytearray(b"\x7f"),
                           env={
                               "offset": 0,
                               "field_size": 1
                           })

    assert decoded is not None
    assert decoded.field_def.size == InfoSize(1, 0)


def test_resolve_info_size_returns_expression_info_size_unchanged():
    """Test that expressions resolving to InfoSize preserve the result."""
    info_size = InfoSize(2, 3)

    resolved = _resolve_info_size("field_size", {"field_size": info_size})

    assert resolved is info_size


def test_decode_struct_instance_size_matches_decoded_layout():
    """Test that decode reports the complete decoded layout size."""
    field_def = FieldDef(name="value",
                         offset=InfoSize(2, 0),
                         size=InfoSize(2, 0),
                         type="unsigned int")
    data = bytearray(b"\x00\x00\x7f\x00")

    decoded = decode(layout_for(StructDef(fields=[field_def])), data)

    assert decoded.size == InfoSize(len(data), 0)


def test_encode_padding_fields_use_zero_value_and_extend_to_struct_size():
    """Test that padding fields are zeroed and trailing bytes are padded.

    Trailing bytes are padded until StructDef.size.
    """
    struct_def = StructDef(fields=[
        FieldDef(name="padding[0]",
                 offset=InfoSize(2, 0),
                 size=InfoSize(2, 0),
                 type="bytes")
    ])
    struct_instance = StructInstance(
        size=InfoSize(6, 0),
        struct_def=struct_def,
        field_instances=[
            FieldInstance(field_def=struct_def.fields[0], value=b"\xff\xff")
        ],
    )
    buf = bytearray(b"\x11\x22")

    encoded = encode(layout_for(struct_def), struct_instance, buf)

    assert encoded is buf
    assert encoded == bytearray(b"\x00\x00\x00\x00\x00\x00")


def test_encode_without_padding_does_not_extend_buf_to_struct_size():
    """Test that trailing size padding is skipped without padding fields."""
    field_def = FieldDef(name="value",
                         offset=InfoSize(0, 0),
                         size=InfoSize(1, 0),
                         type="unsigned int")
    struct_instance = StructInstance(
        size=InfoSize(4, 0),
        struct_def=StructDef(fields=[field_def]),
        field_instances=[FieldInstance(field_def=field_def, value=0x7F)],
    )
    buf = bytearray()

    encoded = encode(layout_for(struct_instance.struct_def), struct_instance,
                     buf)

    assert encoded is buf
    assert encoded == bytearray(b"\x7f\x00\x00\x00")


def _run_notify(monkeypatch, steps):
    """Feed (time, bits) steps through _notify_progress; return reported."""
    clock = {"now": 0.0}
    monkeypatch.setattr(codec_module.time, "monotonic", lambda: clock["now"])
    reported = []
    state = {}
    for now, bits in steps:
        clock["now"] = now
        _notify_progress(reported.append, state, InfoSize(0, 0),
                         InfoSize(0, bits), 10000)
    return reported


def test_notify_progress_throttles_by_progress_delta(monkeypatch):
    """Test small changes within 100 ms are skipped, >0.01 changes pass."""
    reported = _run_notify(monkeypatch, [(0.0, 100), (0.01, 150),
                                         (0.02, 300), (0.03, 301),
                                         (0.04, 500)])
    assert reported == [0.01, 0.03, 0.05]


def test_notify_progress_throttles_by_time(monkeypatch):
    """Test tiny changes are reported once 100 ms have elapsed."""
    reported = _run_notify(monkeypatch, [(0.0, 100), (0.05, 101),
                                         (0.1, 102), (0.15, 103)])
    assert reported == [0.01, 0.0102]


def test_notify_progress_always_reports_completion(monkeypatch):
    """Test 1.0 is reported even if throttling conditions are not met."""
    reported = _run_notify(monkeypatch, [(0.0, 9995), (0.01, 10000)])
    assert reported == [0.9995, 1.0]

def test_get_struct_def_returns_none_on_zero_division():
    """Test that a failing type expression is treated as an unknown type."""
    assert codec_module._get_struct_def("1 / 0") is None


def test_decode_fixed_repeat_fills_none_when_data_runs_out():
    """Test a fixed repeat count yields None for missing elements and tail."""
    repeated = FieldDef(name="value",
                        offset=InfoSize(0, 0),
                        size=InfoSize(1, 0),
                        type="unsigned int",
                        repeat=3)
    tail = FieldDef(name="tail",
                    offset=InfoSize(3, 0),
                    size=InfoSize(1, 0),
                    type="unsigned int")

    decoded = decode(layout_for([repeated, tail]), bytearray(b"\x01\x02"))

    assert [f.value for f in decoded.field_instances] == [1, 2, None, None]


@pytest.mark.parametrize("content", ["{not json", "[]", '{"struct_dict": {"A": 1}}'])
def test_load_struct_layout_raises_value_error_on_invalid_file(tmp_path, content):
    """Test malformed layout files raise ValueError with the file path."""
    path = tmp_path / "layout.json"
    path.write_text(content, encoding="utf-8")

    with pytest.raises(ValueError, match="layout.json"):
        codec_module.load_struct_layout(path)
