import { ChangeDetectionStrategy, Component, input } from '@angular/core';
import { MarkdownComponent } from 'ngx-markdown';

@Component({
  selector: 'app-markdown-content',
  imports: [MarkdownComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  styles: `
    :host { display: block; min-width: 0; }
    .answer ::ng-deep img { max-width: 100%; height: auto; }
    /* The answer is Markdown rendered by ngx-markdown (sanitized by Angular). Its HTML is created at
       runtime, so these rules reach it through ::ng-deep, scoped to .answer only. */
    .answer { display: block; font-size: 1.0625rem; line-height: 1.95; overflow-wrap: anywhere; text-align: start; }
    .answer ::ng-deep :is(p, ul, ol, blockquote, pre, table) { margin: 0 0 0.875rem; }
    .answer ::ng-deep > :last-child { margin-bottom: 0; }
    .answer ::ng-deep :is(h1, h2, h3, h4) { margin: 1.25rem 0 0.5rem; font-family: var(--font-display); font-weight: 600; line-height: 1.5; }
    .answer ::ng-deep h1 { font-size: 1.375rem; }
    .answer ::ng-deep h2 { font-size: 1.25rem; }
    .answer ::ng-deep :is(h3, h4) { font-size: 1.0625rem; }
    .answer ::ng-deep :is(ul, ol) { padding-inline-start: 1.375rem; }
    .answer ::ng-deep li { margin-bottom: 0.375rem; }
    .answer ::ng-deep li::marker { color: var(--accent-text); }
    .answer ::ng-deep strong { font-weight: 700; }
    .answer ::ng-deep a { color: var(--accent-text); text-underline-offset: 0.2em; }
    .answer ::ng-deep blockquote { padding: 0.25rem 1rem; border-inline-start: 3px solid var(--accent); color: var(--text-muted); }
    .answer ::ng-deep hr { border: 0; border-top: 1px solid var(--border); margin: 1.25rem 0; }
    .answer ::ng-deep code { font-family: ui-monospace, 'Cascadia Code', Consolas, monospace; font-size: 0.875em; padding: 0.1em 0.4em; border-radius: 0.375rem; background: var(--surface-raised); direction: ltr; unicode-bidi: isolate; }
    .answer ::ng-deep pre { direction: ltr; text-align: left; padding: 0.875rem 1rem; border-radius: var(--radius-md); background: var(--surface); border: 1px solid var(--border); overflow-x: auto; line-height: 1.6; }
    .answer ::ng-deep pre code { padding: 0; background: none; font-size: 0.875rem; }
    .answer ::ng-deep table { width: 100%; border-collapse: collapse; font-size: 0.9375rem; display: block; overflow-x: auto; }
    .answer ::ng-deep :is(th, td) { padding: 0.5rem 0.75rem; border: 1px solid var(--border); text-align: start; }
    .answer ::ng-deep th { background: var(--surface); font-weight: 600; }
  `,
  template: `<markdown class="answer" dir="auto" [data]="text()" />`
})
export class MarkdownContent {
  readonly text = input.required<string>();
}
