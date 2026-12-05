# Same-source Xavier NX qualification

The [report](report.md) records results and coverage gaps from the diagnostic ARM64 build. [NVIDIA inventory](coverage.md) identifies the hardware and software references. All raw input, output and logs from this run are retained on persistent SSD storage; the repository contains the recipes, measurements and asset hashes.

## Results after decoder and encoder fixes

| Path | Xavier result |
| --- | --- |
| HEVC Main10 encode | CPU P010 through FFmpeg produces Main10 elementary streams and MP4. Independent software decoding recovered all 877 luma levels of the precision plate. See [encoder measurements](encode/report.md). |
| HEVC and VP9 12-bit 4:2:0 decode | Native P012 matches the software reference at every sample. Exported frames remain valid across resize, flush and close. Go-VOD requests native depth when probing and transcoding. See [12-bit measurements](12bit/measurements.md). |
| HEVC 12-bit 4:4:4 decode | NVIDIA's capture API returns no usable format. Go-VOD successfully delivers a software-decoded, hardware-encoded H.264 MP4. |
| Baseline vertical 4:2:2 JPEG and MJPEG | The qualified 1280×720 pictures use the still engine. Each picture is independently decoded, and abbreviated streams retain their coding tables. See the [JPEG tests and remaining restrictions](jpeg/README.md). |
| AVC MVC | Hardware outputs the verified base view. Explicit requests for other views fail cleanly. The separate JM reference decoder can decode both eyes. |
| Multiview HEVC | Hardware outputs the verified base view. FFmpeg's native HEVC decoder can extract the right view or both views. The [view-selection measurements](stereo/routing-results.txt) cover elementary streams and a valid single-track MP4. |

The original inventory and failure audit document the earlier revisions. A valid single-track multiview MP4 must retain both layers' parameter sets and reordered packet timestamps. The tested Go-VOD endpoint serves a single video view.

On the encoding host, place the common source in `src/source.mp4` under the workspace, matching the sample dimensions and count in the report. Use FFmpeg with libx264, libx265 and libvpx compiled for the needed depths. Set `CJPEG` to the libjpeg-turbo cjpeg binary. With Python 3, run `generate.py` from the workspace; it creates `inputs/`, `refs/` and `manifest.json`. Stereo assets separately use the JM 19 encoder/decoder and an x265 CLI built with ENABLE_MULTIVIEW=ON. The exact JM mirror revision is 9a95402307aa454fd2381ae3016e03d0887fa2a4. Apply jm-mvc-sps.patch before building that mirror. Set JM and X265_MV as described in make-stereo.sh. The second view is a horizontal mirror of the first.

Copy inputs and manifest to the board, create an empty results directory and set TEST_FFMPEG to the native qualification FFmpeg executable, NVMPI_LIB_DIR to the built library directory, and TEST_IMAGE to the matching JetPack userspace container. Run qualify.py on the board. Each case records the selected decoder, return code, raw pixels and kernel log interval. The runner stops if the kernel reports a device fault. Copy results back to the encoding workspace and run compare.py with NumPy. Additional multiview, JPEG range, and legacy tag tests are described in the report; compare-extra.py expects the diagnostic paths used in that run.

## Packaged image verification

The pinned ARM64 image built on bunnybox was loaded by image ID on the Xavier NX. The tested configuration ID was e407114a0a17e0a2a3e786c31569ceab79b1601e29dcd6a368078248443be064. A clean rebuild of the Go-VOD payload from a385582e6f866f48e18d1d2d0ebdd31f26d62601 matched the packaged build input byte-for-byte. The merged libnvmpi at 7c8c3fc84920576d6f6b11b2a3e98940e2d62cbb passed all 16 test groups.

To repeat the image checks, build the smoke client from this checkout with `CGO_ENABLED=0 GOOS=linux GOARCH=arm64 go test -c recipe/smoke_test.go -o image-smoke`. Place the validated single-track multiview MP4 from stereo/wrap-hevc.py alongside the elementary inputs as mv-hevc-valid.mp4. Run `python3 tests/qualification/verify_image.py IMAGE INPUTS OUTPUT ./image-smoke` on the Xavier with Python 3.11 or later and a private disk-backed output directory.

The installed FFmpeg matched the full native HEVC and VP9 12-bit frame hashes and the JPEG horizontal/vertical reference hashes. MVC base and native MV-HEVC right matched their independent references, including MV-HEVC hardware base and software left/right in MP4. Explicit unsupported secondary hardware selection returned an error with an empty output. The packaged Main10 encoder produced 12 MP4 frames, 877 distinct luma levels and 1,800 exact sample centers. Go-VOD served all three 12-bit inputs over HTTP. Both 4:2:0 cases selected hardware decode/encode with P012 decoder output. The 4:4:4 case selected software decode and hardware encode. The harness checked the actual serving command and independently decoded all 12 H.264 frames at 854×480 for each response. Both regular SDR and HDR HLS seek smoke tests also passed.
