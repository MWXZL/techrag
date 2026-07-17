export type KnowledgeBase = {
  id: string;
  name: string;
  description: string | null;
  embedding_model: string;
  created_at: string;
};

export type Document = {
  id: string;
  knowledge_base_id: string;
  filename: string;
  title: string;
  document_type: string;
  project: string | null;
  version: string | null;
  module: string | null;
  status: string;
  visibility: string;
  ingestion_status: string;
  ingestion_duration_ms: number | null;
  error_message: string | null;
  chunk_count: number;
  created_at: string;
  updated_at: string;
};

export type Chunk = {
  id: string;
  ordinal: number;
  heading_path: string[];
  content: string;
  token_count: number;
};

export type DocumentDetail = Document & { chunks: Chunk[] };

export type Citation = {
  citation_id: number;
  chunk_id: string;
  document_id: string;
  title: string;
  heading_path: string[];
  content: string;
  retrieval_score: number | null;
  rerank_score: number | null;
};

export type Session = {
  id: string;
  knowledge_base_id: string;
  title: string;
  summary: string | null;
  created_at: string;
  updated_at: string;
};

export type Message = {
  id?: string;
  role: "user" | "assistant";
  content: string;
  citations: Citation[];
  request_id?: string | null;
  created_at?: string;
  pending?: boolean;
  error?: boolean;
};

export type ToolCall = {
  id: string;
  sequence: number;
  tool_name: string;
  arguments: Record<string, unknown>;
  result: Record<string, unknown>;
  status: string;
  error_code: string | null;
  latency_ms: number;
};

export type Trace = {
  request_id: string;
  knowledge_base_id: string;
  query: string;
  rewritten_query: string | null;
  operation: "chat" | "agent";
  replay_of: string | null;
  filters: Record<string, unknown>;
  retrieval_results: Record<string, unknown>[];
  answer: string | null;
  status: string;
  error_code: string | null;
  retrieval_latency_ms: number | null;
  generation_latency_ms: number | null;
  first_token_latency_ms: number | null;
  total_latency_ms: number | null;
  prompt: Record<string, unknown>;
  token_usage: Record<string, number>;
  created_at: string;
  tool_calls: ToolCall[];
};

export type EvaluationRun = {
  id: string;
  knowledge_base_id: string;
  name: string;
  mode: string;
  status: string;
  case_count: number;
  completed_count: number;
  configuration: Record<string, unknown>;
  metrics: Record<string, number>;
  created_at: string;
  results: Array<{
    id: string;
    case_id: string;
    category: string;
    question: string;
    case_metrics: Record<string, number | boolean>;
    latency_ms: number | null;
    error_code: string | null;
  }>;
};
