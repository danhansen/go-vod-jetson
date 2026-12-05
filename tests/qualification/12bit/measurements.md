# Native 12-bit capture on Xavier NX

The R36.5.2 NVIDIA GStreamer decoder negotiated I420_12LE in NVMM. Its actual surface was semiplanar NV12_12LE, 1280×720 luma at two bytes per pixel and 640×360 interleaved chroma at four bytes per pair. Both plane pitches were 2560, although the V4L2 capture G_FMT described a luma stride of 1280. The working driver-owned capture queue used MMAP, ten slots, and EXPBUF plane zero once per slot. It queued all ten slots before STREAMON.

The appsink probe uses NvBufSurface2Raw on the decoder-owned surface before conversion. Each 12-frame stream contained 16,588,800 samples. All luma, Cb and Cr samples matched an independent software decoder exactly for both HEVC Main 12 and VP9 Profile 2 12-bit. The low four padding bits were zero. The candidate FFmpeg and libnvmpi path with explicit P012 output produced the identical byte stream in both cases.

The qualification GStreamer image uses matching nvidia-l4t-gstreamer, the Ubuntu GStreamer tools and kmod. The plugin tests for a loaded nvgpu module using lsmod. Its helper libraries must be on LD_LIBRARY_PATH (/usr/lib/aarch64-linux-gnu/nvidia and /opt/jetson/lib). The pipeline uses filesrc, matroskademux, h265parse or vp9parse, nvv4l2decoder, and the appsink in read.c. Use verify.py with the original Matroska fixture and raw output on a host with software decoding available.

This result covers 4:2:0. It does not qualify 12-bit 4:4:4, other dimensions, HDR tone mapping, or color matrices.

## HEVC 12-bit 4:4:4 delivery

The same GStreamer decoder rejected this stream while acquiring the capture format, before preroll, reporting an unsupported four-character code. An independent MMAPI trace recorded numeric format zero and zero capture planes. Neither decoder has a valid hardware surface to export on this BSP.

With the unmodified 12-frame Matroska input served over an isolated HTTP origin, the candidate Go-VOD media endpoint automatically selected software HEVC decode and Jetson hardware H.264 encode. The request for 480p.mp4 returned HTTP 200 and 192,247 bytes. An independent software decoder read all 12 H.264 Main frames at 854×480, yuv420p. This verifies delivery through the normal fallback without a hardware-format override.

For FD output the adversarial test held one picture from each resolution through close. Three 640×360 to 320×240 continuous changes and three flush-and-resize runs each returned all 16 pictures, byte-exact to software, with 27 warm process FDs after final release. The MMAPI ownership observer found the original 13 capture exports still live after STREAMOFF and already closed when REQBUFS(MMAP,0) returned. Libnvmpi releases its imported allocations separately from those NVIDIA-owned exports. A source surface can have a visible height of 360 even when capture G_FMT reports a padded coded height of 368.

### Where 12-bit 4:4:4 stops

NVIDIA's R36.5.2 libtegrav4l2 resolution-change log recognizes the 1280×720 12-bit 4:4:4 fixture, requests nine surfaces, and reports internal color-format value 8 and semiplanar storage. The same fields appear for 10-bit 4:4:4. For 12-bit 4:2:0 the internal value is 5 and the library reports P012M on G_FMT. For 12-bit 4:4:4 G_FMT returns success with zero FourCC and zero planes. An internal sequence description alone does not prove any decoded picture was written. Repeating VPS/SPS/PPS at each IDR with Annex B access-unit alignment produced the same rejection. A second control with BT.2020/PQ metadata and verified in-band parameter sets also failed at capture-format acquisition.

The Xavier NX silicon data sheet lists HEVC Main 444 12 in Table 2-7. NVIDIA's DeepStream 6.3 release notes for the Xavier-era JetPack 5.1.2 stack explicitly list 8-bit YUV444 decode on Jetson and 10/12-bit YUV444 on x86. This describes the published software interface. It does not settle what the decoder firmware can produce through a different interface. The published open Tegra FFmpeg backend proposed in May 2024 also expressly omitted 12-bit HEVC. The nearest Jetson forum NV24 workaround concerns a different packing/bit-depth case.

[NVIDIA Xavier NX data sheet](https://makerselectronics.com/wp-content/uploads/2023/04/Jetson-Xavier-NX-Series-Modules-DS-10184-001_v1.9.pdf#page=22) · [DeepStream 6.3 release notes](https://docs.nvidia.com/metropolis/deepstream/DeepStream_6.3_Release_Notes.pdf#page=3) · [NVIDIA forum discussion of NV24](https://forums.developer.nvidia.com/t/is-h265-encoding-via-01-video-encode-really-lossless/261860) · [FFmpeg Tegra backend submission](https://ffmpeg.org/pipermail/ffmpeg-devel/2024-May/328549.html)
