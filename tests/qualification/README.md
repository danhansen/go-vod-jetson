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
