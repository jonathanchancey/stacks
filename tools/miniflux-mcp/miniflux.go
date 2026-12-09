package main

import (
	"cmp"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"slices"
	"strconv"
	"strings"
	"time"
	"unicode/utf8"

	"github.com/modelcontextprotocol/go-sdk/mcp"
	"golang.org/x/net/html"
)

const (
	requestTimeout   = 10 * time.Second
	maxResponseBytes = 4 << 20
	defaultPageSize  = 10
	maxPageSize      = 25
	maxPageOffset    = 10_000
	maxTitleChars    = 200
	maxExcerptChars  = 600
)

var errResponseTooLarge = errors.New("miniflux api response exceeds 4 mib")

type miniflux struct {
	baseURL *url.URL
	apiKey  string
	http    *http.Client
}

func newMiniflux(baseURL, apiKey string) (*miniflux, error) {
	base, err := url.Parse(baseURL)
	if err != nil || base.Scheme != "https" || base.Hostname() == "" ||
		base.User != nil || base.ForceQuery || base.RawQuery != "" || base.Fragment != "" {
		return nil, errors.New("MINIFLUX_URL must be an https url without credentials, a query, or a fragment")
	}
	if strings.TrimSpace(apiKey) == "" {
		return nil, errors.New("MINIFLUX_API_KEY must be set")
	}
	return &miniflux{
		baseURL: base,
		apiKey:  apiKey,
		http: &http.Client{
			Timeout: requestTimeout,
			CheckRedirect: func(*http.Request, []*http.Request) error {
				return http.ErrUseLastResponse
			},
		},
	}, nil
}

func (api *miniflux) get(ctx context.Context, path string, query url.Values, dst any) error {
	target := api.baseURL.JoinPath("v1", path)
	target.RawQuery = query.Encode()
	request, err := http.NewRequestWithContext(ctx, http.MethodGet, target.String(), nil)
	if err != nil {
		return errors.New("could not construct miniflux api request")
	}
	request.Header.Set("Accept", "application/json")
	request.Header.Set("X-Auth-Token", api.apiKey)
	response, err := api.http.Do(request)
	if err != nil {
		return errors.New("could not reach miniflux api over https")
	}
	defer response.Body.Close()
	if response.StatusCode != http.StatusOK {
		return fmt.Errorf("miniflux api returned http %d", response.StatusCode)
	}

	body, err := io.ReadAll(io.LimitReader(response.Body, maxResponseBytes+1))
	if err != nil {
		return errors.New("could not read miniflux api response")
	}
	if len(body) > maxResponseBytes {
		return errResponseTooLarge
	}
	if err := json.Unmarshal(body, dst); err != nil {
		return errors.New("miniflux api returned invalid json")
	}
	return nil
}

type pageInput struct {
	Limit  *int `json:"limit,omitempty" jsonschema:"items per page, 1 to 25 (default 10)"`
	Offset int  `json:"offset,omitempty" jsonschema:"next_offset from the previous page, or omit for the first page"`
}

func (input pageInput) limit() (int, error) {
	if input.Offset < 0 || input.Offset > maxPageOffset {
		return 0, errors.New("offset must be between 0 and 10000")
	}
	if input.Limit == nil {
		return defaultPageSize, nil
	}
	if *input.Limit < 1 || *input.Limit > maxPageSize {
		return 0, errors.New("limit must be between 1 and 25")
	}
	return *input.Limit, nil
}

type page[T any] struct {
	Items      []T  `json:"items"`
	Total      int  `json:"total"`
	NextOffset *int `json:"next_offset,omitempty"`
	Truncated  bool `json:"truncated,omitempty"`
}

func resultPage[T any](items []T, total, offset, consumed int) page[T] {
	if items == nil {
		items = []T{}
	}
	result := page[T]{Items: items, Total: total}
	next := offset + consumed
	if consumed > 0 && next < total {
		if next > maxPageOffset {
			result.Truncated = true
		} else {
			result.NextOffset = &next
		}
	}
	return result
}

type category struct {
	ID    int64  `json:"id"`
	Title string `json:"title"`
}

type feed struct {
	ID       int64     `json:"id"`
	Title    string    `json:"title"`
	Category *category `json:"category,omitempty"`
}

type entry struct {
	ID          int64     `json:"id"`
	Title       string    `json:"title"`
	URL         string    `json:"url,omitempty"`
	PublishedAt time.Time `json:"published_at"`
	FeedID      int64     `json:"feed_id"`
	Feed        *feed     `json:"feed,omitempty"`
	Excerpt     string    `json:"excerpt"`
}

type storedEntry struct {
	entry
	Content string `json:"content"`
}

type entryPage struct {
	page[entry]
	OversizedEntryID int64 `json:"oversized_entry_id,omitempty"`
}

type entryInput struct {
	pageInput
	Search          string     `json:"search,omitempty" jsonschema:"miniflux full-text topic or phrase, up to 200 characters"`
	FeedID          *int64     `json:"feed_id,omitempty" jsonschema:"feed id from list_feeds"`
	CategoryID      *int64     `json:"category_id,omitempty" jsonschema:"category id from list_categories"`
	PublishedAfter  *time.Time `json:"published_after,omitempty" jsonschema:"exclusive publication lower bound in rfc3339, at whole-second precision"`
	PublishedBefore *time.Time `json:"published_before,omitempty" jsonschema:"exclusive publication upper bound in rfc3339, at whole-second precision"`
}

func (input entryInput) query(limit int) (url.Values, error) {
	query := url.Values{
		"order":     {"published_at"},
		"direction": {"desc"},
		"limit":     {strconv.Itoa(limit)},
		"offset":    {strconv.Itoa(input.Offset)},
	}
	search := strings.TrimSpace(input.Search)
	if utf8.RuneCountInString(search) > 200 || strings.ContainsRune(search, '\x00') {
		return nil, errors.New("search must be at most 200 characters and contain no nul bytes")
	}
	if search != "" {
		query.Set("search", search)
	}
	for name, id := range map[string]*int64{"feed_id": input.FeedID, "category_id": input.CategoryID} {
		if id == nil {
			continue
		}
		if *id < 1 {
			return nil, fmt.Errorf("%s must be a positive integer", name)
		}
		query.Set(name, strconv.FormatInt(*id, 10))
	}
	for name, bound := range map[string]*time.Time{
		"published_after": input.PublishedAfter, "published_before": input.PublishedBefore,
	} {
		if bound == nil {
			continue
		}
		if bound.Unix() <= 0 || bound.Nanosecond() != 0 {
			return nil, fmt.Errorf("%s must be a whole-second rfc3339 timestamp after the unix epoch", name)
		}
		query.Set(name, strconv.FormatInt(bound.Unix(), 10))
	}
	if input.PublishedBefore != nil && input.PublishedAfter != nil &&
		!input.PublishedAfter.Before(*input.PublishedBefore) {
		return nil, errors.New("published_before must be later than published_after")
	}
	return query, nil
}

func (api *miniflux) listEntries(ctx context.Context, _ *mcp.CallToolRequest, input entryInput) (*mcp.CallToolResult, entryPage, error) {
	limit, err := input.limit()
	if err != nil {
		return nil, entryPage{}, err
	}
	query, err := input.query(limit)
	if err != nil {
		return nil, entryPage{}, err
	}
	var data struct {
		Entries []storedEntry `json:"entries"`
		Total   *int          `json:"total"`
	}
	ctx, cancel := context.WithTimeout(ctx, requestTimeout)
	defer cancel()
	for {
		err := api.get(ctx, "entries", query, &data)
		if err == nil {
			break
		}
		if !errors.Is(err, errResponseTooLarge) {
			return nil, entryPage{}, err
		}
		if limit == 1 {
			result, err := api.oversizedEntryPage(ctx, query, input.Offset)
			return nil, result, err
		}
		limit /= 2
		query.Set("limit", strconv.Itoa(limit))
	}
	if data.Total == nil {
		return nil, entryPage{}, errors.New("miniflux api response is missing the entry total")
	}
	count := min(len(data.Entries), limit)
	items := make([]entry, 0, count)
	for _, stored := range data.Entries[:count] {
		item := stored.entry
		item.Title = boundedText(item.Title, maxTitleChars)
		item.URL = articleURL(item.URL)
		item.Excerpt = excerpt(stored.Content)
		if item.Feed != nil {
			item.Feed.cleanTitles()
		}
		items = append(items, item)
	}
	return nil, entryPage{page: resultPage(items, *data.Total, input.Offset, count)}, nil
}

func (api *miniflux) oversizedEntryPage(ctx context.Context, query url.Values, offset int) (entryPage, error) {
	var data struct {
		EntryIDs []int64 `json:"entry_ids"`
		Total    *int    `json:"total"`
	}
	if err := api.get(ctx, "entries/ids", query, &data); err != nil {
		return entryPage{}, err
	}
	if data.Total == nil {
		return entryPage{}, errors.New("miniflux api response is missing the entry total")
	}
	if len(data.EntryIDs) == 0 && offset >= *data.Total {
		return entryPage{page: resultPage[entry](nil, *data.Total, offset, 0)}, nil
	}
	if len(data.EntryIDs) != 1 || data.EntryIDs[0] < 1 {
		return entryPage{}, errors.New("miniflux api did not identify the oversized entry")
	}
	return entryPage{
		page:             resultPage[entry](nil, *data.Total, offset, 1),
		OversizedEntryID: data.EntryIDs[0],
	}, nil
}

func (api *miniflux) listFeeds(ctx context.Context, _ *mcp.CallToolRequest, input pageInput) (*mcp.CallToolResult, page[feed], error) {
	limit, err := input.limit()
	if err != nil {
		return nil, page[feed]{}, err
	}
	var feeds []feed
	if err := api.get(ctx, "feeds", nil, &feeds); err != nil {
		return nil, page[feed]{}, err
	}
	slices.SortFunc(feeds, func(a, b feed) int { return cmp.Compare(a.ID, b.ID) })
	start, end := pageRange(len(feeds), input.Offset, limit)
	for i := start; i < end; i++ {
		feeds[i].cleanTitles()
	}
	return nil, resultPage(feeds[start:end], len(feeds), input.Offset, end-start), nil
}

func (api *miniflux) listCategories(ctx context.Context, _ *mcp.CallToolRequest, input pageInput) (*mcp.CallToolResult, page[category], error) {
	limit, err := input.limit()
	if err != nil {
		return nil, page[category]{}, err
	}
	var categories []category
	if err := api.get(ctx, "categories", nil, &categories); err != nil {
		return nil, page[category]{}, err
	}
	slices.SortFunc(categories, func(a, b category) int { return cmp.Compare(a.ID, b.ID) })
	start, end := pageRange(len(categories), input.Offset, limit)
	for i := start; i < end; i++ {
		categories[i].Title = boundedText(categories[i].Title, maxTitleChars)
	}
	return nil, resultPage(categories[start:end], len(categories), input.Offset, end-start), nil
}

func pageRange(total, offset, limit int) (int, int) {
	return min(total, offset), min(total, offset+limit)
}

func (f *feed) cleanTitles() {
	f.Title = boundedText(f.Title, maxTitleChars)
	if f.Category != nil {
		f.Category.Title = boundedText(f.Category.Title, maxTitleChars)
	}
}

func articleURL(raw string) string {
	if len(raw) > 2048 {
		return ""
	}
	link, err := url.Parse(raw)
	if err != nil || (link.Scheme != "https" && link.Scheme != "http") || link.Hostname() == "" || link.User != nil {
		return ""
	}
	return raw
}

func boundedText(text string, maxChars int) string {
	text = strings.Join(strings.Fields(text), " ")
	for start := range text {
		if maxChars == 0 {
			return strings.TrimSpace(text[:start])
		}
		maxChars--
	}
	return text
}

func excerpt(content string) string {
	tokens := html.NewTokenizer(strings.NewReader(content))
	var text strings.Builder
	hidden := false
	for {
		kind := tokens.Next()
		switch kind {
		case html.ErrorToken:
			return boundedText(text.String(), maxExcerptChars)
		case html.TextToken:
			if !hidden {
				text.Write(tokens.Text())
			}
		case html.StartTagToken, html.EndTagToken, html.SelfClosingTagToken:
			tag, _ := tokens.TagName()
			switch string(tag) {
			case "script", "style":
				hidden = kind == html.StartTagToken
			case "p", "br", "hr", "div", "li", "blockquote", "pre", "h1", "h2", "h3", "h4", "h5", "h6",
				"table", "caption", "tr", "td", "th":
				text.WriteByte(' ')
			}
		}
	}
}
