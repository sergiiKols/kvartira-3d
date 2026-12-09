// tg.mjs — тонкая обёртка над Telegram Bot API. Без зависимостей.
//
// Почему не grammy, который уже стоит в nataly: он под TypeScript и тянет
// сборку, а наш модуль разбора — обычный Node ESM. Здесь нужно ровно четыре
// вызова, и они умещаются в сотню строк без единого пакета.

import { writeFileSync } from 'node:fs';

const API = (token) => `https://api.telegram.org/bot${token}`;

export class Tg {
  constructor(token) {
    if (!token) throw new Error('нет токена бота');
    this.token = token;
    this.offset = 0;
  }

  async call(method, body, { timeout = 60_000 } = {}) {
    const res = await fetch(`${API(this.token)}/${method}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body || {}),
      signal: AbortSignal.timeout(timeout),
    });
    const j = await res.json().catch(() => ({}));
    if (!j.ok) throw new Error(`${method}: ${j.description || res.status}`);
    return j.result;
  }

  /**
   * Длинный опрос. timeout 50 с на стороне Telegram: соединение висит,
   * пока не появится сообщение, — это дешевле частых пустых запросов
   * и даёт мгновенную реакцию.
   */
  async poll(handler) {
    for (;;) {
      let updates = [];
      try {
        updates = await this.call('getUpdates',
          { offset: this.offset, timeout: 50, allowed_updates: ['message'] },
          { timeout: 70_000 });
      } catch (e) {
        // Сеть рвётся, Telegram перезагружается — это норма, не повод падать.
        console.error('опрос:', e.message.slice(0, 120));
        await new Promise((r) => setTimeout(r, 3000));
        continue;
      }
      for (const u of updates) {
        this.offset = u.update_id + 1;
        try {
          await handler(u);
        } catch (e) {
          console.error('обработка:', e.stack || e.message);
        }
      }
    }
  }

  send(chat_id, text, extra = {}) {
    // Telegram режет сообщения длиннее 4096 — рвём по строкам сами,
    // иначе длинный список вопросов просто не дойдёт.
    const parts = [];
    let cur = '';
    for (const line of String(text).split('\n')) {
      if ((cur + line).length > 3900) { parts.push(cur); cur = ''; }
      cur += line + '\n';
    }
    if (cur.trim()) parts.push(cur);
    return parts.reduce(
      (p, part) => p.then(() => this.call('sendMessage',
        { chat_id, text: part, disable_web_page_preview: true, ...extra })),
      Promise.resolve());
  }

  typing(chat_id) {
    return this.call('sendChatAction', { chat_id, action: 'typing' }).catch(() => {});
  }

  /** Скачивает файл Telegram на диск. Возвращает путь. */
  async download(file_id, dest) {
    const f = await this.call('getFile', { file_id });
    const res = await fetch(`https://api.telegram.org/file/bot${this.token}/${f.file_path}`,
      { signal: AbortSignal.timeout(120_000) });
    if (!res.ok) throw new Error('скачивание файла: ' + res.status);
    writeFileSync(dest, Buffer.from(await res.arrayBuffer()));
    return dest;
  }

  async me() { return this.call('getMe'); }
}

/** Самое крупное изображение из массива photo[]. */
export function biggestPhoto(photos) {
  return (photos || []).reduce((a, p) => (!a || p.file_size > a.file_size ? p : a), null);
}
