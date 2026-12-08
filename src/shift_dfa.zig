//! UTF-8 and WTF-8 shift DFAs based on orlp's automaton and Z3 generator:
//! https://orlp.net/blog/utf8-dfa/.
//!
//! WTF-8 uses the same codepoint rules as UTF-8, allowing surrogate codepoints.
//! Like std.unicode.wtf8ValidateSlice, this does not enforce unpaired surrogates.
//! Reproduce its packing with `python tools/synthesize_wtf8.py` (requires Z3).
//! The saved model is tools/wtf8-shift-dfa.json; --verify checks it without Z3.

const std = @import("std");

pub const utf8 = Validator(.{
    .accept = 2,
    .sync = 16,
    .transitions = utf8_transitions,
    .valid_mask = 0x4459a285,
    .partial_mask = 0x92283845,
    .partial_offset = 12,
});

// Z3 5.4.1, seed 0: 79.241 seconds. State offsets:
// ACC=16 SYNC=2 1/2=20 1/3=10 2/3=14 1/4=17 2/4=6 3/4=4 E0=27 F0=23 F4=29.
// ED shares the E1..EF class; all 21 other offsets are sticky error states.
pub const wtf8 = Validator(.{
    .accept = 16,
    .sync = 2,
    .transitions = wtf8_transitions,
    .valid_mask = 0x28934454,
    .partial_mask = 0x53d9144d,
    .partial_offset = 15,
});

/// Return the length of the longest well-formed UTF-8 prefix.
pub const validUpTo = utf8.validUpTo;
/// Return whether the entire slice is well-formed UTF-8.
pub const validate = utf8.validate;

const utf8_transitions: [256]u32 = blk: {
    var table: [256]u32 = undefined;
    for (&table, 0..) |*word, byte| {
        word.* = switch (byte) {
            0x00...0x7f => 0xcae2bb8a,
            0x80...0x8f => 0xaef05f22,
            0x90...0x9f => 0xbff05f22,
            0xa0...0xbf => 0xbf905f22,
            0xc0...0xc1, 0xf5...0xff => 0xc6318cbb,
            0xc2...0xdf => 0xcb8dc637,
            0xe0 => 0xc6565dd9,
            0xe1...0xec, 0xee...0xef => 0xc8c7771d,
            0xed => 0xc63318cc,
            0xf0 => 0xcbbaeeeb,
            0xf1...0xf3 => 0xc8c97725,
            0xf4 => 0xc6546551,
            else => unreachable,
        };
    }
    break :blk table;
};

const wtf8_transitions: [256]u32 = blk: {
    var table: [256]u32 = undefined;
    for (&table, 0..) |*word, byte| {
        word.* = switch (byte) {
            0x00...0x7f => 0x79f03fc0,
            0x80...0x8f => 0xcf0c390b,
            0x90...0x9f => 0xf30c390b,
            0xa0...0xbf => 0x730c390b,
            0xc0...0xc1, 0xf5...0xff => 0x0796796b,
            0xc2...0xdf => 0xfcb4f2d2,
            0xe0 => 0xfe5b596d,
            0xe1...0xef => 0xf96acb2b,
            0xf0 => 0xf2d7cb5e,
            0xf1...0xf3 => 0xfcf1e7c7,
            0xf4 => 0x00fd67f5,
            else => unreachable,
        };
    }
    break :blk table;
};

const Config = struct {
    accept: u32,
    sync: u32,
    transitions: [256]u32,
    valid_mask: u32,
    partial_mask: u32,
    partial_offset: u32,
};

fn Validator(comptime config: Config) type {
    return struct {
        inline fn step(state: u32, byte: u8) u32 {
            return config.transitions[byte] >> @as(u5, @truncate(state));
        }

        inline fn isError(state: u32) bool {
            return ((config.valid_mask >> @as(u5, @truncate(state))) & 1) == 0;
        }

        inline fn partial(state: u32) usize {
            return (config.partial_mask >> @as(u5, @truncate(state +% config.partial_offset))) & 3;
        }

        /// Return the length of the longest valid prefix for this encoding.
        /// On malformed or truncated input this points to the start of the failed
        /// codepoint, which can precede the byte that caused rejection.
        pub fn validUpTo(bytes: []const u8) usize {
            var state: u32 = config.accept;
            var i: usize = 0;
            while (bytes.len - i >= 32) : (i += 32) {
                var first = state;
                var second = config.sync;
                for (0..18) |j| {
                    first = step(first, bytes[i + j]);
                    second = step(second, bytes[i + j + 14]);
                }
                if (@intFromBool(isError(first)) | @intFromBool(isError(second)) != 0) break;
                state = second;
            }
            // Replay a rejected chunk from its original state to locate the error.
            while (i < bytes.len) : (i += 1) {
                const next = step(state, bytes[i]);
                if (isError(next)) break;
                state = next;
            }
            return i - partial(state);
        }

        /// Return whether the entire slice is valid for this encoding.
        pub fn validate(bytes: []const u8) bool {
            return @This().validUpTo(bytes) == bytes.len;
        }
    };
}

fn referenceValidUpTo(comptime allow_surrogates: bool, bytes: []const u8) usize {
    const decode = if (allow_surrogates) std.unicode.wtf8Decode else std.unicode.utf8Decode;
    var i: usize = 0;
    while (i < bytes.len) {
        const len = std.unicode.utf8ByteSequenceLength(bytes[i]) catch return i;
        if (bytes.len - i < len) return i;
        _ = decode(bytes[i..][0..len]) catch return i;
        i += len;
    }
    return i;
}

fn expectMatches(bytes: []const u8) !void {
    try std.testing.expectEqual(referenceValidUpTo(false, bytes), validUpTo(bytes));
    try std.testing.expectEqual(std.unicode.utf8ValidateSlice(bytes), validate(bytes));
    // Zig 0.17.1's wtf8ValidateSlice accepts overlong E0 sequences; its
    // decoder correctly rejects them, so use the decoding oracle here.
    const wtf8_end = referenceValidUpTo(true, bytes);
    try std.testing.expectEqual(wtf8_end, wtf8.validUpTo(bytes));
    try std.testing.expectEqual(wtf8_end == bytes.len, wtf8.validate(bytes));
}

test "shift DFAs accept every codepoint allowed by their encoding and reject truncations" {
    var bytes: [4]u8 = undefined;
    for (0..0x110000) |value| {
        const len = try std.unicode.wtf8Encode(@intCast(value), &bytes);
        try std.testing.expect(wtf8.validate(bytes[0..len]));
        try std.testing.expectEqual(value < 0xd800 or value > 0xdfff, validate(bytes[0..len]));
        for (1..len) |end| {
            try std.testing.expectEqual(@as(usize, 0), validUpTo(bytes[0..end]));
            try std.testing.expectEqual(@as(usize, 0), wtf8.validUpTo(bytes[0..end]));
        }
    }
    try expectMatches("");
}

test "shift DFA agrees on every one and two byte input" {
    var bytes: [2]u8 = undefined;
    for (0..256) |first| {
        bytes[0] = @intCast(first);
        try expectMatches(bytes[0..1]);
        for (0..256) |second| {
            bytes[1] = @intCast(second);
            try expectMatches(&bytes);
        }
    }
}

test "shift DFA byte classes across synchronization and chunk boundaries" {
    // Every transition class, including the constrained E0, ED, F0 and F4
    // leads and all three continuation ranges. All four-byte combinations.
    const classes = [_]u8{ 0x41, 0x80, 0x90, 0xa0, 0xc0, 0xc2, 0xe0, 0xe1, 0xed, 0xf0, 0xf1, 0xf4, 0xf5 };
    var bytes: [96]u8 = @splat('a');
    for ([_]usize{ 0, 12, 14, 28, 30, 60 }) |offset| {
        for (classes) |a| for (classes) |b| for (classes) |c| for (classes) |d| {
            bytes[offset..][0..4].* = .{ a, b, c, d };
            try expectMatches(&bytes);
            try expectMatches(bytes[0 .. offset + 4]);
        };
        @memset(bytes[offset..][0..4], 'a');
    }
}

test "shift DFA mutations and truncations of mixed width text" {
    const text = "aéΣ한漢字🧌";
    var bytes: [text.len * 8]u8 = undefined;
    for (0..8) |i| @memcpy(bytes[i * text.len ..][0..text.len], text);
    for (0..bytes.len + 1) |len| try expectMatches(bytes[0..len]);
    for (&bytes) |*byte| {
        const original = byte.*;
        for (0..256) |value| {
            byte.* = @intCast(value);
            try expectMatches(&bytes);
        }
        byte.* = original;
    }
}

test "WTF-8 shift DFA preserves surrogate codepoints across every chunk offset" {
    var bytes: [96]u8 = @splat('a');
    for (0xd800..0xe000) |value| {
        var surrogate: [3]u8 = undefined;
        _ = try std.unicode.wtf8Encode(@intCast(value), &surrogate);
        for (0..64) |offset| {
            @memcpy(bytes[offset..][0..3], &surrogate);
            try expectMatches(&bytes);
            for (1..4) |len| try expectMatches(bytes[0 .. offset + len]);
            @memset(bytes[offset..][0..3], 'a');
        }
    }
    // Match Zig's codepoint-level WTF-8 contract, even for adjacent halves.
    const text = "a\xed\xa0\x80\xed\xbf\xbfé🧌";
    var mixed: [text.len * 8]u8 = undefined;
    for (0..8) |i| @memcpy(mixed[i * text.len ..][0..text.len], text);
    for (0..mixed.len + 1) |end| try expectMatches(mixed[0..end]);
    for (&mixed) |*byte| {
        const original = byte.*;
        for (0..256) |value| {
            byte.* = @intCast(value);
            try expectMatches(&mixed);
        }
        byte.* = original;
    }
}
