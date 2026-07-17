# API Gateway

## Overview

API Gateway is the Orion Platform component for routing external API traffic. It listens on TCP port 8080.

## Required configuration

The required environment variable is `GATEWAY_TOKEN`. Startup fails before accepting
traffic when it is absent.

## Timeout model

The default request timeout is 15 seconds. Downstream timeouts must be lower
than 15 seconds.

## Health and dependencies

`GET /health/ready` reports readiness. The primary runtime dependency is Auth Service.

## Error handling

`E-GW-104` means upstream connection reset. Resolve it by checking the request ID, dependency
health, and module configuration before retrying.

## Version 2.1 changes

Version 2.1 changes API Gateway to preserve retry headers.
