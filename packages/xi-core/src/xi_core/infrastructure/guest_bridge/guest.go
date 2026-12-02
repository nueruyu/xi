// A guest-side client and relay. Only the host chooses the Run and credentials.
package main

import (
	"bufio"
	"encoding/binary"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"os"
	"path/filepath"
	"sync"
	"time"

	"xi.local/guest/xic"
)

const maxBody = 64 << 20
const maxHeader = 16384
const cliLimit = 1 << 20

type header struct {
	ID          uint64 `json:"id,omitempty"`
	Service     string `json:"service,omitempty"`
	Method      string `json:"method,omitempty"`
	Path        string `json:"path,omitempty"`
	Accept      string `json:"accept,omitempty"`
	Protocol    string `json:"protocol,omitempty"`
	Encoding    string `json:"encoding,omitempty"`
	Status      int    `json:"status,omitempty"`
	ContentType string `json:"content_type,omitempty"`
	Port        int    `json:"port,omitempty"`
}
type frame struct {
	header
	body []byte
}
type wire struct {
	output  sync.Mutex
	mu      sync.Mutex
	next    uint64
	pending map[uint64]chan frame
}

func (w *wire) send(h header, body []byte) error {
	b, err := json.Marshal(h)
	if err != nil {
		return err
	}
	if len(b) > maxHeader || len(body) > maxBody {
		return errors.New("request exceeds relay limit")
	}
	w.output.Lock()
	defer w.output.Unlock()
	var sizes [8]byte
	binary.BigEndian.PutUint32(sizes[:4], uint32(len(b)))
	binary.BigEndian.PutUint32(sizes[4:], uint32(len(body)))
	for _, chunk := range [][]byte{sizes[:], b, body} {
		if _, err = os.Stdout.Write(chunk); err != nil {
			return err
		}
	}
	return nil
}

func (w *wire) receive() error {
	r := bufio.NewReader(os.Stdin)
	for {
		var sizes [2]uint32
		if err := binary.Read(r, binary.BigEndian, &sizes); err != nil {
			return err
		}
		if sizes[0] > maxHeader || sizes[1] > maxBody {
			return errors.New("invalid response size")
		}
		meta, body := make([]byte, sizes[0]), make([]byte, sizes[1])
		if _, err := io.ReadFull(r, meta); err != nil {
			return err
		}
		if _, err := io.ReadFull(r, body); err != nil {
			return err
		}
		f := frame{body: body}
		if err := json.Unmarshal(meta, &f.header); err != nil {
			return err
		}
		w.mu.Lock()
		ch := w.pending[f.ID]
		w.mu.Unlock()
		if ch != nil {
			ch <- f
		}
	}
}

func (w *wire) handler(service string) http.HandlerFunc {
	return func(out http.ResponseWriter, req *http.Request) {
		slot := make(chan frame, 1)
		w.mu.Lock()
		if len(w.pending) >= 16 {
			w.mu.Unlock()
			http.Error(out, "Relay busy", 429)
			return
		}
		w.next++
		id := w.next
		w.pending[id] = slot
		w.mu.Unlock()
		defer func() { w.mu.Lock(); delete(w.pending, id); w.mu.Unlock() }()
		limit := int64(maxBody)
		dest := service
		if service == "api" && req.URL.Path == "/_xic" {
			dest = "xic"
			limit = cliLimit
		}
		body, err := io.ReadAll(http.MaxBytesReader(out, req.Body, limit))
		if err != nil {
			http.Error(out, "Request exceeds relay limit", 413)
			return
		}
		err = w.send(header{ID: id, Service: dest, Method: req.Method, Path: req.URL.RequestURI(), Accept: req.Header.Get("Accept"), Protocol: req.Header.Get("Git-Protocol"), Encoding: req.Header.Get("Content-Encoding")}, body)
		if err != nil {
			http.Error(out, "Guest relay unavailable", 502)
			return
		}
		select {
		case <-req.Context().Done():
			_ = w.send(header{ID: id, Service: "cancel"}, nil)
		case reply := <-slot:
			out.Header().Set("Content-Type", reply.ContentType)
			out.WriteHeader(reply.Status)
			_, _ = out.Write(reply.body)
		}
	}
}

func serve(dir string) error {
	if err := os.Mkdir(dir, 0700); err != nil {
		return err
	}
	defer os.RemoveAll(dir)
	socket, err := net.Listen("unix", filepath.Join(dir, "guest.sock"))
	if err != nil {
		return err
	}
	defer socket.Close()
	git, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		return err
	}
	defer git.Close()
	if err = os.WriteFile(filepath.Join(dir, "config.yml"), []byte("http_unix_socket: "+filepath.Join(dir, "guest.sock")+"\n"), 0600); err != nil {
		return err
	}
	w := wire{pending: make(map[uint64]chan frame)}
	done := make(chan error, 3)
	for ln, service := range map[net.Listener]string{socket: "api", git: "git"} {
		srv := &http.Server{Handler: w.handler(service), ReadHeaderTimeout: 10 * time.Second, MaxHeaderBytes: maxHeader}
		go func(l net.Listener, s *http.Server) { done <- s.Serve(l) }(ln, srv)
	}
	if err = w.send(header{Service: "ready", Port: git.Addr().(*net.TCPAddr).Port}, nil); err != nil {
		return err
	}
	go func() { done <- w.receive() }()
	return <-done
}

func main() {
	var err error
	if len(os.Args) == 3 && os.Args[1] == "--serve" {
		err = serve(os.Args[2])
		if errors.Is(err, io.EOF) {
			return
		}
	} else {
		err = xic.Call(os.Args[1:])
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
