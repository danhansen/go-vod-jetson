#include "nvmpi.h"
#include "nvbufsurface.h"
#include <vector>
#include <fstream>
#include <iterator>
#include <string>
#include <cstdio>
#include <cstdlib>
int main(int argc,char**argv) {
  auto c=nvmpi_create_jpeg_decoder_fmt(NV_PIX_YUV420,3);
  if(!c) return 2;
  for(int i=1;i<argc;i++){
    std::string s=argv[i];std::ifstream in(std::string("/fixtures/")+s+".jpg",std::ios::binary);
    std::vector<unsigned char> data{std::istreambuf_iterator<char>(in),{}};
    if(data.empty())return 3;
    nvPacket p{};p.payload=data.data();p.payload_size=data.size();p.pts=i;
    int put=nvmpi_jpeg_decoder_put_packet(c,&p);
    nvmpi_fd_frame f{}; f.struct_size=sizeof(f);nvmpi_frame_release_cb release=nullptr;void* opaque=nullptr;
    int get=(put==0)?nvmpi_jpeg_decoder_get_frame_fd(c,&f,&release,&opaque,true):-999;
    printf("packet=%s put=%d get=%d w=%u h=%u pts=%ld\n",s.c_str(),put,get,f.width,f.height,(long)f.timestamp);fflush(stdout);
    if(release) {
       NvBufSurface* surf=nullptr;if(NvBufSurfaceFromFd(f.fd,(void**)&surf)!=0 || !surf)return 6;
       std::string dest=std::string("/out/")+getenv("CASE")+"-"+std::to_string(i)+"-"+s+".yuv";
       std::ofstream out(dest,std::ios::binary);
       for(unsigned pl=0;pl<f.num_planes;pl++){
          if(NvBufSurfaceMap(surf,0,pl,NVBUF_MAP_READ)!=0||NvBufSurfaceSyncForCpu(surf,0,pl)!=0)return 7;
          unsigned w=pl?(f.width+1)/2:f.width,h=pl?(f.height+1)/2:f.height;
          const char* row=(const char*)surf->surfaceList[0].mappedAddr.addr[pl];
          for(unsigned y=0;y<h;y++)out.write(row+y*f.pitch[pl],w);
          NvBufSurfaceUnMap(surf,0,pl);
       }
       if(!out.good())return 8;
       release(opaque);
    }
  }
  return nvmpi_jpeg_decoder_close(c);
}
