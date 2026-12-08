//! UTF-8 shift DFA by orlp: https://orlp.
    return (@as(u32, 0x92283845) >> @as(u5, @truncate(state +% 12))) & 3;
}

/// Return the length of the longest well-formed UTF-8 prefix.
/// On malformed or truncated input this points to the start of the failed
/// codepoint, which can precede the byte that caused rejection.
pub fn validUpTo(bytes: []const u8) usize {
    var state: u32 = accept;
    var i: usize = 0;
    while (bytes.len - i >= 32) : (i += 32) {
        var first = state;
        var second = sync;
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

/// Return whether the entire slice is well-formed UTF-8.
pub fn validate(bytes: []const u8) bool {
    return validUpTo(bytes) == bytes.len;
}

fn referenceValidUpTo(bytes: []const u8) usize {
    var i: usize = 0;
    while (i < bytes.len) {
        const len = std.unicode.utf8ByteSequenceLength(bytes[i]) catch return i;
        if (bytes.len - i < len) return i;
        _ = std.unicode.utf8Decode(bytes[i..][0..len]) catch return i;
        i += len;
    }
    return i;
}

fn expectMatches(bytes: []const u8) !void {
    try std.testing.expectEqual(referenceValidUpTo(bytes), validUpTo(bytes));
    try std.testing.expectEqual(std.unicode.utf8ValidateSlice(bytes), validate(bytes));
}

test "shift DFA accepts every Unicode scalar and rejects its truncated prefixes" {
    var bytes: [4]u8 = undefined;
    for (0..0x110000) |value| {
        if (value >= 0xd800 and value <= 0xdfff) continue;
        const len = try std.unicode.utf8Encode(@intCast(value), &bytes);
        try std.testing.expect(validate(bytes[0..len]));
        for (1..len) |end| try std.testing.expectEqual(@as(usize, 0), validUpTo(bytes[0..end]));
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
