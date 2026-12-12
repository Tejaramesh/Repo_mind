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
  confidence: "high" | "low" | string;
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
