#include "OMX_Component.h"
#include <dlfcn.h>
#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <inttypes.h>
#include <cstring>
#include <fstream>
#include <iterator>
#include <mutex>
#include <vector>
#include <deque>
#include <string>

struct Events {
    std::mutex lock;
    std::condition_variable ready;
    unsigned changes=0, returned=0;
    bool enabled=false, bad_size=false, native=false;
    std::deque<OMX_BUFFERHEADERTYPE*> free_in, free_out;
    unsigned count=0;
    FILE *raw=nullptr;
    OMX_STATETYPE state=OMX_StateLoaded;
    bool disabled=false;
    OMX_ERRORTYPE error=OMX_ErrorNone;
};
static OMX_ERRORTYPE event(OMX_HANDLETYPE, OMX_PTR priv, OMX_EVENTTYPE e, OMX_U32 a, OMX_U32 b, OMX_PTR) {
    auto &s=*static_cast<Events*>(priv);
    std::lock_guard<std::mutex> guard(s.lock);
    std::fprintf(stderr,"event=%u a=%#x b=%#x\n",unsigned(e),a,b);
    if(e==OMX_EventCmdComplete && a==OMX_CommandStateSet)s.state=static_cast<OMX_STATETYPE>(b);
    if(e==OMX_EventCmdComplete && a==OMX_CommandPortDisable && b==1)s.disabled=true;
    if(e==OMX_EventCmdComplete && a==OMX_CommandPortEnable && b==1)s.enabled=true;
    if(e==OMX_EventPortSettingsChanged)++s.changes;
    if(e==OMX_EventError)s.error=static_cast<OMX_ERRORTYPE>(a);
    s.ready.notify_all();return OMX_ErrorNone;
}
static OMX_ERRORTYPE empty(OMX_HANDLETYPE,OMX_PTR priv,OMX_BUFFERHEADERTYPE* b){
    auto &s=*static_cast<Events*>(priv);std::lock_guard<std::mutex> guard(s.lock);++s.returned;s.free_in.push_back(b);s.ready.notify_all();return OMX_ErrorNone;
}
static OMX_ERRORTYPE filled(OMX_HANDLETYPE,OMX_PTR priv,OMX_BUFFERHEADERTYPE* b){
    auto &s=*static_cast<Events*>(priv);std::lock_guard<std::mutex> guard(s.lock);
    if (b->nOffset>b->nAllocLen || b->nFilledLen>b->nAllocLen-b->nOffset) s.bad_size=true;
    else if (b->nFilledLen) {
        std::fprintf(stderr,"picture %u bytes=%u pts=%lld flags=%#x\n",s.count,b->nFilledLen,(long long)b->nTimeStamp,b->nFlags);
        if (!s.native && (!s.raw || fwrite(b->pBuffer+b->nOffset,1,b->nFilledLen,s.raw)!=b->nFilledLen)) s.bad_size=true;
        // Report only geometry-shaped words inside the returned payload.
        // The values are hypotheses until the SDK call-site trace corroborates them.
        if (s.native && s.count == 0 && b->pBuffer && (b->nFlags & 0x10000000)) {
            const auto *payload = b->pBuffer + b->nOffset;
            for (size_t offset = 0; offset + 16 <= b->nFilledLen; offset += 4) {
                uint32_t dimensions[2];
                std::memcpy(dimensions, payload + offset, sizeof dimensions);
                const auto width = dimensions[0], height = dimensions[1];
                if ((width == 1280 || width == 640) && (height == 720 || height == 360)) {
                    uint64_t color;
                    std::memcpy(&color, payload + offset + 8, sizeof color);
                    std::fprintf(stderr, "GEOMETRY offset=%zu %ux%u adjacent=%#" PRIx64 "\n",
                                 offset, width, height, color);
                }
            }
        }
        ++s.count;
    }
    s.free_out.push_back(b);s.ready.notify_all();return OMX_ErrorNone;
}
template <typename T> static void init(T &s,unsigned port) {
    s={};s.nSize=sizeof(s);s.nVersion.s.nVersionMajor=1;s.nVersion.s.nVersionMinor=1;s.nPortIndex=port;
}
template <typename F> static bool wait_for(Events &s,F f) {
    std::unique_lock<std::mutex> guard(s.lock);
    s.ready.wait_for(guard,std::chrono::seconds(3),[&]{return f()||s.error!=OMX_ErrorNone;});
    return f() && !s.error;
}
#define CHECK(op) do {auto r=(op); if(r!=OMX_ErrorNone){std::fprintf(stderr,"line %d OMX %#x\n",__LINE__,unsigned(r));return 2;}}while(0)
int main(int argc,char**argv){
    if(argc<2)return 1;
    void *lib=dlopen("libnvomx.so",RTLD_NOW);if(!lib){puts(dlerror());return 1;}
    auto omxinit=(OMX_ERRORTYPE(*)())dlsym(lib,"OMX_Init");auto deinit=(OMX_ERRORTYPE(*)())dlsym(lib,"OMX_Deinit");
    auto acquire=(OMX_ERRORTYPE(*)(OMX_HANDLETYPE*,char*,void*,OMX_CALLBACKTYPE*))dlsym(lib,"OMX_GetHandle");
    auto release=(OMX_ERRORTYPE(*)(OMX_HANDLETYPE))dlsym(lib,"OMX_FreeHandle");
    if(!omxinit||!deinit||!acquire||!release)return 1;
    CHECK(omxinit()); Events s; s.native=std::getenv("QUALIFY_OMX_NATIVE")!=nullptr; OMX_CALLBACKTYPE cb={event,empty,filled};OMX_HANDLETYPE h=nullptr;
    char name[]="OMX.Nvidia.h265.decode";CHECK(acquire(&h,name,&s,&cb));auto *c=(OMX_COMPONENTTYPE*)h;
    auto getport=[&](unsigned port,OMX_PARAM_PORTDEFINITIONTYPE &q){
        init(q,port);auto rc=c->GetParameter(h,OMX_IndexParamPortDefinition,&q);
        if(!rc)std::fprintf(stderr,"port=%u enabled=%u count=%u size=%u format=%#x codec=%#x dimensions=%ux%u stride=%d slice=%u\n",
            port,unsigned(q.bEnabled),q.nBufferCountActual,q.nBufferSize,unsigned(q.format.video.eColorFormat),
            unsigned(q.format.video.eCompressionFormat),q.format.video.nFrameWidth,q.format.video.nFrameHeight,
            q.format.video.nStride,q.format.video.nSliceHeight);
        return rc;};
    OMX_PARAM_PORTDEFINITIONTYPE in,out;CHECK(getport(0,in));CHECK(getport(1,out));
    for(unsigned i=0;i<32;i++){OMX_VIDEO_PARAM_PORTFORMATTYPE q;init(q,1);q.nIndex=i;
        if(c->GetParameter(h,OMX_IndexParamVideoPortFormat,&q))break;
        std::fprintf(stderr,"output choice %u color=%#x\n",i,unsigned(q.eColorFormat));}
    // The default input buffer is for the pre-stream 176x144 port.
    in.nBufferSize = 512 * 1024;
    CHECK(c->SetParameter(h, OMX_IndexParamPortDefinition, &in));
    CHECK(getport(0, in));
    CHECK(c->SendCommand(h,OMX_CommandPortDisable,1,nullptr));
    if(!wait_for(s,[&]{return s.disabled;}))return 3;
    CHECK(c->SendCommand(h,OMX_CommandStateSet,OMX_StateIdle,nullptr));
    if(!in.nBufferCountActual || in.nBufferCountActual>64 || !in.nBufferSize || in.nBufferSize>32*1024*1024)return 4;
    std::vector<OMX_BUFFERHEADERTYPE*> buffers(in.nBufferCountActual);
    for(auto &b:buffers)CHECK(c->AllocateBuffer(h,&b,0,nullptr,in.nBufferSize));
    if(!wait_for(s,[&]{return s.state==OMX_StateIdle;}))return 5;
    CHECK(c->SendCommand(h,OMX_CommandStateSet,OMX_StateExecuting,nullptr));
    if(!wait_for(s,[&]{return s.state==OMX_StateExecuting;}))return 6;
    unsigned submitted=0;
    for(int i=1;i<argc && submitted<buffers.size();i++){
        std::ifstream f(argv[i],std::ios::binary);
        std::vector<char> data((std::istreambuf_iterator<char>(f)),{});
        auto *b=buffers[submitted];if(data.empty() || data.size()>b->nAllocLen)return 7;
        std::memcpy(b->pBuffer,data.data(),data.size());b->nOffset=0;b->nFilledLen=data.size();
        b->nFlags=OMX_BUFFERFLAG_ENDOFFRAME;b->nTimeStamp=41667*(i-1);
        CHECK(c->EmptyThisBuffer(h,b));++submitted;
    }
    bool changed=wait_for(s,[&]{return s.changes>0;});
    CHECK(getport(1,out));
    std::fprintf(stderr,"settings-change=%d submitted=%u\n",changed,submitted);
    if (!changed || !out.nBufferCountActual || out.nBufferCountActual>64 || !out.nBufferSize || out.nBufferSize>32*1024*1024) return 11;
    if (s.native) {
        // NVIDIA gst-omx uses this SetParameter on the disabled output port.
        struct NativeBufferMode { OMX_U32 nSize; OMX_VERSIONTYPE nVersion; OMX_U32 nPortIndex; OMX_BOOL bUseNvBuffer; } mode;
        init(mode,1);mode.bUseNvBuffer=OMX_TRUE;
        OMX_INDEXTYPE ext;
        char key[]="OMX.Nvidia.index.config.usenvbuffer";
        CHECK(c->GetExtensionIndex(h,key,&ext));
        CHECK(c->SetParameter(h,ext,&mode));
        CHECK(getport(1,out));
    } else {
        s.raw=fopen("/result/frames.yuv","wb");if(!s.raw)return 12;
    }
    CHECK(c->SendCommand(h,OMX_CommandPortEnable,1,nullptr));
    std::vector<OMX_BUFFERHEADERTYPE*> outputs(out.nBufferCountActual);
    for(auto &b:outputs)CHECK(c->AllocateBuffer(h,&b,1,nullptr,out.nBufferSize));
    if(!wait_for(s,[&]{return s.enabled;}))return 13;
    for(auto b:outputs){b->nFilledLen=0;CHECK(c->FillThisBuffer(h,b));}
    for(int i=submitted+1; i<=argc; ++i){
        if(!wait_for(s,[&]{return !s.free_in.empty();}))return 14;
        OMX_BUFFERHEADERTYPE* b;
        {std::lock_guard<std::mutex> guard(s.lock);b=s.free_in.front();s.free_in.pop_front();}
        b->nOffset=0;b->nTimeStamp=41667*(i-1);
        if(i==argc){b->nFilledLen=0;b->nFlags=OMX_BUFFERFLAG_EOS;}
        else {
            std::ifstream f(argv[i],std::ios::binary);std::vector<char> data((std::istreambuf_iterator<char>(f)),{});
            if(data.empty()||data.size()>b->nAllocLen)return 15;
            std::memcpy(b->pBuffer,data.data(),data.size());b->nFilledLen=data.size();b->nFlags=OMX_BUFFERFLAG_ENDOFFRAME;
        }
        CHECK(c->EmptyThisBuffer(h,b));
    }
    for(unsigned step=0;step<48;++step){
        if(!wait_for(s,[&]{return s.bad_size||!s.free_out.empty();}))break;
        OMX_BUFFERHEADERTYPE* b;
        {std::lock_guard<std::mutex> guard(s.lock);if(s.bad_size)return 16;b=s.free_out.front();s.free_out.pop_front();}
        if(b->nFlags&OMX_BUFFERFLAG_EOS)break;
        b->nFilledLen=0;b->nOffset=0;b->nFlags=0;CHECK(c->FillThisBuffer(h,b));
    }
    CHECK(c->SendCommand(h,OMX_CommandStateSet,OMX_StateIdle,nullptr));
    if(!wait_for(s,[&]{return s.state==OMX_StateIdle;}))return 8;
    CHECK(c->SendCommand(h,OMX_CommandStateSet,OMX_StateLoaded,nullptr));
    for(auto b:buffers)CHECK(c->FreeBuffer(h,0,b));
    for(auto b:outputs)CHECK(c->FreeBuffer(h,1,b));
    if(!wait_for(s,[&]{return s.state==OMX_StateLoaded;}))return 9;
    CHECK(release(h));CHECK(deinit());std::fprintf(stderr,"output items=%u native=%d\n",s.count,s.native);return (s.raw && fclose(s.raw)) || s.bad_size || s.count!=12;
}
