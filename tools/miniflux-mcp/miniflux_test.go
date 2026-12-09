package main

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"net/url"
	"reflect"
	"strings"
	"testing"
	"time"

	"github.com/modelcontextprotocol/go-sdk/mcp"
)

func TestReadOnlyTools(t *testing.T) {
	upstream := httptest.NewTLSServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodGet || r.Header.Get("X-Auth-Token") != "test-api-key" {
			t.Error("expected an authenticated get")
			w.WriteHeader(http.StatusUnauthorized)
			return
		}
		switch r.URL.Path {
		case "/reader/v1/entries":
			want := url.Values{
				"order":            {"published_at"},
				"direction":        {"desc"},
				"search":           {`"flux cd" & kubernetes`},
				"feed_id":          {"42"},
				"category_id":      {"5"},
				"published_after":  {"1796083200"},
				"published_before": {"1796688000"},
				"offset":           {"1"},
				"limit":            {"1"},
			}
			if got := r.URL.Query(); !reflect.DeepEqual(got, want) {
				t.Errorf("entry query = %v, want %v", got, want)
			}
			fmt.Fprint(w, `{"total":3,"entries":[
				{"id":7,"title":"  flux cd  ","url":"https://example.org/article?ref=rss","published_at":"2026-12-02T00:00:00Z","feed_id":42,
				 "content":"<p>flux &amp; kubernetes</p><script>script sentinel</script><p>some <b>text</b>.</p>",
				 "feed":{"id":42,"title":"example","feed_url":"https://example.org/?key=feed-sentinel","password":"password-sentinel","category":{"id":5,"title":"infra"}},
				 "share_code":"share-sentinel"},
				{"id":8,"title":"overflow sentinel"}
			]}`)
		case "/reader/v1/feeds":
			fmt.Fprint(w, `[{"id":43,"title":"later"},{"id":42,"title":"example","cookie":"cookie-sentinel","category":{"id":5,"title":"infra"}}]`)
		case "/reader/v1/categories":
			fmt.Fprint(w, `[{"id":5,"title":"infra"}]`)
		default:
			t.Errorf("unexpected request path %s", r.URL.Path)
			w.WriteHeader(http.StatusNotFound)
		}
	}))
	defer upstream.Close()
	api, err := newMiniflux(upstream.URL+"/reader/", "test-api-key")
	if err != nil {
		t.Fatal(err)
	}
	api.http.Transport = upstream.Client().Transport

	ctx, cancel := context.WithTimeout(t.Context(), 10*time.Second)
	defer cancel()
	clientTransport, serverTransport := mcp.NewInMemoryTransports()
	serverSession, err := newServer(api).Connect(ctx, serverTransport, nil)
	if err != nil {
		t.Fatal(err)
	}
	defer serverSession.Close()
	clientSession, err := mcp.NewClient(&mcp.Implementation{Name: "test", Version: "1.0.0"}, nil).
		Connect(ctx, clientTransport, nil)
	if err != nil {
		t.Fatal(err)
	}
	defer clientSession.Close()

	list, err := clientSession.ListTools(ctx, nil)
	if err != nil {
		t.Fatal(err)
	}
	wantTools := map[string]bool{"list_entries": true, "list_feeds": true, "list_categories": true}
	for _, tool := range list.Tools {
		if !wantTools[tool.Name] || tool.Annotations == nil || !tool.Annotations.ReadOnlyHint || tool.OutputSchema == nil {
			t.Errorf("unexpected tool registration for %s", tool.Name)
		}
		delete(wantTools, tool.Name)
	}
	if len(wantTools) != 0 {
		t.Fatalf("missing tools: %v", wantTools)
	}

	entries := call(t, ctx, clientSession, "list_entries", map[string]any{
		"search": `"flux cd" & kubernetes`, "feed_id": 42, "category_id": 5, "offset": 1, "limit": 1,
		"published_after": "2026-12-01T00:00:00Z", "published_before": "2026-12-08T00:00:00Z",
	})
	var results page[entry]
	if err := json.Unmarshal(entries, &results); err != nil {
		t.Fatal(err)
	}
	if len(results.Items) != 1 || results.Total != 3 || results.NextOffset == nil || *results.NextOffset != 2 {
		t.Fatalf("unexpected entries page: %s", entries)
	}
	got := results.Items[0]
	if got.URL != "https://example.org/article?ref=rss" || got.Title != "flux cd" ||
		got.Excerpt != "flux & kubernetes some text." || got.Feed == nil || got.Feed.ID != 42 {
		t.Errorf("unexpected entry: %s", entries)
	}

	feeds := call(t, ctx, clientSession, "list_feeds", map[string]any{"limit": 1})
	if string(feeds) != `{"items":[{"category":{"id":5,"title":"infra"},"id":42,"title":"example"}],"next_offset":1,"total":2}` {
		t.Errorf("unexpected feeds page: %s", feeds)
	}
	categories := call(t, ctx, clientSession, "list_categories", map[string]any{"offset": 1})
	if string(categories) != `{"items":[],"total":1}` {
		t.Errorf("unexpected empty category page: %s", categories)
	}
	for _, args := range []map[string]any{
		{"limit": 0}, {"limit": 26}, {"offset": 10001}, {"category_id": -1},
		{"published_after": "2026-12-08T00:00:00Z", "published_before": "2026-12-01T00:00:00Z"},
	} {
		result, err := clientSession.CallTool(ctx, &mcp.CallToolParams{Name: "list_entries", Arguments: args})
		if err != nil || !result.IsError {
			t.Errorf("expected tool error for %v, got %v (%v)", args, result, err)
		}
	}
}

func call(t *testing.T, ctx context.Context, client *mcp.ClientSession, name string, arguments map[string]any) []byte {
	t.Helper()
	result, err := client.CallTool(ctx, &mcp.CallToolParams{Name: name, Arguments: arguments})
	if err != nil || result.IsError {
		t.Fatalf("%s failed: %#v (%v)", name, result, err)
	}
	wire, err := json.Marshal(result)
	if err != nil {
		t.Fatal(err)
	}
	if strings.Contains(string(wire), "sentinel") {
		t.Errorf("%s exposed data outside its result fields", name)
	}
	body, err := json.Marshal(result.StructuredContent)
	if err != nil {
		t.Fatal(err)
	}
	return body
}

func TestUpstreamErrorHandling(t *testing.T) {
	upstream := httptest.NewTLSServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.Path {
		case "/v1/feeds":
			http.Redirect(w, r, "/article", http.StatusFound)
		case "/v1/categories":
			w.WriteHeader(http.StatusUnauthorized)
			fmt.Fprint(w, "upstream secret detail")
		case "/v1/entries":
			io.Copy(w, strings.NewReader(strings.Repeat(" ", maxResponseBytes+1)))
		default:
			t.Errorf("unexpected request to %s", r.URL.Path)
		}
	}))
	defer upstream.Close()
	api, err := newMiniflux(upstream.URL, "test-api-key")
	if err != nil {
		t.Fatal(err)
	}
	api.http.Transport = upstream.Client().Transport
	for path, want := range map[string]string{
		"feeds": "miniflux api returned http 302", "categories": "miniflux api returned http 401",
		"entries": "miniflux api response exceeds 4 mib",
	} {
		var data any
		if err := api.get(t.Context(), path, nil, &data); err == nil || err.Error() != want {
			t.Errorf("request to %s: %v, want %q", path, err, want)
		}
	}
}
