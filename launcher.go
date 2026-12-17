// First-run installer and launcher. The downloaded tools live in the user's profile.
package main

import (
	"archive/zip"
	"bytes"
	"crypto/sha256"
	"embed"
	"encoding/json"
	"fmt"
	"io"
	"io/fs"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"time"
)

//go:embed reader.py accelerator.py documents.py speech.py english.py setup_assets.py platform_app.py requirements.txt gpu.txt index.html icon.svg style.css ui.js pdf-viewer.js reading-time.js packaging/*.json samples/af_*.wav samples/am_*.wav samples/b*.wav samples/vox.wav samples/talesyntese.wav
var app embed.FS

type Tool struct{ URL, SHA256 string }

func installUV(dest string) error {
	b, err := app.ReadFile("packaging/tools.json")
	if err != nil {
		return err
	}
	var tools map[string]Tool
	if err = json.Unmarshal(b, &tools); err != nil {
		return err
	}
	t := tools[runtime.GOOS]
	client := http.Client{Timeout: 10 * time.Minute}
	resp, err := client.Get(t.URL)
	if err != nil {
		return err
	}
	defer resp.Body.Close()
	if resp.StatusCode != 200 {
		return fmt.Errorf("uv download failed (%s)", resp.Status)
	}
	data, err := io.ReadAll(io.LimitReader(resp.Body, 32<<20))
	if err != nil {
		return err
	}
	if fmt.Sprintf("%x", sha256.Sum256(data)) != t.SHA256 {
		return fmt.Errorf("uv checksum mismatch")
	}
	z, err := zip.NewReader(bytes.NewReader(data), int64(len(data)))
	if err != nil {
		return err
	}
	for _, file := range z.File {
		if strings.HasSuffix(file.Name, "/scripts/"+filepath.Base(dest)) {
			r, err := file.Open()
			if err != nil {
				return err
			}
			defer r.Close()
			exe, err := io.ReadAll(r)
			if err != nil {
				return err
			}
			if err = os.WriteFile(dest+".new", exe, 0755); err != nil {
				return err
			}
			return os.Rename(dest+".new", dest)
		}
	}
	return fmt.Errorf("uv executable missing")
}
func run(bin string, args ...string) error {
	cmd := exec.Command(bin, args...)
	cmd.Stdout = os.Stdout
	cmd.Stderr = os.Stderr
	cmd.Stdin = os.Stdin
	return cmd.Run()
}
func exists(path string) bool { _, err := os.Stat(path); return err == nil }
func start() error {
	home, err := os.UserHomeDir()
	if err != nil {
		return err
	}
	windows := runtime.GOOS == "windows"
	root := filepath.Join(home, ".local", "share", "lyd-reader", "app")
	uvName, py := "uv", ".runtime/bin/python"
	if windows {
		root = filepath.Join(os.Getenv("LOCALAPPDATA"), "Lyd", "app")
		uvName = "uv.exe"
		py = ".runtime/Scripts/python.exe"
	}
	uv := filepath.Join(root, uvName)
	args := os.Args[1:]
	if len(args) > 0 && !strings.HasPrefix(args[0], "--") {
		args[0], err = filepath.Abs(args[0])
		if err != nil {
			return err
		}
	}
	if err = os.MkdirAll(root, 0700); err != nil {
		return err
	}
	if err = os.Chdir(root); err != nil {
		return err
	}
	os.Setenv("PYTHONUTF8", "1")
	os.Setenv("UV_HTTP_TIMEOUT", "180")
	hash := sha256.New()
	err = fs.WalkDir(app, ".", func(path string, d fs.DirEntry, err error) error {
		if err != nil {
			return err
		}
		if d.IsDir() {
			return os.MkdirAll(path, 0700)
		}
		data, err := app.ReadFile(path)
		if err != nil {
			return err
		}
		hash.Write(data)
		old, _ := os.ReadFile(path)
		if bytes.Equal(data, old) {
			return nil
		}
		return os.WriteFile(path, data, 0600)
	})
	if err != nil {
		return err
	}
	version := hash.Sum(nil)
	installed, _ := os.ReadFile(".installed")
	gpu := len(args) > 0 && args[0] == "--gpu"
	if !bytes.Equal(installed, version) || !exists(py) || !exists("voices/kokoro.onnx") || gpu {
		fmt.Println("Setting up Lyd. Keep this window open while the reader and voices download.")
		if !exists(uv) {
			if err = installUV(uv); err != nil {
				return err
			}
		}
		if !exists(py) {
			if err = run(uv, "venv", "--python", "3.14", ".runtime"); err != nil {
				return err
			}
		}
		if err = run(uv, "pip", "install", "--python", py, "--only-binary", ":all:", "--require-hashes", "-r", "requirements.txt"); err != nil {
			return err
		}
		setup := []string{"setup_assets.py"}
		if gpu {
			if err = run(uv, "pip", "install", "--python", py, "--target", ".gpu", "--no-deps", "--only-binary", ":all:", "--require-hashes", "-r", "gpu.txt"); err != nil {
				return err
			}
			setup = append(setup, "--gpu")
		}
		if err = run(py, setup...); err != nil {
			return err
		}
		if err = os.WriteFile(".installed", version, 0600); err != nil {
			return err
		}
	}
	if len(args) > 0 && args[0] == "--self-test" {
		return run(py, "-c", `import reader,speech,documents,pypdfium2; assert documents.read('txt',b'Hello'); assert speech.render('Hei fra Norge.','vox','cpu')['audio']; assert speech.render('Hello from Lyd.','kokoro:af_heart','cpu')['audio']; print('Lyd offline speech OK')`)
	}
	if gpu {
		args = nil
	}
	fmt.Println("Opening Lyd. Close the reading window to quit.")
	return run(py, append([]string{"reader.py"}, args...)...)
}
func main() {
	if err := start(); err != nil {
		fmt.Fprintln(os.Stderr, "Lyd:", err)
		if runtime.GOOS == "windows" && os.Getenv("CI") == "" {
			fmt.Println("Press Enter to close.")
			fmt.Scanln()
		}
		os.Exit(1)
	}
}
