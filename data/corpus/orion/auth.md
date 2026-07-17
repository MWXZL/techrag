# Auth Service

## Overview

Auth Service is the Orion Platform component for issuing and validating access tokens. It listens on TCP port 8081.

## Required configuration

The required environment variable is `AUTH_SIGNING_KEY`. Startup fails before accepting
traffic when it is absent.

## Timeout model

The default request timeout is 5 seconds. Downstream timeouts must be lower
than 5 seconds.

## Health and dependencies

`GET /health/ready` reports readiness. The primary runtime dependency is Config Service.

## Error handling

`E-AUTH-401` means token clock skew. Resolve it by checking the request ID, dependency
health, and module configuration before retrying.

## Version 2.1 changes

Version 2.1 changes Auth Service to rotate signing keys without restart.
