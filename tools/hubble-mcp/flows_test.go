package main

import (
	"context"
	"encoding/json"
	"net"
	"strings"
	"testing"
	"time"

	"github.com/cilium/cilium/api/v1/flow"
	"github.com/cilium/cilium/api/v1/observer"
	"github.com/cilium/cilium/api/v1/relay"
	"github.com/modelcontextprotocol/go-sdk/mcp"
	"google.golang.org/grpc"
	"google.golang.org/grpc/codes"
	"google.golang.org/grpc/credentials/insecure"
	"google.golang.org/grpc/status"
	"google.golang.org/grpc/test/bufconn"
	"google.golang.org/protobuf/types/known/timestamppb"
)

const testPair = `"source":{"namespace":"web","kind":"Deployment","name":"frontend"},"destination":{"namespace":"data","kind":"StatefulSet","name":"backend"}`

func TestObserveFlows(t *testing.T) {
	ctx, session := connectTestServer(t, func(req *observer.GetFlowsRequest, stream observer.Observer_GetFlowsServer) error {
		filters := req.GetWhitelist()
		if len(filters) != 1 || req.GetFollow() || req.GetNumber() != 0 ||
			req.GetUntil().AsTime().Sub(req.GetSince().AsTime()) != time.Minute {
			t.Errorf("expected one bounded filter and the default lookback")
		}
		if len(filters) == 1 {
			filter := filters[0]
			if len(filter.GetSourcePod()) != 1 || filter.GetSourcePod()[0] != "web/" ||
				len(filter.GetDestinationPod()) != 1 || filter.GetDestinationPod()[0] != "data/" ||
				len(filter.GetSourceWorkload()) != 1 || filter.GetSourceWorkload()[0].GetName() != "frontend" ||
				filter.GetSourceWorkload()[0].GetKind() != "Deployment" ||
				len(filter.GetDestinationWorkload()) != 1 || filter.GetDestinationWorkload()[0].GetName() != "backend" ||
				filter.GetDestinationWorkload()[0].GetKind() != "StatefulSet" ||
				len(filter.GetVerdict()) != 1 || filter.GetVerdict()[0] != flow.Verdict_DROPPED {
				t.Errorf("expected both namespaced owners and forwarded drop filter")
			}
		}
		if mask := req.GetFieldMask(); !mask.IsValid(&flow.Flow{}) || len(mask.GetPaths()) != 7 {
			t.Errorf("expected a valid field mask with only the necessary metadata")
		}
		event := &flow.Flow{
			Time:           timestamppb.New(req.GetUntil().AsTime().Add(-time.Second)),
			Verdict:        flow.Verdict_DROPPED,
			DropReasonDesc: flow.DropReason_POLICY_DENIED,
			Source:         &flow.Endpoint{Namespace: "web", Workloads: []*flow.Workload{{Kind: "Deployment", Name: "frontend"}}},
			Destination:    &flow.Endpoint{Namespace: "data", Workloads: []*flow.Workload{{Kind: "StatefulSet", Name: "backend"}}},
			L7:             &flow.Layer7{Record: &flow.Layer7_Http{Http: &flow.HTTP{Url: "https://private.example"}}},
		}
		if err := sendFlow(stream, event); err != nil {
			return err
		}
		event.Source.Namespace = "same-owner-different-namespace"
		if err := sendFlow(stream, event); err != nil {
			return err
		}
		event.Source.Namespace = "web"
		event.DropReasonDesc = flow.DropReason_INVALID_SOURCE_IP
		event.Source.Workloads[0].Kind = "StatefulSet"
		if err := sendFlow(stream, event); err != nil {
			return err
		}
		event.Source.Workloads[0].Kind = "Deployment"
		event.Destination.Workloads[0].Kind = "Deployment"
		if err := sendFlow(stream, event); err != nil {
			return err
		}
		event.Destination.Workloads[0].Kind = "StatefulSet"
		event.DropReasonDesc = flow.DropReason_POLICY_DENIED
		for range 30 {
			if err := sendFlow(stream, event); err != nil {
				return err
			}
		}
		return nil
	})

	tools, err := session.ListTools(ctx, nil)
	if err != nil || len(tools.Tools) != 1 || !tools.Tools[0].Annotations.ReadOnlyHint {
		t.Fatalf("expected exactly one read-only tool, got %v, %v", tools, err)
	}
	result := callObserve(t, ctx, session, `{`+testPair+`,"drops_only":true}`)
	var data observation
	encoded, err := json.Marshal(result.StructuredContent)
	if err != nil {
		t.Fatal(err)
	}
	if err := json.Unmarshal(encoded, &data); err != nil {
		t.Fatal(err)
	}
	if len(data.Flows) != 30 || !data.Truncated || !data.ObservationGap {
		t.Fatalf("expected 30 rows, a truncation flag and a gap flag, got %d, %t, %t", len(data.Flows), data.Truncated, data.ObservationGap)
	}
	for _, row := range data.Flows {
		if row.Verdict != "DROPPED" || row.DropReason != "POLICY_DENIED" {
			t.Errorf("missing drop verdict or reason in projected row")
		}
	}
	fullResult, err := json.Marshal(result)
	if err != nil {
		t.Fatal(err)
	}
	if strings.Contains(string(fullResult), "private.example") || strings.Contains(string(fullResult), "same-owner-different-namespace") {
		t.Fatal("relay details escaped the metadata projection")
	}
}

func TestObserveEmptyCoverage(t *testing.T) {
	for _, state := range []relay.NodeState{relay.NodeState_NODE_CONNECTED, relay.NodeState_NODE_UNAVAILABLE} {
		t.Run(state.String(), func(t *testing.T) {
			ctx, session := connectTestServer(t, func(_ *observer.GetFlowsRequest, stream observer.Observer_GetFlowsServer) error {
				return stream.Send(&observer.GetFlowsResponse{
					ResponseTypes: &observer.GetFlowsResponse_NodeStatus{
						NodeStatus: &relay.NodeStatusEvent{StateChange: state},
					},
				})
			})
			result := callObserve(t, ctx, session, `{`+testPair+`}`)
			encoded, err := json.Marshal(result.StructuredContent)
			if err != nil {
				t.Fatal(err)
			}
			var data observation
			if err := json.Unmarshal(encoded, &data); err != nil {
				t.Fatal(err)
			}
			wantGap := state == relay.NodeState_NODE_UNAVAILABLE
			if data.Flows == nil || len(data.Flows) != 0 || data.Truncated || data.ObservationGap != wantGap {
				t.Fatalf("expected [] and observation_gap=%t, got %s", wantGap, encoded)
			}
		})
	}
}

func TestObservePartialResults(t *testing.T) {
	for _, tc := range []struct {
		name          string
		flows         int
		connected     int
		terminalCode  codes.Code
		wantToolError bool
	}{
		{name: "flow limit", flows: 2},
		{name: "response limit", flows: 1, connected: 512},
		{name: "deadline after a row", flows: 1, terminalCode: codes.DeadlineExceeded},
		{name: "deadline before rows", terminalCode: codes.DeadlineExceeded, wantToolError: true},
		{name: "cancellation after a row", flows: 1, terminalCode: codes.Canceled, wantToolError: true},
	} {
		t.Run(tc.name, func(t *testing.T) {
			ctx, session := connectTestServer(t, func(req *observer.GetFlowsRequest, stream observer.Observer_GetFlowsServer) error {
				for range tc.flows {
					if err := sendFlow(stream, &flow.Flow{
						Time:        timestamppb.New(req.GetUntil().AsTime().Add(-time.Second)),
						Verdict:     flow.Verdict_FORWARDED,
						Source:      &flow.Endpoint{Namespace: "web", Workloads: []*flow.Workload{{Kind: "Deployment", Name: "frontend"}}},
						Destination: &flow.Endpoint{Namespace: "data", Workloads: []*flow.Workload{{Kind: "StatefulSet", Name: "backend"}}},
					}); err != nil {
						return err
					}
				}
				for range tc.connected {
					if err := stream.Send(&observer.GetFlowsResponse{
						ResponseTypes: &observer.GetFlowsResponse_NodeStatus{
							NodeStatus: &relay.NodeStatusEvent{StateChange: relay.NodeState_NODE_CONNECTED},
						},
					}); err != nil {
						return err
					}
				}
				return status.Error(tc.terminalCode, "synthetic relay error")
			})
			result, err := session.CallTool(ctx, &mcp.CallToolParams{
				Name:      "observe_flows",
				Arguments: json.RawMessage(`{` + testPair + `,"limit":1}`),
			})
			if err != nil {
				t.Fatal(err)
			}
			if result.IsError != tc.wantToolError {
				t.Fatalf("expected isError=%t, got %t", tc.wantToolError, result.IsError)
			}
			if tc.wantToolError {
				return
			}
			encoded, err := json.Marshal(result.StructuredContent)
			if err != nil {
				t.Fatal(err)
			}
			var data observation
			if err := json.Unmarshal(encoded, &data); err != nil {
				t.Fatal(err)
			}
			if len(data.Flows) != 1 || !data.Truncated || !data.ObservationGap {
				t.Fatalf("expected one row and both flags, got %d rows, truncated=%t, observation_gap=%t", len(data.Flows), data.Truncated, data.ObservationGap)
			}
			if data.Flows[0].Verdict != "FORWARDED" {
				t.Errorf("expected the validated forwarded row, got verdict %q", data.Flows[0].Verdict)
			}
		})
	}
}

func TestObserveRejectsBroadQueries(t *testing.T) {
	ctx, session := connectTestServer(t, func(_ *observer.GetFlowsRequest, _ observer.Observer_GetFlowsServer) error {
		t.Error("an invalid query reached the relay")
		return nil
	})
	for _, arguments := range []string{
		`{"source":{"namespace":"web","kind":"Deployment","name":"frontend"}}`,
		`{` + strings.Replace(testPair, `,"kind":"Deployment"`, "", 1) + `}`,
		`{` + strings.Replace(testPair, `"Deployment"`, `"*"`, 1) + `}`,
		`{` + strings.Replace(testPair, `"web"`, `"*"`, 1) + `}`,
		`{` + strings.Replace(testPair, `"frontend"`, `""`, 1) + `}`,
		`{` + testPair + `,"lookback_seconds":301}`,
		`{` + testPair + `,"limit":101}`,
		`{` + testPair + `,"follow":true}`,
	} {
		result, err := session.CallTool(ctx, &mcp.CallToolParams{Name: "observe_flows", Arguments: json.RawMessage(arguments)})
		if err == nil && !result.IsError {
			t.Errorf("expected MCP to reject %s", arguments)
		}
	}
}

func callObserve(t *testing.T, ctx context.Context, session *mcp.ClientSession, arguments string) *mcp.CallToolResult {
	t.Helper()
	result, err := session.CallTool(ctx, &mcp.CallToolParams{Name: "observe_flows", Arguments: json.RawMessage(arguments)})
	if err != nil {
		t.Fatal(err)
	}
	if result.IsError {
		t.Fatalf("observe_flows failed: %+v", result.Content)
	}
	return result
}

type testRelay struct {
	observer.UnimplementedObserverServer
	getFlows func(*observer.GetFlowsRequest, observer.Observer_GetFlowsServer) error
}

func (s testRelay) GetFlows(req *observer.GetFlowsRequest, stream observer.Observer_GetFlowsServer) error {
	return s.getFlows(req, stream)
}

func sendFlow(stream observer.Observer_GetFlowsServer, event *flow.Flow) error {
	return stream.Send(&observer.GetFlowsResponse{ResponseTypes: &observer.GetFlowsResponse_Flow{Flow: event}})
}

func connectTestServer(t *testing.T, getFlows func(*observer.GetFlowsRequest, observer.Observer_GetFlowsServer) error) (context.Context, *mcp.ClientSession) {
	t.Helper()
	listener := bufconn.Listen(64 * 1024)
	grpcServer := grpc.NewServer()
	observer.RegisterObserverServer(grpcServer, testRelay{getFlows: getFlows})
	go func() { _ = grpcServer.Serve(listener) }()
	t.Cleanup(grpcServer.Stop)

	conn, err := grpc.NewClient("passthrough:///relay",
		grpc.WithContextDialer(func(ctx context.Context, _ string) (net.Conn, error) { return listener.DialContext(ctx) }),
		grpc.WithTransportCredentials(insecure.NewCredentials()),
	)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = conn.Close() })
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	t.Cleanup(cancel)
	clientTransport, serverTransport := mcp.NewInMemoryTransports()
	server := newServer(observer.NewObserverClient(conn))
	serverSession, err := server.Connect(ctx, serverTransport, nil)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = serverSession.Close() })
	client := mcp.NewClient(&mcp.Implementation{Name: "hubble-mcp-test", Version: "0.1.0"}, nil)
	session, err := client.Connect(ctx, clientTransport, nil)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = session.Close() })
	return ctx, session
}
