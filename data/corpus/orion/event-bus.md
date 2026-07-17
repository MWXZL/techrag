# Event Bus

## Overview

Event Bus is the Orion Platform component for delivering durable events. It listens on TCP port 8085.

## Required configuration

The required environment variable is `BROKER_URL`. Startup fails before accepting
traffic when it is absent.

## Timeout model

The default request timeout is 10 seconds. Downstream timeouts must be lower
than 10 seconds.

## Health and dependencies

`GET /health/ready` reports readiness. The primary runtime dependency is Storage Service.

## Error handling

`E-BUS-429` means consumer backpressure. Resolve it by checking the request ID, dependency
health, and module configuration before retrying.

## Version 2.1 changes

Version 2.1 changes Event Bus to route exhausted events to a dead-letter topic.
