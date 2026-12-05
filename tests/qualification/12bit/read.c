#include <gst/app/gstappsink.h>
#include "nvbufsurface.h"
#include <stdio.h>
#include <stdlib.h>

static gboolean dump(GstBuffer *buffer, FILE *file, unsigned frame) {
    GstMapInfo map = GST_MAP_INFO_INIT;
    if (!gst_buffer_map(buffer,&map,GST_MAP_READ)) return FALSE;
    gboolean ok = FALSE;
    if (map.size < sizeof(NvBufSurface)) goto end;
    NvBufSurface *surf=(NvBufSurface *)map.data;
    if (!surf->surfaceList || surf->batchSize != 1 || surf->memType != NVBUF_MEM_SURFACE_ARRAY) goto end;
    NvBufSurfaceParams *s=surf->surfaceList;
    NvBufSurfacePlaneParams *p=&s->planeParams;
    if (!frame) fprintf(stderr,"format=%d layout=%d planes=%u visible=%ux%u\n",s->colorFormat,s->layout,p->num_planes,s->width,s->height);
    if(p->num_planes!=2 || s->width!=1280 || s->height!=720) goto end;
    for (unsigned i=0;i<2;i++) {
        if (!frame) fprintf(stderr,"plane %u: %ux%u bpp=%u pitch=%u bytes=%u\n",i,p->width[i],p->height[i],p->bytesPerPix[i],p->pitch[i],p->psize[i]);
        unsigned w=1280/(i+1),h=720/(i+1),bpp=2*(i+1);
        if(p->width[i]<w || p->height[i]<h || p->bytesPerPix[i]!=bpp || p->pitch[i]<w*bpp || p->psize[i] < (h-1)*p->pitch[i]+w*bpp || p->psize[i]>64*1024*1024) goto end;
        unsigned char *raw=g_malloc0(p->psize[i]);
        gboolean written=NvBufSurface2Raw(surf,0,i,w,h,raw)==0 && fwrite(raw,(size_t)w*bpp,h,file)==h;
        g_free(raw);
        if(!written) goto end;
    }
    ok=TRUE;
end:
    gst_buffer_unmap(buffer,&map);
    return ok;
}
int main(int argc,char **argv) {
    if(argc!=4) return 1;
    gst_init(&argc,&argv);
    GError *err=NULL;
    gchar *spec=g_strdup_printf("filesrc location=\"%s\" ! matroskademux ! %s ! nvv4l2decoder ! appsink name=out sync=false max-buffers=2",argv[1],argv[2]);
    GstElement *pipe=gst_parse_launch(spec,&err);
    g_free(spec);
    if(err || !pipe) return 2;
    GstAppSink *sink=GST_APP_SINK(gst_bin_get_by_name(GST_BIN(pipe),"out"));
    FILE *f=fopen(argv[3],"wb"); unsigned frames=0;
    if(!f || gst_element_set_state(pipe,GST_STATE_PLAYING)==GST_STATE_CHANGE_FAILURE) return 3;
    for(;;) {
        GstSample *sample=gst_app_sink_try_pull_sample(sink,5*GST_SECOND);
        if(!sample) break;
        gboolean ok=dump(gst_sample_get_buffer(sample),f,frames);
        gst_sample_unref(sample);
        if(!ok) break;
        frames++;
    }
    gboolean eos=gst_app_sink_is_eos(sink);
    gst_element_set_state(pipe,GST_STATE_NULL);
    gst_object_unref(sink); gst_object_unref(pipe);
    fprintf(stderr,"samples=%u eos=%d\n",frames,eos);
    return fclose(f) || frames!=12 || !eos;
}
