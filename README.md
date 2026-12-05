# go-vod for Jetson

An ARM64 external video transcoder for Nextcloud Memories. The image includes go-vod 0.7.3 for Memories 11.1.4, FFmpeg 9.0.2, libnvmpi 4.10.4 and the multimedia and driver libraries needed from JetPack 6.2.3 (L4T 36.5.2). The kernel and device interfaces come from the host. Tested on a Xavier NX running a custom Tegra kernel under Fedora with rootless Podman. NVIDIA's official JetPack 6 hardware targets are Orin boards. Other boards and kernels require testing.

## Run

```sh
podman pull ghcr.io/danhansen/go-vod-jetson:latest
```

Merge [the Compose service](compose.example.yaml) into the network used by your Nextcloud installation. Set `NEXTCLOUD_DOMAIN` to its trusted HTTPS hostname. The example maps that hostname to the host gateway for a local reverse proxy. Adjust for your network. The device paths and supplementary groups shown are for rootless Podman on the tested host. Give the container user permission to open the board's device nodes. The example exposes the health endpoint only on loopback and mounts a cache volume. In Memories administration enable external transcoding and enter `go-vod:47788` as the connect address. Keep the image tag matched to your Memories version.

go-vod probes one video frame and caches the working decoder/encoder combination per source revision and rendition in the cache volume. It prefers hardware for both, then software decode, then software encode, and finally software for both.

## Build and release

On ARM64 with Go 1.27.3, Make, Podman, Git and curl, run `make test image` on disk-backed storage. Go can also be cross-compiled on x86. The tag contains the Memories version and L4T release. The [Go fork](https://github.com/danhansen/memories/tree/e7afbb40b59bf4cd2341871fdb2ddc94068cfd58/go-vod) is pinned in the Makefile. The [Containerfile](recipe/Containerfile) pins the base and FFmpeg source and patches. The [package manifest](recipe/packages.lock) pins each vendor Debian artifact by URL and digest. The image includes the libraries observed during hardware transcoding and their ELF dependencies.

Pull requests build and test on GitHub's hosted ARM64 runner. A release tag such as `v11.1.4-l4t36.5.2-r5` produces an OCI archive. The hardware verifier downloads the tagged build, tests playback on the board, then dispatches publication of that archive by SHA-256. The publisher verifies the originating workflow and tag before copying the original manifest to GHCR. The `latest` image tag follows the newest version published after hardware verification. Use a versioned tag to pin a release. The board never accepts GitHub runner jobs. See [hardware verification](hardware/README.md).

The build pins our libnvmpi fork while the [H.264 automatic level fix](https://github.com/gjrtimmer/jetson-nvmpi/issues/170) is pending upstream. Once a release includes it, update the source URL and checksum in the manifest and run the hardware verification before tagging the replacement.

## Licensing and source

This repository's packaging code uses the Apache License 2.0. Other components retain their respective licenses. The Go daemon ships with its Apache 2.0 license. FFmpeg is built from [the 9.0.2 source](https://ffmpeg.org/releases/ffmpeg-9.0.2.tar.xz) with the patches fetched or included by this repository and with GPLv3 enabled for the libx264 software encoder. Source for [libnvmpi](https://github.com/danhansen/jetson-nvmpi/tree/d11c96f9f124a92a808758c71a2f579cff9d3cbc) and the [FFmpeg nvmpi patch](https://github.com/gjrtimmer/jetson-ffmpeg/tree/c36aadc7d3f2faed8a02eabb3ecb19d3730ea81b) is public. The image preserves the NVIDIA binaries and provides the accompanying agreements and package notices under `/usr/share/doc/jetson-payloads`, including the Tegra Software License Agreement under `nvidia-l4t-core`. The NVIDIA software is licensed for supported use with NVIDIA hardware under its own terms.
