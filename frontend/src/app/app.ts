import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';

interface IngestedVideo {
  youtube_video_id: string;
  url: string;
  title: string;
  intervals_imported: number;
  intervals_updated: number;
  intervals_removed: number;
  intervals_unchanged: number;
}

interface IngestVideoResponse {
  video: IngestedVideo;
}

interface AdminVideo {
  id: number;
  youtube_video_id: string;
  url: string;
  title: string;
  ingested_at: string;
}

const API_BASE_URL =
  window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1'
    ? 'http://localhost:8000'
    : '/api';

@Component({
  selector: 'app-root',
  imports: [ReactiveFormsModule],
  templateUrl: './app.html',
  styleUrl: './app.css'
})
export class App implements OnInit {
  private readonly formBuilder = inject(FormBuilder);
  private readonly http = inject(HttpClient);

  protected readonly isSubmitting = signal(false);
  protected readonly isLoadingVideos = signal(false);
  protected readonly errorMessage = signal('');
  protected readonly ingestedVideo = signal<IngestedVideo | null>(null);
  protected readonly videos = signal<AdminVideo[]>([]);
  protected readonly submitLabel = computed(() => (this.isSubmitting() ? 'Ingesting...' : 'Ingest video'));

  protected readonly form = this.formBuilder.nonNullable.group({
    videoUrl: ['', [Validators.required, Validators.pattern(/^https?:\/\/.+/i)]]
  });

  protected logSubmitClick(): void {
    console.log('[admin-ui] Ingest button clicked', {
      rawValue: this.form.controls.videoUrl.value,
      valid: this.form.valid,
      invalid: this.form.invalid,
      errors: this.form.controls.videoUrl.errors,
      isSubmitting: this.isSubmitting()
    });
  }

  ngOnInit(): void {
    this.loadVideos();
  }

  protected submit(): void {
    console.log('[admin-ui] Submit handler started');
    this.form.markAllAsTouched();

    if (this.form.invalid || this.isSubmitting()) {
      console.warn('[admin-ui] Submit blocked', {
        invalid: this.form.invalid,
        errors: this.form.controls.videoUrl.errors,
        isSubmitting: this.isSubmitting()
      });
      return;
    }

    const videoUrl = this.form.controls.videoUrl.value.trim();

    this.isSubmitting.set(true);
    this.errorMessage.set('');
    this.ingestedVideo.set(null);

    console.log('[admin-ui] Sending ingestion request', {
      endpoint: `${API_BASE_URL}/admin/ingestion/videos`,
      videoUrl
    });

    this.http
      .post<IngestVideoResponse>(`${API_BASE_URL}/admin/ingestion/videos`, {
        video_url: videoUrl
      })
      .subscribe({
        next: (response) => {
          console.log('[admin-ui] Ingestion succeeded', response);
          this.ingestedVideo.set(response.video);
          this.form.reset();
          this.isSubmitting.set(false);
          this.loadVideos();
        },
        error: (error: HttpErrorResponse) => {
          console.error('[admin-ui] Ingestion failed', {
            status: error.status,
            statusText: error.statusText,
            message: error.message,
            error: error.error
          });
          this.errorMessage.set(this.errorText(error));
          this.isSubmitting.set(false);
        }
      });
  }

  protected loadVideos(): void {
    this.isLoadingVideos.set(true);
    this.http.get<AdminVideo[]>(`${API_BASE_URL}/admin/ingestion/videos`).subscribe({
      next: (videos) => {
        this.videos.set(videos);
        this.isLoadingVideos.set(false);
      },
      error: (error: HttpErrorResponse) => {
        console.error('[admin-ui] Loading ingested videos failed', {
          status: error.status,
          statusText: error.statusText,
          message: error.message,
          error: error.error
        });
        this.isLoadingVideos.set(false);
      }
    });
  }

  private errorText(error: HttpErrorResponse): string {
    if (error.status === 0) {
      return 'The admin UI could not reach the API at localhost:8000. Make sure the FastAPI backend is running.';
    }

    if (error.status === 409) {
      return 'That video is already ingested.';
    }

    if (error.status === 404) {
      return 'The ingestion endpoint was not found on the API. Make sure you are running the latest backend code on localhost:8000.';
    }

    if (error.error?.detail) {
      return String(error.error.detail);
    }

    return `The video could not be ingested. API status: ${error.status || 'unknown'}.`;
  }
}
