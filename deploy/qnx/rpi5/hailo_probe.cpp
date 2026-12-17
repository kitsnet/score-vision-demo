// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0

#include <hailo/hailort.h>

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

namespace
{
bool Check(const char* operation, hailo_status status)
{
    if (status == HAILO_SUCCESS)
        return true;
    std::fprintf(stderr, "HAILO %s failed status=%d (%s)\n", operation, status, hailo_get_status_message(status));
    return false;
}

constexpr size_t kMaxStreams = 16;

template <typename Params>
struct Streams
{
    Params params[kMaxStreams]{};
    hailo_stream_raw_buffer_by_name_t buffers[kMaxStreams]{};
    std::vector<unsigned char> data[kMaxStreams];
    size_t count{kMaxStreams};

    bool Prepare(hailo_vstream_info_t* infos, size_t total, hailo_stream_direction_t direction)
    {
        for (size_t i = 0; i < count; ++i)
        {
            size_t j = 0;
            while (j < total && std::strcmp(infos[j].name, params[i].name) != 0)
                ++j;
            if (j == total || infos[j].direction != direction)
                return false;
            auto& info = infos[j];
            size_t bytes{};
            if (!Check("frame size",
                       hailo_get_vstream_frame_size(&info, &params[i].params.user_buffer_format, &bytes)) ||
                bytes == 0 || bytes > 16 * 1024 * 1024)
                return false;
            std::printf("HAILO %s %s shape=%ux%ux%u order=%d type=%d bytes=%zu scale=%g zp=%g\n",
                        direction == HAILO_H2D_STREAM ? "input" : "output",
                        info.name,
                        info.shape.height,
                        info.shape.width,
                        info.shape.features,
                        info.format.order,
                        info.format.type,
                        bytes,
                        info.quant_info.qp_scale,
                        info.quant_info.qp_zp);
            data[i].resize(bytes);
            std::memcpy(buffers[i].name, info.name, sizeof(info.name));
            buffers[i].raw_buffer = {data[i].data(), bytes};
        }
        return true;
    }
};

bool Run(hailo_device device, hailo_hef hef)
{
    hailo_configured_network_group group{};
    size_t groups = 1;
    if (!Check("configure", hailo_configure_device(device, hef, nullptr, &group, &groups)) || groups != 1)
        return false;
    Streams<hailo_input_vstream_params_by_name_t> inputs;
    Streams<hailo_output_vstream_params_by_name_t> outputs;
    hailo_vstream_info_t infos[kMaxStreams]{};
    size_t total = kMaxStreams;
    if (!Check("streams", hailo_hef_get_all_vstream_infos(hef, nullptr, infos, &total)) ||
        !Check("inputs",
               hailo_make_input_vstream_params(group, true, HAILO_FORMAT_TYPE_AUTO, inputs.params, &inputs.count)) ||
        !Check("outputs",
               hailo_make_output_vstream_params(group, true, HAILO_FORMAT_TYPE_AUTO, outputs.params, &outputs.count)) ||
        inputs.count != 1 || outputs.count == 0 || inputs.count + outputs.count != total ||
        !inputs.Prepare(infos, total, HAILO_H2D_STREAM) || !outputs.Prepare(infos, total, HAILO_D2H_STREAM))
        return false;

    hailo_activated_network_group active{};
    if (!Check("activate", hailo_activate_network_group(group, nullptr, &active)))
        return false;
    const bool inferred = Check(
        "infer",
        hailo_infer(
            group, inputs.params, inputs.buffers, inputs.count, outputs.params, outputs.buffers, outputs.count, 1));
    return Check("deactivate", hailo_deactivate_network_group(active)) && inferred;
}

bool Probe(hailo_device device)
{
    hailo_device_identity_t identity{};
    if (!Check("identify", hailo_identify(device, &identity)))
        return false;
    const auto& fw = identity.fw_version;
    std::printf("HAILO arch=%d firmware=%u.%u.%u\n", identity.device_architecture, fw.major, fw.minor, fw.revision);
    std::printf("HAILO board=%.*s product=%.*s part=%.*s\n",
                identity.board_name_length,
                identity.board_name,
                identity.product_name_length,
                identity.product_name,
                identity.part_number_length,
                identity.part_number);
    if ((identity.device_architecture != HAILO_ARCH_HAILO8L && identity.device_architecture != HAILO_ARCH_HAILO8) ||
        fw.major != 4 || fw.minor != 14)
        return false;
    hailo_hef hef{};
    if (!Check("load HEF", hailo_create_hef_file(&hef, "/etc/yolov8s_pose.hef")))
        return false;
    const bool success = Run(device, hef);
    return Check("release HEF", hailo_release_hef(hef)) && success;
}
}  // namespace

int main()
{
    std::setvbuf(stdout, nullptr, _IONBF, 0);
    hailo_version_t version{};
    if (!Check("version", hailo_get_library_version(&version)))
        return EXIT_FAILURE;
    std::printf("HAILO runtime=%u.%u.%u\n", version.major, version.minor, version.revision);
    hailo_device_id_t id{};
    size_t count = 1;
    if (!Check("scan", hailo_scan_devices(nullptr, &id, &count)) || count != 1)
        return EXIT_FAILURE;
    std::printf("HAILO device=%s\n", id.id);
    hailo_device device{};
    if (!Check("open", hailo_create_device_by_id(&id, &device)))
        return EXIT_FAILURE;
    const bool success = Probe(device);
    if (!Check("release device", hailo_release_device(device)) || !success)
        return EXIT_FAILURE;
    std::puts("HAILO PASS model=yolov8s_pose.hef target=Hailo-8L frames=1");
    return EXIT_SUCCESS;
}
