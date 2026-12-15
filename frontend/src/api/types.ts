// Response shapes used by the components, matching contracts/rest-api.md.

export interface RepoRow {
  repo_id: string;
  source_url: string;
  github_owner: string;
  github_name: string;
  has_complete_index: boolean;
  index_status: string | null;
  index_stage: string | null;
  index_embed_done: number | null;
  index_embed_total: number | null;
  failure_reason: string | null;
  indexed_at: string | null;
  file_count: number | null;
  commit_sha: string | null;
  created_at: string | null;
}

export interface IngestResponse {
  job_id: string;
  repo_id: string;
  status: string;
}

export interface JobResponse {
  job_id: string;
  repo_id: string;
  status: "queued" | "running" | "done" | "failed" | string;
  failure_reason: string | null;
  stage: string | null;
  embed_done: number | null;
  embed_total: number | null;
}

export interface Citation {
  file_path: string;
  start_line: number;
  end_line: number;
  excerpt: string;
}

export interface AskResponse {
  answer: string;
  citations: Citation[];
  /** Null for the fallback answer, which has no confidence. */
  confidence: "high" | "low" | null;
  /** The conversation this answer was saved to (spec 003). */
  conversation_id: string;
}

/** One saved question and answer (spec 003). */
export interface ConversationTurn {
  id: string;
  question: string;
  answer: string;
  citations: Citation[];
  confidence: "high" | "low" | null;
  created_at: string;
}

export interface ConversationSummary {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
  turn_count: number;
}

export interface ConversationDetail {
  id: string;
  repo_id: string;
  title: string;
  created_at: string;
  updated_at: string;
  turns: ConversationTurn[];
}

export interface ImpactDependent {
  file_path: string;
  depth: number;
}

export interface ImpactResponse {
  repo_id: string;
  file_path: string;
  analysis_scope: string;
  scope_note: string;
  dependency_info: "available" | "not_available";
  dependents: ImpactDependent[] | null;
  message?: string;
  explanation: string | null;
  explanation_available: boolean;
  /** Why no explanation was written. Null or absent when the explanation is available. */
  explanation_unavailable_reason?: "model_unavailable" | "model_error" | null;
}
