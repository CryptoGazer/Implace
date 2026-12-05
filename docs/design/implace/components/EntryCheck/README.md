Подтверждение записи буклета, прочитанной неуверенно (шаг 1.5): фармацевт проверяет записи по одной, прежде чем они пойдут в расчёт.

**Что передать**
- `entry: { label, date, asWritten?, doubt }` — как прочитано: `label` — болезнь или антиген, никогда не препарат и не бренд; `date` — с той точностью, что прочитана: «1977», «06.2013», «14.05.2019»; `asWritten` — строка дословно из буклета; `doubt` — что вызвало сомнение: `date`, `product` или `other`.
- `image` — вырезка из фото с этой строкой буклета, готовая, примерно 3:1, до 560px шириной. Нет вырезки — блок без неё.
- `index`, `total` — счётчик «1 von 3» справа сверху.
- `history: [{ question, answer }]` — уже проверенные записи, например «Diphtherie / Tetanus · 1977» → «Stimmt».
- `onConfirm()`, `onIllegible()` — через 240 мс после выбора плитки, пока она подтверждается. `onCorrect(text)` — текст исправленной записи.
- `reading`, `error` — пока сервер разбирает исправление, и одна строка ошибки над полем; как у `BookletText`.

**Правила**
- Вырезка без рамки, край растворяется в `paper`. Под ней: болезнь и дата стилем `vaccine-name`, цифры табличные; строкой `ink-muted` — «Im Ausweis steht: rappel Tétanos (recopié) · 1977».
- Сомнение — слово и значок, никогда только цветом: волна — «Datum unsicher», «?» — «Impfstoff nicht erkannt», «?» — «Eintrag unsicher».
- Вопрос «Stimmt das?» и три плитки на `mist`: «Stimmt» — главная (`glass-ink`, текст `paper`), «Unleserlich», «Korrigieren». Клавиши 1–3.
- «Korrigieren» раскрывает на месте `BookletText` с уже вписанной строкой «Diphtherie / Tetanus 1977»; отправка как у `BookletText` — шприц или Ctrl/⌘ + Enter. «Zurück» возвращает плитки.
- Записи идут по одной. Отвеченные поднимаются вверх, размываются и гаснут (`fade-1…3`, `blur-1…3`), как в `Clarify`.
- Стоит над текстурой шага 1.5 (`TEXTURE_STEPS[1.5]`). Обращение «Sie / vous», короткие фактические фразы.

| | DE | FR | EN |
| --- | --- | --- | --- |
| Счётчик | 1 von 3 | 1 sur 3 | 1 of 3 |
| Как в буклете | Im Ausweis steht: | Dans le carnet : | The booklet says: |
| Дата | Datum unsicher | Date incertaine | Date uncertain |
| Препарат | Impfstoff nicht erkannt | Vaccin non reconnu | Vaccine not recognised |
| Другое | Eintrag unsicher | Inscription incertaine | Entry uncertain |
| Вопрос | Stimmt das? | Est-ce exact ? | Is this right? |
| Плитки | Stimmt · Unleserlich · Korrigieren | C’est exact · Illisible · Corriger | That’s right · Illegible · Edit |
| Подсказка над полем | Eintrag so eintippen, wie er im Ausweis steht – Impfung und Datum. | Saisissez l’inscription telle qu’elle figure dans le carnet – vaccin et date. | Type the entry as it stands in the booklet – vaccination and date. |
