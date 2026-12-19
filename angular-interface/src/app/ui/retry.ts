import { ChangeDetectionStrategy, Component, input, output } from '@angular/core';

@Component({
  selector: 'app-retry',
  changeDetection: ChangeDetectionStrategy.OnPush,
  styles: `
    p { margin: .5rem; font-size: .875rem; color: var(--danger-text); text-align: center; }
    button { border: 0; background: none; color: var(--accent-text); text-decoration: underline; }
  `,
  template: `<p role="alert">{{ message() }} <button type="button" (click)="retry.emit()">جرّب مرة ثانية</button></p>`
})
export class Retry {
  readonly message = input.required<string>();
  readonly retry = output<void>();
}
