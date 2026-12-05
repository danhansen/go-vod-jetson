#include "nvmpi.h"
#include <cerrno>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iterator>
#include <memory>
#include <vector>

int main(int argc, char **argv)
{
    const int pictures = argc - 1;
    if (pictures <= 0)
        return 2;
    nvDecParam param{};
    param.codingType = NV_VIDEO_CodingHEVC;
    param.pixFormat = NV_PIX_P012;
    param.frame_pool_size = 12;
    param.wait_timeout = 150;
    std::unique_ptr<nvmpictx, decltype(&nvmpi_decoder_close)> ctx(
        nvmpi_create_decoder(&param), nvmpi_decoder_close);
    if (!ctx)
        return 3;

    unsigned count = 0;
    constexpr unsigned pitch = 1280 * 2;
    constexpr unsigned luma = pitch * 720;
    constexpr unsigned chroma = pitch * 360;
    std::vector<unsigned char> pixels(luma + chroma);
    auto drain = [&](bool wait) {
        nvFrame frame{};
        frame.linesize[0] = frame.linesize[1] = pitch;
        frame.payload_size[0] = luma;
        frame.payload_size[1] = chroma;
        frame.payload[0] = pixels.data();
        frame.payload[1] = pixels.data() + luma;
        const int status = nvmpi_decoder_get_frame2(ctx.get(), &frame, wait);
        if (status != 0)
            return status;
        if (frame.width != 1280 || frame.height != 720)
            return -100;
        char path[96];
        std::snprintf(path, sizeof(path), "/out/%02u-%llu.raw", count++,
                      static_cast<unsigned long long>(frame.timestamp));
        FILE *file = std::fopen(path, "wb");
        if (!file)
            return -101;
        const bool written = std::fwrite(pixels.data(), 1, pixels.size(), file) == pixels.size();
        return std::fclose(file) == 0 && written ? 0 : -102;
    };
    for (int i = 1; i < argc; ++i) {
        const char *dash = std::strrchr(argv[i], '-');
        if (!dash)
            return 4;
        std::ifstream input(argv[i], std::ios::binary);
        std::vector<unsigned char> contents((std::istreambuf_iterator<char>(input)), {});
        if (contents.empty())
            return 5;
        nvPacket packet{};
        packet.payload = contents.data();
        packet.payload_size = contents.size();
        packet.pts = std::strtoll(dash + 1, nullptr, 10);
        if (nvmpi_decoder_put_packet(ctx.get(), &packet) != 0)
            return 6;
        int status;
        do {
            status = drain(false);
        } while (status == 0);
        if (status != -1)
            return 7;
    }
    nvPacket eos{};
    if (nvmpi_decoder_put_packet(ctx.get(), &eos) != 0)
        return 8;
    for (int i = 0; i < 40 && count < static_cast<unsigned>(pictures); ++i) {
        const int status = drain(true);
        if (status != 0 && status != -1)
            return 9;
    }
    return count == static_cast<unsigned>(pictures) ? 0 : 10;
}
