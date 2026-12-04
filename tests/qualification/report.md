# Xavier NX decoder qualification

Tested on raptorbox with the diagnostic libnvmpi capture and error-handling changes, L4T 36.5.2 userspace and a qualification FFmpeg 9.0.2 build. The deployed go-vod image has a smaller decoder list. These are server-side decoder tests. Client Safari, Android and desktop browser players were outside this run.

The initial run is summarized below. The mobile-focused follow-up is reported separately.

The common source is 12 moving frames at 1280×720 and 24 fps, SHA-256 `ef1c2060dfb23985a62570776b70b17c3faccc95020b9697257e4ca8cd23de42`. Encoders ran on bunnybox. FFprobe verified each emitted profile and picture count. For each bitstream we compared the forced nvmpi decoder output to a software decode of that same encode, checking frame count, order by closest reference luma, and Y/U/V errors. For a non-exact match the diagnostic tolerance is worst single-frame mean absolute error of 1 luma and 2 chroma code values normalized to 8-bit. This measures one clip and configuration; it is not profile or throughput certification.

## Final common-format candidate

The combined candidate includes the libnvmpi full-range JPEG allocation and VP9 capability reporting (commit d67c89c), the FFmpeg nvmpi P010 negotiation correction, and the matching go-vod source change (cbc05ab). The qualification binary enabled the respective FFmpeg hardware wrappers. Actual hardware tests here use CPU-accessible frames from those wrappers; DRM PRIME zero-copy is outside this matrix. The complete initial matrix below is retained to distinguish before and after.

| Common case | Result on the corrected candidate, 12 ordered frames per input |
| --- | --- |
| AVC Constrained Baseline/Main/High, HEVC Main/Main 10, VP8, VP9 Profile 0 **and 10-bit Profile 2** | Byte-exact against software at the tested 8- or 10-bit depth. Separate JM Baseline test also passed on the capture-fix build. |
| HEVC 4:4:4, 8/10-bit | Exact luma and within tolerance after 4:2:0 conversion; not a 4:4:4 output claim. |
| JPEG and MJPEG 4:2:0, horizontal 4:2:2, 4:4:4 and grayscale | Both still-sequence and MJPEG paths passed within tolerance under normal range negotiation. Worst frame mean luma error is under 0.004 across these cases. |
| 12-bit HEVC, 12-bit VP9 and vertical 4:2:2 JPEG/MJPEG | Remain unavailable or fail on this stack. Software fallback was not credited as hardware success. |

This is one 12-frame source. HDR/Dolby Vision rendering, live streaming, and actual client-device playback require different tests.

## Initial phone, Linux and browser media

| Compressed input | Hardware-wrapper result |
| --- | --- |
| H.264 Baseline, Constrained Baseline, Main, High (8-bit 4:2:0) | All twelve frames exact and in order. Unconstrained Baseline used JM; the FFmpeg software decode matched JM's encoder reconstruction. |
| HEVC Main 8-bit and Main 10, 4:2:0 | All twelve frames exact. Main 10 was compared at 10-bit precision. |
| HEVC 4:4:4 8- and 10-bit | Both delivered all frames in order at matching depth as 4:2:0. Luma exact; mean U/V differences of 0.52/0.92 and 0.53/0.93 after chroma conversion (8-bit-equivalent units). Full-resolution chroma output was not tested. |
| VP8 and VP9 Profile 0 (8-bit) | All twelve frames exact and in order. |
| VP9 Profile 2 (10-bit) | Forcing P010 was rejected by the FFmpeg nvmpi adapter, which restricts P010 to HEVC. The 8-bit preview delivered 12 frames with mean Y/U/V errors of 0.06/0.09/0.08. Native 10-bit output failed this qualification. |
| Baseline JPEG still sequence and MJPEG, 4:2:0, horizontal 4:2:2, 4:4:4, grayscale | All returned 12 frames. Default range handling failed our pixel criterion (mean luma error approximately 7). Treating the decoder's raw output as limited range brought worst single-frame luma MAE below 0.08 for all four still sequences, and U/V below 1.30. The default still-sequence and MJPEG outputs were byte-identical for each successful sampling case. NVJPG runtime-active time increased during the separate JPEG hardware test. |
| Vertical 4:2:2 JPEG (FFprobe yuvj440p), still sequence and MJPEG | Zero frames. NVIDIA's JPEG sample class reported that libnvjpeg did not support this format. |
| AV1 | The T194 MMAPI support table lists AV1 only for T234. No Xavier hardware pass claimed. |

## Other documented formats

| Input | Result |
| --- | --- |
| MPEG-1 | 12 frames through the MPEG-2 wrapper with the MPEG-1 bitstream; Y/U/V MAE 0.012/0.021/0.020. The diagnostic FFmpeg exposes no separate mpeg1_nvmpi decoder. |
| MPEG-2 Main; MPEG-4 Part 2 Simple and Advanced Simple | 12 frames in order, all within the tolerance. |
| DIVX-tagged SP and DX50-tagged ASP | Both AVI compatibility cases matched their corresponding tested MPEG-4 outputs byte for byte. A genuine historical DivX 4/5 encoder was unavailable. |
| VC-1 | Named in the silicon summary. A legacy OMX VC-1 component is registered, but libnvmpi exposes no VC-1 wrapper and no same-source VC-1 encoder was available. No decode pass claimed. |
| HEVC Main 12 and 4:4:4 12-bit | Both rejected cleanly at capture setup, even requesting only P010 output; zero frames. For 4:2:0 the driver reported PM12. The published API offers no 12-bit CPU output layout. |
| VP9 Profile 2 (12-bit) | Native-depth output unavailable. Both P010 and an 8-bit output attempt failed. |
| AVC MVC stereo | Independent JM decoding confirmed two 12-frame views. Hardware delivered all 24 pictures interleaved, exactly matching the two JM references. Both FFmpeg view selections returned the same interleaved stream. Per-view selection failed. |
| MV-HEVC | Independent FFmpeg software decoding produced two distinct 12-frame views. Both hardware view selections returned 12 identical left-view frames. Right view missing. |

The two stereo inputs use the original picture for the left view and its horizontal mirror for the right. Input asset hashes: AVC MVC `ad214286a1704e2ef2a12677e4472669829da63fa2fbd64e3575ae9272ec839a`; MV-HEVC `db6904602ef146dffd22dbced1e95bad774b88a04d7e3bc8a30f5e054be762dc`. The valid AVC MVC fixture was created after correcting the JM reference encoder's omission of FRExt fields in the SPS. Both its reconstructed views match JM's independently decoded files. Results of the initial invalid MVC fixture are excluded.

No case in the completed matrix logged a new SMMU context fault, VPR violation or host1x timeout. Software fallback is excluded from the hardware results. The checks do not cover every level, resolution, B-frame pattern, range, HDR transfer function or container.

[Data sheet v1.9, Table 2-7](https://makerselectronics.com/wp-content/uploads/2023/04/Jetson-Xavier-NX-Series-Modules-DS-10184-001_v1.9.pdf) · [Xavier NX multimedia features](https://docs.nvidia.com/jetson/archives/r35.7.0/DeveloperGuide/SO/JetsonXavierNxSeries.html) · [MMAPI compressed formats by SoC](https://docs.nvidia.com/jetson/archives/r35.6.0/ApiReference/group__V4L2Dec.html)
