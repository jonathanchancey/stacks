package main

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"slices"
	"time"

	"github.com/cilium/cilium/api/v1/flow"
	"github.com/cilium/cilium/api/v1/observer"
	"github.com/cilium/cilium/api/v1/relay"
	"github.com/modelcontextprotocol/go-sdk/mcp"
	"google.golang.org/grpc/codes"
	"google.golang.org/grpc/status"
	"google.golang.org/protobuf/types/known/fieldmaskpb"
	"google.golang.org/protobuf/types/known/timestamppb"
)

const observeInputSchema = `{
  "type": "object",
  "additionalProperties": false,
  "required": ["source", "destination"],
  "properties": {
    "source": {"$ref": "#/$defs/workload"},
    "destination": {"$ref": "#/$defs/workload"},
    "lookback_seconds": {"type": "integer", "minimum": 1, "maximum": 300, "default": 60},
    "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 30},
    "drops_only": {"type": "boolean", "default": false}
  },
  "$defs": {
    "workload": {
      "type": "object",
      "additionalProperties": false,
      "required": ["namespace", "kind", "name"],
      "properties": {
        "namespace": {"type": "string", "maxLength": 63, "pattern": "^[a-z0-9]([-a-z0-9]*[a-z0-9])?$"},
        "kind": {"type": "string", "maxLength": 63, "pattern": "^[A-Za-z]([-A-Za-z0-9]*[A-Za-z0-9])?$"},
        "name": {"type": "string", "maxLength": 253, "pattern": "^[a-z0-9]([-a-z0-9]*[a-z0-9])?(\\.[a-z0-9]([-a-z0-9]*[a-z0-9])?)*$"}
      }
    }
  }
}`

type workload struct {
	Namespace string `json:"namespace"`
	Kind      string `json:"kind"`
	Name      string `json:"name"`
}

func (w workload) matches(endpoint *flow.Endpoint) bool {
	return endpoint.GetNamespace() == w.Namespace && slices.ContainsFunc(endpoint.GetWorkloads(), func(owner *flow.Workload) bool {
		return owner.GetKind() == w.Kind && owner.GetName() == w.Name
	})
}

type observeInput struct {
	Source          workload `json:"source"`
	Destination     workload `json:"destination"`
	LookbackSeconds int      `json:"lookback_seconds"`
	Limit           int      `json:"limit"`
	DropsOnly       bool     `json:"drops_only"`
}

type observedFlow struct {
	Time       time.Time `json:"time"`
	Verdict    string    `json:"verdict"`
	DropReason string    `json:"drop_reason,omitempty"`
}

type observation struct {
	Since          time.Time      `json:"since"`
	Until          time.Time      `json:"until"`
	Flows          []observedFlow `json:"flows"`
	Truncated      bool           `json:"truncated" jsonschema:"the query stopped at its flow limit, response limit, or deadline"`
	ObservationGap bool           `json:"observation_gap" jsonschema:"available results may be incomplete because of relay coverage or the query ending early"`
}

func newServer(observerClient observer.ObserverClient) *mcp.Server {
	server := mcp.NewServer(&mcp.Implementation{Name: "hubble-mcp", Version: "0.1.0"}, nil)
	active := make(chan struct{}, 2)
	mcp.AddTool(server, &mcp.Tool{
		Name:        "observe_flows",
		Description: "Read recent Hubble flow verdicts in one direction between two known Kubernetes workload owners. Match exact namespaces, kinds, and owner names. Returns retained flow events and any reported drop reasons. An empty result cannot establish that traffic was absent.",
		InputSchema: json.RawMessage(observeInputSchema),
		Annotations: &mcp.ToolAnnotations{ReadOnlyHint: true},
	}, func(ctx context.Context, _ *mcp.CallToolRequest, input observeInput) (*mcp.CallToolResult, observation, error) {
		select {
		case active <- struct{}{}:
			defer func() { <-active }()
		default:
			return nil, observation{}, errors.New("two hubble queries are already running")
		}
		result, err := observe(ctx, observerClient, input)
		return nil, result, err
	})
	return server
}

func observe(ctx context.Context, client observer.ObserverClient, input observeInput) (observation, error) {
	ctx, cancel := context.WithTimeout(ctx, 5*time.Second)
	defer cancel()

	until := time.Now().UTC()
	since := until.Add(-time.Duration(input.LookbackSeconds) * time.Second)
	filter := &flow.FlowFilter{
		SourcePod:           []string{input.Source.Namespace + "/"},
		DestinationPod:      []string{input.Destination.Namespace + "/"},
		SourceWorkload:      []*flow.Workload{{Kind: input.Source.Kind, Name: input.Source.Name}},
		DestinationWorkload: []*flow.Workload{{Kind: input.Destination.Kind, Name: input.Destination.Name}},
	}
	if input.DropsOnly {
		filter.Verdict = []flow.Verdict{flow.Verdict_DROPPED}
	}
	stream, err := client.GetFlows(ctx, &observer.GetFlowsRequest{
		Since:     timestamppb.New(since),
		Until:     timestamppb.New(until),
		Whitelist: []*flow.FlowFilter{filter},
		FieldMask: &fieldmaskpb.FieldMask{Paths: []string{
			"time", "verdict", "drop_reason_desc", "source.namespace", "source.workloads",
			"destination.namespace", "destination.workloads",
		}},
	})
	if err != nil {
		return observation{}, fmt.Errorf("could not query hubble relay (%s)", status.Code(err))
	}

	result := observation{Since: since, Until: until, Flows: make([]observedFlow, 0, input.Limit)}
	peerSeen := false
responses:
	for range 512 {
		response, err := stream.Recv()
		if errors.Is(err, io.EOF) {
			result.ObservationGap = result.ObservationGap || !peerSeen
			return result, nil
		}
		if err != nil {
			code := status.Code(err)
			if code == codes.DeadlineExceeded && len(result.Flows) > 0 {
				break
			}
			return observation{}, fmt.Errorf("could not read hubble relay (%s). check the port-forward and try a shorter lookback", code)
		}

		switch message := response.GetResponseTypes().(type) {
		case *observer.GetFlowsResponse_Flow:
			event := message.Flow
			when := event.GetTime().AsTime()
			verdict := event.GetVerdict()
			if !event.GetTime().IsValid() || when.Before(since) || when.After(until) ||
				!input.Source.matches(event.GetSource()) || !input.Destination.matches(event.GetDestination()) ||
				(input.DropsOnly && verdict != flow.Verdict_DROPPED) {
				result.ObservationGap = true
				continue
			}
			if len(result.Flows) == input.Limit {
				break responses
			}
			peerSeen = true
			row := observedFlow{Time: when, Verdict: verdict.String()}
			if verdict == flow.Verdict_DROPPED {
				row.DropReason = event.GetDropReasonDesc().String()
			}
			result.Flows = append(result.Flows, row)
		case *observer.GetFlowsResponse_NodeStatus:
			if message.NodeStatus.GetStateChange() == relay.NodeState_NODE_CONNECTED {
				peerSeen = true
			} else {
				result.ObservationGap = true
			}
		case *observer.GetFlowsResponse_LostEvents:
			result.ObservationGap = true
		}
	}
	result.Truncated = true
	result.ObservationGap = true
	return result, nil
}
