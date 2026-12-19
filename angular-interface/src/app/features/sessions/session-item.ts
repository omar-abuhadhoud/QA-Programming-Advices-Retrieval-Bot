import { ChangeDetectionStrategy, Component, input, output } from '@angular/core';

@Component({
  selector: 'app-session-item',
  changeDetection: ChangeDetectionStrategy.OnPush,
  styles: `
    :host { display: block; }
    button {
      display: block;
      width: 100%;
      min-height: 44px;
      padding: 10px 16px;
      border: 0;
      border-radius: var(--radius-pill);
      background: transparent;
      color: var(--text-muted);
      text-align: start;
      font-size: 15px;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
      transition: background-color 150ms ease;
    }
    button:hover { background: var(--surface-raised); color: var(--text); }
    button[aria-current='true'] { background: var(--surface-raised); color: var(--text); font-weight: 600; }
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
