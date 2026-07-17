import {
  Activity,
  Bot,
  Box,
  Check,
  ChevronRight,
  CircleAlert,
  Clock3,
  Database,
  FileCode2,
  FileSearch,
  Files,
  FlaskConical,
  Gauge,
  Layers3,
  LoaderCircle,
  Menu,
  MessageSquareText,
  PanelLeftClose,
  Play,
  Plus,
  RefreshCw,
  RotateCcw,
  Search,
  Send,
  Settings2,
  ShieldCheck,
  Upload,
  X,
} from "lucide-react";
import {
  FormEvent,
  ReactNode,
  useCallback,
  useEffect,
  useMemo,
  useState,
} from "react";
import { api, ApiError, streamChat } from "./api";
import type {
  Citation,
  Document,
  DocumentDetail,
  EvaluationRun,
  KnowledgeBase,
  Message,
  Session,
  Trace,
} from "./types";

type View = "documents" | "chat" | "agent" | "observability";

const NAV_ITEMS: Array<{ id: View; label: string; icon: typeof Files }> = [
  { id: "documents", label: "文档", icon: Files },
  { id: "chat", label: "问答", icon: MessageSquareText },
  { id: "agent", label: "排障 Agent", icon: Bot },
  { id: "observability", label: "观测与评测", icon: Activity },
];

const FORMAL_RUNS = [
  {
    mode: "Dense",
    id: "d1e2d2e4-8469-4cfb-97a6-8be1f2529f61",
    recall: 0.9417,
    mrr: 0.934,
    ndcg: 0.9427,
    p95: 49.17,
  },
  {
    mode: "Hybrid",
    id: "ea89c6e2-fe1a-4f20-95ec-d8be5454e6ac",
    recall: 1,
    mrr: 0.9958,
    ndcg: 0.9896,
    p95: 52.84,
  },
  {
    mode: "Hybrid + Rerank",
    id: "b28afa41-d8eb-4c15-8455-567445774b58",
    recall: 0.9833,
    mrr: 0.8611,
    ndcg: 0.888,
    p95: 314.71,
  },
  {
    mode: "Hybrid · No Filter",
    id: "22128b6a-bbff-47f5-a260-9cd32061c2ef",
    recall: 0.7958,
    mrr: 0.6726,
    ndcg: 0.713,
    p95: 49.79,
  },
];

function formatDate(value: string): string {
  return new Intl.DateTimeFormat("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(value));
}

function shortId(value: string): string {
  return value.slice(0, 8);
}

function errorText(error: unknown): string {
  return error instanceof ApiError
    ? `${error.code}: ${error.message}`
    : "请求失败，请检查服务状态";
}

function IconButton({
  label,
  children,
  onClick,
  disabled,
}: {
  label: string;
  children: ReactNode;
  onClick?: () => void;
  disabled?: boolean;
}) {
  return (
    <button
      className="icon-button"
      type="button"
      title={label}
      aria-label={label}
      onClick={onClick}
      disabled={disabled}
    >
      {children}
    </button>
  );
}

function StatusPill({ value }: { value: string }) {
  const ok = ["active", "completed", "succeeded", "ready"].includes(value);
  const pending = ["running", "processing", "pending"].includes(value);
  return (
    <span
      className={`status-pill ${ok ? "ok" : pending ? "pending" : "error"}`}
    >
      <span />
      {value}
    </span>
  );
}

function ErrorBanner({ message }: { message: string }) {
  return (
    <div className="error-banner">
      <CircleAlert size={16} /> <span>{message}</span>
    </div>
  );
}

function EmptyState({
  icon,
  title,
  action,
}: {
  icon: ReactNode;
  title: string;
  action?: ReactNode;
}) {
  return (
    <div className="empty-state">
      {icon}
      <strong>{title}</strong>
      {action}
    </div>
  );
}

function Modal({
  title,
  children,
  onClose,
  wide = false,
}: {
  title: string;
  children: ReactNode;
  onClose: () => void;
  wide?: boolean;
}) {
  return (
    <div className="modal-backdrop" role="presentation" onMouseDown={onClose}>
      <section
        className={`modal ${wide ? "wide" : ""}`}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        onMouseDown={(event) => event.stopPropagation()}
      >
        <header>
          <h2>{title}</h2>
          <IconButton label="关闭" onClick={onClose}>
            <X size={18} />
          </IconButton>
        </header>
        <div className="modal-body">{children}</div>
      </section>
    </div>
  );
}

export default function App() {
  const [view, setView] = useState<View>("documents");
  const [knowledgeBases, setKnowledgeBases] = useState<KnowledgeBase[]>([]);
  const [knowledgeBaseId, setKnowledgeBaseId] = useState("");
  const [ready, setReady] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(() => window.innerWidth > 820);
  const [createOpen, setCreateOpen] = useState(false);
  const [error, setError] = useState("");

  const loadKnowledgeBases = useCallback(async () => {
    try {
      const items = await api<KnowledgeBase[]>("/api/v1/knowledge-bases");
      setKnowledgeBases(items);
      setKnowledgeBaseId((current) => current || items[0]?.id || "");
      setError("");
    } catch (requestError) {
      setError(errorText(requestError));
    }
  }, []);

  useEffect(() => {
    void loadKnowledgeBases();
    api<{ status: string }>("/ready")
      .then(() => setReady(true))
      .catch(() => setReady(false));
  }, [loadKnowledgeBases]);

  const selectedKnowledgeBase = knowledgeBases.find(
    (item) => item.id === knowledgeBaseId,
  );

  return (
    <div className={`app-shell ${sidebarOpen ? "" : "sidebar-collapsed"}`}>
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">
            <Layers3 size={21} />
          </div>
          <div>
            <strong>TechRAG</strong>
            <span>研发知识控制台</span>
          </div>
        </div>
        <nav>
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <button
                key={item.id}
                className={view === item.id ? "active" : ""}
                onClick={() => {
                  setView(item.id);
                  if (window.innerWidth <= 820) setSidebarOpen(false);
                }}
                title={item.label}
              >
                <Icon size={18} />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>
        <div className="sidebar-foot">
          <div className="service-state">
            <span className={ready ? "online" : "offline"} />
            <div>
              <strong>{ready ? "服务正常" : "服务离线"}</strong>
              <small>API · PostgreSQL · Qdrant</small>
            </div>
          </div>
          <button
            className="collapse-button"
            onClick={() => setSidebarOpen((value) => !value)}
            title="收起侧栏"
          >
            <PanelLeftClose size={18} />
            <span>收起侧栏</span>
          </button>
        </div>
      </aside>

      <main>
        <header className="topbar">
          <IconButton
            label="打开导航"
            onClick={() => setSidebarOpen((value) => !value)}
          >
            <Menu size={19} />
          </IconButton>
          <div className="kb-selector">
            <Database size={16} />
            <select
              aria-label="当前知识库"
              value={knowledgeBaseId}
              onChange={(event) => setKnowledgeBaseId(event.target.value)}
            >
              <option value="">选择知识库</option>
              {knowledgeBases.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
          </div>
          <button
            className="button secondary compact"
            onClick={() => setCreateOpen(true)}
          >
            <Plus size={16} />
            知识库
          </button>
          <a
            className="docs-link"
            href="/docs"
            target="_blank"
            rel="noreferrer"
          >
            <FileCode2 size={16} />
            API
          </a>
        </header>
        {error && (
          <div className="global-error">
            <ErrorBanner message={error} />
          </div>
        )}
        {!knowledgeBaseId ? (
          <EmptyState
            icon={<Database size={28} />}
            title="创建或选择知识库"
            action={
              <button
                className="button primary"
                onClick={() => setCreateOpen(true)}
              >
                <Plus size={16} />
                新建知识库
              </button>
            }
          />
        ) : (
          <div className="view-host">
            {view === "documents" && (
              <DocumentsView
                knowledgeBaseId={knowledgeBaseId}
                knowledgeBase={selectedKnowledgeBase}
              />
            )}
            {view === "chat" && <ChatView knowledgeBaseId={knowledgeBaseId} />}
            {view === "agent" && (
              <AgentView knowledgeBaseId={knowledgeBaseId} />
            )}
            {view === "observability" && (
              <ObservabilityView knowledgeBaseId={knowledgeBaseId} />
            )}
          </div>
        )}
      </main>
      {createOpen && (
        <CreateKnowledgeBase
          onClose={() => setCreateOpen(false)}
          onCreated={async (item) => {
            await loadKnowledgeBases();
            setKnowledgeBaseId(item.id);
            setCreateOpen(false);
          }}
        />
      )}
    </div>
  );
}

function CreateKnowledgeBase({
  onClose,
  onCreated,
}: {
  onClose: () => void;
  onCreated: (item: KnowledgeBase) => void;
}) {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      onCreated(
        await api<KnowledgeBase>("/api/v1/knowledge-bases", {
          method: "POST",
          body: JSON.stringify({ name, description: description || null }),
        }),
      );
    } catch (requestError) {
      setError(errorText(requestError));
      setBusy(false);
    }
  }
  return (
    <Modal title="新建知识库" onClose={onClose}>
      <form className="form-stack" onSubmit={submit}>
        {error && <ErrorBanner message={error} />}
        <label>
          名称
          <input
            value={name}
            onChange={(event) => setName(event.target.value)}
            required
            maxLength={160}
          />
        </label>
        <label>
          描述
          <textarea
            value={description}
            onChange={(event) => setDescription(event.target.value)}
            rows={4}
            maxLength={2000}
          />
        </label>
        <div className="form-actions">
          <button className="button secondary" type="button" onClick={onClose}>
            取消
          </button>
          <button className="button primary" disabled={busy}>
            {busy && <LoaderCircle className="spin" size={16} />}创建
          </button>
        </div>
      </form>
    </Modal>
  );
}

function DocumentsView({
  knowledgeBaseId,
  knowledgeBase,
}: {
  knowledgeBaseId: string;
  knowledgeBase?: KnowledgeBase;
}) {
  const [documents, setDocuments] = useState<Document[]>([]);
  const [detail, setDetail] = useState<DocumentDetail | null>(null);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [loading, setLoading] = useState(true);
  const [actionBusy, setActionBusy] = useState(false);
  const [error, setError] = useState("");
  const load = useCallback(async () => {
    setLoading(true);
    try {
      setDocuments(
        await api<Document[]>(
          `/api/v1/knowledge-bases/${knowledgeBaseId}/documents`,
        ),
      );
      setError("");
    } catch (requestError) {
      setError(errorText(requestError));
    } finally {
      setLoading(false);
    }
  }, [knowledgeBaseId]);
  useEffect(() => {
    void load();
  }, [load]);

  async function openDocument(document: Document) {
    try {
      setDetail(
        await api<DocumentDetail>(
          `/api/v1/knowledge-bases/${knowledgeBaseId}/documents/${document.id}`,
        ),
      );
    } catch (requestError) {
      setError(errorText(requestError));
    }
  }

  async function reindexDocument() {
    if (!detail) return;
    setActionBusy(true);
    setError("");
    try {
      await api(
        `/api/v1/knowledge-bases/${knowledgeBaseId}/documents/${detail.id}/reindex`,
        { method: "POST" },
      );
      setDetail(null);
      await load();
    } catch (requestError) {
      setError(errorText(requestError));
    } finally {
      setActionBusy(false);
    }
  }

  async function deleteDocument() {
    if (!detail || !window.confirm(`确认删除“${detail.title}”及其全部索引？`))
      return;
    setActionBusy(true);
    setError("");
    try {
      await api(
        `/api/v1/knowledge-bases/${knowledgeBaseId}/documents/${detail.id}`,
        { method: "DELETE" },
      );
      setDetail(null);
      await load();
    } catch (requestError) {
      setError(errorText(requestError));
    } finally {
      setActionBusy(false);
    }
  }

  const chunkCount = detail?.chunks.length;
  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <p className="eyebrow">KNOWLEDGE BASE</p>
          <h1>{knowledgeBase?.name ?? "文档管理"}</h1>
          <p>{knowledgeBase?.description ?? knowledgeBase?.embedding_model}</p>
        </div>
        <button className="button primary" onClick={() => setUploadOpen(true)}>
          <Upload size={17} />
          上传文档
        </button>
      </div>
      <div className="metric-strip">
        <div>
          <span>文档总数</span>
          <strong>{documents.length}</strong>
        </div>
        <div>
          <span>已就绪</span>
          <strong>
            {
              documents.filter((item) => item.ingestion_status === "succeeded")
                .length
            }
          </strong>
        </div>
        <div>
          <span>Chunk 总数</span>
          <strong>
            {documents.reduce((total, item) => total + item.chunk_count, 0)}
          </strong>
        </div>
        <div>
          <span>向量模型</span>
          <strong className="metric-model">
            {knowledgeBase?.embedding_model.split("/").at(-1) ?? "-"}
          </strong>
        </div>
      </div>
      <div className="section-toolbar">
        <div className="section-title">
          <Files size={18} />
          <h2>文档索引</h2>
        </div>
        <IconButton
          label="刷新文档"
          onClick={() => void load()}
          disabled={loading}
        >
          <RefreshCw className={loading ? "spin" : ""} size={17} />
        </IconButton>
      </div>
      {error && <ErrorBanner message={error} />}
      {loading ? (
        <div className="loading-row">
          <LoaderCircle className="spin" size={18} />
          读取索引
        </div>
      ) : documents.length === 0 ? (
        <EmptyState
          icon={<FileSearch size={28} />}
          title="暂无文档"
          action={
            <button
              className="button primary"
              onClick={() => setUploadOpen(true)}
            >
              <Upload size={16} />
              上传文档
            </button>
          }
        />
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>文档</th>
                <th>项目 / 模块</th>
                <th>版本</th>
                <th>Chunks</th>
                <th>权限</th>
                <th>摄取状态</th>
                <th>处理耗时</th>
                <th>更新时间</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {documents.map((document) => (
                <tr
                  key={document.id}
                  onClick={() => void openDocument(document)}
                >
                  <td>
                    <div className="file-cell">
                      <FileCode2 size={18} />
                      <div>
                        <strong>{document.title}</strong>
                        <span>
                          {document.filename} ·{" "}
                          {document.document_type.toUpperCase()}
                        </span>
                      </div>
                    </div>
                  </td>
                  <td>
                    {[document.project, document.module]
                      .filter(Boolean)
                      .join(" / ") || "-"}
                  </td>
                  <td>
                    <code>{document.version ?? "-"}</code>
                  </td>
                  <td>{document.chunk_count}</td>
                  <td>
                    <span className="visibility">
                      <ShieldCheck size={14} />
                      {document.visibility}
                    </span>
                  </td>
                  <td>
                    <StatusPill value={document.ingestion_status} />
                  </td>
                  <td>
                    {document.ingestion_duration_ms?.toFixed(1) ?? "-"} ms
                  </td>
                  <td>{formatDate(document.updated_at)}</td>
                  <td>
                    <ChevronRight size={16} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {detail && (
        <Modal title={detail.title} onClose={() => setDetail(null)} wide>
          <div className="document-detail-actions">
            <div className="detail-meta">
              <span>{detail.filename}</span>
              <span>{detail.document_type.toUpperCase()}</span>
              <span>{chunkCount} chunks</span>
              <span>{detail.status}</span>
              <span>{detail.ingestion_duration_ms?.toFixed(1) ?? "-"} ms</span>
              <span>{detail.visibility}</span>
            </div>
            <div>
              <button
                className="button secondary compact"
                onClick={() => void reindexDocument()}
                disabled={actionBusy}
              >
                <RefreshCw className={actionBusy ? "spin" : ""} size={15} />
                重建索引
              </button>
              <button
                className="button danger compact"
                onClick={() => void deleteDocument()}
                disabled={actionBusy}
              >
                删除文档
              </button>
            </div>
          </div>
          {detail.error_message && (
            <ErrorBanner message={detail.error_message} />
          )}
          <div className="chunk-list">
            {detail.chunks.map((chunk) => (
              <article key={chunk.id}>
                <header>
                  <strong>
                    #{chunk.ordinal + 1}{" "}
                    {chunk.heading_path.join(" / ") || "正文"}
                  </strong>
                  <span>{chunk.token_count} tokens</span>
                </header>
                <p>{chunk.content}</p>
                <code>{chunk.id}</code>
              </article>
            ))}
          </div>
        </Modal>
      )}
      {uploadOpen && (
        <UploadDocument
          knowledgeBaseId={knowledgeBaseId}
          onClose={() => setUploadOpen(false)}
          onUploaded={() => {
            setUploadOpen(false);
            void load();
          }}
        />
      )}
    </div>
  );
}

function UploadDocument({
  knowledgeBaseId,
  onClose,
  onUploaded,
}: {
  knowledgeBaseId: string;
  onClose: () => void;
  onUploaded: () => void;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [documentType, setDocumentType] = useState("guide");
  const [visibility, setVisibility] = useState("private");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file) return;
    setBusy(true);
    setError("");
    const form = new FormData(event.currentTarget);
    form.set("file", file);
    form.set("document_type", documentType);
    try {
      await api(`/api/v1/knowledge-bases/${knowledgeBaseId}/documents`, {
        method: "POST",
        body: form,
      });
      onUploaded();
    } catch (requestError) {
      setError(errorText(requestError));
      setBusy(false);
    }
  }
  return (
    <Modal title="上传并索引" onClose={onClose}>
      <form className="form-stack" onSubmit={submit}>
        {error && <ErrorBanner message={error} />}
        <label className="drop-zone">
          <Upload size={24} />
          <strong>{file?.name ?? "选择文档"}</strong>
          <span>PDF · Markdown · HTML · JSON · TXT</span>
          <input
            type="file"
            accept=".pdf,.md,.markdown,.html,.htm,.json,.txt"
            onChange={(event) => setFile(event.target.files?.[0] ?? null)}
            required
          />
        </label>
        <div className="form-grid">
          <label>
            文档类型
            <input
              value={documentType}
              onChange={(event) => setDocumentType(event.target.value)}
              placeholder="guide / api / incident"
              required
            />
          </label>
          <label>
            项目
            <input name="project" placeholder="orion" />
          </label>
          <label>
            模块
            <input name="module" placeholder="gateway" />
          </label>
          <label>
            版本
            <input name="version" placeholder="v2.4" />
          </label>
            <label>
              文档状态
              <select name="document_status" defaultValue="active">
                <option value="active">active</option>
                <option value="draft">draft</option>
                <option value="deprecated">deprecated</option>
              </select>
            </label>
            <label>
              权限
            <select
              name="visibility"
              value={visibility}
              onChange={(event) => setVisibility(event.target.value)}
            >
              <option value="private">private</option>
              <option value="public">public</option>
              <option value="group">group</option>
            </select>
          </label>
          {visibility === "group" && (
            <label>
              用户组 UUID（JSON 数组）
              <input
                name="allowed_group_ids"
                placeholder={'["uuid"]'}
                required
              />
            </label>
          )}
        </div>
        <div className="form-actions">
          <button className="button secondary" type="button" onClick={onClose}>
            取消
          </button>
          <button className="button primary" disabled={!file || busy}>
            {busy ? (
              <LoaderCircle className="spin" size={16} />
            ) : (
              <Upload size={16} />
            )}
            上传并索引
          </button>
        </div>
      </form>
    </Modal>
  );
}

function ChatView({ knowledgeBaseId }: { knowledgeBaseId: string }) {
  const [sessions, setSessions] = useState<Session[]>([]);
  const [sessionId, setSessionId] = useState("");
  const [messages, setMessages] = useState<Message[]>([]);
  const [query, setQuery] = useState("");
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [filters, setFilters] = useState({
    project: "",
    version: "",
    module: "",
  });
  const [sending, setSending] = useState(false);
  const [streamState, setStreamState] = useState("就绪");
  const [error, setError] = useState("");
  const [activeCitation, setActiveCitation] = useState<Citation | null>(null);

  const loadSessions = useCallback(async () => {
    try {
      const items = (await api<Session[]>("/api/v1/sessions")).filter(
        (item) => item.knowledge_base_id === knowledgeBaseId,
      );
      setSessions(items);
      setSessionId((current) =>
        current && items.some((item) => item.id === current)
          ? current
          : (items[0]?.id ?? ""),
      );
    } catch (requestError) {
      setError(errorText(requestError));
    }
  }, [knowledgeBaseId]);

  useEffect(() => {
    setMessages([]);
    setSessionId("");
    void loadSessions();
  }, [loadSessions]);
  useEffect(() => {
    if (!sessionId) {
      setMessages([]);
      return;
    }
    api<Session & { messages: Message[] }>(`/api/v1/sessions/${sessionId}`)
      .then((detail) => setMessages(detail.messages))
      .catch((requestError) => setError(errorText(requestError)));
  }, [sessionId]);

  async function newSession(title = "新会话"): Promise<string> {
    const created = await api<Session>("/api/v1/sessions", {
      method: "POST",
      body: JSON.stringify({ knowledge_base_id: knowledgeBaseId, title }),
    });
    setSessions((current) => [created, ...current]);
    setSessionId(created.id);
    setMessages([]);
    return created.id;
  }

  function updateAssistant(id: string, update: (message: Message) => Message) {
    setMessages((current) =>
      current.map((message) => (message.id === id ? update(message) : message)),
    );
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    const value = query.trim();
    if (!value || sending) return;
    setSending(true);
    setError("");
    setQuery("");
    setStreamState("创建会话");
    let currentSessionId = sessionId;
    try {
      if (!currentSessionId)
        currentSessionId = await newSession(value.slice(0, 36));
      const assistantId = `pending-${Date.now()}`;
      setMessages((current) => [
        ...current,
        {
          id: `user-${Date.now()}`,
          role: "user",
          content: value,
          citations: [],
        },
        {
          id: assistantId,
          role: "assistant",
          content: "",
          citations: [],
          pending: true,
        },
      ]);
      await streamChat(
        {
          knowledge_base_id: knowledgeBaseId,
          session_id: currentSessionId,
          query: value,
          filters: {
            project: filters.project || null,
            version: filters.version || null,
            module: filters.module || null,
            status: "active",
          },
          candidate_limit: 20,
          top_k: 6,
        },
        ({ event: eventName, data }) => {
          if (eventName === "session")
            setStreamState(`请求 ${shortId(String(data.request_id))}`);
          if (eventName === "retrieval")
            setStreamState(
              data.status === "completed"
                ? `检索 ${data.latency_ms} ms`
                : "混合检索",
            );
          if (eventName === "citation")
            updateAssistant(assistantId, (message) => ({
              ...message,
              citations: [...message.citations, data as unknown as Citation],
            }));
          if (eventName === "token")
            updateAssistant(assistantId, (message) => ({
              ...message,
              content: message.content + String(data.content ?? ""),
            }));
          if (eventName === "done") {
            updateAssistant(assistantId, (message) => ({
              ...message,
              pending: false,
              request_id: String(data.request_id),
            }));
            setStreamState(data.abstained ? "已拒答" : "完成");
          }
          if (eventName === "error") {
            updateAssistant(assistantId, (message) => ({
              ...message,
              pending: false,
              error: true,
              content: `${data.code}: ${data.message}`,
            }));
            setStreamState("失败");
          }
        },
      );
      await loadSessions();
    } catch (requestError) {
      setError(errorText(requestError));
      setStreamState("失败");
    } finally {
      setSending(false);
    }
  }

  return (
    <div className="chat-layout">
      <aside className="session-panel">
        <div className="session-head">
          <strong>会话</strong>
          <IconButton label="新建会话" onClick={() => void newSession()}>
            <Plus size={17} />
          </IconButton>
        </div>
        <div className="session-list">
          {sessions.map((session) => (
            <button
              key={session.id}
              className={session.id === sessionId ? "active" : ""}
              onClick={() => setSessionId(session.id)}
            >
              <MessageSquareText size={16} />
              <span>
                <strong>{session.title}</strong>
                <small>{formatDate(session.updated_at)}</small>
              </span>
            </button>
          ))}
        </div>
      </aside>
      <section className="chat-main">
        <header className="chat-header">
          <div>
            <h1>技术文档问答</h1>
            <span className="stream-state">
              <span className={sending ? "pulse" : ""} />
              {streamState}
            </span>
          </div>
          <IconButton
            label="检索过滤"
            onClick={() => setFiltersOpen((value) => !value)}
          >
            <Settings2 size={18} />
          </IconButton>
        </header>
        {filtersOpen && (
          <div className="filter-bar">
            <label>
              项目
              <input
                value={filters.project}
                onChange={(event) =>
                  setFilters((value) => ({
                    ...value,
                    project: event.target.value,
                  }))
                }
              />
            </label>
            <label>
              版本
              <input
                value={filters.version}
                onChange={(event) =>
                  setFilters((value) => ({
                    ...value,
                    version: event.target.value,
                  }))
                }
              />
            </label>
            <label>
              模块
              <input
                value={filters.module}
                onChange={(event) =>
                  setFilters((value) => ({
                    ...value,
                    module: event.target.value,
                  }))
                }
              />
            </label>
          </div>
        )}
        {error && (
          <div className="chat-error">
            <ErrorBanner message={error} />
          </div>
        )}
        <div className="messages">
          {messages.length === 0 ? (
            <div className="chat-empty">
              <div className="chat-symbol">
                <MessageSquareText size={26} />
              </div>
              <h2>开始检索技术文档</h2>
              <div className="suggestions">
                <button
                  onClick={() =>
                    setQuery("Gateway 出现 GW-1042 错误时如何排查？")
                  }
                >
                  GW-1042 排障
                </button>
                <button
                  onClick={() => setQuery("v2.4 版本认证配置有哪些变化？")}
                >
                  版本差异
                </button>
                <button onClick={() => setQuery("如何配置 Webhook 重试策略？")}>
                  Webhook 重试
                </button>
              </div>
            </div>
          ) : (
            messages.map((message, index) => (
              <article
                className={`message ${message.role} ${message.error ? "message-error" : ""}`}
                key={message.id ?? index}
              >
                <div className="message-role">
                  {message.role === "assistant" ? (
                    <Bot size={17} />
                  ) : (
                    <span>你</span>
                  )}
                </div>
                <div className="message-content">
                  <p>
                    {message.content || (message.pending ? "正在生成..." : "")}
                  </p>
                  {message.citations?.length > 0 && (
                    <div className="citation-chips">
                      {message.citations.map((citation) => (
                        <button
                          key={citation.chunk_id}
                          onClick={() => setActiveCitation(citation)}
                        >
                          [{citation.citation_id}] {citation.title}
                        </button>
                      ))}
                    </div>
                  )}
                  {message.request_id && (
                    <code className="request-id">
                      trace {shortId(message.request_id)}
                    </code>
                  )}
                </div>
              </article>
            ))
          )}
        </div>
        <form className="composer" onSubmit={submit}>
          <textarea
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault();
                event.currentTarget.form?.requestSubmit();
              }
            }}
            placeholder="输入技术问题"
            rows={2}
          />
          <button
            type="submit"
            className="send-button"
            title="发送"
            aria-label="发送"
            disabled={!query.trim() || sending}
          >
            {sending ? (
              <LoaderCircle className="spin" size={19} />
            ) : (
              <Send size={19} />
            )}
          </button>
        </form>
      </section>
      {activeCitation && (
        <aside className="citation-panel">
          <header>
            <div>
              <span>引用 {activeCitation.citation_id}</span>
              <strong>{activeCitation.title}</strong>
            </div>
            <IconButton
              label="关闭引用"
              onClick={() => setActiveCitation(null)}
            >
              <X size={17} />
            </IconButton>
          </header>
          <p className="heading-path">
            {activeCitation.heading_path.join(" / ")}
          </p>
          <div className="citation-content">{activeCitation.content}</div>
          <dl>
            <div>
              <dt>召回分</dt>
              <dd>{activeCitation.retrieval_score?.toFixed(4) ?? "-"}</dd>
            </div>
            <div>
              <dt>重排分</dt>
              <dd>{activeCitation.rerank_score?.toFixed(4) ?? "-"}</dd>
            </div>
          </dl>
          <code>{activeCitation.chunk_id}</code>
        </aside>
      )}
    </div>
  );
}

function AgentView({ knowledgeBaseId }: { knowledgeBaseId: string }) {
  const [issue, setIssue] = useState("");
  const [module, setModule] = useState("");
  const [version, setVersion] = useState("");
  const [fromVersion, setFromVersion] = useState("");
  const [toVersion, setToVersion] = useState("");
  const [result, setResult] = useState<Record<string, unknown> | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setResult(null);
    try {
      setResult(
        await api<Record<string, unknown>>("/api/v1/agent/troubleshoot", {
          method: "POST",
          body: JSON.stringify({
            knowledge_base_id: knowledgeBaseId,
            issue,
            filters: {
              module: module || null,
              version: version || null,
              status: "active",
            },
            from_version: fromVersion || null,
            to_version: toVersion || null,
          }),
        }),
      );
    } catch (requestError) {
      setError(errorText(requestError));
    } finally {
      setBusy(false);
    }
  }
  const executions = (result?.tool_executions ?? []) as Array<{
    tool_name: string;
    status: string;
    latency_ms: number;
    arguments: Record<string, unknown>;
    result: Record<string, unknown>;
  }>;
  const plan = result?.plan as Record<string, unknown> | undefined;
  return (
    <div className="page agent-page">
      <div className="page-heading">
        <div>
          <p className="eyebrow">BOUNDED AGENT</p>
          <h1>技术排障</h1>
          <p>最多 5 次工具调用 · 参数校验 · 超时审计</p>
        </div>
        <div className="agent-limit">
          <Gauge size={18} />
          <span>MAX STEPS</span>
          <strong>5</strong>
        </div>
      </div>
      <div className="agent-grid">
        <form className="agent-form" onSubmit={submit}>
          <label>
            故障现象
            <textarea
              value={issue}
              onChange={(event) => setIssue(event.target.value)}
              placeholder="描述错误码、日志和已执行操作"
              rows={8}
              required
            />
          </label>
          <div className="form-grid">
            <label>
              模块
              <input
                value={module}
                onChange={(event) => setModule(event.target.value)}
                placeholder="gateway"
              />
            </label>
            <label>
              当前版本
              <input
                value={version}
                onChange={(event) => setVersion(event.target.value)}
                placeholder="v2.4"
              />
            </label>
            <label>
              对比起始版本
              <input
                value={fromVersion}
                onChange={(event) => setFromVersion(event.target.value)}
              />
            </label>
            <label>
              对比目标版本
              <input
                value={toVersion}
                onChange={(event) => setToVersion(event.target.value)}
              />
            </label>
          </div>
          {error && <ErrorBanner message={error} />}
          <button className="button primary" disabled={busy || !issue.trim()}>
            {busy ? (
              <LoaderCircle className="spin" size={17} />
            ) : (
              <Play size={17} />
            )}
            执行排障
          </button>
        </form>
        <section className="agent-result">
          {!result && !busy ? (
            <EmptyState icon={<Bot size={30} />} title="等待排障任务" />
          ) : busy ? (
            <div className="agent-running">
              <LoaderCircle className="spin" size={24} />
              <strong>Agent 正在执行</strong>
              <span>检索与工具调用会写入 Trace</span>
            </div>
          ) : (
            <>
              <div className="plan-head">
                <div>
                  <Check size={18} />
                  <span>执行完成</span>
                </div>
                <code>{shortId(String(result?.request_id))}</code>
              </div>
              {plan && (
                <div className="plan-block">
                  <h2>{String(plan.title ?? "排障计划")}</h2>
                  <pre>{JSON.stringify(plan, null, 2)}</pre>
                </div>
              )}
              <div className="tool-timeline">
                {executions.map((execution, index) => (
                  <article key={`${execution.tool_name}-${index}`}>
                    <div className="tool-index">{index + 1}</div>
                    <div>
                      <header>
                        <strong>{execution.tool_name}</strong>
                        <StatusPill value={execution.status} />
                        <span>{execution.latency_ms} ms</span>
                      </header>
                      <details>
                        <summary>参数与结果</summary>
                        <pre>
                          {JSON.stringify(
                            {
                              arguments: execution.arguments,
                              result: execution.result,
                            },
                            null,
                            2,
                          )}
                        </pre>
                      </details>
                    </div>
                  </article>
                ))}
              </div>
            </>
          )}
        </section>
      </div>
    </div>
  );
}

function ObservabilityView({ knowledgeBaseId }: { knowledgeBaseId: string }) {
  const [tab, setTab] = useState<"traces" | "evaluations">("traces");
  return (
    <div className="page observability-page">
      <div className="page-heading">
        <div>
          <p className="eyebrow">OBSERVABILITY</p>
          <h1>观测与评测</h1>
          <p>请求轨迹、工具审计与离线检索指标</p>
        </div>
      </div>
      <div className="tabs">
        <button
          className={tab === "traces" ? "active" : ""}
          onClick={() => setTab("traces")}
        >
          <Activity size={16} />
          Trace / Replay
        </button>
        <button
          className={tab === "evaluations" ? "active" : ""}
          onClick={() => setTab("evaluations")}
        >
          <FlaskConical size={16} />
          Eval
        </button>
      </div>
      {tab === "traces" ? (
        <TracesPanel knowledgeBaseId={knowledgeBaseId} />
      ) : (
        <EvaluationsPanel knowledgeBaseId={knowledgeBaseId} />
      )}
    </div>
  );
}

function TracesPanel({ knowledgeBaseId }: { knowledgeBaseId: string }) {
  const [traces, setTraces] = useState<Trace[]>([]);
  const [selected, setSelected] = useState<Trace | null>(null);
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [replaying, setReplaying] = useState(false);
  const [error, setError] = useState("");
  const load = useCallback(async () => {
    setLoading(true);
    try {
      setTraces(
        (await api<Trace[]>("/api/v1/traces?limit=100")).filter(
          (trace) => trace.knowledge_base_id === knowledgeBaseId,
        ),
      );
      setError("");
    } catch (requestError) {
      setError(errorText(requestError));
    } finally {
      setLoading(false);
    }
  }, [knowledgeBaseId]);
  useEffect(() => {
    void load();
  }, [load]);

  async function openTrace(requestId: string) {
    try {
      setSelected(await api<Trace>(`/api/v1/traces/${requestId}`));
      setError("");
    } catch (requestError) {
      setError(errorText(requestError));
    }
  }
  async function replay() {
    if (!selected) return;
    setReplaying(true);
    try {
      const replayed = await api<Trace>(
        `/api/v1/traces/${selected.request_id}/replay`,
        { method: "POST" },
      );
      setSelected(replayed);
      await load();
    } catch (requestError) {
      setError(errorText(requestError));
    } finally {
      setReplaying(false);
    }
  }
  const filtered = traces.filter((trace) =>
    `${trace.request_id} ${trace.query} ${trace.error_code ?? ""}`
      .toLowerCase()
      .includes(query.toLowerCase()),
  );
  return (
    <div className="panel-content">
      <div className="section-toolbar">
        <div className="search-field">
          <Search size={16} />
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="检索 request ID、问题或错误码"
          />
        </div>
        <IconButton
          label="刷新 Trace"
          onClick={() => void load()}
          disabled={loading}
        >
          <RefreshCw className={loading ? "spin" : ""} size={17} />
        </IconButton>
      </div>
      {error && <ErrorBanner message={error} />}
      {loading ? (
        <div className="loading-row">
          <LoaderCircle className="spin" size={18} />
          读取 Trace
        </div>
      ) : filtered.length === 0 ? (
        <EmptyState icon={<Activity size={28} />} title="暂无请求轨迹" />
      ) : (
        <div className="trace-layout">
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>请求</th>
                  <th>操作</th>
                  <th>状态</th>
                  <th>耗时</th>
                  <th>时间</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {filtered.map((trace) => (
                  <tr
                    key={trace.request_id}
                    className={
                      selected?.request_id === trace.request_id
                        ? "selected"
                        : ""
                    }
                    onClick={() => void openTrace(trace.request_id)}
                  >
                    <td>
                      <div className="trace-query">
                        <code>{shortId(trace.request_id)}</code>
                        <strong>{trace.query}</strong>
                      </div>
                    </td>
                    <td>{trace.operation}</td>
                    <td>
                      <StatusPill value={trace.status} />
                    </td>
                    <td>{trace.total_latency_ms?.toFixed(1) ?? "-"} ms</td>
                    <td>{formatDate(trace.created_at)}</td>
                    <td>
                      <ChevronRight size={16} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {selected && (
            <aside className="trace-detail">
              <header>
                <div>
                  <span>REQUEST TRACE</span>
                  <strong>{selected.request_id}</strong>
                </div>
                <IconButton label="关闭详情" onClick={() => setSelected(null)}>
                  <X size={17} />
                </IconButton>
              </header>
              <div className="trace-actions">
                <StatusPill value={selected.status} />
                <button
                  className="button secondary compact"
                  onClick={() => void replay()}
                  disabled={replaying}
                >
                  {replaying ? (
                    <LoaderCircle className="spin" size={15} />
                  ) : (
                    <RotateCcw size={15} />
                  )}
                  Replay
                </button>
              </div>
              <dl className="trace-metrics">
                <div>
                  <dt>总耗时</dt>
                  <dd>{selected.total_latency_ms ?? "-"} ms</dd>
                </div>
                <div>
                  <dt>检索耗时</dt>
                  <dd>{selected.retrieval_latency_ms ?? "-"} ms</dd>
                </div>
                <div>
                  <dt>首 Token</dt>
                  <dd>{selected.first_token_latency_ms ?? "-"} ms</dd>
                </div>
                <div>
                  <dt>生成耗时</dt>
                  <dd>{selected.generation_latency_ms ?? "-"} ms</dd>
                </div>
                <div>
                  <dt>Token</dt>
                  <dd>{selected.token_usage.total_tokens ?? "-"}</dd>
                </div>
                <div>
                  <dt>召回结果</dt>
                  <dd>{selected.retrieval_results.length}</dd>
                </div>
                <div>
                  <dt>工具调用</dt>
                  <dd>{selected.tool_calls.length}</dd>
                </div>
              </dl>
              {selected.replay_of && (
                <p className="replay-source">
                  <RotateCcw size={14} />
                  源请求 {selected.replay_of}
                </p>
              )}
              <section>
                <h3>Query</h3>
                <p>{selected.query}</p>
              </section>
              {selected.rewritten_query && (
                <section>
                  <h3>Rewritten Query</h3>
                  <p>{selected.rewritten_query}</p>
                </section>
              )}
              {selected.error_code && (
                <section>
                  <h3>Error</h3>
                  <code className="error-code">{selected.error_code}</code>
                </section>
              )}
              <section>
                <h3>Filters</h3>
                <pre>{JSON.stringify(selected.filters, null, 2)}</pre>
              </section>
              {Object.keys(selected.prompt).length > 0 && (
                <section>
                  <h3>Final prompt</h3>
                  <pre>{JSON.stringify(selected.prompt, null, 2)}</pre>
                </section>
              )}
              {Object.keys(selected.token_usage).length > 0 && (
                <section>
                  <h3>Token usage</h3>
                  <pre>{JSON.stringify(selected.token_usage, null, 2)}</pre>
                </section>
              )}
              {selected.retrieval_results.length > 0 && (
                <section>
                  <h3>Retrieval stages</h3>
                  {selected.retrieval_results.map((hit, index) => (
                    <details key={String(hit.chunk_id ?? index)}>
                      <summary>
                        {index + 1}. {String(hit.title ?? hit.chunk_id)}
                      </summary>
                      <pre>
                        {JSON.stringify(
                          {
                            chunk_id: hit.chunk_id,
                            heading_path: hit.heading_path,
                            retrieval_score: hit.retrieval_score,
                            rerank_score: hit.rerank_score,
                            stages: hit.retrieval_stages,
                          },
                          null,
                          2,
                        )}
                      </pre>
                    </details>
                  ))}
                </section>
              )}
              {selected.tool_calls.length > 0 && (
                <section>
                  <h3>Tool calls</h3>
                  {selected.tool_calls.map((call) => (
                    <details key={call.id}>
                      <summary>
                        {call.sequence}. {call.tool_name} · {call.latency_ms} ms
                      </summary>
                      <pre>
                        {JSON.stringify(
                          { arguments: call.arguments, result: call.result },
                          null,
                          2,
                        )}
                      </pre>
                    </details>
                  ))}
                </section>
              )}
            </aside>
          )}
        </div>
      )}
    </div>
  );
}

function EvaluationsPanel({ knowledgeBaseId }: { knowledgeBaseId: string }) {
  const [runs, setRuns] = useState<EvaluationRun[]>([]);
  const [selected, setSelected] = useState<EvaluationRun | null>(null);
  const [runOpen, setRunOpen] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const load = useCallback(async () => {
    setLoading(true);
    try {
      setRuns(
        (
          await api<EvaluationRun[]>("/api/v1/evaluations/runs?limit=100")
        ).filter((run) => run.knowledge_base_id === knowledgeBaseId),
      );
      setError("");
    } catch (requestError) {
      setError(errorText(requestError));
    } finally {
      setLoading(false);
    }
  }, [knowledgeBaseId]);
  useEffect(() => {
    void load();
  }, [load]);
  async function openRun(id: string) {
    try {
      setSelected(await api<EvaluationRun>(`/api/v1/evaluations/runs/${id}`));
    } catch (requestError) {
      setError(errorText(requestError));
    }
  }
  return (
    <div className="panel-content">
      <div className="benchmark-head">
        <div>
          <span>ORION BENCHMARK</span>
          <strong>132 cases · 13 docs · 78 chunks</strong>
        </div>
        <div className="benchmark-guards">
          <span>
            <ShieldCheck size={15} />
            ACL 0 violations
          </span>
          <span>
            <Check size={15} />
            Filter 100%
          </span>
        </div>
      </div>
      <div className="benchmark-grid">
        {FORMAL_RUNS.map((run) => (
          <article
            key={run.mode}
            className={run.mode === "Hybrid" ? "recommended" : ""}
          >
            <header>
              <strong>{run.mode}</strong>
              {run.mode === "Hybrid" && <span>推荐</span>}
            </header>
            <div className="score">
              <strong>{(run.mrr * 100).toFixed(2)}</strong>
              <span>MRR@10</span>
            </div>
            <dl>
              <div>
                <dt>Recall@5</dt>
                <dd>{run.recall.toFixed(4)}</dd>
              </div>
              <div>
                <dt>nDCG@10</dt>
                <dd>{run.ndcg.toFixed(4)}</dd>
              </div>
              <div>
                <dt>P95</dt>
                <dd>{run.p95.toFixed(2)} ms</dd>
              </div>
            </dl>
            <code>{shortId(run.id)}</code>
          </article>
        ))}
      </div>
      <div className="section-toolbar">
        <div className="section-title">
          <FlaskConical size={18} />
          <h2>评测运行</h2>
        </div>
        <div className="toolbar-actions">
          <IconButton
            label="刷新评测"
            onClick={() => void load()}
            disabled={loading}
          >
            <RefreshCw className={loading ? "spin" : ""} size={17} />
          </IconButton>
          <button
            className="button primary compact"
            onClick={() => setRunOpen(true)}
          >
            <Play size={15} />
            运行评测
          </button>
        </div>
      </div>
      {error && <ErrorBanner message={error} />}
      {loading ? (
        <div className="loading-row">
          <LoaderCircle className="spin" size={18} />
          读取评测
        </div>
      ) : runs.length === 0 ? (
        <EmptyState
          icon={<FlaskConical size={28} />}
          title="当前身份暂无评测记录"
        />
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>名称</th>
                <th>模式</th>
                <th>进度</th>
                <th>MRR@10</th>
                <th>nDCG@10</th>
                <th>P95</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {runs.map((run) => (
                <tr key={run.id} onClick={() => void openRun(run.id)}>
                  <td>
                    <strong>{run.name}</strong>
                    <small className="cell-subtitle">
                      {formatDate(run.created_at)}
                    </small>
                  </td>
                  <td>
                    <code>{run.mode}</code>
                  </td>
                  <td>
                    {run.completed_count}/{run.case_count}
                  </td>
                  <td>{run.metrics.mrr_at_10?.toFixed(4) ?? "-"}</td>
                  <td>{run.metrics.ndcg_at_10?.toFixed(4) ?? "-"}</td>
                  <td>{run.metrics.latency_p95_ms?.toFixed(2) ?? "-"} ms</td>
                  <td>
                    <ChevronRight size={16} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {selected && (
        <Modal title={selected.name} onClose={() => setSelected(null)} wide>
          <div className="eval-summary">
            <div>
              <span>MRR@10</span>
              <strong>{selected.metrics.mrr_at_10?.toFixed(4) ?? "-"}</strong>
            </div>
            <div>
              <span>nDCG@10</span>
              <strong>{selected.metrics.ndcg_at_10?.toFixed(4) ?? "-"}</strong>
            </div>
            <div>
              <span>Recall@5</span>
              <strong>{selected.metrics.recall_at_5?.toFixed(4) ?? "-"}</strong>
            </div>
            <div>
              <span>P95</span>
              <strong>
                {selected.metrics.latency_p95_ms?.toFixed(2) ?? "-"} ms
              </strong>
            </div>
          </div>
          <div className="table-wrap eval-results">
            <table>
              <thead>
                <tr>
                  <th>Case</th>
                  <th>类别</th>
                  <th>问题</th>
                  <th>MRR</th>
                  <th>耗时</th>
                </tr>
              </thead>
              <tbody>
                {selected.results.map((result) => (
                  <tr key={result.id}>
                    <td>
                      <code>{result.case_id}</code>
                    </td>
                    <td>{result.category}</td>
                    <td>{result.question}</td>
                    <td>
                      {typeof result.case_metrics.mrr_at_10 === "number"
                        ? result.case_metrics.mrr_at_10.toFixed(3)
                        : "-"}
                    </td>
                    <td>{result.latency_ms?.toFixed(1) ?? "-"} ms</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Modal>
      )}
      {runOpen && (
        <RunEvaluation
          knowledgeBaseId={knowledgeBaseId}
          onClose={() => setRunOpen(false)}
          onComplete={(run) => {
            setRunOpen(false);
            setRuns((current) => [run, ...current]);
            setSelected(run);
          }}
        />
      )}
    </div>
  );
}

function RunEvaluation({
  knowledgeBaseId,
  onClose,
  onComplete,
}: {
  knowledgeBaseId: string;
  onClose: () => void;
  onComplete: (run: EvaluationRun) => void;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [name, setName] = useState("Console evaluation");
  const [mode, setMode] = useState("hybrid");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!file) return;
    setBusy(true);
    setError("");
    try {
      const lines = (await file.text())
        .split(/\r?\n/)
        .filter((line) => line.trim());
      const cases = lines.map(
        (line) => JSON.parse(line) as Record<string, unknown>,
      );
      onComplete(
        await api<EvaluationRun>("/api/v1/evaluations/runs", {
          method: "POST",
          body: JSON.stringify({
            name,
            knowledge_base_id: knowledgeBaseId,
            mode,
            candidate_limit: 20,
            top_k: 10,
            cases,
          }),
        }),
      );
    } catch (requestError) {
      setError(
        requestError instanceof SyntaxError
          ? "JSONL 文件格式错误"
          : errorText(requestError),
      );
      setBusy(false);
    }
  }
  return (
    <Modal title="运行离线评测" onClose={onClose}>
      <form className="form-stack" onSubmit={submit}>
        {error && <ErrorBanner message={error} />}
        <label>
          运行名称
          <input
            value={name}
            onChange={(event) => setName(event.target.value)}
            required
          />
        </label>
        <label>
          检索模式
          <select
            value={mode}
            onChange={(event) => setMode(event.target.value)}
          >
            <option value="dense">Dense</option>
            <option value="hybrid">Hybrid</option>
            <option value="hybrid_rerank">Hybrid + Rerank</option>
            <option value="hybrid_no_metadata_filter">
              Hybrid · 无 Metadata Filter
            </option>
          </select>
        </label>
        <label className="drop-zone compact-zone">
          <FlaskConical size={23} />
          <strong>{file?.name ?? "选择 JSONL 数据集"}</strong>
          <span>每行一个评测 Case</span>
          <input
            type="file"
            accept=".jsonl,.json"
            onChange={(event) => setFile(event.target.files?.[0] ?? null)}
            required
          />
        </label>
        <div className="form-actions">
          <button type="button" className="button secondary" onClick={onClose}>
            取消
          </button>
          <button className="button primary" disabled={!file || busy}>
            {busy ? (
              <LoaderCircle className="spin" size={16} />
            ) : (
              <Play size={16} />
            )}
            运行
          </button>
        </div>
      </form>
    </Modal>
  );
}
