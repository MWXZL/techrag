# Worker Service Guide

Worker Service executes asynchronous tool calls for the Agent runtime.

## Required environment variables

The service requires `WORKER_TOKEN`, `DATABASE_URL`, and `TOOL_TIMEOUT_SECONDS`.
For production, set `TOOL_TIMEOUT_SECONDS` to `30` unless a tool has a documented
long-running profile.

## Tool call timeout

When a tool call times out, first verify that the worker can reach the tool endpoint.
Then compare `TOOL_TIMEOUT_SECONDS` with the timeout configured by the Agent API.
The Agent API timeout must be greater than the worker timeout.

```text
Agent API timeout > Worker timeout > Tool connection timeout
```

## Version 2.1 changes

Version 2.1 adds a request ID to every tool invocation. Search the Worker and Agent API
logs with the same request ID before retrying a failed operation.
