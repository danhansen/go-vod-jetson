#define _GNU_SOURCE
#include <dlfcn.h>
#include <sys/stat.h>
#include <linux/videodev2.h>
#include <stdio.h>
#include <errno.h>
#include <stdarg.h>
#include <pthread.h>
#include <unistd.h>
struct tracked {int fd,used;struct stat id;};
static struct tracked saved[64];
static int (*next)(int,unsigned long,...);
static pthread_once_t init_once=PTHREAD_ONCE_INIT;
static void init(void){void *lib=dlopen("libv4l2.so.0",RTLD_NOW|RTLD_NOLOAD);if(lib)next=dlsym(lib,"v4l2_ioctl");if(!next)_exit(125);}
static void report(const char *where){int live=0,gone=0,reused=0;for(unsigned i=0;i<64;i++)if(saved[i].used){struct stat now;if(fstat(saved[i].fd,&now))gone++;else if(now.st_dev!=saved[i].id.st_dev||now.st_ino!=saved[i].id.st_ino)reused++;else live++;}fprintf(stderr,"%s live=%d gone=%d reused=%d\n",where,live,gone,reused);}
int v4l2_ioctl(int fd,unsigned long op,...){
 int orig=errno;pthread_once(&init_once,init);va_list ap;va_start(ap,op);void *arg=va_arg(ap,void*);va_end(ap);
 int capoff=op==VIDIOC_STREAMOFF && *(enum v4l2_buf_type*)arg==V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE;
 int release=op==VIDIOC_REQBUFS && ((struct v4l2_requestbuffers*)arg)->type==V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE && ((struct v4l2_requestbuffers*)arg)->count==0;
 if(capoff)report("before STREAMOFF");if(release)report("before REQBUFS(0)");errno=orig;
 int rc=next(fd,op,arg),err=errno;
 if(op==VIDIOC_EXPBUF && rc==0){struct v4l2_exportbuffer *b=arg;if(b->type==V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE && b->index<64){saved[b->index].used=1;saved[b->index].fd=b->fd;fstat(b->fd,&saved[b->index].id);}}
 if(capoff)report("after STREAMOFF");if(release){report("after REQBUFS(0)");for(unsigned i=0;i<64;i++)saved[i].used=0;}
 errno=err;return rc;
}
