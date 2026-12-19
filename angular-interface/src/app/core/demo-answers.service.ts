import { Injectable } from '@angular/core';
import { Observable, delay, of } from 'rxjs';

import { AskResponse, AskResult } from './models';

/**
 * Demo-only stand-in for POST /questions/ask. The UI is not connected to the
 * backend yet: this returns made-up results in the same shape, after a short
 * delay, so every state (loading, results, no match) can be tried.
 */
const SAMPLE_MOMENTS: Array<Pick<AskResult, 'question' | 'video_title' | 'start_seconds'>> = [
  { question: 'من وين أبدأ إذا كنت مبتدئ تماماً بالبرمجة؟', video_title: 'جلسة أسئلة وأجوبة (مثال)', start_seconds: 872 },
  { question: 'هل لازم أتعلم أساسيات الكمبيوتر قبل أول لغة؟', video_title: 'لقاء الطلاب الجدد (مثال)', start_seconds: 2465 },
  { question: 'شو أحسن طريقة أتعلم فيها لوحدي من غير كورسات؟', video_title: 'جلسة أسئلة وأجوبة (مثال)', start_seconds: 4068 },
  { question: 'كم ساعة لازم أدرس باليوم عشان أتطور؟', video_title: 'جلسة مفتوحة مع المتابعين (مثال)', start_seconds: 1310 },
  { question: 'هل الرياضيات ضرورية لأصير مبرمج؟', video_title: 'لقاء الطلاب الجدد (مثال)', start_seconds: 395 },
  { question: 'إمتى بعرف إني جاهز أقدّم على أول وظيفة؟', video_title: 'جلسة أسئلة وأجوبة (مثال)', start_seconds: 3188 }
];

const MIN_QUESTION_LENGTH = 8;

@Injectable({ providedIn: 'root' })
export class DemoAnswersService {
  private nextId = 1;

  ask(question: string, limit = 3): Observable<AskResponse> {
    // Very short questions show the "no match" state.
    if (question.length < MIN_QUESTION_LENGTH) {
      return of<AskResponse>({
        results: [],
        message: 'ما لقينا لحظة بتجاوب على هاد السؤال. جرّب تكتبه بتفصيل أكثر.'
      }).pipe(delay(700));
    }

    const offset = [...question].reduce((sum, char) => sum + char.charCodeAt(0), 0) % SAMPLE_MOMENTS.length;
    const results: AskResult[] = Array.from({ length: limit }, (_, rank) => {
      const moment = SAMPLE_MOMENTS[(offset + rank) % SAMPLE_MOMENTS.length];
      const id = this.nextId++;
      return {
        ...moment,
        result_id: id,
        interval_id: id,
        rank: rank + 1,
        youtube_video_id: 'demo',
        end_seconds: null,
        url: `https://www.youtube.com/results?search_query=${encodeURIComponent(moment.question)}`
      };
    });

    return of<AskResponse>({ results, message: null }).pipe(delay(1100));
  }
}
