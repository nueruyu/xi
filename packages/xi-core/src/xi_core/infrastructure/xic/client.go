package xic

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"io"
	"net"
	"net/http"
	"os"
	"unicode/utf8"
)

// Call forwards one CLI invocation to its shell relay.
func Call(args []string) error {
	if args == nil {
		args = []string{}
	}
	var input []byte
	if len(args) > 0 && args[0] == "apply-patch" {
		help := false
		for _, arg := range args[1:] {
			if arg == "--help" || arg == "-h" {
				help = true
			}
		}
		if !help {
			var err error
			input, err = io.ReadAll(io.LimitReader(os.Stdin, 96*1024+1))
			if err != nil {
				return err
			}
			if !utf8.Valid(input) {
				return errors.New("patch must be UTF-8")
			}
			if len(input) > 96*1024 {
				return errors.New("patch exceeds 96 KiB")
			}
		}
	}
	payload, err := json.Marshal(struct {
		Args  []string `json:"args"`
		Input string   `json:"input"`
	}{args, string(input)})
	if err != nil {
		return err
	}
	sock := os.Getenv("XI_GUEST_SOCKET")
	if sock == "" {
		return errors.New("this shell has no xi guest connection")
	}
	client := http.Client{Transport: &http.Transport{DialContext: func(ctx context.Context, _, _ string) (net.Conn, error) {
		return (&net.Dialer{}).DialContext(ctx, "unix", sock)
	}}}
	res, err := client.Post("http://guest/_xic", "application/json", bytes.NewReader(payload))
	if err != nil {
		return err
	}
	defer res.Body.Close()
	target := os.Stdout
	if res.StatusCode != 200 {
		target = os.Stderr
	}
	if _, err = io.Copy(target, res.Body); err != nil {
		return err
	}
	if res.StatusCode != 200 {
		return errors.New("request failed")
	}
	return nil
}
