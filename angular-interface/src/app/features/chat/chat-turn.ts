import { ChangeDetectionStrategy, Component, input } from '@angular/core';
import { MarkdownComponent } from 'ngx-markdown';

import { ChatTurn } from '../../core/models';
import { ResultItem } from './result-item';

/** The user's question as a message bubble, then the written answer and the moments it came from. */
@Component({
  selector: 'app-chat-turn',
  imports: [MarkdownComponent, ResultItem],
  changeDetection: ChangeDetectionStrategy.OnPush,
  styles: `
    :host { display: flex; flex-direction: column; gap: 1rem; }
    .reply {
      display: flex;
      flex-direction: column;
      gap: 1.25rem;
      padding: clamp(1rem, 3%, 1.5rem);
      border-radius: var(--radius-lg);
      border: 1px solid var(--border);
      background: var(--panel);
    }
    /* The user's message sits at the inline END of the column: left in Arabic (RTL),
       right in English (LTR). Text inside follows its own direction via dir="auto". */
    .question {
      align-self: flex-end;
      max-width: min(85%, 34rem);
      margin: 0;
      padding: 0.75rem 1.125rem;
      border-radius: var(--radius-lg);
      border-end-end-radius: 0.375rem;
      background: var(--accent);
      color: var(--on-accent);
      font-size: 1rem;
      line-height: 1.7;
      text-align: start;
      white-space: pre-wrap;
      overflow-wrap: anywhere;
    }
    /* dir="auto" here, not on .question, so the hidden Arabic label can't force RTL on English text. */
    .question .text { display: block; text-align: start; }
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
    .sources { display: flex; flex-direction: column; gap: 0.75rem; margin-top: 0.25rem; }
    .sources h3 { margin: 0; font-family: var(--font-display); font-size: 0.875rem; font-weight: 500; color: var(--text-muted); }
    .results { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 14rem), 1fr)); gap: 0.625rem; }
    .note {
      margin: 0;
      padding: 0.875rem 1.125rem;
      border-radius: var(--radius-md);
      background: var(--danger-soft);
      color: var(--danger-text);
      line-height: 1.8;
    }
    /* Loading: lines shaped like the answer that is on its way. */
    .loading { display: flex; flex-direction: column; gap: 0.75rem; }
    .loading .label { font-size: 0.875rem; color: var(--text-muted); }
    .loading span:not(.label) {
      height: 0.875rem;
      border-radius: var(--radius-pill);
      background: linear-gradient(90deg, var(--surface-raised) 0%, var(--border-strong) 50%, var(--surface-raised) 100%);
      background-size: 200% 100%;
      animation: shimmer 1.4s ease-in-out infinite;
    }
    .loading span:nth-of-type(2) { width: 100%; }
    .loading span:nth-of-type(3) { width: 88%; }
    .loading span:nth-of-type(4) { width: 62%; }
    @keyframes shimmer { from { background-position: 100% 0; } to { background-position: -100% 0; } }
  `,
  template: `
    @if (turn().question) {
      <p class="question"><span class="visually-hidden">سؤالك: </span><span class="text" dir="auto">{{ turn().question }}</span></p>
    }

    <div class="reply">
    @switch (turn().status) {
      @case ('pending') {
        <div class="loading" role="status">
          <span class="label">بندوّر باللايفات ونكتبلك الجواب…</span>
          <span></span><span></span><span></span>
        </div>
      }
      @case ('error') {
        <p class="note" role="alert">{{ turn().message }}</p>
      }
      @default {
        <markdown class="answer" dir="auto" [data]="turn().answer ?? ''" />
        @if (turn().sources.length) {
          <section class="sources">
            <h3>اللحظات اللي انحكى فيها الجواب</h3>
            <ol class="results">
              @for (source of turn().sources; track source.interval_id) {
                <li><app-result-item [result]="source" /></li>
              }
            </ol>
          </section>
        }
      }
    }
    </div>
  `
})
export class ChatTurnView {
  readonly turn = input.required<ChatTurn>();
}
