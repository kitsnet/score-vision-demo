# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Generate the Pi multimedia Launch Manager configuration."""

def _multimedia_config_impl(ctx):
    args = ctx.actions.args()
    args.add_all([ctx.file.config, ctx.file.identities, ctx.outputs.out, "qnx-secpol", "--multimedia"])
    for option, setting in [
        ("--backend", "vision_estimator"),
        ("--long-edge", "vision_movenet_long_edge"),
        ("--threads", "vision_movenet_threads"),
        ("--hud", "vision_viewer_hud"),
    ]:
        if setting in ctx.var:
            args.add(option, ctx.var[setting])
    ctx.actions.run(
        executable = ctx.attr.generator[DefaultInfo].files_to_run,
        inputs = [ctx.file.config, ctx.file.identities],
        outputs = [ctx.outputs.out],
        arguments = [args],
        mnemonic = "MultimediaLaunchConfig",
    )

multimedia_config = rule(
    implementation = _multimedia_config_impl,
    attrs = {
        "config": attr.label(allow_single_file = True, mandatory = True),
        "generator": attr.label(cfg = "exec", executable = True, mandatory = True),
        "identities": attr.label(allow_single_file = True, mandatory = True),
        "out": attr.output(mandatory = True),
    },
)
