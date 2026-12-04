On a Go machine compile the standalone test with `CGO_ENABLED=0 GOOS=linux GOARCH=arm64 go test -c -o check-hls recipe/smoke_test.go`. Generate two ten-second fixtures using an FFmpeg build with libx265:

```sh
ffmpeg -f lavfi -i testsrc2=size=1280x720:rate=24 -f lavfi -i sine=f=997:r=48000 -t 10 -c:v libx265 -pix_fmt yuv420p -c:a aac -ac 2 -movflags +faststart sdr.mp4
ffmpeg -f lavfi -i testsrc2=size=1280x720:rate=24 -f lavfi -i sine=f=997:r=48000 -t 10 -c:v libx265 -pix_fmt yuv420p10le -x265-params colorprim=bt2020:transfer=smpte2084:colormatrix=bt2020nc -color_primaries bt2020 -color_trc smpte2084 -colorspace bt2020nc -c:a aac -ac 2 -movflags +faststart hdr.mp4
```

On the Xavier, configure absolute paths in `CHECK`, `SDR_CLIP`, `HDR_CLIP`, and a private disk-backed `STATE_DIR`. Run `hardware/verify-release` from a trusted local checkout under a user timer. It requires authenticated GitHub CLI access to read artifacts and dispatch the publication workflow, plus Podman, GNU Make, flock, GNU tar and jq. The timer needs no inbound network access. The tests run in a disposable offline container with the board's video devices and synthetic fixtures. The local user must have device access. Each completed dispatch leaves its digests and the hardware test logs in the state directory. Check the publish workflow for the release result. To retry publication after a registry error, dispatch the workflow again with the verified run ID and archive SHA from that record.
