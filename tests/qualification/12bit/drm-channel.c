#include <drm/tegra_drm.h>
#include <fcntl.h>
#include <stdio.h>
#include <sys/ioctl.h>
#include <unistd.h>

int main(int argc, char **argv)
{
    const char *node = argc > 1 ? argv[1] : "/dev/dri/renderD128";
    int fd = open(node, O_RDWR | O_CLOEXEC);
    if (fd < 0) {
        perror(node);
        return 1;
    }
    /* HOST1X_CLASS_NVDEC and HOST1X_CLASS_NVDEC1 from linux/host1x.h. */
    const unsigned classes[] = {0xf0, 0xf5};
    int failed = 0;
    for (unsigned i = 0; i < sizeof(classes) / sizeof(classes[0]); i++) {
        struct drm_tegra_channel_open channel = {.host1x_class = classes[i]};
        if (ioctl(fd, DRM_IOCTL_TEGRA_CHANNEL_OPEN, &channel) < 0) {
            fprintf(stderr, "class %#x: ", classes[i]);
            perror("DRM_IOCTL_TEGRA_CHANNEL_OPEN");
            failed = 1;
            continue;
        }
        printf("class %#x: engine version %#x, channel capabilities %#x\n",
               classes[i], channel.version, channel.capabilities);
        struct drm_tegra_channel_close request = {.context = channel.context};
        if (ioctl(fd, DRM_IOCTL_TEGRA_CHANNEL_CLOSE, &request) < 0) {
            perror("DRM_IOCTL_TEGRA_CHANNEL_CLOSE");
            failed = 1;
        }
    }
    close(fd);
    return failed;
}
