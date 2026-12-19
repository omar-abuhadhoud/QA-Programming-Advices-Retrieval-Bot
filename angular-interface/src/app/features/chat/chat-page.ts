import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  afterRenderEffect,
  inject,
  viewChild
} from '@angular/core';

import { ChatStore } from '../../core/chat-store.service';
import { ChatComposer } from './chat-composer';
import { ChatTurnView } from './chat-turn';

@Component({
  selector: 'app-chat-page',
  imports: [ChatComposer, ChatTurnView],
  changeDetection: ChangeDetectionStrategy.OnPush,
  styles: `
    :host { display: flex; flex-direction: column; min-width: 0; min-height: 0; height: 100%; }
    .scroll { flex: 1; min-height: 0; overflow-y: auto; display: flex; flex-direction: column; padding: 44px 32px 16px; }
    .column { width: 100%; max-width: 800px; margin: 0 auto; }
    .turns { display: flex; flex-direction: column; gap: 40px; }
    .welcome { flex: 1; display: flex; flex-direction: column; justify-content: center; gap: 12px; padding-bottom: 10vh; }
    .welcome h1 {
      margin: 0;
      font-family: var(--font-display);
      font-size: clamp(26px, 3.4vw, 38px);
      font-weight: 700;
      line-height: 1.5;
      text-wrap: balance;
    }
    .welcome p { margin: 0; max-width: 56ch; color: var(--text-muted); font-size: 17px; line-height: 1.8; }
    .composer { padding: 12px 32px 28px; }
    @media (max-width: 640px) {
      .scroll { padding: 28px 16px 12px; }
      .composer { padding: 8px 12px 16px; }
    }
  `,
  template: `
    <div class="scroll" #scroll>
      <div class="column" [class.welcome]="!store.activeSession()">
        @if (store.activeSession(); as session) {
          <div class="turns">
            @for (turn of session.turns; track turn.id) {
              <app-chat-turn [turn]="turn" />
            }
          </div>
        } @else {
          <h1>شو سؤالك البرمجي؟</h1>
          <p>اكتب سؤالك بكلماتك، وبنلاقيلك اللحظة بالضبط بجلسات الأسئلة والأجوبة اللي انجاوب فيها على سؤال قريب منه.</p>
        }
      </div>
    </div>

    <div class="composer">
      <div class="column">
        <app-chat-composer [busy]="store.isAsking()" (ask)="store.ask($event)" />
      </div>
    </div>
  `
})
export class ChatPage {
  protected readonly store = inject(ChatStore);
  private readonly scroll = viewChild.required<ElementRef<HTMLElement>>('scroll');
  private readonly composer = viewChild.required(ChatComposer);

  constructor() {
    // Keep the newest turn in view whenever the conversation changes.
    afterRenderEffect(() => {
      this.store.activeSession();
      const element = this.scroll().nativeElement;
      element.scrollTop = element.scrollHeight;
    });
  }

  focusComposer(): void {
    this.composer().focus();
  }
}
