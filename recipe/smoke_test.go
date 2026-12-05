package smoke

import (
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"testing"
	"time"
)

// Run inside the candidate container. No production tokens, files, or
// settings are needed: the origin serves exactly one generated test clip.
func TestJetsonHLS(t *testing.T) {
	clip := os.Getenv("VOD_TEST_CLIP")
	quality := os.Getenv("VOD_TEST_QUALITY")
	if quality == "" {
		quality = "480p"
	}
	height, err := strconv.Atoi(strings.TrimSuffix(quality, "p"))
	if err != nil {
		t.Fatal(err)
	}
	if clip == "" {
		t.Skip("set VOD_TEST_CLIP to a 10s 720p SDR HEVC + stereo AAC fixture")
	}
	dir := t.TempDir()
	origin := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.Path {
		case "/index.php/apps/memories/api/describe":
			fmt.Fprint(w, "{}")
		case "/index.php/apps/memories/api/stream/1":
			if r.Header.Get("X-Memories-Service-Token") != "fixture" {
				http.Error(w, "no fixture token", 403)
				return
			}
			http.ServeFile(w, r, clip)
		default:
			http.NotFound(w, r)
		}
	}))
	defer origin.Close()
	listener, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	bind := listener.Addr().String()
	listener.Close()
	conf, _ := json.Marshal(map[string]any{"bind": bind, "tempdir": filepath.Join(dir, "segments"), "cacheDir": filepath.Join(dir, "cache")})
	path := filepath.Join(dir, "go-vod.json")
	if err := os.WriteFile(path, conf, 0600); err != nil {
		t.Fatal(err)
	}
	cmd := exec.Command("/usr/local/bin/go-vod", path)
	cmd.Env = append(os.Environ(), "NEXTCLOUD_HOST="+origin.URL, "GO_VOD_BRIDGE_ENABLED=false", "CACHE_DIR="+filepath.Join(dir, "cache"))
	logf, err := os.Create(filepath.Join(dir, "sidecar.log"))
	if err != nil {
		t.Fatal(err)
	}
	defer logf.Close()
	cmd.Stderr, cmd.Stdout = logf, logf
	if err := cmd.Start(); err != nil {
		t.Fatal(err)
	}
	defer func() {
		cmd.Process.Kill()
		cmd.Wait()
		data, err := os.ReadFile(logf.Name())
		if err != nil {
			t.Error(err)
			return
		}
		if os.Getenv("VOD_TEST_MP4") != "" {
			for _, line := range strings.Split(string(data), "\n") {
				if strings.Contains(line, " -f mp4 pipe:") {
					t.Logf("MP4 serving command %s", line)
				}
			}
		}
		if t.Failed() {
			t.Log(string(data))
		} else if mode := os.Getenv("VOD_TEST_MODE"); mode != "" {
			parts := strings.Split(mode, "/")
			if len(parts) != 2 {
				t.Fatal("invalid mode", mode)
			}
			expected := fmt.Sprintf("Jetson frame probe selected software decode=%t encode=%t", parts[0] == "sw", parts[1] == "sw")
			if !bytes.Contains(data, []byte(expected)) {
				t.Errorf("missing %s in %s", expected, data)
			}
		} else if os.Getenv("VOD_TEST_HDR") != "" {
			// The output assertions below validate the H.264 rendition. Its
			// encoder may be hardware or software, but HDR must be tone-mapped.
			if !bytes.Contains(data, []byte("tonemap=hable")) {
				t.Error("missing HDR tone mapping", string(data))
			}
		} else if !bytes.Contains(data, []byte("h264_nvmpi")) || !bytes.Contains(data, []byte("hevc_nvmpi")) {
			t.Error("missing SDR hardware pipeline", string(data))
		}
	}()
	base := "http://" + bind
	client := http.Client{Timeout: 45 * time.Second}
	for i := 0; i < 50; i++ {
		r, err := client.Get(base + "/ping")
		if err == nil {
			r.Body.Close()
			if r.StatusCode == 200 {
				break
			}
		}
		time.Sleep(100 * time.Millisecond)
	}
	post := func(leaf string) []byte {
		body, _ := json.Marshal(map[string]any{"client": "0123456789abcdef", "fileid": 1, "etag": "fixture1", "serviceToken": "fixture", "profile": leaf,
			"config": map[string]any{"chunkSize": 2, "qf": 22, "vaapi": true}})
		for attempt := 1; ; attempt++ {
			res, err := client.Post(base+"/vod", "application/json", bytes.NewReader(body))
			if err != nil {
				t.Fatal(leaf, err)
			}
			out, err := io.ReadAll(res.Body)
			res.Body.Close()
			// Upstream deliberately answers 408 after ten seconds while the
			// encoder keeps working. Retry the same fragment, not a new job.
			if err == nil && res.StatusCode == http.StatusRequestTimeout && strings.HasSuffix(leaf, ".m4s") && attempt < 3 {
				t.Logf("%s: cold-start timeout on attempt %d", leaf, attempt)
				continue
			}
			if err != nil || res.StatusCode != 200 || len(out) == 0 {
				t.Fatalf("%s: %s, %d bytes, %v", leaf, res.Status, len(out), err)
			}
			return out
		}
	}
	// Short qualification clips fit in a single MP4. The caller independently
	// checks its decoded frames, and the normal mode assertion checks routing.
	if out := os.Getenv("VOD_TEST_MP4"); out != "" {
		body := post(quality + ".mp4")
		if err := os.WriteFile(out, body, 0600); err != nil {
			t.Fatal(err)
		}
		t.Logf("MP4 HTTP 200, %d bytes", len(body))
		return
	}
	if !strings.Contains(string(post("index.m3u8")), quality+".m3u8") {
		t.Fatal("missing downscaled rendition")
	}
	if !strings.Contains(string(post(quality+".m3u8")), quality+"-000003.m4s") {
		t.Fatal("missing later segment")
	}
	// Request the late segment first so the encoder must seek and start
	// a fresh fragment sequence. Probe and independently decode it.
	seg := post(quality + "-000003.m4s")
	init := post(quality + "-init.m4s")
	out := filepath.Join(dir, "sample.mp4")
	if err := os.WriteFile(out, append(init, seg...), 0600); err != nil {
		t.Fatal(err)
	}
	probe, err := exec.Command("/usr/bin/jetson-ffprobe", "-v", "error", "-count_frames", "-show_entries", "stream=codec_name,pix_fmt,width,height,channels,nb_read_frames", "-of", "json", out).CombinedOutput()
	if err != nil {
		t.Fatalf("%v: %s", err, probe)
	}
	var media struct {
		Streams []struct {
			Codec    string `json:"codec_name"`
			Pix      string `json:"pix_fmt"`
			Height   int
			Channels int
			Frames   string `json:"nb_read_frames"`
		}
	}
	if err := json.Unmarshal(probe, &media); err != nil {
		t.Fatal(err)
	}
	video, audio := false, false
	for _, s := range media.Streams {
		video = video || s.Codec == "h264" && s.Pix == "yuv420p" && s.Height == height && s.Frames != "" && s.Frames != "0" && s.Frames != "N/A"
		audio = audio || s.Codec == "aac" && s.Channels == 2
	}
	if !video || !audio {
		t.Fatalf("unexpected output: %s", probe)
	}
	t.Logf("validated seeked hardware HLS fragment: %s", probe)
}
