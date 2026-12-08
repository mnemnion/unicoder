//! Read once, then validate enough times to amortize process and file I/O.
const std = @import("std");
const unicoder = @import("unicoder.zig");
const dfa = @import("dfa.zig").utf8;
const shift_dfa = @import("shift_dfa.zig");

const Validator = enum { unicoder, std, hoehrmann, shift, wtf8, std_wtf8, overhead };

pub fn main(init: std.process.Init) !void {
    var args = init.minimal.args.iterate();
    _ = args.next();
    const name = args.next() orelse return error.MissingValidator;
    const path = args.next() orelse return error.MissingFile;
    const count = args.next() orelse return error.MissingIterations;
    if (args.next() != null) return error.ExtraArgument;
    const validator = std.meta.stringToEnum(Validator, name) orelse return error.UnknownValidator;
    const iterations = try std.fmt.parseInt(usize, count, 10);
    if (iterations == 0) return error.ZeroIterations;
    const bytes = try std.Io.Dir.cwd().readFileAlloc(init.io, path, init.gpa, .limited(64 * 1024 * 1024));
    defer init.gpa.free(bytes);
    if (bytes.len == 0) return error.EmptyCorpus;
    // Every timed command verifies the corpus once, including the overhead control.
    const valid = switch (validator) {
        .wtf8, .std_wtf8 => std.unicode.wtf8ValidateSlice(bytes),
        else => std.unicode.utf8ValidateSlice(bytes),
    };
    if (!valid) return error.InvalidCorpus;
    const accepted = switch (validator) {
        .unicoder => run(unicoder.utf8.validate, bytes, iterations),
        .std => run(std.unicode.utf8ValidateSlice, bytes, iterations),
        .hoehrmann => run(hoehrmann, bytes, iterations),
        .shift => run(shift_dfa.validate, bytes, iterations),
        .wtf8 => run(unicoder.wtf8.validate, bytes, iterations),
        .std_wtf8 => run(std.unicode.wtf8ValidateSlice, bytes, iterations),
        .overhead => run(overhead, bytes, iterations),
    };
    if (accepted != iterations) return error.ValidatorDisagrees;
}

fn run(comptime validate: fn ([]const u8) bool, bytes: []const u8, iterations: usize) usize {
    // Reload an opaque slice each iteration so LLVM cannot hoist validation
    // out of the loop. Keep calls out of line, with identical call overhead.
    const input: *const volatile []const u8 = &bytes;
    var accepted: usize = 0;
    for (0..iterations) |_| {
        accepted += @intFromBool(@call(.never_inline, validate, .{input.*}));
    }
    return accepted;
}

fn hoehrmann(bytes: []const u8) bool {
    var state: u8 = dfa.accept;
    for (bytes) |byte| {
        dfa.step1(&state, byte);
        if (state == dfa.reject) return false;
    }
    return state == dfa.accept;
}

fn overhead(bytes: []const u8) bool {
    return bytes.len != 0;
}
