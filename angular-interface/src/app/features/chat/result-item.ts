import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';

import { formatTimestamp } from '../../core/format';
import { AskResult } from '../../core/models';
import { Icon } from '../../ui/icon';

/** One matching moment: big timestamp, the original question, the video title. */
@Component({
  selector: 'app-result-item',
  imports: [Icon],
  changeDetection: ChangeDetectionStrategy.OnPush,
  styles: `
    :host { display: block; }
    a {
      display: grid;
      grid-template-columns: 150px minmax(0, 1fr) 48px;
      align-items: center;
      gap: 20px;
      padding: 18px 20px;
      border-radius: var(--radius-lg);
      color: var(--text);
      text-decoration: none;
      transition: background-color 150ms ease;
    }
    a:hover { background: var(--surface); }
    a:hover .play { background: var(--accent); color: var(--on-accent); border-color: var(--accent); }
    .time {
      font-family: var(--font-display);
      font-size: 30px;
      font-weight: 700;
      line-height: 1.2;
      color: var(--accent-text);
      text-align: end;
      direction: ltr;
      font-variant-numeric: tabular-nums;
    }
    .body { display: flex; flex-direction: column; gap: 4px; min-width: 0; }
    .question { font-size: 17px; font-weight: 600; line-height: 1.6; }
    .video { font-size: 14px; color: var(--text-muted); }
    .play {
      width: 48px;
      height: 48px;
      border-radius: var(--radius-pill);
      border: 1px solid var(--border-strong);
      display: flex;
      align-items: center;
      justify-content: center;
      color: var(--accent-text);
      --icon-size: 16px;
      transition: background-color 150ms ease;
    }
    @media (max-width: 640px) {
      a { grid-template-columns: minmax(0, 1fr) 44px; gap: 6px 14px; padding: 16px; }
      .time { grid-column: 1; text-align: start; font-size: 24px; }
      .body { grid-column: 1; }
      .play { grid-column: 2; grid-row: 1 / span 2; }
    }
  `,
  template: `
    <a [href]="result().url" target="_blank" rel="noopener noreferrer">
      <span class="time">{{ time() }}</span>
      <span class="body">
        <span class="question">{{ result().question }}</span>
        <span class="video">{{ result().video_title }}</span>
      </span>
      <span class="play"><app-icon name="play" /></span>
      <span class="visually-hidden">(يفتح الفيديو على يوتيوب عند الدقيقة {{ time() }})</span>
    </a>
  `
})
export class ResultItem {
  readonly result = input.required<AskResult>();
  protected readonly time = computed(() => formatTimestamp(this.result().start_seconds));
}
