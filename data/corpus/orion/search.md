# Search Service

## Overview

Search Service is the Orion Platform component for querying indexed technical records. It listens on TCP port 8088.

## Required configuration

The required environment variable is `SEARCH_INDEX_URL`. Startup fails before accepting
traffic when it is absent.

## Timeout model

The default request timeout is 25 seconds. Downstream timeouts must be lower
than 25 seconds.

## Health and dependencies

`GET /health/ready` reports readiness. The primary runtime dependency is Event Bus.

## Error handling

`E-SEARCH-408` means expired pagination cursor. Resolve it by checking the request ID, dependency
health, and module configuration before retrying.

## Version 2.1 changes

Version 2.1 changes Search Service to use signed stateless cursors.
