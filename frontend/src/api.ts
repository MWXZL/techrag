export class ApiError extends Error {
  code: string;
  status: number;

  constructor(message: string, code = "REQUEST_FAILED", status = 0) {
    super(message);
    this.code = code;
    this.status = status;
  }
}

const baseUrl = import.meta.env.VITE_API_BASE_URL ?? "";

function headers(init?: HeadersInit): Headers {
  const value = new Headers(init);
  const token = localStorage.getItem("techrag_token");
  if (token) value.set("Authorization", `Bearer ${token}`);
  return value;
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const requestHeaders = headers(init.headers);
  if (init.body && !(init.body instanceof FormData)) {
    requestHeaders.set("Content-Type", "application/json");
  }
  const response = await fetch(`${baseUrl}${path}`, {
    ...init,
    headers: requestHeaders,
  });
  if (!response.ok) {
    let payload: { error?: { code?: string; message?: string } } = {};
    try {
      payload = await response.json();
    } catch {
      // Preserve the HTTP status when a proxy returns a non-JSON response.
    }
    throw new ApiError(
      payload.error?.message ?? `Request failed with status ${response.status}`,
      payload.error?.code,
      response.status,
    );
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export type SseEvent = { event: string; data: Record<string, unknown> };

export async function streamChat(
  payload: Record<string, unknown>,
  onEvent: (event: SseEvent) => void,
): Promise<void> {
  const response = await fetch(`${baseUrl}/api/v1/chat/stream`, {
    method: "POST",
    headers: headers({
      "Content-Type": "application/json",
      Accept: "text/event-stream",
    }),
    body: JSON.stringify(payload),
  });
  if (!response.ok || !response.body) {
    throw new ApiError(
      `Stream request failed with status ${response.status}`,
      "STREAM_FAILED",
      response.status,
    );
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { done, value } = await reader.read();
    buffer += decoder.decode(value ?? new Uint8Array(), { stream: !done });
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop() ?? "";
    for (const block of blocks) {
      const event = block.match(/^event:\s*(.+)$/m)?.[1] ?? "message";
      const raw = block.match(/^data:\s*(.+)$/m)?.[1];
      if (raw)
        onEvent({ event, data: JSON.parse(raw) as Record<string, unknown> });
    }
    if (done) break;
  }
}
