import { ChangeDetectionStrategy, Component, input } from '@angular/core';

import { ChatTurn } from '../../core/models';
import { ResultItem } from './result-item';

/** The user's question as a message bubble, followed by its matching moments or a message. */
@Component({
  selector: 'app-chat-turn',
  imports: [ResultItem],
  changeDetection: ChangeDetectionStrategy.OnPush,
  styles: `
    :host { display: flex; flex-direction: column; gap: 16px; }
    /* The user's message sits at the inline END of the column: left in Arabic (RTL),
       right in English (LTR). Text inside follows its own direction via dir="auto". */
    .question {
      align-self: flex-end;
      max-width: min(80%, 560px);
      margin: 0;
      padding: 12px 18px;
      border-radius: 24px;
      border-end-end-radius: 8px;
      background: var(--surface-raised);
      border: 1px solid var(--border);
      font-size: 16px;
      line-height: 1.7;
      text-align: start;
      white-space: pre-wrap;
      overflow-wrap: anywhere;
    }
    /* dir="auto" here, not on .question, so the hidden Arabic label can't force RTL on English text. */
    .question .text { display: block; text-align: start; }
    .results { list-style: none; margin: 0 -20px; padding: 0; display: flex; flex-direction: column; gap: 2px; }
    .note {
      margin: 0;
      padding: 16px 20px;
      border-radius: var(--radius-md);
      background: var(--surface);
      color: var(--text);
      line-height: 1.8;
    }
    .note.error { color: var(--danger-text); }
    .loading { display: flex; flex-direction: column; gap: 10px; }
    .loading span {
      height: 72px;
      border-radius: var(--radius-lg);
      background: var(--surface);
      animation: pulse 1.4s ease-in-out infinite;
    }
    .loading span:nth-child(2) { animation-delay: 150ms; }
    .loading span:nth-child(3) { animation-delay: 300ms; }
    @keyframes pulse { 50% { opacity: 0.45; } }
  `,
  template: `
    <p class="question"><span class="visually-hidden">سؤالك: </span><span class="text" dir="auto">{{ turn().question }}</span></p>

    @switch (turn().status) {
      @case ('pending') {
        <div class="loading" role="status" aria-label="بندوّر على اللحظات المناسبة">
          <span></span><span></span><span></span>
        </div>
      }
      @case ('error') {
        <p class="note error" role="alert">{{ turn().message }}</p>
      }
      @default {
        @if (turn().results.length) {
          <ol class="results">
            @for (result of turn().results; track result.result_id) {
              <li><app-result-item [result]="result" /></li>
            }
          </ol>
        } @else {
          <p class="note">{{ turn().message ?? 'ما لقينا لحظة بتجاوب على هاد السؤال. جرّب تصيغه بكلمات ثانية.' }}</p>
        }
      }
    }
  `
})
export class ChatTurnView {
  readonly turn = input.required<ChatTurn>();
}
