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
    audit_args.add("--hailo", ctx.attr.hailo)
    audit_args.add("--policy", ctx.file.policy)
    audit_inputs = [unchecked, ctx.file._shell_dependencies, ctx.file.policy]
    if ctx.attr.sovd:
        audit_args.add("--sovd")
    if ctx.attr.authorization:
        audit_args.add("--authorization")
    if ctx.file.multimedia_inventory:
        audit_args.add("--multimedia-inventory", ctx.file.multimedia_inventory)
        audit_inputs.append(ctx.file.multimedia_inventory)
    if ctx.file.collection_policy:
        audit_args.add("--collection-policy", ctx.file.collection_policy)
        audit_args.add("--collection-config", ctx.file.collection_config)
        audit_inputs.extend([ctx.file.collection_policy, ctx.file.collection_config])
    if ctx.attr.trial_return:
        audit_args.add("--trial-return")
    if ctx.attr.movenet:
        audit_args.add("--movenet")
    ctx.actions.run(
        executable = ctx.attr._verify_image[DefaultInfo].files_to_run,
        inputs = depset(audit_inputs, transitive = [tool_info.tools]),
        outputs = [output, report],
        arguments = [audit_args],
        env = dict(tool_info.env, PATH = "/usr/bin:/bin"),
        mnemonic = "QnxImageAudit",
    )
    return [DefaultInfo(files = depset([output]))]

# qnx_ifs 0.1.0 accepts packaged files and build fragments as inputs.
# A bootstrap executable needs a declared input without a second file entry.
_rpi5_ifs = rule(
    implementation = _rpi5_ifs_impl,
    attrs = dict(
        COMMON_RULES_ATTRS,
        authorization = attr.bool(),
        collection_config = attr.label(allow_single_file = True),
        collection_policy = attr.label(allow_single_file = True),
        hailo = attr.string(default = "none", values = ["none", "probe", "live"]),
        multimedia_inventory = attr.label(allow_single_file = True),
        movenet = attr.bool(),
        sovd = attr.bool(),
        trial_return = attr.bool(),
        policy = attr.label(allow_single_file = True, mandatory = True),
        startup = attr.label(allow_single_file = True, mandatory = True),
        _shell_dependencies = attr.label(
            default = Label("//deploy/qnx/rpi5:shell-dependencies.json"),
            allow_single_file = True,
        ),
        _verify_image = attr.label(
            default = Label("//deploy/qnx/rpi5:verify_image"),
            cfg = "exec",
            executable = True,
        ),
    ),
    toolchains = [QNX_FS_TOOLCHAIN],
)

def rpi5_image(name, out, extra_build_files, uboot = None, collection_policy = None, hailo = "none", trial_return = False, **kwargs):
    """Declare one firmware image and optionally its (target, output) U-Boot pair."""
    collection_config = None
    if collection_policy:
        service = "multimedia" if hailo == "none" else "hailo"
        collection_config = "//deploy/qnx/security:collection/" + service + ".cfg"
        extra_build_files = extra_build_files + ["policy-collection.build"]

    images = [(name, out, ":trial-return.build" if trial_return else ":firmware.build")]
    if uboot:
        uboot_name, uboot_out = uboot
        images.append((uboot_name, uboot_out, ":uboot.build"))
    for target, output, bootstrap in images:
        _rpi5_ifs(
            name = target,
            out = output,
            build_file = bootstrap,
            trial_return = trial_return,
            extra_build_files = extra_build_files,
            collection_policy = collection_policy,
            collection_config = collection_config,
            hailo = hailo,
            startup = ":startup-bcm2712-rpi5",
            tags = ["manual"],
            target_compatible_with = ["@platforms//cpu:aarch64", "@platforms//os:qnx"],
            **kwargs
        )
