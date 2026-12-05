#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <fcntl.h>
#include <unistd.h>
#include <dirent.h>
#include <stdint.h>
#include "nvmpi.h"
#include "nvbufsurface.h"
#define REQ(c) do{if(!(c)){fprintf(stderr,"FAIL line %d: %s; errno=%d\n",__LINE__,#c,errno); return 1;}}while(0)
struct borrow { nvmpi_fd_frame f; nvmpi_frame_release_cb rel; void *op; int n,w,h; };
static int fd_count(void){int n=0;DIR *d=opendir("/proc/self/fd");if(!d)return -1;while(readdir(d))n++;closedir(d);return n-3;}
static int check(struct borrow *b){
    nvmpi_fd_frame *f=&b->f;NvBufSurface *s=NULL;char path[64];snprintf(path,sizeof(path),"/w/%d.ref",b->w);
    REQ(f->width==(unsigned)b->w && f->height==(unsigned)b->h && f->format==NV_PIX_P012 && f->num_planes==2 && f->fd>=0);
    REQ(NvBufSurfaceFromFd(f->fd,(void**)&s)==0 && s && s->surfaceList);
    NvBufSurfaceParams *sp=&s->surfaceList[0];REQ(sp->layout==NVBUF_LAYOUT_PITCH);
    FILE *ref=fopen(path,"rb");REQ(ref);size_t bytes=(size_t)b->w*b->h*3;
    REQ(fseek(ref,(long)(bytes*b->n),SEEK_SET)==0);
    unsigned char *row=malloc(2*b->w);REQ(row);
    for(unsigned p=0;p<2;p++){
        unsigned rows=p?(b->h/2):b->h, line=2*b->w;
        REQ(f->pitch[p]==sp->planeParams.pitch[p] && f->offset[p]==sp->planeParams.offset[p] &&
            f->pitch[p]>=line && (uint64_t)f->offset[p]+(uint64_t)(rows-1)*f->pitch[p]+line<=f->size);
        REQ(NvBufSurfaceMap(s,0,p,NVBUF_MAP_READ)==0 && NvBufSurfaceSyncForCpu(s,0,p)==0);
        const unsigned char *mem=sp->mappedAddr.addr[p];REQ(mem);
        for(unsigned y=0;y<rows;y++){REQ(fread(row,1,line,ref)==line);REQ(memcmp(row,mem+(size_t)y*f->pitch[p],line)==0);}
        REQ(NvBufSurfaceUnMap(s,0,p)==0);
    }
    free(row);fclose(ref);return 0;
}
static int receive(nvmpictx *ctx,struct borrow hold[2],int *seen,bool wait){
    struct borrow b={0};b.f.struct_size=sizeof(b.f);
    int r=nvmpi_decoder_get_frame_fd2(ctx,&b.f,&b.rel,&b.op,wait);
    if(r==-1)return 0;
    REQ(r==0 && b.rel);
    int id=(int)b.f.timestamp;
    REQ(id>=1 && id<=16 && !(seen[id-1]++));
    int g=id>8;b.w=g?320:640;b.h=g?240:360;b.n=(id-1)%8;
    REQ(check(&b)==0);
    if(b.n==0)hold[g]=b; else b.rel(b.op);
    return 0;
}
static int cycle(int flush){
    nvDecParam p={0};p.codingType=NV_VIDEO_CodingHEVC;p.pixFormat=NV_PIX_P012;p.frame_pool_size=6;p.wait_timeout=150;p.disable_dpb=1;
    nvmpictx *ctx=nvmpi_create_decoder(&p);REQ(ctx);int seen[16]={0};struct borrow hold[2]={0};
    for(int g=0;g<2;g++){
        if(g && flush){REQ(nvmpi_decoder_flush(ctx)==0);REQ(hold[0].rel && check(hold)==0);}
        for(int i=0;i<8;i++){
            char path[64];snprintf(path,sizeof(path),"/w/%d-%d.au",g?320:640,i);FILE *fp=fopen(path,"rb");REQ(fp);
            REQ(fseek(fp,0,SEEK_END)==0);long len=ftell(fp);rewind(fp);unsigned char *data=malloc(len);REQ(data && fread(data,1,len,fp)==(size_t)len);fclose(fp);
            nvPacket pkt={0};pkt.payload=data;pkt.payload_size=len;pkt.pts=1+8*g+i;
            REQ(nvmpi_decoder_put_packet(ctx,&pkt)==0);free(data);REQ(receive(ctx,hold,seen,true)==0);
        }
        if(!g && flush){nvPacket eos={0};REQ(nvmpi_decoder_put_packet(ctx,&eos)==0);for(int j=0;j<12&&!seen[7];j++)REQ(receive(ctx,hold,seen,true)==0);}
    }
    nvPacket eos={0};REQ(nvmpi_decoder_put_packet(ctx,&eos)==0);
    for(int j=0;j<16 && !seen[15];j++)REQ(receive(ctx,hold,seen,true)==0);
    for(int j=0;j<16;j++){if(!seen[j])fprintf(stderr,"missing id=%d\n",j+1);REQ(seen[j]==1);}
    REQ(hold[0].rel && hold[1].rel && check(&hold[0])==0 && check(&hold[1])==0);
    REQ(nvmpi_decoder_close(ctx)==0);
    for(int g=0;g<2;g++){REQ(check(&hold[g])==0);hold[g].rel(hold[g].op);}
    fprintf(stderr,"PASS flush=%d 16 exact frames; both leases valid after close; open FDs=%d\n",flush,fd_count());
    return 0;
}
int main(int argc,char**argv){int flush=argc>1 && strcmp(argv[1],"flush")==0;int n=-1;for(int i=0;i<3;i++){REQ(cycle(flush)==0);int now=fd_count();if(n>=0)REQ(n==now);n=now;}return 0;}
