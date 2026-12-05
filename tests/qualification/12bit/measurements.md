# Native 12-bit capture on Xavier NX

The R36.5.2 NVIDIA GStreamer decoder negotiated I420_12LE in NVMM. Its actual surface was semiplanar NV12_12LE, 1280×720 luma at two bytes per pixel and 640×360 interleaved chroma at four bytes per pair. Both plane pitches were 2560, although the V4L2 capture G_FMT described a luma stride of 1280. The working driver-owned capture queue used MMAP, ten slots, and EXPBUF plane zero once per slot. It queued all ten slots before STREAMON.

The appsink probe uses NvBufSurface2Raw on the decoder-owned surface before conversion. Each 12-frame stream contained 16,588,800 samples. All luma, Cb and Cr samples matched an independent software decoder exactly for both HEVC Main 12 and VP9 Profile 2 12-bit. The low four padding bits were zero. The candidate FFmpeg and libnvmpi path with explicit P012 output produced the identical byte stream in both cases.

The qualification GStreamer image uses matching nvidia-l4t-gstreamer, the Ubuntu GStreamer tools and kmod. The plugin tests for a loaded nvgpu module using lsmod. Its helper libraries must be on LD_LIBRARY_PATH (/usr/lib/aarch64-linux-gnu/nvidia and /opt/jetson/lib). The pipeline uses filesrc, matroskademux, h265parse or vp9parse, nvv4l2decoder, and the appsink in read.c. Use verify.py with the original Matroska fixture and raw output on a host with software decoding available.

This result covers 4:2:0. It does not qualify 12-bit 4:4:4, other dimensions, HDR tone mapping, or color matrices.

## HEVC 12-bit 4:4:4 delivery

The same GStreamer decoder rejected this stream while acquiring the capture format, before preroll, reporting an unsupported four-character code. An independent MMAPI trace recorded numeric format zero and zero capture planes. Neither decoder has a valid hardware surface to export on this BSP.

With the unmodified 12-frame Matroska input served over an isolated HTTP origin, the candidate Go-VOD media endpoint automatically selected software HEVC decode and Jetson hardware H.264 encode. The request for 480p.mp4 returned HTTP 200 and 192,247 bytes. An independent software decoder read all 12 H.264 Main frames at 854×480, yuv420p. This verifies delivery through the normal fallback without a hardware-format override.

For FD output the adversarial test held one picture from each resolution through close. Three 640×360 to 320×240 continuous changes and three flush-and-resize runs each returned all 16 pictures, byte-exact to software, with 27 warm process FDs after final release. The MMAPI ownership observer found the original 13 capture exports still live after STREAMOFF and already closed when REQBUFS(MMAP,0) returned. Libnvmpi releases its imported allocations separately from those NVIDIA-owned exports. A source surface can have a visible height of 360 even when capture G_FMT reports a padded coded height of 368.
