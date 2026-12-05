#include "nvmpi.h"
#include "nvbufsurface.h"
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <vector>
#include <fstream>
#include <iterator>
#include <string>
#include <stdexcept>
struct Borrow { nvmpi_fd_frame f{}; nvmpi_frame_release_cb release=nullptr; void *opaque=nullptr; };
static void expect(bool v,const char *msg) {if(!v) throw std::runtime_error(msg);}
static std::vector<unsigned char> snapshot(const Borrow& b) {
 auto& f=b.f;
 expect(f.fd>=0&&fcntl(f.fd,F_GETFD)>=0,"invalid live FD");
 NvBufSurface *surf=nullptr;
 expect(NvBufSurfaceFromFd(f.fd,(void**)&surf)==0 && surf && surf->surfaceList,"unregistered surface");
 auto &sp=surf->surfaceList[0];auto &planes=sp.planeParams;
 expect(planes.num_planes==f.num_planes && sp.dataSize==f.size,"descriptor extent mismatch");
 size_t cw=(f.width+1)/2,ch=(f.height+1)/2,sizeY=f.width*f.height;
 std::vector<unsigned char> data(sizeY+2*cw*ch);
 for(unsigned p=0;p<f.num_planes;p++) {
    bool uv=(p==1&&f.format==NV_PIX_NV12);
    size_t bytes=p?cw*(uv?2:1):f.width,rows=p?ch:f.height;
    expect(f.offset[p]==planes.offset[p] && f.pitch[p]==planes.pitch[p],"descriptor offset/pitch mismatch");
    expect(f.pitch[p]>=bytes && f.offset[p]+(rows-1)*f.pitch[p]+bytes<=f.size,"invalid row extent");
    expect(NvBufSurfaceMap(surf,0,p,NVBUF_MAP_READ)==0,"map");
    expect(NvBufSurfaceSyncForCpu(surf,0,p)==0,"sync");
    for(size_t y=0;y<rows;y++){
       auto src=(unsigned char*)sp.mappedAddr.addr[p]+y*f.pitch[p];
       if(uv) for(size_t x=0;x<cw;x++){data[sizeY+y*cw+x]=src[x*2];data[sizeY+cw*ch+y*cw+x]=src[x*2+1];}
       else memcpy(data.data()+(p?sizeY+(p-1)*cw*ch:0)+y*bytes,src,bytes);
    }
    expect(NvBufSurfaceUnMap(surf,0,p)==0,"unmap");
 }
 return data;
}
int main(int argc,char**argv) try {
 expect(argc==2,"format required");
 bool nv12=std::string(argv[1])=="nv12";auto fmt=nv12?NV_PIX_NV12:NV_PIX_YUV420;
 nvmpictx *ctx=nvmpi_create_jpeg_decoder_fmt(fmt,4);expect(ctx,"create");
 Borrow held;std::vector<unsigned char> original;
 for(int i=0;i<6;i++){
    char id='a'+i;std::string path=std::string("/fixtures/")+id+".jpg";
    std::ifstream in(path,std::ios::binary);std::vector<unsigned char> jpeg{std::istreambuf_iterator<char>(in),{}};
    nvPacket pkt{};pkt.payload=jpeg.data();pkt.payload_size=jpeg.size();pkt.pts=21000+i;
    expect(nvmpi_jpeg_decoder_put_packet(ctx,&pkt)==0,"put");
    Borrow b;b.f.struct_size=sizeof(b.f);
    expect(nvmpi_jpeg_decoder_get_frame_fd(ctx,&b.f,&b.release,&b.opaque,true)==0 && b.release,"get fd");
    unsigned w=i==3||i==4?1024:1280,h=i==3||i==4?576:720;
    expect(b.f.width==w&&b.f.height==h&&b.f.format==fmt&&b.f.num_planes==(nv12?2u:3u)&&b.f.timestamp==21000+i&&(b.f.flags&NVMPI_FD_FRAME_FULL_RANGE),"frame metadata");
    auto bytes=snapshot(b);std::ofstream out(std::string("/out/")+argv[1]+"-"+id+".yuv",std::ios::binary);
    out.write((const char*)bytes.data(),bytes.size());expect(out.good(),"write");
    if(!i){held=b;original=bytes;}
    else {expect(snapshot(held)==original,"old frame changed");b.release(b.opaque);}
    printf("frame=%c size=%ux%u planes=%u pitch=%u firstfd=%d fd=%d\n",id,w,h,b.f.num_planes,b.f.pitch[0],held.f.fd,b.f.fd);
 }
 expect(nvmpi_jpeg_decoder_close(ctx)==0,"close");
 expect(snapshot(held)==original,"held pixels changed after close");
 held.release(held.opaque);
 expect(fcntl(held.f.fd,F_GETFD)==-1,"retired fd still alive");
 puts("PASS mixed format and size, held data stable across decoder close");
 return 0;
} catch(const std::exception &e) {fprintf(stderr,"FAIL: %s\n",e.what()); return 1;}
