// Build script for unicoder
const std = @import("std");

pub fn build(b: *std.Build) void {
    const target = b.standardTargetOptions(.{});
    const optimize = b.standardOptimizeOption(.{});

    const shift_dfa_module = b.addModule("shift_dfa", .{
        .root_source_file = b.path("src/shift_dfa.zig"),
        .target = target,
        .optimize = optimize,
    });

    const dfa_module = b.addModule("dfa", .{
        .root_source_file = b.path("src/dfa.zig"),
        .target = target,
        .optimize = optimize,
    });

    const unicoder_module = b.addModule("unicoder", .{
        .root_source_file = b.path("src/unicoder.zig"),
        .target = target,
        .optimize = optimize,
    });
    const unicoder_docs = b.addLibrary(.{
        .linkage = .static,
        .name = "unicoder",
        .root_module = unicoder_module,
    });
    const install_docs = b.addInstallDirectory(.{
        .source_dir = unicoder_docs.getEmittedDocs(),
        .install_dir = .prefix,
        .install_subdir = "docs",
    });
    const docs_step = b.step("docs", "Generate documentation");
    docs_step.dependOn(&install_docs.step);

    const plan9_module = b.addModule("plan9", .{
        .root_source_file = b.path("src/plan9.zig"),
        .target = target,
        .optimize = optimize,
    });

    const test_filters = b.option(
        []const []const u8,
        "test-filter",
        "Skip tests that do not match any filter",
    ) orelse &[0][]const u8{};

    const module_unit_tests = b.addTest(.{
        .root_module = unicoder_module,
        .filters = test_filters,
    });

    const dfa_unit_tests = b.addTest(.{
        .root_module = dfa_module,
        .filters = test_filters,
    });

    const plan9_unit_tests = b.addTest(.{
        .root_module = plan9_module,
        .filters = test_filters,
    });

    const run_module_unit_tests = b.addRunArtifact(module_unit_tests);
    const run_dfa_unit_tests = b.addRunArtifact(dfa_unit_tests);
    const run_plan9_unit_tests = b.addRunArtifact(plan9_unit_tests);

    const test_step = b.step("test", "Run unit tests");

    test_step.dependOn(&run_module_unit_tests.step);
    test_step.dependOn(&run_dfa_unit_tests.step);
    test_step.dependOn(&run_plan9_unit_tests.step);
    const shift_dfa_tests = b.addTest(.{
        .root_module = shift_dfa_module,
        .filters = test_filters,
    });
    test_step.dependOn(&b.addRunArtifact(shift_dfa_tests).step);

    const benchmark = b.addExecutable(.{
        .name = "validate-bench",
        .root_module = b.createModule(.{
            .root_source_file = b.path("src/validate_bench.zig"),
            .target = target,
            .optimize = optimize,
        }),
    });
    const bench_step = b.step("bench", "Build the UTF-8 validation benchmark");
    bench_step.dependOn(&b.addInstallArtifact(benchmark, .{}).step);

    const run_kcov = b.addSystemCommand(&.{
        "kcov",
        "--clean",
        "--exclude-line=unreachable,expect(false),@panic,kcov-defer-error,kcov-test-cleanup,kcov-miss",
    });
    run_kcov.addDirectoryArg2(b.path("src"), .{ .prefix = "--include-pattern=", .make_absolute = true });
    const coverage_output = run_kcov.addOutputDirectoryArg(".");
    run_kcov.addArtifactArg(module_unit_tests);

    run_kcov.enableTestRunnerMode();

    const install_coverage = b.addInstallDirectory(.{
        .source_dir = coverage_output,
        .install_dir = .{ .custom = "coverage" },
        .install_subdir = "",
    });

    const coverage_step = b.step("coverage", "Generate coverage (kcov must be installed)");
    coverage_step.dependOn(&install_coverage.step);
}
