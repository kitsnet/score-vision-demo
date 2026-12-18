# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Use ImageFS packaging with a BSP-built startup program as a mkifs input."""

load("@score_rules_imagefs//rules/qnx:common/common.bzl", "COMMON_RULES_ATTRS", "gen_image", "prep_inputs", "prep_output")
load("@score_rules_imagefs//rules/qnx:ifs.bzl", "QNX_FS_TOOLCHAIN")

def _rpi5_ifs_impl(ctx):
    build_file, inputs = prep_inputs(ctx)
    output = prep_output(ctx, "ifs")
    unchecked = ctx.actions.declare_file(ctx.label.name + ".unchecked.ifs")
    args = ctx.actions.args()
    args.add_all([build_file, unchecked.path])
    gen_image(
        ctx,
        # mkifs consumes the startup ELF from the bootstrap build file.
        inputs = inputs + [ctx.file.startup],
        outputs = [unchecked],
        arguments = [args],
        image_tc_type = QNX_FS_TOOLCHAIN,
    )

    tool_info = ctx.toolchains[QNX_FS_TOOLCHAIN].imagefs_toolchain_info
    report = ctx.actions.declare_file(output.basename + ".shell-audit.txt")
    audit_args = ctx.actions.args()
    audit_args.add_all([unchecked, ctx.file._shell_dependencies, output, report])
    audit_inputs = [unchecked, ctx.file._shell_dependencies]
    if ctx.file.multimedia_inventory:
        audit_args.add("--multimedia-inventory", ctx.file.multimedia_inventory)
        audit_inputs.append(ctx.file.multimedia_inventory)
    if ctx.file.hailo_policy:
        audit_args.add("--hailo-policy", ctx.file.hailo_policy)
        audit_inputs.append(ctx.file.hailo_policy)
    if ctx.attr.policy_collection:
        audit_args.add("--policy-collection")
    if ctx.attr.movenet:
        audit_args.add("--movenet")
    ctx.actions.run(
        executable = ctx.attr._verify_shell[DefaultInfo].files_to_run,
        inputs = depset(audit_inputs, transitive = [tool_info.tools]),
        outputs = [output, report],
        arguments = [audit_args],
        env = dict(tool_info.env, PATH = "/usr/bin:/bin"),
        mnemonic = "QnxShellAudit",
    )
    return [DefaultInfo(files = depset([output]))]

# qnx_ifs 0.1.0 accepts packaged files and build fragments as inputs.
# A bootstrap executable needs a declared input without a second file entry.
rpi5_ifs = rule(
    implementation = _rpi5_ifs_impl,
    attrs = dict(
        COMMON_RULES_ATTRS,
        hailo_policy = attr.label(allow_single_file = True),
        multimedia_inventory = attr.label(allow_single_file = True),
        movenet = attr.bool(),
        policy_collection = attr.bool(),
        startup = attr.label(allow_single_file = True, mandatory = True),
        _shell_dependencies = attr.label(
            default = Label("//deploy/qnx/rpi5:shell-dependencies.json"),
            allow_single_file = True,
        ),
        _verify_shell = attr.label(
            default = Label("//deploy/qnx/rpi5:verify_shell"),
            cfg = "exec",
            executable = True,
        ),
    ),
    toolchains = [QNX_FS_TOOLCHAIN],
)
