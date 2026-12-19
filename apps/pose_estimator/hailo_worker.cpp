// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#include "apps/pose_estimator/hailo_ipc.h"
#include "apps/pose_estimator/yolo_pose.h"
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
#include <stdexcept>

namespace
{
using namespace vision;
volatile std::sig_atomic_t stopping = 0;
void stop(int)
{
    stopping = 1;
}

void check(hailo_status status)
{
    if (status != HAILO_SUCCESS)
        throw std::runtime_error(hailo_get_status_message(status));
}

struct Buffer
{
    void* data{};
    size_t size{};
    template <class T>
    void bind(yolo::Tensor<T>& tensor, const hailo_vstream_info_t& info)
    {
        if (tensor.scale != 0 || !(info.quant_info.qp_scale > 0) || !std::isfinite(info.quant_info.qp_scale) ||
            !std::isfinite(info.quant_info.qp_zp) ||
            info.format.type != (sizeof(T) == 1 ? HAILO_FORMAT_TYPE_UINT8 : HAILO_FORMAT_TYPE_UINT16))
            throw std::runtime_error("invalid YOLO tensor");
        tensor.scale = info.quant_info.qp_scale;
        tensor.zero = info.quant_info.qp_zp;
        data = tensor.data.data();
        size = tensor.data.size() * sizeof(T);
    }
};

// One configured device, one active group and persistent virtual streams.
class Network
{
  public:
    void open()
    {
        hailo_device_id_t id{};
        size_t count = 1;
        check(hailo_scan_devices(nullptr, &id, &count));
        if (count != 1)
            throw std::runtime_error("expected one Hailo device");
        check(hailo_create_device_by_id(&id, &device_));
        check(hailo_create_hef_file(&hef_, "/etc/yolov8s_pose.hef"));
        hailo_configured_network_group group{};
        check(hailo_configure_device(device_, hef_, nullptr, &group, &count));
        if (count != 1)
            throw std::runtime_error("expected one group");
        // A 400-byte hardware frame loses the final rows and pairs scores
        // with unrelated boxes. Require the corrected stride before inference.
        std::array<hailo_stream_info_t, 9> streams{};
        size_t total{};
        check(hailo_network_group_get_output_stream_infos(group, streams.data(), streams.size(), &total));
        const auto scores = std::find_if(streams.begin(), streams.end(), [](const auto& stream) {
            return std::strcmp(stream.name, "yolov8s_pose/conv71") == 0;
        });
        if (total != streams.size() || scores == streams.end() || scores->hw_shape.width != 24 ||
            scores->hw_frame_size != 480)
            throw std::runtime_error("expected 20 rows of 24 bytes on conv71");
        hailo_input_vstream_params_by_name_t input{};
        check(hailo_make_input_vstream_params(group, true, HAILO_FORMAT_TYPE_AUTO, &input, &count));
        if (count != 1)
            throw std::runtime_error("expected one input");
        input.params.timeout_ms = 500;
        check(hailo_create_input_vstreams(group, &input, 1, &input_));
        hailo_vstream_info_t info{};
        check(hailo_get_input_vstream_info(input_, &info));
        check(hailo_get_input_vstream_user_format(input_, &info.format));
        if (info.shape.width != yolo::edge || info.shape.height != yolo::edge || info.shape.features != 3 ||
            info.format.type != HAILO_FORMAT_TYPE_UINT8 || info.format.order != HAILO_FORMAT_ORDER_NHWC)
            throw std::runtime_error("expected 640x640 RGB");
        hailo_output_vstream_params_by_name_t params[9]{};
        count = outputs_.size();
        check(hailo_make_output_vstream_params(group, true, HAILO_FORMAT_TYPE_AUTO, params, &count));
        if (count != outputs_.size())
            throw std::runtime_error("expected nine outputs");
        for (auto& param : params)
        {
            // AUTO preserves FCR on several heads in HailoRT 4.14.
            param.params.user_buffer_format.order = HAILO_FORMAT_ORDER_NHWC;
            param.params.timeout_ms = 500;
        }
        check(hailo_create_output_vstreams(group, params, count, outputs_.data()));
        output_count_ = count;
        for (size_t i = 0; i < count; ++i)
        {
            check(hailo_get_output_vstream_info(outputs_[i], &info));
            check(hailo_get_output_vstream_user_format(outputs_[i], &info.format));
            auto head = std::find_if(heads_.begin(), heads_.end(), [&](const auto& h) {
                return h.grid == info.shape.width;
            });
            if (head == heads_.end() || info.shape.height != head->grid || info.format.order != HAILO_FORMAT_ORDER_NHWC)
                throw std::runtime_error("unexpected grid or layout");
            switch (info.shape.features)
            {
                case 64:
                    buffers_[i].bind(head->boxes, info);
                    break;
                case 1:
                    buffers_[i].bind(head->scores, info);
                    break;
                case 51:
                    buffers_[i].bind(head->joints, info);
                    break;
                default:
                    throw std::runtime_error("unexpected channel count");
            }
        }
        check(hailo_activate_network_group(group, nullptr, &active_));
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
    hailo::Result run(const VideoFrame& frame)
    {
        const auto crop = yolo::prepare(frame, rgb_);
        const auto prepared = now_ns();
        check(hailo_vstream_write_raw_buffer(input_, rgb_.data(), rgb_.size()));
        for (size_t i = 0; i < output_count_; ++i)
            check(hailo_vstream_read_raw_buffer(outputs_[i], buffers_[i].data, buffers_[i].size));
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

void serve(Network& network, uid_t estimator, int fd)
{
    auto frame = std::make_unique<VideoFrame>();
    // The default name_attach channel sets _NTO_CHF_UNBLOCK, which requires
    // the worker to cooperate even when the client's reply timer expires.
    const int chid = ChannelCreate(_NTO_CHF_DISCONNECT);
    if (chid < 0)
        throw std::runtime_error("ChannelCreate failed");
    std::unique_ptr<dispatch_t, decltype(&dispatch_destroy)> dispatch(dispatch_create_channel(chid, 0),
                                                                      dispatch_destroy);
    if (!dispatch)
    {
        ChannelDestroy(chid);
        throw std::runtime_error("dispatch_create_channel failed");
    }
    std::unique_ptr<name_attach_t, void (*)(name_attach_t*)> channel(name_attach(dispatch.get(), hailo::endpoint, 0),
                                                                     [](name_attach_t* p) {
                                                                         name_detach(p, NAME_FLAG_DETACH_SAVEDPP);
                                                                     });
    if (!channel)
        throw std::runtime_error("name_attach failed");
    std::puts("HAILO worker ready");
    unsigned frames = 0, people = 0;
    auto last = now_ns();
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
            throw std::runtime_error("TimerTimeout failed");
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
            throw std::runtime_error("MsgReceive failed");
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
        // The estimator may already have abandoned this frame.
        if (MsgReply(rcvid, sizeof(result), &result, sizeof(result)) < 0)
            continue;
        progress(fd, 'F');
        ++frames;
        people += result.pose.count;
        if (result.timing.finished_ns - last >= 5'000'000'000)
        {
            std::printf(
                "HAILO frames=%u people=%u elapsed_ms=%llu invoke_us=%llu\n",
                frames,
                people,
                static_cast<unsigned long long>((result.timing.finished_ns - last) / 1000000),
                static_cast<unsigned long long>((result.timing.inferred_ns - result.timing.preprocessed_ns) / 1000));
            frames = people = 0;
            last = result.timing.finished_ns;
        }
    }
}
}  // namespace
int main(int argc, char** argv)
{
    std::setvbuf(stdout, nullptr, _IONBF, 0);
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
    try
    {
        Network network;
        network.open();
        serve(network, uid, fd);
        return EXIT_SUCCESS;
    }
    catch (const std::exception& e)
    {
        std::fprintf(stderr, "HAILO worker failed: %s\n", e.what());
        return EXIT_FAILURE;
    }
}
