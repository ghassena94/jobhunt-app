// The one fetch wrapper: same-origin JSON, the CSRF header, and the error envelope as an exception.
import { toast } from './util.js';

const AI_PATH = /\/(cv-runs|cover-letter|follow-up|interview-prep|analysis|settings\/test|posting|import\/propose|projects\/ideas|projects\/drafts|targets\/suggest|leads\/\d+)$/;

export class ApiError extends Error {
  constructor(status, code, message) { super(message); this.status = status; this.code = code; }
}

export async function api(method, path, body) {
  let res;
  try {
    res = await fetch('/api' + path, {
      method,
      headers: { 'X-JobHunt': '1', ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}) },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch (e) {
    toast('JobHunt is not running — start it with: docker compose up');
    throw new ApiError(0, 'offline', 'JobHunt is not running');
  }
  const data = await res.json().catch(() => ({}));
  // a write that may have spent an AI request: the sidebar's "12 / 40 today" is asked for again
  if (method !== 'GET' && AI_PATH.test(path)) document.dispatchEvent(new Event('jobhunt:ai'));
  if (!res.ok) {
    const err = data.error || { code: 'error', message: `Request failed (${res.status})` };
    throw new ApiError(res.status, err.code, err.message);
  }
  return data;
}

// A file as the request body (the CV of the import wizard): the same envelope, the same CSRF header.
export async function upload(path, file) {
  let res;
  try {
    res = await fetch(`/api${path}?name=${encodeURIComponent(file.name)}`, {
      method: 'POST', headers: { 'X-JobHunt': '1', 'Content-Type': 'application/octet-stream' }, body: file });
  } catch (e) {
    toast('JobHunt is not running — start it with: docker compose up');
    throw new ApiError(0, 'offline', 'JobHunt is not running');
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = data.error || { code: 'error', message: `Request failed (${res.status})` };
    throw new ApiError(res.status, err.code, err.message);
  }
  return data;
}

// For user actions: show the server's message instead of failing silently.
export async function act(promise) {
  try { return await promise; } catch (e) { if (e.code !== 'offline') toast(e.message); return null; }
}
