// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#include <arpa/inet.h>
#include <netinet/in.h>
#include <sys/socket.h>
#include <unistd.h>
#include <array>
#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <cstdlib>

int main(int argc, char** argv)
{
    if (argc != 4)
        return 2;

    const int fd = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
    const int reuse = 1;
    sockaddr_in local{};
    local.sin_family = AF_INET;
    local.sin_port = htons(static_cast<std::uint16_t>(std::strtoul(argv[2], nullptr, 10)));
    ip_mreq membership{};
    if (fd < 0 || setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &reuse, sizeof(reuse)) < 0 ||
        bind(fd, reinterpret_cast<sockaddr*>(&local), sizeof(local)) < 0 ||
        inet_pton(AF_INET, argv[1], &membership.imr_multiaddr) != 1 ||
        inet_pton(AF_INET, argv[3], &membership.imr_interface) != 1 ||
        setsockopt(fd, IPPROTO_IP, IP_ADD_MEMBERSHIP, &membership, sizeof(membership)) < 0)
    {
        std::perror("DLT multicast setup");
        return 1;
    }

    std::array<unsigned char, 65535> datagram{};
    std::size_t written = 0;
    while (written < 2 * 1024 * 1024)
    {
        const auto size = recv(fd, datagram.data(), datagram.size(), 0);
        if (size < 0 && errno == EINTR)
            continue;
        if (size < 0)
        {
            std::perror("DLT receive");
            return 1;
        }
        const auto bytes = static_cast<std::size_t>(size);
        const auto length = htons(static_cast<std::uint16_t>(bytes));
        if (std::fwrite(&length, sizeof(length), 1, stdout) != 1 ||
            std::fwrite(datagram.data(), 1, bytes, stdout) != bytes || std::fflush(stdout) != 0)
            return 1;
        written += sizeof(length) + bytes;
    }
    close(fd);
    return 0;
}
