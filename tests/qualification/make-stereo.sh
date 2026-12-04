#!/usr/bin/env bash
# Run on the CPU encoding host from the fixture workspace.
set -euo pipefail
: "${JM:?Set JM to the JM 19.0 bin directory}"
: "${X265_MV:?Set X265_MV to the multiview-enabled x265 CLI}"
mkdir -p stereo inputs refs
cd stereo
ffmpeg -nostdin -y -v error -i ../src/source.mp4 -an -pix_fmt yuv420p -f rawvideo left.yuv
ffmpeg -nostdin -y -v error -i ../src/source.mp4 -an -vf hflip -pix_fmt yuv420p -f rawvideo right.yuv
printf '%s\n' '--num-views 2' '--format 0' '--input left.yuv' '--input right.yuv' > mv.cfg
"$X265_MV" --input-res 1280x720 --fps 24 --frames 12 --preset ultrafast --pools 2 --frame-threads 1 --crf 20 --multiview-config mv.cfg -o ../inputs/mv-hevc.hevc
ffmpeg -nostdin -y -v error -i ../inputs/mv-hevc.hevc -map 0:v:0:vidx:0 -fps_mode passthrough -pix_fmt yuv420p -f rawvideo ../refs/mv-hevc-left.yuv -map 0:v:0:vidx:1 -fps_mode passthrough -pix_fmt yuv420p -f rawvideo ../refs/mv-hevc-right.yuv
sed 's/sample_right_320x240.yuv/right.yuv/' "$JM/encoder_view1.cfg" > view1.cfg
"$JM/lencod.exe" -d "$JM/encoder_stereo.cfg" -p InputFile=left.yuv -p View1ConfigFile=view1.cfg -p SourceWidth=1280 -p SourceHeight=720 -p FrameRate=24 -p FramesToBeEncoded=12 -p NumberBFrames=0 -p FrameSkip=0 -p SearchRange=8 -p Transform8x8Mode=0 -p OutputFile=../inputs/mvc.h264
"$JM/ldecod.exe" -d "$JM/decoder_stereo.cfg" -p InputFile=../inputs/mvc.h264 -p OutputFile=decoded-mvc.yuv
cmp test_rec.yuv decoded-mvc_ViewId0000.yuv
cmp test_rec2.yuv decoded-mvc_ViewId0001.yuv
