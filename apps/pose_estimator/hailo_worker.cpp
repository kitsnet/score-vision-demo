// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#include "apps/pose_estimator/hailo_ipc.h"
#include "apps/pose_estimator/yolo_pose.h"
#include "libs/application/error.h"
#include "libs/application/frame_time.h"
#include <charconv>
#include <hailo/hailort.h>
#include <sys/dispatch.h>
#include <sys/iomsg.h>
#include <sys/neutrino.h>
#include <unistd.h>
#include <algorithm>
#include <cerrno>
#include <cmath>
#include <csignal>
#include <cstdio>
#include <cstring>
#include <memory>

namespace
{
using namespace vision;
volatile std::sig_atomic_t stopping = 0;
void stop(int)
{
    stopping = 1;
}

score::Unexpected hailo_error(hailo_status status)
{
    const char* message = hailo_get_status_message(status);
    return score::MakeUnexpected(AppError::inference, message ? message : "unknown HailoRT status");
}

struct Buffer
{
    void* data{};
    size_t size{};
    template <class T>
    bool bind(yolo::Tensor<T>& tensor, const hailo_vstream_info_t& info)
    {
        if (tensor.scale != 0 || !(info.quant_info.qp_scale > 0) || !std::isfinite(info.quant_info.qp_scale) ||
            !std::isfinite(info.quant_info.qp_zp) ||
            info.format.type != (sizeof(T) == 1 ? HAILO_FORMAT_TYPE_UINT8 : HAILO_FORMAT_TYPE_UINT16))
            return false;
        tensor.scale = info.quant_info.qp_scale;
        tensor.zero = info.quant_info.qp_zp;
        data = tensor.data.data();
        size = tensor.data.size() * sizeof(T);
        return true;
    }
};

// One configured device, one active group and persistent virtual streams.
class Network
{
  public:
    score::Result<void> open()
    {
        hailo_device_id_t id{};
        size_t count = 1;
        if (const auto status = hailo_scan_devices(nullptr, &id, &count); status != HAILO_SUCCESS)
            return hailo_error(status);
        if (count != 1)
            return score::MakeUnexpected(AppError::inference, "expected one Hailo device");
        if (const auto status = hailo_create_device_by_id(&id, &device_); status != HAILO_SUCCESS)
            return hailo_error(status);
        if (const auto status = hailo_create_hef_file(&hef_, "/etc/yolov8s_pose.hef"); status != HAILO_SUCCESS)
            return hailo_error(status);
        hailo_configured_network_group group{};
        if (const auto status = hailo_configure_device(device_, hef_, nullptr, &group, &count); status != HAILO_SUCCESS)
            return hailo_error(status);
        if (count != 1)
            return score::MakeUnexpected(AppError::inference, "expected one group");
        // A 400-byte hardware frame loses the final rows and pairs scores
        // with unrelated boxes. Require the corrected stride before inference.
        std::array<hailo_stream_info_t, 9> streams{};
        size_t total{};
        if (const auto status =
                hailo_network_group_get_output_stream_infos(group, streams.data(), streams.size(), &total);
            status != HAILO_SUCCESS)
            return hailo_error(status);
        const auto scores = std::find_if(streams.begin(), streams.end(), [](const auto& stream) {
            return std::strcmp(stream.name, "yolov8s_pose/conv71") == 0;
        });
        if (total != streams.size() || scores == streams.end() || scores->hw_shape.width != 24 ||
            scores->hw_frame_size != 480)
            return score::MakeUnexpected(AppError::inference, "expected 20 rows of 24 bytes on conv71");
        hailo_input_vstream_params_by_name_t input{};
        if (const auto status = hailo_make_input_vstream_params(group, true, HAILO_FORMAT_TYPE_AUTO, &input, &count);
            status != HAILO_SUCCESS)
            return hailo_error(status);
        if (count != 1)
            return score::MakeUnexpected(AppError::inference, "expected one input");
        input.params.timeout_ms = 500;
        if (const auto status = hailo_create_input_vstreams(group, &input, 1, &input_); status != HAILO_SUCCESS)
            return hailo_error(status);
        hailo_vstream_info_t info{};
        if (const auto status = hailo_get_input_vstream_info(input_, &info); status != HAILO_SUCCESS)
            return hailo_error(status);
        if (const auto status = hailo_get_input_vstream_user_format(input_, &info.format); status != HAILO_SUCCESS)
            return hailo_error(status);
        if (info.shape.width != yolo::edge || info.shape.height != yolo::edge || info.shape.features != 3 ||
            info.format.type != HAILO_FORMAT_TYPE_UINT8 || info.format.order != HAILO_FORMAT_ORDER_NHWC)
            return score::MakeUnexpected(AppError::inference, "expected 640x640 RGB");
        hailo_output_vstream_params_by_name_t params[9]{};
        count = outputs_.size();
        if (const auto status = hailo_make_output_vstream_params(group, true, HAILO_FORMAT_TYPE_AUTO, params, &count);
            status != HAILO_SUCCESS)
            return hailo_error(status);
        if (count != outputs_.size())
            return score::MakeUnexpected(AppError::inference, "expected nine outputs");
        for (auto& param : params)
        {
            // AUTO preserves FCR on several heads in HailoRT 4.14.
            param.params.user_buffer_format.order = HAILO_FORMAT_ORDER_NHWC;
            param.params.timeout_ms = 500;
        }
        if (const auto status = hailo_create_output_vstreams(group, params, count, outputs_.data());
            status != HAILO_SUCCESS)
            return hailo_error(status);
        output_count_ = count;
        for (size_t i = 0; i < count; ++i)
        {
            if (const auto status = hailo_get_output_vstream_info(outputs_[i], &info); status != HAILO_SUCCESS)
                return hailo_error(status);
            if (const auto status = hailo_get_output_vstream_user_format(outputs_[i], &info.format);
                status != HAILO_SUCCESS)
                return hailo_error(status);
            auto head = std::find_if(heads_.begin(), heads_.end(), [&](const auto& h) {
                return h.grid == info.shape.width;
            });
            if (head == heads_.end() || info.shape.height != head->grid || info.format.order != HAILO_FORMAT_ORDER_NHWC)
                return score::MakeUnexpected(AppError::inference, "unexpected grid or layout");
            bool bound{};
            switch (info.shape.features)
            {
                case 64:
                    bound = buffers_[i].bind(head->boxes, info);
                    break;
                case 1:
                    bound = buffers_[i].bind(head->scores, info);
                    break;
                case 51:
                    bound = buffers_[i].bind(head->joints, info);
                    break;
                default:
                    return score::MakeUnexpected(AppError::inference, "unexpected channel count");
            }
            if (!bound)
                return score::MakeUnexpected(AppError::inference, "invalid YOLO tensor");
        }
        if (const auto status = hailo_activate_network_group(group, nullptr, &active_); status != HAILO_SUCCESS)
            return hailo_error(status);
        return {};
    }
    ~Network()
    {
        if (active_)
            hailo_deactivate_network_group(active_);
        if (output_count_)
            hailo_release_output_vstreams(outputs_.data(), output_count_);
        if (input_)
            hailo_release_input_vstreams(&input_, 1);
        if (hef_)
            hailo_release_hef(hef_);
        if (device_)
            hailo_release_device(device_);
    }
    score::Result<hailo::Result> run(const VideoFrame& frame)
    {
        const auto crop = yolo::prepare(frame, rgb_);
        const auto prepared = now_ns();
        if (const auto status = hailo_vstream_write_raw_buffer(input_, rgb_.data(), rgb_.size());
            status != HAILO_SUCCESS)
            return hailo_error(status);
        for (size_t i = 0; i < output_count_; ++i)
            if (const auto status = hailo_vstream_read_raw_buffer(outputs_[i], buffers_[i].data, buffers_[i].size);
                status != HAILO_SUCCESS)
                return hailo_error(status);
        const auto inferred = now_ns();
        hailo::Result result{};
        result.pose.id = frame.id;
        yolo::decode(heads_, crop, result.pose);
        result.timing = {prepared, inferred, now_ns()};
        return result;
    }

  private:
    hailo_device device_{};
    hailo_hef hef_{};
    hailo_activated_network_group active_{};
    hailo_input_vstream input_{};
    std::array<hailo_output_vstream, 9> outputs_{};
    size_t output_count_{};
    std::array<Buffer, 9> buffers_{};
    yolo::Heads heads_{yolo::Head(80), yolo::Head(40), yolo::Head(20)};
    std::vector<uint8_t> rgb_;
};

// The board supervisor supplies a private nonblocking pipe. Keep standalone use.
void progress(int fd, char event)
{
    if (fd >= 0)
        (void)write(fd, &event, 1);
}

score::Result<void> serve(Network& network, uid_t estimator, int fd)
{
    auto frame = std::make_unique<VideoFrame>();
    // The default name_attach channel sets _NTO_CHF_UNBLOCK, which requires
    // the worker to cooperate even when the client's reply timer expires.
    const int chid = ChannelCreate(_NTO_CHF_DISCONNECT);
    if (chid < 0)
        return score::MakeUnexpected(AppError::io, "ChannelCreate failed");
    std::unique_ptr<dispatch_t, decltype(&dispatch_destroy)> dispatch(dispatch_create_channel(chid, 0),
                                                                      dispatch_destroy);
    if (!dispatch)
    {
        ChannelDestroy(chid);
        return score::MakeUnexpected(AppError::io, "dispatch_create_channel failed");
    }
    std::unique_ptr<name_attach_t, void (*)(name_attach_t*)> channel(name_attach(dispatch.get(), hailo::endpoint, 0),
                                                                     [](name_attach_t* p) {
                                                                         name_detach(p, NAME_FLAG_DETACH_SAVEDPP);
                                                                     });
    if (!channel)
        return score::MakeUnexpected(AppError::io, "name_attach failed");
    while (!stopping)
    {
        union
        {
            _pulse pulse;
            uint16_t type;
        } header{};
        _msg_info info{};
        const uint64_t timeout = 250'000'000;
        if (TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_RECEIVE, nullptr, &timeout, nullptr) < 0)
            return score::MakeUnexpected(AppError::io, "TimerTimeout failed");
        const auto rcvid = MsgReceive(channel->chid, &header, sizeof(header), &info);
        if (rcvid < 0)
        {
            if (errno == ETIMEDOUT)
            {
                progress(fd, 'I');
                continue;
            }
            if (errno == EINTR)
                continue;
            return score::MakeUnexpected(AppError::io, "MsgReceive failed");
        }
        if (rcvid == 0)
        {
            if (header.pulse.code == _PULSE_CODE_DISCONNECT)
                ConnectDetach(header.pulse.scoid);
            continue;
        }
        _client_info client{};
        if (ConnectClientInfo(info.scoid, &client, 0) < 0 || client.cred.euid != estimator)
        {
            MsgError(rcvid, EACCES);
            continue;
        }
        if (header.type == _IO_CONNECT)
        {
            MsgReply(rcvid, EOK, nullptr, 0);
            continue;
        }
        constexpr auto prefix = sizeof(header.type);
        if (header.type != hailo::infer || info.srcmsglen < prefix + offsetof(VideoFrame, pixels) ||
            info.srcmsglen > prefix + sizeof(VideoFrame) ||
            MsgRead(rcvid, frame.get(), info.srcmsglen - prefix, prefix) !=
                static_cast<ssize_t>(info.srcmsglen - prefix) ||
            !valid(*frame) || info.srcmsglen != prefix + offsetof(VideoFrame, pixels) + frame->size_bytes)
        {
            MsgError(rcvid, EINVAL);
            continue;
        }
        const auto result = network.run(*frame);
        if (!result)
            return score::Unexpected{result.error()};
        // The estimator may already have abandoned this frame.
        if (MsgReply(rcvid, sizeof(*result), &*result, sizeof(*result)) < 0)
            continue;
        progress(fd, 'F');
    }
    return {};
}

score::Result<void> run_worker(uid_t uid, int fd)
{
    Network network;
    if (auto opened = network.open(); !opened)
        return opened;
    return serve(network, uid, fd);
}
}  // namespace
int main(int argc, char** argv)
{
    if (argc != 2 && argc != 3)
        return EXIT_FAILURE;
    uid_t uid{};
    const auto end = argv[1] + std::strlen(argv[1]);
    const auto parsed = std::from_chars(argv[1], end, uid);
    if (parsed.ec != std::errc{} || parsed.ptr != end || !uid)
        return EXIT_FAILURE;
    std::signal(SIGTERM, stop);
    int fd = -1;
    if (argc == 3)
    {
        const auto limit = argv[2] + std::strlen(argv[2]);
        const auto parsed_fd = std::from_chars(argv[2], limit, fd);
        if (parsed_fd.ec != std::errc{} || parsed_fd.ptr != limit || fd < 3)
            return EXIT_FAILURE;
        // Keep driver readiness checks out of the supervising process.
        while (!stopping && access("/dev/hailo", F_OK) != 0)
            usleep(100000);
        if (stopping)
            return EXIT_SUCCESS;
    }
    const auto result = run_worker(uid, fd);
    if (!result)
    {
        const auto message = result.error().UserMessage();
        std::fprintf(stderr, "HAILO worker failed: %.*s\n", static_cast<int>(message.size()), message.data());
        return EXIT_FAILURE;
    }
    return EXIT_SUCCESS;
}
