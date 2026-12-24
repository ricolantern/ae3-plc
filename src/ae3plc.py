#!/usr/bin/env python3
"""ae3plc — lossless .plc <-> JSON converter for Ape Escape 3 stage placeholder files.

``placeholder.plc`` is a per-area registry of named anchors / entity templates. This tool only moves its bytes:
it reads the file into typed objects, writes an editable JSON document, and rebuilds byte-identical binaries
from that JSON. It never interprets entities, never resolves tags against other files, and never repairs
anything — problems are reported as warnings with byte offsets.

The field layout used here was recovered by reverse engineering and is documented separately; this script does
not restate it. Where a value has no known meaning the bytes are kept exactly as read under an ``unknown_0xNN``
name rather than guessed at.

USAGE (exact CLI contract)
--------------------------
    ae3plc decode <input.plc> <output.json>     # .plc -> JSON document
    ae3plc encode <input.json> <output.plc>     # JSON document -> .plc bytes
    ae3plc verify <input.plc>                   # in-memory tiered check; input is never touched

Optional flag (the bare forms behave identically without it):

    --strict   decode/encode/verify: any warning becomes a hard failure (exit 4). Without the flag warnings go
               to stderr and the output file is still written.

Each subcommand has its own ``--help``; there are no other positional arguments. Inputs are opened read-only
and never renamed or truncated. Outputs are written to a temporary file in the destination directory and moved
into place with ``os.replace``, so a failure cannot leave a half-written file. Writing an output path that
resolves to an input path is refused as a usage error.

EXIT CODES
----------
    0   success (verify: every tier passed)
    1   unexpected internal or I/O failure
    2   usage error (argparse, or output path == input path)
    3   parse error — the .plc bytes cannot be represented by this build
    4   warning-level failure under --strict
    5   JSON/schema error — missing or unknown ``schema_version``, malformed value, a record whose byte length
        disagrees with its fields, or an inconsistent header escape
    6   verification failure — digest mismatch, non-determinism, unstable JSON canonicalisation, or a
        manifest-invariance violation

JSON DOCUMENT SCHEMA (this tool's own format; not part of the .plc)
-------------------------------------------------------------------
Exactly two top-level keys, inserted in this order and never sorted at the top level:

    { "data": {...}, "manifest": {...} }

``data`` holds decoded content only; no tool-only value appears inside it. The header is not stored — count,
offset table and padding are rebuilt on write. Shapes:

    data.records[]                 ordered list; order is preserved exactly as read
      .name                        first 32-byte block, plain string.
      .second_name                 second 32-byte slot, may be empty
      .pos                         {x, y, z} floats
      .unknown_0x4c                float, carried through uninterpreted
      .quat                        {x, y, z, w} floats; bytes kept exactly as read
      .vec                         {x, y, z} floats
      .unknown_0x6c                float, carried through uninterpreted
      .unknown_0x70                integer, carried through uninterpreted
      .slot_count                  integer; decides how many trailing slots are read and written
      .extra_slot                  integer; treated as truthiness only
      .unknown_0x7c                integer, no decoded view offered
      .strings[]                   trailing 32-byte blocks: ``slot_count`` entries when that value is > 0, plus
                                   one more when ``extra_slot`` != 0

    Conditional keys, emitted only for files that need them:
      .size                        record byte length, only when it disagrees with the derived rule
                                   ``0x80 + slot_count*0x20 (+0x20)``. The stored value wins; editing
                                   ``slot_count``/``extra_slot`` without updating ``size`` is refused rather than
                                   silently re-laid-out.
      .extra_bytes_hex             bytes inside the record that no known field covers (tail past the last slot,
                                   or a whole record shorter than 0x80). No fields are invented for them; the
                                   file offset is reported in warnings and verify output instead.
    data.header                    emitted only when the file deviates from the derived layout:
      .count                       u32 count value, only when it differs from len(records)
      .header_pad_hex              padding between the offset table and record 0, only when those bytes are not
                                   simply zeros up to the next alignment boundary (such input still round-trips
                                   exactly)
    data.trailing_bytes_hex        bytes after the end-of-file marker, only when present

Slot values are always plain strings; there are no escape shapes. A block whose bytes are not ASCII text, or that
holds non-zero bytes after its terminator, is refused at parse time (exit 3) rather than carried through a shape
no supplied file has exercised. A block with no NUL at all — text running to the last byte — is written as a plain
string of exactly SLOT_SIZE characters, since that length already implies there is no room for a terminator; such
slots are listed in ``lint_findings`` so they stay visible instead of passing silently.

Numbers are written as JSON numbers and rebuilt with ``struct``; every float32 value survives the round trip
exactly. Non-finite floats use the strings ``"nan"``, ``"inf"`` and ``"-inf"``, since JSON has no literals for
them.

Slot text longer than SLOT_SIZE characters is refused in both directions: a fixed-width block has nowhere to put
it. That rule is temporary — see ``_bytes32`` — and exists only because nothing else can be done with such a
name yet.

``manifest`` — reference information only, always last. Keys are lowercase snake_case and none reuses .plc field
vocabulary, so a manifest key stays recognisable as tool-only even out of context. None of it is .plc data: all
of it is recomputed from the bytes on every decode, and encode ignores it completely — the only key consulted
during encode is ``schema_version``, used purely as a version gate. Everything needed to rebuild the file lives
in ``data``; if a future manifest key would become load-bearing it has to move there.

    schema_version        integer layout revision of this document. Absent or unknown on encode is a hard error
                          (exit 5); unrecognised extra keys inside the manifest are ignored with a warning, so
                          newer documents stay readable.
    source_sha256         digest of the bytes that were decoded (reference only).
    source_file_size      byte length of those bytes.
    record_total          number of records in ``data.records``.
    lint_findings         every warning raised while decoding, as {code, message, file_offset}, sorted by code
                          then offset.

IMPLEMENTATION NOTE — standard library only, deliberately. The format needs four stdlib capabilities: ``struct``
for little-endian u32/int32/float32 codecs, ``hashlib.sha256`` for the digest gate and reference digests,
``json`` at the document boundary, and ``os``/``tempfile`` for atomic writes. A third party would add nothing
and would put the self-contained-script requirement at risk. No deviation from "standard library only" is made.
"""

from __future__ import annotations

# Standard library only — see the implementation note in the module docstring.
import argparse
import hashlib
import json
import math
import os
import struct
import sys
import tempfile
from dataclasses import dataclass, field
from typing import Final, Mapping, Sequence


# ---------------------------------------------------------------------------------------------
# Layout constants
# ---------------------------------------------------------------------------------------------

SLOT_SIZE: Final[int] = 0x20           # width of one name or string block; record sizes are multiples of it
FIXED_BLOCK_END: Final[int] = 0x80     # start of the trailing string run, and the smallest record parsed into fields
HEADER_ALIGN: Final[int] = 16          # header is zero-padded up to a multiple of this before record 0
COUNT_FIELD_SIZE: Final[int] = 4       # width of the count field at +0x00
OFFSET_STRIDE: Final[int] = 4          # offset-table entries are read and written back-to-back at this stride
MAX_SLOT_CHARS: Final[int] = 32        # longest text one block can hold; see _bytes32

SCHEMA_VERSION: Final[int] = 1         # manifest.schema_version; unknown version => hard error on encode

_U32: Final[struct.Struct] = struct.Struct("<I")   # every multi-byte value in the image is little-endian
_I32: Final[struct.Struct] = struct.Struct("<i")
_F32: Final[struct.Struct] = struct.Struct("<f")


# ---------------------------------------------------------------------------------------------
# Typed errors with byte-offset context
# ---------------------------------------------------------------------------------------------


class Ae3PlcError(Exception):
    """Base error; carries the file offset that caused it when one is known."""

    exit_code: int = 1

    def __init__(self, message: str, *, file_offset: int | None = None) -> None:
        self.message = message
        self.file_offset = file_offset
        super().__init__(f"{message} @0x{file_offset:X}" if file_offset is not None else message)


class ParseError(Ae3PlcError):
    """.plc bytes that cannot be represented (exit 3)."""

    exit_code: int = 3


class SchemaError(Ae3PlcError):
    """JSON document / schema / layout-consistency error (exit 5)."""

    exit_code: int = 5


class EncodeError(SchemaError):
    """The model cannot be written without changing bytes — refused rather than normalised."""


class StrictLintFailure(Ae3PlcError):
    """--strict was requested and warnings exist (exit 4)."""

    exit_code: int = 4


@dataclass(slots=True)
class Warning_:
    """One reported problem. Never repaired automatically, never dropped."""

    code: str
    message: str
    file_offset: int | None = None

    def sort_key(self) -> tuple[str, int]:
        return (self.code, -1 if self.file_offset is None else self.file_offset)


# ---------------------------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------------------------


def _group(value: object, *, where: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise SchemaError(f"{where}: must be an object with x/y/z components")
    return value  # type: ignore[return-value]


def align_up(value: int, alignment: int) -> int:
    """Round ``value`` up to a multiple of ``alignment``."""
    return ((value + alignment - 1) // alignment) * alignment


def _require_hex(obj: Mapping[str, object], key: str, *, where: str) -> bytes:
    """Read a hex escape value; reject anything else loudly."""
    value = obj.get(key)
    if not isinstance(value, str):
        raise SchemaError(f"{where}: '{key}' must be a hex string")
    try:
        return bytes.fromhex(value)
    except ValueError as exc:
        raise SchemaError(f"{where}: '{key}' is not valid hex: {value!r}") from exc


def _as_int(obj: Mapping[str, object], key: str, *, where: str, low: int, high: int) -> int:
    value = obj.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise SchemaError(f"{where}: '{key}' must be an integer")
    if not low <= value <= high:
        raise SchemaError(f"{where}: '{key}' must be between {low} and {high}, got {value}")
    return value


def _bytes32(value: str, *, where: str) -> bytes:
    """Validate slot text and return the bytes that go at the front of a block.

    Two rules, both hard limits of a fixed-width block: at most SLOT_SIZE characters (longer has nowhere to go),
    and pure ASCII. Text of exactly SLOT_SIZE characters produces a block with no terminator, which is legal and
    round-trips as-is.

    Temporary in the same sense as the length cap: the ceiling exists because nothing else can be done with such
    a name yet, and should be revisited once engine behaviour for longer names is known.
    """
    if len(value) > MAX_SLOT_CHARS:
        raise SchemaError(
            f"{where}: slot text is {len(value)} characters; a {SLOT_SIZE}-byte block holds at most "
            f"{MAX_SLOT_CHARS}, and longer names have no storage"
        )
    try:
        return value.encode("ascii")
    except UnicodeEncodeError as exc:
        raise SchemaError(
            f"{where}: slot text must be ASCII ({exc.reason} at index {exc.start}); got {value!r}"
        ) from exc


# ---------------------------------------------------------------------------------------------
# Fixed-width field codecs. Objects hold the bytes as read; dicts exist only at the JSON boundary.
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True)
class Slot:
    """One 32-byte block: a name field or a trailing string slot.

    The whole block is stored, padding included, so re-encoding reproduces the input bytes exactly. Nothing is
    trimmed at the terminator and nothing is regenerated; a block with no NUL simply runs to its last byte.
    A block is only representable as a plain string when it is ASCII text zero-filled after its terminator —
    anything else is refused where it enters the model rather than escaped.
    """

    raw: bytes  # exactly SLOT_SIZE bytes

    def __post_init__(self) -> None:
        if len(self.raw) != SLOT_SIZE:
            raise SchemaError(f"Slot needs {SLOT_SIZE} bytes, got {len(self.raw)}")

    @property
    def terminator(self) -> int | None:
        """Index of the first NUL byte, or None when the block contains no NUL."""
        end = self.raw.find(b"\x00")
        return None if end < 0 else end

    def text(self) -> str | None:
        """ASCII characters before the terminator — or the whole block when it has none; None when any byte is
        not ASCII. Display only — never used to rebuild bytes."""
        end = self.terminator
        body = self.raw if end is None else self.raw[:end]
        try:
            return body.decode("ascii")
        except UnicodeDecodeError:
            return None

    def trailing(self) -> bytes:
        """Bytes after the terminator (empty when the block has no NUL or nothing follows it)."""
        end = self.terminator
        return b"" if end is None else self.raw[end + 1:]

    @classmethod
    def from_bytes(cls, raw: bytes, *, file_offset: int) -> Slot:
        # Only one shape survives into JSON: ASCII text that stops at the first NUL (or fills the block when
        # there is none), zero-filled to SLOT_SIZE. Non-ASCII bytes and non-zero bytes past the terminator are
        # refused here — no supplied file exercises either, so there is nothing to verify an escape against.
        try:
            raw.decode("ascii")                   # validation only; the block itself is what gets stored
        except UnicodeDecodeError as exc:
            raise ParseError(
                f"slot at 0x{file_offset:X} holds non-ASCII bytes ({exc.reason} at index {exc.start}); "
                f"raw bytes: {raw.hex()}",
                file_offset=file_offset,
            ) from exc

        end = raw.find(b"\x00")
        if end >= 0 and any(raw[end + 1:]):
            raise ParseError(
                f"slot at 0x{file_offset:X} has non-zero bytes after its terminator; raw bytes: {raw.hex()}",
                file_offset=file_offset,
            )

        return cls(raw=raw)

    def to_json(self) -> str:
        """Plain string. Parse-time validation means this cannot fail for anything read from a file."""
        text = self.text()
        if text is None:                          # unreachable via from_bytes; guards hand-built models
            raise EncodeError("slot bytes are not ASCII and cannot be written as a string")
        return text

    @staticmethod
    def from_json(value: object, *, where: str) -> Slot:
        if not isinstance(value, str):
            raise SchemaError(f"{where}: a slot is a plain string; escape objects are not accepted")
        body = _bytes32(value, where=where)
        return Slot(raw=body + b"\x00" * (SLOT_SIZE - len(body)))


@dataclass(slots=True)
class FloatField:
    """A 4-byte little-endian float. Bytes are kept as read; JSON shows a plain number."""

    raw: bytes  # exactly 4 bytes

    def __post_init__(self) -> None:
        if len(self.raw) != 4:
            raise SchemaError(f"FloatField needs 4 bytes, got {len(self.raw)}")

    @property
    def value(self) -> float | None:
        decoded = _F32.unpack(self.raw)[0]
        return None if not math.isfinite(decoded) else decoded   # JSON has no nan/inf literals

    def to_json(self) -> float | str:
        value = self.value
        if value is None:
            decoded = _F32.unpack(self.raw)[0]
            return "nan" if math.isnan(decoded) else ("inf" if decoded > 0 else "-inf")
        return value

    @staticmethod
    def from_scalar(value: object, *, where: str) -> FloatField:
        """Build from a JSON number or one of nan/inf/-inf; bytes are produced with struct."""
        if isinstance(value, bool):
            raise SchemaError(f"{where}: must be a number")
        if isinstance(value, (int, float)):
            return FloatField(raw=struct.pack("<f", float(value)))
        specials: dict[str, float] = {"nan": math.nan, "inf": math.inf, "-inf": -math.inf}
        if isinstance(value, str) and value in specials:      # JSON has no literals for these
            return FloatField(raw=struct.pack("<f", specials[value]))
        raise SchemaError(f"{where}: must be a number or one of nan/inf/-inf")


@dataclass(slots=True)
class IntField:
    """A 4-byte little-endian integer. Bytes are kept as read; JSON shows a plain number."""

    raw: bytes  # exactly 4 bytes

    def __post_init__(self) -> None:
        if len(self.raw) != 4:
            raise SchemaError(f"IntField needs 4 bytes, got {len(self.raw)}")

    @property
    def value(self) -> int:
        return _I32.unpack(self.raw)[0]

    def to_json(self) -> int:
        return self.value

    @staticmethod
    def from_scalar(value: object, *, where: str) -> IntField:
        if isinstance(value, bool) or not isinstance(value, int):
            raise SchemaError(f"{where}: must be an integer")
        if not -2**31 <= value <= 2**31 - 1:
            raise SchemaError(f"{where}: must fit in a signed 32-bit integer, got {value}")
        return IntField(raw=_I32.pack(value))


@dataclass(slots=True)
class Vec3:
    """Three consecutive floats at a fixed offset inside a record."""

    x: FloatField
    y: FloatField
    z: FloatField

    def raw_bytes(self) -> bytes:
        return self.x.raw + self.y.raw + self.z.raw

    def to_json(self) -> dict[str, object]:
        return {"x": self.x.to_json(), "y": self.y.to_json(), "z": self.z.to_json()}

    @staticmethod
    def from_json(obj: Mapping[str, object], *, where: str) -> Vec3:
        members: dict[str, FloatField] = {
            key: FloatField.from_scalar(_group(obj, where=where)[key], where=f"{where}.{key}")
            for key in ("x", "y", "z") if key in _group(obj, where=where)
        }
        for key in ("x", "y", "z"):
            if key not in members:
                raise SchemaError(f"{where}: missing '{key}'")
        return Vec3(x=members["x"], y=members["y"], z=members["z"])


@dataclass(slots=True)
class Quat4:
    """Four consecutive floats. The raw bytes are stored as read, so any residue in a component survives."""

    x: FloatField
    y: FloatField
    z: FloatField
    w: FloatField

    def raw_bytes(self) -> bytes:
        return self.x.raw + self.y.raw + self.z.raw + self.w.raw

    def to_json(self) -> dict[str, object]:
        return {"x": self.x.to_json(), "y": self.y.to_json(), "z": self.z.to_json(), "w": self.w.to_json()}

    @staticmethod
    def from_json(obj: Mapping[str, object], *, where: str) -> Quat4:
        source = _group(obj, where=where)
        members: dict[str, FloatField] = {}
        for key in ("x", "y", "z", "w"):
            if key not in source:
                raise SchemaError(f"{where}: missing '{key}'")
            members[key] = FloatField.from_scalar(source[key], where=f"{where}.{key}")
        return Quat4(x=members["x"], y=members["y"], z=members["z"], w=members["w"])


# ---------------------------------------------------------------------------------------------
# Record codec — one class per struct, owning its layout
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True)
class PlcRecord:
    """One record: two name slots + the fixed field block + a self-describing run of string slots.

    ``size`` is the byte length taken from consecutive offset-table entries and is never inferred. Fields are cut
    out of it, so when a hand edit changes ``slot_count``/``extra_slot`` the stored size decides: either the bytes
    still fit (fine) or writing is refused with both numbers named.
    """

    index: int                    # position in the record list; kept in file order, never sorted or deduplicated
    file_offset: int              # start of this record; informational, placement is rebuilt on write
    size: int                     # byte length as read from the offset table

    name: Slot | None = None      # first 32-byte block at +0x00; used as the record's key
    second_name: Slot | None = None   # second 32-byte block at +0x20; may be empty

    pos: Vec3 | None = None       # three floats at +0x40/+0x44/+0x48
    unknown_0x4c: FloatField | None = None      # float at +0x4C, carried through uninterpreted
    quat: Quat4 | None = None     # four floats at +0x50..+0x5C
    vec: Vec3 | None = None       # three floats at +0x60/+0x64/+0x68
    unknown_0x6c: FloatField | None = None      # float at +0x6C, carried through uninterpreted

    unknown_0x70: IntField | None = None        # int32 at +0x70, carried through uninterpreted
    slot_count: IntField | None = None          # int32 at +0x74; drives the trailing run, read only when > 0
    extra_slot: IntField | None = None          # int32 at +0x78; truthiness only — one more slot when non-zero
    unknown_0x7c: IntField | None = None        # int32 at +0x7C, carried through uninterpreted

    strings: list[Slot] = field(default_factory=list)   # trailing blocks starting at +0x80
    extra: bytes = b""                                 # bytes no known field covers (see below)
    extra_name: str = "record_tail"                   # label used in warnings/verify output only

    # -- structure helpers ----------------------------------------------------------------------

    def is_structured(self) -> bool:
        """True when every field of the fixed block is present; a record kept whole as raw bytes has none."""
        return self.name is not None and self.pos is not None and self.unknown_0x7c is not None

    def slot_run_length(self) -> int:
        """Slots this tool reads and writes: ``slot_count`` when it is > 0, plus one more if the flag is non-zero."""
        count = 0 if self.slot_count is None else self.slot_count.value
        extra = 0 if self.extra_slot is None or self.extra_slot.value == 0 else 1
        return (count if count > 0 else 0) + extra

    def derived_size(self) -> int:
        """``0x80 + slot_count*0x20 (+0x20 when the flag != 0)``; compared and linted only — ``size`` always wins."""
        return FIXED_BLOCK_END + self.slot_run_length() * SLOT_SIZE

    # -- byte codec ---------------------------------------------------------------------------

    def to_bytes(self) -> bytes:
        if not self.is_structured():
            payload = self.extra
            if len(payload) != self.size:
                raise EncodeError(
                    f"record {self.index} @0x{self.file_offset:X}: kept bytes are {len(payload)} B but the "
                    f"table says {self.size} (0x{self.size:X})"
                )
            return payload

        parts: list[bytes] = [
            self.name.raw, self.second_name.raw,                       # +0x00 / +0x20
            self.pos.raw_bytes(),                                      # +0x40/+0x44/+0x48
            self.unknown_0x4c.raw,                                     # +0x4C
            self.quat.raw_bytes(),                                     # +0x50..+0x5C
            self.vec.raw_bytes(),                                      # +0x60/+0x64/+0x68
            self.unknown_0x6c.raw,                                     # +0x6C
            self.unknown_0x70.raw,                                     # +0x70
            self.slot_count.raw,                                       # +0x74
            self.extra_slot.raw,                                       # +0x78
            self.unknown_0x7c.raw,                                     # +0x7C
        ]
        parts.extend(slot.raw for slot in self.strings)               # trailing blocks from +0x80, whole as read
        if self.extra:
            parts.append(self.extra)                                  # bytes no field claims; written back unchanged
        payload = b"".join(parts)
        if len(payload) != self.size:
            raise EncodeError(
                f"record {self.index} @0x{self.file_offset:X}: fields add up to {len(payload)} B but the "
                f"stored size is {self.size} (0x{self.size:X}) — update 'size' or the field values"
            )
        return payload

    def raw_field_view(self) -> list[tuple[str, int, bytes]]:
        """(label, offset inside the record, bytes) for every byte this record owns. Used by Tier 3 so
        each mismatch can be printed with a file offset instead of an abstract field name."""
        if not self.is_structured():
            return [(self.extra_name, 0, self.extra)]
        view: list[tuple[str, int, bytes]] = [
            ("name", 0x00, self.name.raw),                    # +0x00
            ("second_name", 0x20, self.second_name.raw),      # +0x20
            ("pos.x", 0x40, self.pos.x.raw),
            ("pos.y", 0x44, self.pos.y.raw),
            ("pos.z", 0x48, self.pos.z.raw),
            ("unknown_0x4c", 0x4C, self.unknown_0x4c.raw),
            ("quat.x", 0x50, self.quat.x.raw),
            ("quat.y", 0x54, self.quat.y.raw),
            ("quat.z", 0x58, self.quat.z.raw),                # +0x58
            ("quat.w", 0x5C, self.quat.w.raw),
            ("vec.x", 0x60, self.vec.x.raw),
            ("vec.y", 0x64, self.vec.y.raw),
            ("vec.z", 0x68, self.vec.z.raw),
            ("unknown_0x6c", 0x6C, self.unknown_0x6c.raw),
            ("unknown_0x70", 0x70, self.unknown_0x70.raw),
            ("slot_count", 0x74, self.slot_count.raw),
            ("extra_slot", 0x78, self.extra_slot.raw),
            ("unknown_0x7c", 0x7C, self.unknown_0x7c.raw),
        ]
        for k, slot in enumerate(self.strings):
            view.append((f"strings[{k}]", FIXED_BLOCK_END + k * SLOT_SIZE, slot.raw))
        cursor = FIXED_BLOCK_END + len(self.strings) * SLOT_SIZE
        if self.extra:
            view.append((self.extra_name, cursor, self.extra))
        return view

    # -- JSON codec ---------------------------------------------------------------------------

    def to_json(self) -> dict[str, object]:
        """Key order is fixed here (deterministic without sorting the document)."""
        payload: dict[str, object] = {}
        if not self.is_structured():
            # Too small to parse into fields: keep the block whole and invent nothing.
            payload["extra_bytes_hex"] = self.extra.hex()
            payload["size"] = self.size
            return payload

        payload.update(
            {
                "name": self.name.to_json(),                       # key block at +0x00
                "second_name": self.second_name.to_json(),         # may be empty
                "pos": self.pos.to_json(),                         # three floats
                "unknown_0x4c": self.unknown_0x4c.to_json(),       # carried through as read
                "quat": self.quat.to_json(),                       # four floats, bytes kept exactly
                "vec": self.vec.to_json(),                         # three floats
                "unknown_0x6c": self.unknown_0x6c.to_json(),       # carried through as read
                "unknown_0x70": self.unknown_0x70.to_json(),       # carried through as read
                "slot_count": self.slot_count.to_json(),           # drives the trailing run
                "extra_slot": self.extra_slot.to_json(),           # truthiness only
                "unknown_0x7c": self.unknown_0x7c.to_json(),       # no decoded view offered
                "strings": [slot.to_json() for slot in self.strings],   # trailing blocks from +0x80
            }
        )
        if self.size != self.derived_size():
            payload["size"] = self.size      # only emitted when it differs from the derived size
        if self.extra:
            payload["extra_bytes_hex"] = self.extra.hex()   # bytes no field claims; left untouched
        return payload

    @staticmethod
    def from_json(obj: Mapping[str, object], *, index: int, file_offset: int) -> PlcRecord:
        where = f"records[{index}]"
        if "name" not in obj:
            # No fields present: this record is kept whole as raw bytes.
            raw = _require_hex(obj, "extra_bytes_hex", where=where)
            size = _as_int(obj, "size", where=where, low=0, high=2**32 - 1)
            if len(raw) != size:
                raise SchemaError(
                    f"{where}: 'extra_bytes_hex' is {len(raw)} B but 'size' says {size}; set one value"
                )
            return PlcRecord(index=index, file_offset=file_offset, size=size, extra=raw,
                             extra_name="unparsed_record_body")

        def member(key: str) -> object:
            if key not in obj:
                raise SchemaError(f"{where}: missing '{key}'")
            return obj[key]

        record = PlcRecord(
            index=index, file_offset=file_offset, size=0,   # size filled in below
            name=Slot.from_json(member("name"), where=f"{where}.name"),                        # +0x00
            second_name=Slot.from_json(member("second_name"), where=f"{where}.second_name"),    # +0x20
            pos=Vec3.from_json(_group(member("pos"), where=where), where=f"{where}.pos"),       # +0x40..+0x48
            unknown_0x4c=FloatField.from_scalar(                                                # +0x4C
                member("unknown_0x4c"), where=f"{where}.unknown_0x4c"),
            quat=Quat4.from_json(_group(member("quat"), where=where), where=f"{where}.quat"),   # +0x50..+0x5C
            vec=Vec3.from_json(_group(member("vec"), where=where), where=f"{where}.vec"),       # +0x60..+0x68
            unknown_0x6c=FloatField.from_scalar(                                                # +0x6C
                member("unknown_0x6c"), where=f"{where}.unknown_0x6c"),
            unknown_0x70=IntField.from_scalar(member("unknown_0x70"), where=f"{where}.unknown_0x70"),
            slot_count=IntField.from_scalar(member("slot_count"), where=f"{where}.slot_count"),  # +0x74
            extra_slot=IntField.from_scalar(member("extra_slot"), where=f"{where}.extra_slot"),  # +0x78
            unknown_0x7c=IntField.from_scalar(member("unknown_0x7c"), where=f"{where}.unknown_0x7c"),
        )

        string_objs = obj.get("strings", [])
        if not isinstance(string_objs, list):
            raise SchemaError(f"{where}: 'strings' must be a list")
        record.strings = [Slot.from_json(item, where=f"{where}.strings[{i}]") for i, item in enumerate(string_objs)]

        # A stored size wins; without one the field bytes decide.
        if "size" in obj:
            record.size = _as_int(obj, "size", where=where, low=0, high=2**32 - 1)
        else:
            record.size = record.derived_size()

        if len(record.strings) > record.slot_run_length():
            raise SchemaError(
                f"{where}: 'strings' has {len(record.strings)} entries but slot_count/extra_slot allow only "
                f"{record.slot_run_length()}"
            )
        extra_hex = obj.get("extra_bytes_hex")
        if extra_hex is not None:
            record.extra = _require_hex(extra_hex, where=where)
            record.extra_name = "record_tail"
        return record


# ---------------------------------------------------------------------------------------------
# File codec — header rebuild, records, trailing bytes
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True)
class PlcFile:
    """A whole ``placeholder.plc`` image as objects. The header is not stored; it is rebuilt on write."""

    count_value: int                  # u32 count value; normally equal to len(records)
    header_pad: bytes                 # padding between the offset table and record 0, kept as read
    records: list[PlcRecord] = field(default_factory=list)
    trailing_bytes: bytes = b""       # bytes after the end-of-file marker

    # -- derived layout ------------------------------------------------------------------------

    @property
    def table_entry_count(self) -> int:
        """Record count plus one; the extra entry is the end-of-file marker."""
        return len(self.records) + 1

    @property
    def header_size(self) -> int:
        return COUNT_FIELD_SIZE + OFFSET_STRIDE * self.table_entry_count

    @property
    def first_record_offset(self) -> int:
        return self.header_size + len(self.header_pad)

    def standard_header_pad(self) -> bytes:
        """Zeros up to the next HEADER_ALIGN boundary; used when no explicit pad was read."""
        table_end = COUNT_FIELD_SIZE + OFFSET_STRIDE * self.table_entry_count
        return b"\x00" * (align_up(table_end, HEADER_ALIGN) - table_end)

    def offset_table(self) -> list[int]:
        """Offsets rebuilt from record sizes, starting at the first record."""
        starts = [self.first_record_offset]
        cursor = self.first_record_offset
        for record in self.records:
            cursor += record.size
            starts.append(cursor)
        return starts

    # -- byte codec ---------------------------------------------------------------------------

    def to_bytes(self) -> bytes:
        """Write the image. Pure function of the model — no disk access, deterministic."""
        if self.count_value != len(self.records):
            raise EncodeError(
                f"count is {self.count_value} but there are {len(self.records)} record(s); one table entry per "
                "record plus the end-of-file marker is required"
            )
        offsets = self.offset_table()
        header = _U32.pack(self.count_value) + b"".join(_U32.pack(off) for off in offsets)   # count, then offsets
        body = b"".join(record.to_bytes() for record in self.records)
        return header + self.header_pad + body + self.trailing_bytes

    # -- JSON codec ---------------------------------------------------------------------------

    def to_json(self) -> dict[str, object]:
        data: dict[str, object] = {}

        # Header escapes are emitted only when this file departs from the derived layout.
        header: dict[str, object] = {}
        if self.count_value != len(self.records):
            header["count"] = self.count_value                    # count value kept as read
        standard_pad = self.standard_header_pad()
        if self.header_pad != standard_pad:
            header["header_pad_hex"] = self.header_pad.hex()      # explicit padding kept as read

        data["records"] = [record.to_json() for record in self.records]   # order preserved exactly as read

        if self.trailing_bytes:
            data["trailing_bytes_hex"] = self.trailing_bytes.hex()       # bytes after the marker
        return data

    @staticmethod
    def from_json(data: Mapping[str, object]) -> tuple[PlcFile, list[Warning_]]:
        warnings: list[Warning_] = []
        header_obj = data.get("header")
        if header_obj is not None and not isinstance(header_obj, Mapping):
            raise SchemaError("'data.header' must be an object when present (it normally is absent)")

        record_objs = data.get("records")
        if not isinstance(record_objs, list):
            raise SchemaError("'data.records' must be a list (order is preserved as read)")

        count_value = len(record_objs)
        pad: bytes | None = None
        if header_obj is not None:
            if "count" in header_obj:
                count_value = _as_int(header_obj, "count", where="data.header", low=0, high=2**32 - 1)
            if "header_pad_hex" in header_obj:
                pad = _require_hex(header_obj, "header_pad_hex", where="data.header")

        # One offset-table entry per record plus the marker is required; a mismatch is refused, not repaired.
        if count_value != len(record_objs):
            raise SchemaError(
                f"data.header.count is {count_value} but there are {len(record_objs)} record(s); one "
                "offset-table entry per record plus an end-of-file marker is required"
            )

        provisional = PlcFile(count_value=count_value, header_pad=pad if pad is not None else b"")
        first_offset = (
            provisional.header_size + len(pad) if pad is not None
            else provisional.header_size + len(provisional.standard_header_pad())
        )

        records: list[PlcRecord] = []
        cursor = first_offset
        for index, item in enumerate(record_objs):
            if not isinstance(item, Mapping):
                raise SchemaError(f"records[{index}] must be an object")
            record = PlcRecord.from_json(item, index=index, file_offset=cursor)   # type: ignore[arg-type]
            records.append(record)
            cursor += record.size

        trailing = b""
        if "trailing_bytes_hex" in data:
            trailing = _require_hex(data, "trailing_bytes_hex", where="data")

        header_pad = pad if pad is not None else PlcFile(
            count_value=count_value, header_pad=b"", records=records
        ).standard_header_pad()

        plc = PlcFile(count_value=count_value, header_pad=header_pad, records=records, trailing_bytes=trailing)
        _lint_file(plc, warnings)
        return plc, warnings


# ---------------------------------------------------------------------------------------------
# Parser: bytes -> objects (+ warnings). Pure; no disk access in this layer.
# ---------------------------------------------------------------------------------------------


def parse_plc(data: bytes) -> tuple[PlcFile, list[Warning_]]:
    """Read a .plc image into objects and collect warnings."""
    warnings_: list[Warning_] = []

    if len(data) < COUNT_FIELD_SIZE:
        raise ParseError(f"file is {len(data)} B; the count field alone needs {COUNT_FIELD_SIZE} B", file_offset=0)

    count_value = _U32.unpack(data[:COUNT_FIELD_SIZE])[0]                # u32 at +0x00
    if count_value >= 2**31:
        # Sizing the table needs ``count + 1`` entries, which cannot exist for a value this large; refuse rather
        # than guess.
        raise ParseError(
            f"count field is {count_value} (signed value {_I32.unpack(data[:COUNT_FIELD_SIZE])[0]}); counts of "
            "zero or less are not supported by this build",
            file_offset=0,
        )

    table_entry_count = count_value + 1                                   # one entry per record, plus the marker
    header_size = COUNT_FIELD_SIZE + OFFSET_STRIDE * table_entry_count
    if header_size > len(data):
        raise ParseError(
            f"offset table for count={count_value} needs {header_size} B but the file is {len(data)} B",
            file_offset=COUNT_FIELD_SIZE,
        )

    offsets = [
        _U32.unpack(data[COUNT_FIELD_SIZE + i * OFFSET_STRIDE: COUNT_FIELD_SIZE + (i + 1) * OFFSET_STRIDE])[0]
        for i in range(table_entry_count)
    ]
    table_end = header_size

    # Header checks — reported only; nothing is rewritten here.
    if offsets[-1] != len(data):
        warnings_.append(
            Warning_(
                "header.eof_marker_mismatch",
                f"last table entry is 0x{offsets[-1]:X} but the file is {len(data)} B (0x{len(data):X}); the "
                "final entry is expected to equal the file size",
                file_offset=table_end - OFFSET_STRIDE,
            )
        )
    if offsets[-1] > len(data):
        raise ParseError(
            f"end-of-file marker 0x{offsets[-1]:X} is past the end of the {len(data)}-byte image",
            file_offset=table_end - OFFSET_STRIDE,
        )

    first_record = offsets[0]
    if first_record < table_end:
        raise ParseError(
            f"first record offset 0x{first_record:X} is inside the offset table (which ends at 0x{table_end:X})",
            file_offset=table_end,
        )

    header_pad = data[table_end:first_record]                            # bytes between table end and first record
    expected_pad = align_up(table_end, HEADER_ALIGN) - table_end
    if len(header_pad) != expected_pad:
        warnings_.append(
            Warning_(
                "header.pad_length_unexpected",
                f"padding after the table is {len(header_pad)} B; alignment to {HEADER_ALIGN} implies "
                f"{expected_pad} B — kept exactly as read via the header escape hatch",
                file_offset=table_end,
            )
        )
    if any(byte != 0 for byte in header_pad):
        warnings_.append(
            Warning_(
                "header.pad_not_zero",
                f"padding after the table contains {sum(1 for b in header_pad if b)} non-zero byte(s); kept "
                "exactly as read",
                file_offset=table_end,
            )
        )

    records: list[PlcRecord] = []
    for index in range(table_entry_count - 1):                           # one entry per record; marker skipped
        start, end = offsets[index], offsets[index + 1]
        size = end - start
        if end > len(data):
            raise ParseError(f"record {index} ends at 0x{end:X}, past the {len(data)}-byte image", file_offset=start)
        if size < 0:
            # Offsets must not go backwards; sizes come straight from the table.
            raise ParseError(
                f"record {index} starts at 0x{start:X} but is followed by a smaller offset 0x{end:X}",
                file_offset=start,
            )
        body = data[start:end]
        if size < FIXED_BLOCK_END:
            warnings_.append(
                Warning_(
                    "record.below_minimum_size",
                    f"record {index} is 0x{size:X} B, below the {FIXED_BLOCK_END:#x} smallest record this build "
                    "parses into fields; kept whole as 'extra_bytes_hex' with no fields invented for it",
                    file_offset=start,
                )
            )
            records.append(
                PlcRecord(index=index, file_offset=start, size=size, extra=body, extra_name="unparsed_record_body")
            )
            continue

        record = _parse_structured_record(index, start, size, body)
        _lint_record(record, warnings_)
        records.append(record)

    trailing = b""
    if offsets[-1] < len(data):
        trailing = data[offsets[-1]:]
        warnings_.append(
            Warning_(
                "file.trailing_bytes",
                f"{len(trailing)} B follow the end-of-file marker at 0x{offsets[-1]:X}; kept as "
                "'trailing_bytes_hex'",
                file_offset=offsets[-1],
            )
        )

    plc = PlcFile(count_value=count_value, header_pad=header_pad, records=records, trailing_bytes=trailing)
    _lint_file(plc, warnings_)
    return plc, warnings_


def _parse_structured_record(index: int, start: int, size: int, body: bytes) -> PlcRecord:
    """Cut one record apart into fields. Every field keeps its bytes exactly as read."""

    def flt(offset: int) -> FloatField:                       # noqa: E301 - local shorthand
        return FloatField(raw=body[offset:offset + 4])

    def integer(offset: int) -> IntField:                     # noqa: E301
        return IntField(raw=body[offset:offset + 4])

    slot_count = _I32.unpack(body[0x74:0x78])[0]              # int32 at +0x74; the run is read only when > 0
    extra_slot = _I32.unpack(body[0x78:0x7C])[0]              # int32 at +0x78; truthiness, not a count

    room_for_slots = (size - FIXED_BLOCK_END) // SLOT_SIZE
    wanted = (slot_count if slot_count > 0 else 0) + (1 if extra_slot != 0 else 0)
    read = min(wanted, room_for_slots)                        # never read past the record ourselves

    strings = [
        Slot.from_bytes(
            body[FIXED_BLOCK_END + k * SLOT_SIZE: FIXED_BLOCK_END + (k + 1) * SLOT_SIZE],
            file_offset=start + FIXED_BLOCK_END + k * SLOT_SIZE,
        )
        for k in range(read)
    ]
    covered = FIXED_BLOCK_END + read * SLOT_SIZE

    extra = b""
    if size > covered:
        # Bytes past the last accounted slot are kept as-is; no field claims them.
        extra = body[covered:]

    return PlcRecord(
        index=index,
        file_offset=start,
        size=size,
        name=Slot.from_bytes(body[0x00:0x20], file_offset=start),               # +0x00
        second_name=Slot.from_bytes(body[0x20:0x40], file_offset=start + 0x20),  # +0x20
        pos=Vec3(x=flt(0x40), y=flt(0x44), z=flt(0x48)),                        # +0x40..+0x48
        unknown_0x4c=flt(0x4C),                                                 # +0x4C
        quat=Quat4(x=flt(0x50), y=flt(0x54), z=flt(0x58), w=flt(0x5C)),         # +0x50..+0x5C
        vec=Vec3(x=flt(0x60), y=flt(0x64), z=flt(0x68)),                        # +0x60..+0x68
        unknown_0x6c=flt(0x6C),                                                 # +0x6C
        unknown_0x70=integer(0x70),                                             # +0x70
        slot_count=integer(0x74),                                               # +0x74
        extra_slot=integer(0x78),                                               # +0x78
        unknown_0x7c=integer(0x7C),                                             # +0x7C
        strings=strings,
        extra=extra,
    )


def _lint_record(record: PlcRecord, warnings: list[Warning_]) -> None:
    """Per-record checks. Warnings only — ``size`` wins and nothing is repaired."""
    at = record.file_offset

    if record.size % SLOT_SIZE != 0:
        warnings.append(
            Warning_(
                "record.size_not_multiple_of_32",
                f"record {record.index} is 0x{record.size:X} B, not a multiple of 0x{SLOT_SIZE:X}; kept as read — "
                "the stored size wins",
                file_offset=at,
            )
        )

    derived = record.derived_size()
    if derived != record.size:
        warnings.append(
            Warning_(
                "record.size_disagrees_with_fields",
                f"record {record.index} @0x{at:X}: table size 0x{record.size:X} != derived 0x{derived:X} "
                "(0x80 + slot_count*0x20 (+0x20)); the stored size wins and nothing is re-laid-out",
                file_offset=at,
            )
        )

    count = record.slot_count.value if record.slot_count else 0
    flag = record.extra_slot.value if record.extra_slot else 0
    room = (record.size - FIXED_BLOCK_END) // SLOT_SIZE

    if count < 0:
        warnings.append(
            Warning_(
                "record.negative_slot_count",
                f"record {record.index} @0x{at:X}: +0x74 is {count}; the trailing run is read only when it is > 0",
                file_offset=at + 0x74,
            )
        )
    if count > room:
        warnings.append(
            Warning_(
                "record.slot_run_overruns_record",
                f"record {record.index} @0x{at:X}: slot_count={count} wants {count} slot(s) but only {room} fit "
                f"in a 0x{record.size:X}-byte record; this build stops at the end of the record",
                file_offset=at + 0x74,
            )
        )
    # Values outside these ranges are flagged as unseen; they still parse either way.
    if flag not in (0, 2):
        warnings.append(
            Warning_(
                "record.unseen_extra_slot_value",
                f"record {record.index} @0x{at:X}: +0x78 is {flag}, outside the values seen so far; treated as "
                "truthiness, not as a count",
                file_offset=at + 0x78,
            )
        )
    if count > 3:
        warnings.append(
            Warning_(
                "record.unseen_slot_count",
                f"record {record.index} @0x{at:X}: slot_count is {count}, above the counts seen so far (0-3)",
                file_offset=at + 0x74,
            )
        )
    if count == 0 and flag != 0:
        warnings.append(
            Warning_(
                "record.unseen_zero_count_with_flag",
                f"record {record.index} @0x{at:X}: slot_count is 0 while +0x78 is non-zero, a combination not seen "
                "so far; one extra slot is still counted in the derived size",
                file_offset=at + 0x74,
            )
        )

    # Full-width blocks are legal input and round-trip exactly; they are listed so they stay visible rather than
    # passing silently.
    blocks: list[tuple[str, Slot, int]] = []
    for label, slot, offset in (("name", record.name, 0x00), ("second_name", record.second_name, 0x20)):
        if slot is not None:
            blocks.append((label, slot, offset))
    for k, slot in enumerate(record.strings):
        blocks.append((f"strings[{k}]", slot, FIXED_BLOCK_END + k * SLOT_SIZE))

    for label, slot, offset in blocks:
        if slot.terminator is None:
            warnings.append(
                Warning_(
                    "slot.unterminated",
                    f"record {record.index} @0x{at:X}: {label} fills all {SLOT_SIZE} bytes with no NUL; kept and "
                    "written back verbatim",
                    file_offset=at + offset,
                )
            )


def _lint_file(plc: PlcFile, warnings: list[Warning_]) -> None:
    """Whole-file checks. Duplicate keys are kept as data: never merged, sorted or reordered."""
    groups: dict[bytes, list[int]] = {}
    for record in plc.records:
        if record.name is not None:
            # Grouped on the whole raw block, so two keys differing only in padding stay distinct.
            groups.setdefault(record.name.raw, []).append(record.index)

    for raw, indices in sorted(groups.items(), key=lambda item: item[1][0]):
        if len(indices) > 1:
            text = Slot(raw=raw).text()
            warnings.append(
                Warning_(
                    "tag.duplicate_key",
                    f"key {text!r} appears at record indices {indices}; kept as read — records are never merged, "
                    "sorted or reordered",
                    file_offset=plc.records[indices[0]].file_offset if indices else None,
                )
            )


# ---------------------------------------------------------------------------------------------
# Manifest — reference information only. Never read when encoding; always recomputed on decode.
# ---------------------------------------------------------------------------------------------

# Keys encode may consult: schema_version only, and purely as a version gate (never as data).
_MANIFEST_KEYS: Final[frozenset[str]] = frozenset(
    {"schema_version", "source_sha256", "source_file_size", "record_total", "lint_findings"}
)


def build_manifest(plc: PlcFile, source_bytes: bytes, warnings: Sequence[Warning_]) -> dict[str, object]:
    """Recompute every reference value from the parsed model; nothing is carried over from an input."""
    manifest: dict[str, object] = {
        "schema_version": SCHEMA_VERSION,
        "source_sha256": hashlib.sha256(source_bytes).hexdigest(),   # digest of the exact bytes decoded
        "source_file_size": len(source_bytes),
        "record_total": len(plc.records),
        "lint_findings": [
            {"code": item.code, "message": item.message, "file_offset": item.file_offset}
            for item in sorted(warnings, key=Warning_.sort_key)
        ],
    }
    # Sorted inside the manifest only — determinism without disturbing document order.
    return dict(sorted(manifest.items()))


def build_document(plc: PlcFile, source_bytes: bytes, warnings: Sequence[Warning_]) -> dict[str, object]:
    """Assemble {data, manifest} with ``data`` first and ``manifest`` last."""
    document: dict[str, object] = {}
    document["data"] = plc.to_json()                                  # decoded content only; everything needed to write
    document["manifest"] = build_manifest(plc, source_bytes, warnings)   # reference only, always last
    return document


def document_to_plc(document: Mapping[str, object]) -> tuple[PlcFile, list[Warning_]]:
    """JSON document -> objects. The manifest is checked but never influences the output bytes."""
    warnings: list[Warning_] = []
    keys = list(document.keys())
    unexpected = [key for key in keys if key not in ("data", "manifest")]
    if unexpected:
        # Refuse rather than guess: an unknown top-level key could hold content the author expects.
        raise SchemaError(
            f"unexpected top-level key(s): {', '.join(unexpected)}; only 'data' and 'manifest' exist"
        )
    if "data" not in document:
        raise SchemaError("document has no 'data' section")

    data_obj = document["data"]
    if not isinstance(data_obj, Mapping):
        raise SchemaError("'data' must be an object holding .plc content only")

    # Version gate: absent or unknown is a hard error.
    manifest_obj = document.get("manifest")
    if manifest_obj is None:
        warnings.append(
            Warning_(
                "document.manifest_missing",
                "'manifest' is absent; tolerated on read with a warning, and ignored when encoding anyway",
            )
        )
    else:
        if not isinstance(manifest_obj, Mapping):
            raise SchemaError("'manifest' must be an object")
        version = manifest_obj.get("schema_version")
        if isinstance(version, bool) or not isinstance(version, int):
            raise SchemaError(
                f"manifest.schema_version is missing or not an integer; the document layout may have changed"
            )
        if version != SCHEMA_VERSION:
            raise SchemaError(
                f"unrecognized manifest.schema_version {version} (this build understands {SCHEMA_VERSION}); "
                "the layout may have changed — refusing to guess"
            )
        for extra_key in sorted(set(manifest_obj) - _MANIFEST_KEYS):
            # Forward compatibility: unknown manifest keys are ignored, with a warning.
            warnings.append(Warning_("document.unknown_manifest_key", f"ignoring unrecognized manifest key '{extra_key}'"))

    plc, parse_warnings = PlcFile.from_json(data_obj)   # type: ignore[arg-type]
    _lint_file(plc, warnings)                           # re-run the tag checks against the rebuilt model
    for record in plc.records:
        if record.is_structured():
            _lint_record(record, warnings)
    return plc, warnings + parse_warnings


# ---------------------------------------------------------------------------------------------
# Verification tiers — pure functions on bytes; no disk access, input untouched.
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True)
class VerifyReport:
    """Outcome of every tier, with the numbers a future batch runner would want."""

    passed: bool
    deterministic: bool
    json_canonical_stable: bool
    manifest_invariant: bool
    document_key_order_ok: bool
    input_size: int
    input_sha256: str
    recompiled_sha256: str
    warnings: list[Warning_] = field(default_factory=list)
    field_diffs: list[str] = field(default_factory=list)


def canonical_json_bytes(value: Mapping[str, object]) -> bytes:
    """Deterministic JSON for hashing only — sorting is fine here, never for the written document."""
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).encode("utf-8")


def diff_files(before: PlcFile, after: PlcFile) -> list[str]:
    """Field-level comparison with a byte offset for every mismatch, including slot padding."""
    diffs: list[str] = []
    if before.count_value != after.count_value:
        diffs.append(f"header @0x0: count {before.count_value} -> {after.count_value}")
    if before.header_pad != after.header_pad:
        diffs.append(
            f"header padding @0x{before.header_size - len(before.header_pad):X}: "
            f"{before.header_pad.hex() or '(none)'} -> {after.header_pad.hex() or '(none)'}"
        )
    if before.trailing_bytes != after.trailing_bytes:
        diffs.append(f"trailing bytes: {len(before.trailing_bytes)} B -> {len(after.trailing_bytes)} B")

    if len(before.records) != len(after.records):
        diffs.append(f"records: {len(before.records)} -> {len(after.records)}")
    for index, (left, right) in enumerate(zip(before.records, after.records)):
        where = f"record {index} @0x{left.file_offset:X}"
        if left.size != right.size:
            diffs.append(f"{where}: size 0x{left.size:X} -> 0x{right.size:X}")
        view_left, view_right = left.raw_field_view(), right.raw_field_view()
        if len(view_left) != len(view_right):
            diffs.append(
                f"{where}: field count {len(view_left)} -> {len(view_right)} (structured vs kept-whole layout)"
            )
        for (label, offset, raw_left), (_, _, raw_right) in zip(view_left, view_right):
            if raw_left != raw_right:
                diffs.append(f"{where} +0x{offset:X} {label}: {raw_left.hex()} -> {raw_right.hex()}")
    return diffs


def verify_bytes(data: bytes) -> VerifyReport:
    """Tier 0 byte-exactness gate, Tiers 1–3 diagnostics, plus determinism and manifest-invariance checks."""
    warnings: list[Warning_] = []
    input_digest = hashlib.sha256(data).hexdigest()

    # Tier 0: parse, rewrite in memory, compare digests. Equal is the pass condition.
    plc, parse_warnings = parse_plc(data)
    warnings.extend(parse_warnings)
    first_write = plc.to_bytes()
    second_write = plc.to_bytes()                    # same parsed state written twice
    recompiled_digest = hashlib.sha256(first_write).hexdigest()

    deterministic = first_write == second_write
    if not deterministic:
        warnings.append(
            Warning_("verify.not_deterministic", "two writes from one parsed state differ; ordering is leaking")
        )

    # Tier 3: re-parse the rewritten image so a failure localises to fields instead of only a digest.
    field_diffs: list[str] = []
    try:
        reparsed, _ = parse_plc(first_write)
        field_diffs = diff_files(plc, reparsed)
    except Ae3PlcError as exc:
        field_diffs.append(f"re-parsing the rewritten image failed: {exc}")

    tier0_ok = input_digest == recompiled_digest
    if not tier0_ok:
        warnings.append(
            Warning_(
                "verify.digest_mismatch",
                f"sha256(input)={input_digest} != sha256(rewritten)={recompiled_digest}",
            )
        )

    # JSON canonicalisation must survive a document round trip. Hashed on 'data' only: the manifest is
    # reference information and is rebuilt with different warnings, so comparing it would be meaningless.
    document = build_document(plc, data, warnings)
    key_order_ok = list(document.keys()) == ["data", "manifest"]
    if not key_order_ok:
        warnings.append(Warning_("verify.document_key_order", f"top-level keys are {list(document.keys())}"))

    data_bytes = canonical_json_bytes(document["data"])  # type: ignore[index]
    round_tripped, _ = document_to_plc(json.loads(json.dumps(document)))
    stable = data_bytes == canonical_json_bytes(round_tripped.to_json()) and data_bytes == canonical_json_bytes(
        json.loads(data_bytes.decode("utf-8"))  # type: ignore[union-attr]
    )
    if not stable:
        warnings.append(Warning_("verify.json_not_canonical", "'data' is not stable across a JSON round trip"))

    # Manifest invariance: absent / stale / extra manifest content must produce identical bytes, and the
    # key order must survive. Encode reads 'data' only — this makes that property testable.
    variants: list[dict[str, object]] = [dict(document)]
    variants.append({key: value for key, value in document.items() if key != "manifest"})   # absent
    stale = dict(document)
    stale["manifest"] = {"schema_version": SCHEMA_VERSION, "source_sha256": "0" * 64, "record_total": -1}
    variants.append(stale)                                                                  # stale values
    extras = dict(document)
    extras["manifest"] = {**document["manifest"], "future_key": True}                     # type: ignore[dict-item]
    variants.append(extras)                                                               # forward-compatible

    digests = {hashlib.sha256(document_to_plc(variant)[0].to_bytes()).hexdigest() for variant in variants}
    manifest_invariant = len(digests) == 1 and digests == {recompiled_digest}
    if not manifest_invariant:
        warnings.append(Warning_("verify.manifest_variant_drift", f"manifest variants produced {sorted(digests)}"))

    return VerifyReport(
        passed=tier0_ok and deterministic and stable and manifest_invariant and key_order_ok,
        deterministic=deterministic,
        json_canonical_stable=stable,
        manifest_invariant=manifest_invariant,
        document_key_order_ok=key_order_ok,
        input_size=len(data),
        input_sha256=input_digest,
        recompiled_sha256=recompiled_digest,
        warnings=warnings,
        field_diffs=field_diffs,
    )


def format_warnings(items: Sequence[Warning_]) -> list[str]:
    lines: list[str] = []
    for item in sorted(items, key=Warning_.sort_key):
        where = f" @0x{item.file_offset:X}" if item.file_offset is not None else ""
        lines.append(f"warning[{item.code}]{where}: {item.message}")
    return lines


# ---------------------------------------------------------------------------------------------
# File I/O — read-only inputs, atomic outputs. Inputs are never written, renamed or truncated.
# ---------------------------------------------------------------------------------------------


def read_bytes(path: str) -> bytes:
    with open(path, "rb") as handle:                 # 'rb' only: no input path is ever opened for writing
        return handle.read()


def atomic_write_bytes(path: str, payload: bytes) -> None:
    """Write to a temporary file in the destination directory, then move it into place."""
    directory = os.path.dirname(os.path.abspath(path)) or "."
    descriptor, temporary = tempfile.mkstemp(prefix=".ae3plc-", dir=directory)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)                 # atomic; a failure above leaves the target untouched
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def assert_output_is_not_input(input_path: str, output_path: str) -> None:
    if os.path.abspath(input_path) == os.path.abspath(output_path):
        raise Ae3PlcError(
            f"refusing to write {output_path!r} over the input path; inputs are never written or truncated"
        )


def serialize_document(document: Mapping[str, object]) -> bytes:
    """Pretty JSON with 'data' first and 'manifest' last. No sort_keys at the top level."""
    return (json.dumps(document, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")


# ---------------------------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True)
class DecodeArgs:
    input_plc: str
    output_json: str
    strict: bool


@dataclass(slots=True)
class EncodeArgs:
    input_json: str
    output_plc: str
    strict: bool


@dataclass(slots=True)
class VerifyArgs:
    input_plc: str
    strict: bool


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ae3plc",
        description="Lossless .plc <-> JSON converter for Ape Escape 3 stage \"placeholder\" files.",
    )
    subcommands = parser.add_subparsers(dest="command", required=True)

    decode = subcommands.add_parser("decode", help="convert a .plc file to the JSON document")
    decode.add_argument("input_plc", metavar="INPUT_PLC", help="source .plc file (read-only)")
    decode.add_argument("output_json", metavar="OUTPUT_JSON", help="destination .json path (written atomically)")
    decode.add_argument("--strict", action="store_true", help="exit 4 if any warning is raised")

    encode = subcommands.add_parser("encode", help="convert the JSON document back to .plc bytes")
    encode.add_argument("input_json", metavar="INPUT_JSON", help="source .json file (read-only)")
    encode.add_argument("output_plc", metavar="OUTPUT_PLC", help="destination .plc path")
    encode.add_argument("--strict", action="store_true", help="exit 4 if any warning is raised")

    verify = subcommands.add_parser("verify", help="tiered in-memory check of a .plc file")
    verify.add_argument("input_plc", metavar="INPUT_PLC", help=".plc file to check (read-only)")
    verify.add_argument("--strict", action="store_true", help="exit 4 if any warning is raised")
    return parser


def command_decode(args: DecodeArgs) -> int:
    assert_output_is_not_input(args.input_plc, args.output_json)
    source = read_bytes(args.input_plc)                     # bytes first: the model keeps them as read
    plc, warnings = parse_plc(source)
    for line in format_warnings(warnings):                  # warnings go to stderr; output is still written
        print(line, file=sys.stderr)
    if args.strict and warnings:
        raise StrictLintFailure(f"{len(warnings)} warning(s); --strict requested")

    document = build_document(plc, source, warnings)        # data first, manifest last; all recomputed here
    atomic_write_bytes(args.output_json, serialize_document(document))
    print(
        f"decoded {args.input_plc}: {len(plc.records)} record(s), {len(source)} B -> {args.output_json} "
        f"(sha256 {hashlib.sha256(source).hexdigest()[:16]}…, {len(warnings)} warning(s))"
    )
    return 0


def command_encode(args: EncodeArgs) -> int:
    assert_output_is_not_input(args.input_json, args.output_plc)
    try:
        document = json.loads(read_bytes(args.input_json).decode("utf-8"))
    except UnicodeDecodeError as exc:
        raise Ae3PlcError(f"{args.input_json} is not valid UTF-8: {exc}", file_offset=None) from exc
    except json.JSONDecodeError as exc:
        raise SchemaError(f"{args.input_json} is not valid JSON: {exc}") from exc
    if not isinstance(document, Mapping):
        raise SchemaError("document root must be a JSON object with 'data' and 'manifest'")

    plc, warnings = document_to_plc(document)               # manifest ignored for the output bytes
    payload = plc.to_bytes()                                # rebuilt from numbers/strings via struct
    for line in format_warnings(warnings):
        print(line, file=sys.stderr)
    if args.strict and warnings:
        raise StrictLintFailure(f"{len(warnings)} warning(s); --strict requested")

    atomic_write_bytes(args.output_plc, payload)
    print(
        f"encoded {args.input_json} -> {args.output_plc}: {len(plc.records)} record(s), {len(payload)} B "
        f"(sha256 {hashlib.sha256(payload).hexdigest()[:16]}…, manifest ignored)"
    )
    return 0


def command_verify(args: VerifyArgs) -> int:
    source = read_bytes(args.input_plc)                     # in memory only; nothing is written
    report = verify_bytes(source)

    print(f"ae3plc verify {args.input_plc}")
    print(f"  size              : {report.input_size} B")
    print(f"  sha256(input)     : {report.input_sha256}")
    print(f"  sha256(rewritten) : {report.recompiled_sha256}")
    print(f"  Tier 0 byte-exactness: {'PASS' if report.input_sha256 == report.recompiled_sha256 else 'FAIL'}")
    print(f"  determinism       : {'PASS' if report.deterministic else 'FAIL'} (two writes from one state)")
    print(f"  json canonical    : {'PASS' if report.json_canonical_stable else 'FAIL'} ('data' section)")
    print(f"  manifest invariance: {'PASS' if report.manifest_invariant else 'FAIL'}")
    print(f"  key order         : {'data,manifest' if report.document_key_order_ok else 'UNEXPECTED'}")

    for line in format_warnings(report.warnings):           # diagnostics with byte offsets
        print(line, file=sys.stderr)
    for diff in report.field_diffs:                         # field-level diffs incl. padding and float bytes
        print(f"diff {diff}", file=sys.stderr)

    if args.strict and (report.warnings or report.field_diffs):
        raise StrictLintFailure("--strict requested and diagnostics were reported")
    return 0 if report.passed else 6


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    namespace = parser.parse_args(list(argv) if argv is not None else None)
    try:
        if namespace.command == "decode":
            return command_decode(DecodeArgs(namespace.input_plc, namespace.output_json, namespace.strict))
        if namespace.command == "encode":
            return command_encode(EncodeArgs(namespace.input_json, namespace.output_plc, namespace.strict))
        if namespace.command == "verify":
            return command_verify(VerifyArgs(namespace.input_plc, namespace.strict))
    except Ae3PlcError as exc:
        print(f"ae3plc: error: {exc}", file=sys.stderr)
        return exc.exit_code
    except OSError as exc:
        print(f"ae3plc: I/O failure: {exc}", file=sys.stderr)
        return 1
    print("ae3plc: no subcommand selected", file=sys.stderr)   # unreachable with required=True; kept explicit
    return 2


if __name__ == "__main__":
    sys.exit(main())
