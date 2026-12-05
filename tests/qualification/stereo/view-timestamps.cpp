#include "nvmpi.h"
#include <vector>
#include <cstdio>
#include <fstream>
#include <iterator>
int main() {
    nvDecParam param{};
    param.codingType=NV_VIDEO_CodingH264;
    param.pixFormat=NV_PIX_YUV420;
    param.frame_pool_size=12;
    param.wait_timeout=100;
    auto *ctx=nvmpi_create_decoder(&param);
    if (!ctx) return 1;
    unsigned count=0;
    std::vector<unsigned char> pix(1280*720*3/2);
    auto drain=[&](bool wait) {
        nvFrame frame{};
        unsigned offset=0;
        for(int p=0;p<3;p++) {
            frame.linesize[p]=p?640:1280;
            frame.payload_size[p]=frame.linesize[p]*(p?360:720);
            frame.payload[p]=pix.data()+offset;
            offset+=frame.payload_size[p];
        }
        int rc=nvmpi_decoder_get_frame2(ctx,&frame,wait);
        if (rc!=0) return rc;
        char name[96]; snprintf(name,sizeof(name),"/w/out/%02u-%llu.yuv",count++,(unsigned long long)frame.timestamp);
        FILE *f=fopen(name,"wb"); if (!f) return -100;
        if(fwrite(pix.data(),1,pix.size(),f)!=pix.size() || fclose(f)) return -101;
        return 0;
    };
    for(unsigned i=0;i<12;i++) for(unsigned eye=0;eye<2;eye++) {
        char name[64];snprintf(name,sizeof(name),"/w/%02u-%u",i,eye);
        std::ifstream f(name,std::ios::binary);
        std::vector<unsigned char> b((std::istreambuf_iterator<char>(f)),{});
        if (b.empty()) return 2;
        nvPacket p{};p.payload=b.data();p.payload_size=b.size();p.pts=1000+eye*257+i*19;
        if (nvmpi_decoder_put_packet(ctx,&p)) return 3;
        while (drain(false)==0) {}
    }
    nvPacket eos{};
    if(nvmpi_decoder_put_packet(ctx,&eos)) return 4;
    for (unsigned i=0;i<60 && count<24;i++) drain(true);
    nvmpi_decoder_close(ctx);fprintf(stderr,"%u pictures\n",count);return count!=24;
}
