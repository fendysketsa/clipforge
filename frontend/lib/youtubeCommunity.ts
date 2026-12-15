import { API_BASE } from './apiClient';

export type CommunityPost = {
  id: string; title: string; caption: string; status: string; due_at: string;
  thumbnail_url: string; image_url: string; post_url: string; message?: string;
  upload_confirmed: boolean; submission_started: boolean;
  engagement?: {version: number; status: string; comment_text: string; comment_id: string;
    liked: boolean; comment_confirmed: boolean; pinned: boolean; last_error?: string; attempts: number};
  content: {label: string; reference: string; source_url: string};
};
export type CommunityState = {
  version: number; target_handle: string; target_url: string; scheduler_running: boolean;
  engagement_version?: number;
  engagement_automation?: {available: boolean; mode: string; reason: string};
  catch_up_interval_hours?: number;
  next_attempt_at?: string;
  config: {enabled: boolean; interval_days: 1 | 3; post_time: string; timezone: string; auto_engagement?: boolean};
  next_due_at: string; next_post: CommunityPost | null; posts: CommunityPost[]; message: string;
};
export async function communityRequest<T>(path = '', body?: unknown): Promise<T> {
  const response = await fetch(`${API_BASE}/api/youtube/community${path}`, {
    method: body === undefined ? 'GET' : 'POST',
    headers: body === undefined ? undefined : {'Content-Type': 'application/json'},
    body: body === undefined ? undefined : JSON.stringify(body),
    signal: AbortSignal.timeout(45_000),
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    throw new Error(typeof payload?.detail === 'string' ? payload.detail : response.status === 404
      ? 'Fitur Community belum aktif pada backend yang berjalan.' : 'Community belum dapat diakses.');
  }
  return response.json() as Promise<T>;
}
export const communityImage = (path: string) => `${API_BASE}${path}`;
