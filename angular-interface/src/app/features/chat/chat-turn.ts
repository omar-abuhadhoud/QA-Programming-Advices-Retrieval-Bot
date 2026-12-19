import { ChangeDetectionStrategy, Component, ElementRef, afterRenderEffect, inject, input, signal } from '@angular/core';
import { MarkdownContent } from '../../ui/markdown-content';

import { ChatTurn } from '../../core/models';
import { TurnViewport } from './turn-viewport';
import { ResultItem } from './result-item';

/** The user's question as a message bubble, then the written answer and the moments it came from. */
@Component({
  selector: 'app-chat-turn',
  imports: [MarkdownContent, ResultItem],
  changeDetection: ChangeDetectionStrategy.OnPush,
  host: { '[style.height.px]': 'placeholderHeight()' },
  styles: `
    :host { display: flex; flex-direction: column; gap: 1.5rem; }
    .reply {
      display: flex;
      flex-direction: column;
      gap: 1.25rem;
    }
    /* The user's message sits at the inline END of the column: left in Arabic (RTL),
       right in English (LTR). Text inside follows its own direction via dir="auto". */
    .question {
      align-self: flex-end;
      min-width: 0;
      max-width: min(85%, 39rem);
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
    .question .text::selection { background: var(--on-accent); color: var(--accent); }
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
    @if (placeholderHeight() === null) {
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
            <app-markdown-content [text]="turn().answer ?? ''" />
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
    }
  `
})
export class ChatTurnView {
  readonly turn = input.required<ChatTurn>();
  readonly virtual = input(false);
  protected readonly placeholderHeight = signal<number | null>(null);
  private readonly viewport = inject(TurnViewport);
  private readonly element = inject(ElementRef<HTMLElement>).nativeElement;

  constructor() {
    // Keep measured space in the list while releasing distant Markdown and video cards.
    afterRenderEffect(onCleanup => {
      if (!this.virtual() || this.turn().status !== 'done') {
        this.placeholderHeight.set(null);
        return;
      }
      onCleanup(this.viewport.watch(this.element, height => this.placeholderHeight.set(height)));
    });
  }
}
