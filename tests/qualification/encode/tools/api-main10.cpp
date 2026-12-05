#include "nvmpi.h"
#include <cstdio>
#include <vector>
#include <array>
#include <memory>
#include <cstdint>
int main() {
    const unsigned w=1280,h=720;
    std::unique_ptr<FILE,decltype(&fclose)> in(fopen("/in/p010le.yuv","rb"),fclose),out(fopen("/out/clip.hevc","wb"),fclose);
    if (!in || !out) return 1;
    std::array<nvPacket,8> pool{};
    std::array<std::vector<unsigned char>,8> blocks;
    nvEncParam p{};p.width=w;p.height=h;p.codingType=NV_VIDEO_CodingHEVC;p.profile=NVMPI_HEVC_PROFILE_MAIN10;p.pixFormat=NV_PIX_P010;
    p.bitrate=4000000;p.fps_n=24;p.fps_d=1;p.iframe_interval=30;p.idr_interval=30;p.capture_num=4;p.hw_preset_type=1;p.wait_timeout=1000;p.insert_spspps_idr=1;
    std::unique_ptr<nvmpictx,decltype(&nvmpi_encoder_close)> enc(nvmpi_create_encoder(&p),nvmpi_encoder_close);
    if (!enc) return 2;
    for (unsigned i=0;i<pool.size();i++){blocks[i].resize(NVMPI_ENC_CHUNK_SIZE);pool[i].payload=blocks[i].data();nvmpi_encoder_qEmptyPacket(enc.get(),&pool[i]);}
    std::vector<unsigned char> raw(w*h*3);
    auto writepacket=[&](nvPacket *pkt){
        bool ok=pkt && fwrite(pkt->payload,1,pkt->payload_size,out.get())==pkt->payload_size;
        if(pkt) nvmpi_encoder_qEmptyPacket(enc.get(),pkt);
        return ok;
    };
    for(unsigned i=0;i<12;i++){
        if(fread(raw.data(),1,raw.size(),in.get())!=raw.size())return 3;
        nvFrame f{};f.width=w;f.height=h;f.type=NV_PIX_P010;f.timestamp=1000000ULL*i/24;
        f.payload[0]=raw.data();f.payload[1]=raw.data()+2*w*h;f.payload_size[0]=2*w*h;f.payload_size[1]=w*h;f.linesize[0]=f.linesize[1]=2*w;
        if(nvmpi_encoder_put_frame(enc.get(),&f)!=0)return 4;
        nvPacket *pkt=nullptr; if(nvmpi_encoder_get_packet(enc.get(),&pkt,true)!=0 || !writepacket(pkt))return 5;
    }
    if(nvmpi_encoder_put_frame(enc.get(),nullptr)!=0)return 6;
    for(;;){nvPacket *pkt=nullptr;int rc=nvmpi_encoder_get_packet(enc.get(),&pkt,false);if(rc==-2)break;if(rc || !writepacket(pkt))return 7;}
    return fflush(out.get())==0 ? 0:8;
}
