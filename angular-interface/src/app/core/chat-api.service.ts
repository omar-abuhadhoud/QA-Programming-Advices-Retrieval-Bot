import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import { ApiSession, ChatResponse, TurnsPage } from './models';

/** The chat endpoints. `/api` is proxied to the backend (proxy.conf.json in dev, nginx in Docker). */
@Injectable({ providedIn: 'root' })
export class ChatApi {
  private readonly http = inject(HttpClient);

  sessions(offset: number, q: string, limit: number): Observable<ApiSession[]> {
    return this.http.get<ApiSession[]>('/api/chat/sessions', { params: { limit, offset, q } });
  }

  session(id: number): Observable<ApiSession> {
    return this.http.get<ApiSession>(`/api/chat/sessions/${id}`);
  }

  turns(sessionId: number, before: number | null = null): Observable<TurnsPage> {
    let params = new HttpParams();
    if (before !== null) {
      params = params.set('before', before);
    }
    return this.http.get<TurnsPage>(`/api/chat/sessions/${sessionId}/turns`, { params });
  }

  /** Without a session id the backend starts a new session and returns its id. */
  send(message: string, sessionId: number | null): Observable<ChatResponse> {
    return this.http.post<ChatResponse>('/api/chat', { session_id: sessionId, message });
  }
}
