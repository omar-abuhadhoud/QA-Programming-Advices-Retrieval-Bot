import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';

import { formatTimestamp } from '../../core/format';
import { ChatSource } from '../../core/models';
import { Icon } from '../../ui/icon';

/** One matching moment: big timestamp, the original question, the video title. */
@Component({
  selector: 'app-result-item',
  imports: [Icon],
  changeDetection: ChangeDetectionStrategy.OnPush,
  styles: `
    :host { display: block; height: 100%; }
    a {
      display: flex;
      flex-direction: column;
      gap: 0.5rem;
      height: 100%;
      padding: 0.875rem 1rem 1rem;
      border-radius: var(--radius-md);
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--text);
      text-decoration: none;
      transition: border-color 150ms ease, background-color 150ms ease;
    }
    a:hover { border-color: var(--moment); background: var(--surface-raised); }
    a:hover .play { background: var(--moment); color: var(--panel); }
    .top { display: flex; align-items: center; justify-content: space-between; gap: 0.75rem; }
    /* The timestamp is the moment itself: the largest, brightest thing on the card. */
    .time {
      font-family: var(--font-display);
      font-size: 1.625rem;
      font-weight: 600;
      line-height: 1.1;
      color: var(--moment);
      direction: ltr;
      font-variant-numeric: tabular-nums;
    }
    .play {
      flex: none;
      width: 2rem;
      height: 2rem;
      border-radius: var(--radius-pill);
      display: flex;
      align-items: center;
      justify-content: center;
      background: var(--moment-soft);
      color: var(--moment);
      --icon-size: 0.875rem;
      transition: background-color 150ms ease, color 150ms ease;
    }
    .question {
      font-size: 0.9375rem;
      font-weight: 500;
      line-height: 1.6;
      display: -webkit-box;
      -webkit-line-clamp: 2;
      -webkit-box-orient: vertical;
      overflow: hidden;
    }
    .video { margin-top: auto; font-size: 0.8125rem; color: var(--text-muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  `,
  template: `
    <a [href]="result().url" target="_blank" rel="noopener noreferrer" [attr.title]="result().question">
      <span class="top">
        <span class="time">{{ time() }}</span>
        <span class="play"><app-icon name="play" /></span>
      </span>
      <span class="question">{{ result().question }}</span>
      <span class="video">{{ result().video_title }}</span>
      <span class="visually-hidden">(يفتح الفيديو على يوتيوب عند الدقيقة {{ time() }})</span>
    </a>
  `
})
export class ResultItem {
  readonly result = input.required<ChatSource>();
  protected readonly time = computed(() => formatTimestamp(this.result().start_seconds));
}
