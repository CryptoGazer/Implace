Шаг 1.5, когда буклет прочитан не до конца: встаёт на место зоны `BookletDrop` и говорит, что не так и что делать дальше.

**Что передать**
- `warnings`: коды сервера как есть, например `['photo_blurry:2', 'birth_date_conflict']`. `:N` — номер фото в порядке загрузки, с 1.
- `photos`: сколько фото отправлено. Если нечитаемы все, это полный отказ.
- `onRetake(n)`: переснять только фото `n`.
- `onType()`: открыть `BookletText`.
- `onOtherPhoto()`: вернуть `BookletDrop`.
- `onSkip()`: «Überspringen», дальше без буклета.
- `onContinue()`: дальше с тем, что прочитано («Mit dem Gelesenen weiter», «Weiter zum Geburtsdatum»). Если не передан, вызывается `onSkip`.
- `readWarnings(warnings, photos)` разбирает коды так же, как компонент, если решение нужно принять до показа.

**Три состояния**
- **Частично.** Заголовок «Gelesen, mit Lücken.» и строка на каждое проблемное фото: «Foto 2: unscharf – einzelne Zeilen fehlen vielleicht.» с «Neu aufnehmen» справа. Ниже — «Fehlende Impfungen eintippen» и «Mit dem Gelesenen weiter».
- **Полный отказ** (`no_entries`, `too_many_photos`, `service_unavailable`, или все фото `page_unreadable` / `not_an_image`). Заголовок «Der Impfausweis konnte nicht gelesen werden.» и причина одной строкой. Главная кнопка — «Impfungen eintippen», тихие — «Anderes Foto» и «Überspringen».
- **Дата неясна** (`birth_date_conflict`, `birth_date_unclear`). Заголовок «Geburtsdatum bitte selbst eingeben», причина и кнопка «Weiter zum Geburtsdatum». Дальше шаг 2 без `target`. Блок может стоять под частичным отказом.

**Правила**
- Каждая проблема — слово и диск 16px: волна (`ink-muted`) — фото прочитано не всё; «?» (`ink`) — не прочитано совсем; «?» (`ink-muted`) — неясна дата. Только цветом проблему не различать.
- Красного и оранжевого нет, рамок нет. Главная кнопка — плитка `glass-ink` с текстом `paper`, остальные — текстовые кнопки.
- Вход как у шага: прозрачность, сдвиг 14px и размытие 6px → 0 за 420 мс (`.im-step-in`).
- Тон фактический: без извинений и восклицаний, обращение на «Sie / vous».
- Неизвестный код показывается как есть, чтобы его заметили.
