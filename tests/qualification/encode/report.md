# Xavier NX hardware encode survey

**Result.** The Xavier NX produced independently decodable AVC, HEVC Main/Main 10, VP9 Profile 0, and baseline JPEG/MJPEG. Go-vod's current FFmpeg wrapper exposes a narrower set. In particular, the silicon and libnvmpi can encode HEVC Main 10, while the tested FFmpeg adapter accepts only 8-bit CPU input for HEVC. All successful cases yielded twelve software-decodable frames in source order.

## Results for a 1280×720 clip

| Codec and requested mode | Independent bitstream result | Integration tested |
| --- | --- | --- |
| AVC Baseline, Main, High, 8-bit 4:2:0 | Baseline requested → Constrained Baseline; Main and High signaled as requested. | FFmpeg nvmpi and SDK |
| AVC Constrained High | High profile ID 100 with constraint flags 4 and 5 set; ordinary High clears those flags. | SDK |
| AVC lossless 4:4:4 | High 4:4:4 Intra, profile ID 244, transform bypass enabled. Every Y/U/V sample matched the NV24 source exactly across all 12 frames. | SDK, semiplanar NV24 input |
| HEVC Main, 8-bit 4:2:0 | Main, yuv420p. Both planar and NV12 input succeeded through the FFmpeg wrapper. | FFmpeg nvmpi and SDK |
| HEVC Main 10, 10-bit 4:2:0 | Main 10, yuv420p10le from P010. With the current FFmpeg wrapper, strictly requiring P010 failed; allowing automatic negotiation converted the same input to 8-bit Main. | SDK and direct libnvmpi C API |
| HEVC 4:4:4 8-bit / 10-bit | HEVC Range Extensions, yuv444p / yuv444p10le. Both decoded in order at the requested chroma layout and bit depth. | SDK using chroma format IDC 3, NV24 / MSB-aligned 10-bit semiplanar input |
| VP9 | Profile 0, 8-bit 4:2:0. SDK output was native IVF with time base 1/24 and timestamps 0–11. | SDK; the libnvmpi build table declares VP9 encode unsupported |
| JPEG / MJPEG | Baseline JPEG, 8-bit 4:2:0. Independently decoded all twelve images as an MJPEG sequence. Buffer, I420 DMA-surface and NV12 DMA-surface pathways all worked. The sample takes a planar I420 file and does the DMA conversion internally. | SDK NVJPG sample; the go-vod FFmpeg image inspected does not include mjpeg_nvmpi |
| AV1, VP8, MPEG-1/2/4 Part 2, VC-1 | No Xavier NX hardware encode pass claimed. The Xavier NX hardware inventory lists AVC, HEVC and VP9 plus the dedicated JPEG engine. Decoder support does not imply encoder support. | Outside the board's documented encode inventory |

### Picture checks

Each encoded stream was inspected with software FFprobe and decoded with software FFmpeg on bunnybox. We compared the result with the exact raw input in a matching chroma format, depth and range; a subsampled luma comparison checked source frame ordering. AVC constraints were also inspected in the SPS. For the lossless case, a separate check compared all decoded planes against the deinterleaved NV24 source.

For this clip at a requested 4 Mb/s, luma PSNR was approximately 52–53 dB for the ordinary AVC cases, 52–53 dB for HEVC Main, 52 dB for HEVC Main 10, 49 dB for HEVC 4:4:4 and 47 dB for VP9. These are single-clip fidelity checks, not codec efficiency rankings. JPEG quality 90 produced 50.87 dB luma PSNR with full-range source samples. Feeding limited-range codes as if they were full-range gave ~29.89 dB. NVJPG runtime-active time advanced in the batch tests.

### Scope and reproduction

The common source was twelve 720p frames at 24 fps (SHA-256 ef1c2060dfb23985a62570776b70b17c3faccc95020b9697257e4ebba6901996), the same input as the decode survey. All programs used CPU-generated raw inputs so a decoder fault could not confound the encoder tests. We tested the forked Jetson libnvmpi runtime and JetPack 6.2.3 / L4T 36.5.2 multimedia sample on the physical Xavier NX. Outputs and logs reside under the persistent encode qualification workspace. FFmpeg and the SDK were tested separately, with the same library available to each. The FFmpeg test binary came from the local candidate image; the live sidecar was inspected separately for its advertised encoders.

The SDK VP9 test also recorded capture-buffer payload sizes for verification. An extra test explicitly selected NV12 input for VP9 in the SDK sample; see the measurements for the result. Unlike a timing benchmark, validation included launch and setup overhead. AVC/HEVC elementary stream frame cadence is not independently certified by these checks. The 10-bit 4:4:4 source was derived from an 8-bit clip and had zero low two bits; the 10-bit output was verified by signaling and decode, not by a native-10-bit lossless preservation test. No 4K throughput, concurrent-session ceiling, browser playback, audio, HDR metadata, or end-to-end go-vod output selection was qualified by this survey.

[NVIDIA Xavier NX hardware data sheet v1.9, table 2-8](https://makerselectronics.com/wp-content/uploads/2023/04/Jetson-Xavier-NX-Series-Modules-DS-10184-001_v1.9.pdf#page=23) · [NVIDIA Xavier NX software features](https://docs.nvidia.com/jetson/archives/r35.7.0/DeveloperGuide/SO/JetsonXavierNxSeries.html) · [Per-case bitstream metadata, sizes and fidelity measurements](measurements.json)

## HEVC Main10 adapter retest on Xavier NX

With the recipe's P010 adapter patch, strict P010 elementary-stream encoding, automatic P010 selection, and MP4 global-header encoding all yielded 12 Main10 frames through independent software decoding. Eight-bit HEVC Main and H.264 High MP4 controls retained their expected profiles. Both H.264 with strict P010 and HEVC Main10 with strict 8-bit NV12 returned errors. The software verifier on bunnybox decoded the 30 Mbps, 1280×720 P010 precision plate encoded by the Xavier. All 1,800 luma tile centers in its first frame matched exactly, covering all 877 limited-range 10-bit codes. The supported 10-bit input is CPU P010. DMA-BUF input uses the NV12 path.
