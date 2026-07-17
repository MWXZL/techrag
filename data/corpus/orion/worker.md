# Worker Service

## Overview

Worker Service is the Orion Platform component for executing asynchronous tools. It listens on TCP port 8082.

## Required configuration

The required environment variable is `WORKER_TOKEN`. Startup fails before accepting
traffic when it is absent.

## Timeout model

The default request timeout is 30 seconds. Downstream timeouts must be lower
than 30 seconds.

## Health and dependencies

`GET /health/ready` reports readiness. The primary runtime dependency is Event Bus.

## Error handling

`E-WORK-504` means tool execution timeout. Resolve it by checking the request ID, dependency
health, and module configuration before retrying.

## Version 2.1 changes

Version 2.1 changes Worker Service to attach request IDs to tool calls.
