import { ChangeDetectionStrategy, Component, input, output } from '@angular/core';

@Component({
  selector: 'app-session-item',
  changeDetection: ChangeDetectionStrategy.OnPush,
  styles: `
    :host { display: block; }
    button {
      position: relative;
      display: block;
      width: 100%;
      min-height: 2.5rem;
      padding: 0.5rem 0.75rem;
      border: 0;
      border-radius: var(--radius-sm);
      background: transparent;
      color: var(--text-muted);
      text-align: start;
      font-size: 0.875rem;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
      transition: background-color 150ms ease, color 150ms ease;
    }
    button:hover { background: var(--surface-raised); color: var(--text); }
    /* The open conversation: tinted with the accent so it reads as "you are here". */
    button[aria-current='true'] { background: var(--accent-soft); color: var(--text); font-weight: 600; }
  `,
  template: `
    <button type="button" [attr.aria-current]="active() ? 'true' : null" (click)="choose.emit()">
      {{ title() }}
    </button>
  `
})
export class SessionItem {
  readonly title = input.required<string>();
  readonly active = input(false);
  readonly choose = output<void>();
}
