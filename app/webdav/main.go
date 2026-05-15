package main

import (
	"crypto/subtle"
	"fmt"
	"log"
	"net/http"
	"net/url"
	"os"
	"path"
	"strconv"
	"strings"
	"time"

	"golang.org/x/net/webdav"
)

var allowedMethods = map[string]bool{
	"OPTIONS":  true,
	"PROPFIND": true,
	"MKCOL":    true,
	"GET":      true,
	"HEAD":     true,
	"DELETE":   true,
	"PUT":      true,
	"COPY":     true,
	"MOVE":     true,
	"LOCK":     true,
	"UNLOCK":   true,
}

func main() {
	root := getenv("ROOT", "/data")
	addr := ":" + getenv("PORT", "8079")
	maxBodyBytes := getenvInt64("MAX_BODY_BYTES", 20*1024*1024*1024)
	token := os.Getenv("WEBDAV_TOKEN")
	if token == "" {
		log.Fatal("WEBDAV_TOKEN is required")
	}

	handler := &webdav.Handler{
		Prefix:     "/",
		FileSystem: webdav.Dir(root),
		LockSystem: webdav.NewMemLS(),
	}

	mux := http.NewServeMux()
	mux.HandleFunc("/healthz", func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write([]byte("ok"))
	})
	mux.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		if !allowedMethods[r.Method] {
			http.Error(w, "method not allowed", http.StatusMethodNotAllowed)
			return
		}

		if !authorized(r, token) {
			w.Header().Set("WWW-Authenticate", `Basic realm="HighClaws WebDAV"`)
			http.Error(w, "unauthorized", http.StatusUnauthorized)
			return
		}

		cleanRequestPath, err := cleanNamespacePath(r.URL.EscapedPath())
		if err != nil {
			http.Error(w, err.Error(), http.StatusBadRequest)
			return
		}
		r.URL.Path = cleanRequestPath
		r.URL.RawPath = ""

		if destination := r.Header.Get("Destination"); destination != "" {
			cleanDest, err := cleanDestination(r, destination)
			if err != nil {
				http.Error(w, err.Error(), http.StatusBadRequest)
				return
			}
			r.Header.Set("Destination", cleanDest)
		}

		if maxBodyBytes > 0 {
			r.Body = http.MaxBytesReader(w, r.Body, maxBodyBytes)
		}

		handler.ServeHTTP(w, r)
	})

	server := &http.Server{
		Addr:              addr,
		Handler:           mux,
		ReadHeaderTimeout: 10 * time.Second,
		IdleTimeout:       2 * time.Minute,
		MaxHeaderBytes:    1 << 20,
	}

	log.Printf("WebDAV serving %s on %s", root, addr)
	log.Fatal(server.ListenAndServe())
}

func getenv(key, fallback string) string {
	if value := os.Getenv(key); value != "" {
		return value
	}
	return fallback
}

func getenvInt64(key string, fallback int64) int64 {
	value := os.Getenv(key)
	if value == "" {
		return fallback
	}
	parsed, err := strconv.ParseInt(value, 10, 64)
	if err != nil {
		log.Fatalf("invalid %s: %v", key, err)
	}
	return parsed
}

func authorized(r *http.Request, token string) bool {
	if auth := r.Header.Get("Authorization"); strings.HasPrefix(auth, "Bearer ") {
		return subtle.ConstantTimeCompare([]byte(strings.TrimPrefix(auth, "Bearer ")), []byte(token)) == 1
	}

	_, password, ok := r.BasicAuth()
	return ok && subtle.ConstantTimeCompare([]byte(password), []byte(token)) == 1
}

func cleanNamespacePath(escapedPath string) (string, error) {
	if escapedPath == "" {
		escapedPath = "/"
	}

	decoded, err := url.PathUnescape(escapedPath)
	if err != nil {
		return "", fmt.Errorf("invalid escaped path")
	}
	if strings.ContainsRune(decoded, '\x00') {
		return "", fmt.Errorf("invalid path: null byte")
	}
	if strings.Contains(decoded, "\\") {
		return "", fmt.Errorf("invalid path: backslash is not allowed")
	}

	for _, segment := range strings.Split(decoded, "/") {
		if segment == ".." {
			return "", fmt.Errorf("invalid path: traversal is not allowed")
		}
	}

	return path.Clean("/" + strings.TrimLeft(decoded, "/")), nil
}

func cleanDestination(r *http.Request, destination string) (string, error) {
	parsed, err := url.Parse(destination)
	if err != nil {
		return "", fmt.Errorf("invalid destination")
	}

	if parsed.IsAbs() {
		if !sameHost(parsed.Host, r.Host) {
			return "", fmt.Errorf("invalid destination: host mismatch")
		}
	} else if !strings.HasPrefix(destination, "/") {
		return "", fmt.Errorf("invalid destination: absolute path required")
	}

	escapedPath := parsed.EscapedPath()
	if escapedPath == "" {
		escapedPath = destination
	}
	cleanPath, err := cleanNamespacePath(escapedPath)
	if err != nil {
		return "", fmt.Errorf("invalid destination: %w", err)
	}

	scheme := parsed.Scheme
	if scheme == "" {
		scheme = schemeForRequest(r)
	}
	host := parsed.Host
	if host == "" {
		host = r.Host
	}
	return scheme + "://" + host + cleanPath, nil
}

func sameHost(a, b string) bool {
	return strings.EqualFold(a, b)
}

func schemeForRequest(r *http.Request) string {
	if proto := r.Header.Get("X-Forwarded-Proto"); proto != "" {
		return strings.Split(proto, ",")[0]
	}
	if r.TLS != nil {
		return "https"
	}
	return "http"
}
