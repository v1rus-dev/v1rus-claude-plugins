# v1rus-dev

Маркетплейс плагинов для [Claude Code](https://code.claude.com/docs) — инженерные
стандарты v1rus, оформленные так, чтобы агент их выполнял, а не читал.

Плагины ставятся один раз и работают в любом проекте: правила общения и качества, обязательные гейты,
конвенции по стекам, ревью-агенты и многоагентный feature-pipeline.

---

## Зачем это нужно

Раньше знание жило в двух местах: в `CLAUDE.md` конкретного проекта и в личном `~/.claude` конкретного
разработчика. Отсюда три проблемы:

- **Не шарится.** У кого-то настроены агенты и правила, у кого-то нет — качество результата зависит от
  того, чей ноутбук.
- **Дублируется.** Одни и те же конвенции переписываются в каждом новом проекте, расходятся и устаревают.
- **Не проверяется.** «Все строки из ресурсов», «фичи не зависят друг от друга», «не коммить в main» —
  правила, которые держались на внимательности ревьюера.

Плагины решают всё три: единый источник, установка одной командой, а часть правил стала
**механически проверяемой** — хуками и линтерами, а не напоминаниями.

---

## Слои

Плагины сложены в граф зависимостей. Ставишь листовой — базовые приезжают автоматически.

```
v1rus-core                        процесс, коммуникация, гейты, ревью-агенты, pipeline
  │
  ├── v1rus-kotlin                Kotlin + JVM + Gradle
  │     └── v1rus-compose         Compose: UI, MVI, Koin, производительность
  │           ├── v1rus-kmp       KMP + iOS: commonMain, expect/actual, Swift
  │           └── v1rus-android   нативный Android: модули, манифест, Room + Ktor
  │
  ├── v1rus-flutter               Flutter + Dart
  │
  ├── v1rus-go                    Go: сервисы, CLI, библиотеки
  │
  ├── v1rus-rust                  Rust: правила по крейтам, cargo-хуки, CLI и библиотеки
  │     ├── v1rus-rust-backend    сервисы: axum, tokio, sqlx, миграции, Docker
  │     ├── v1rus-rust-embedded   no_std: esp-hal, embassy, прошивка
  │     └── v1rus-rust-android    мост Rust ⇄ Kotlin: uniffi, cargo-ndk (+ v1rus-android)
  │
  ├── v1rus-typescript            TypeScript: типы, границы I/O, ESM, ESLint
  │     ├── v1rus-node            бэкенд: NestJS, Prisma, конфиг, очереди
  │     └── v1rus-react           веб: React + Next App Router, состояния, a11y
  │
  └── v1rus-dotnet                C# + ASP.NET Core: слои, EF Core, ProblemDetails

v1rus-fullstack                   шов между v1rus-node и v1rus-react: монорепа,
                                   контракт API, сессия, e2e — зависит от обоих
```

Принцип: **правило живёт на самом верхнем слое, где оно ещё верно.** «Не коммить в main» — в `core`.
`implementation` вместо `api` — в `v1rus-kotlin`. Всё про Compose — UI, MVI, рекомпозиции — в
`v1rus-compose`, потому что одинаково верно для CMP и Jetpack Compose. `commonMain` без `java.*` — в
`v1rus-kmp`, потому что верно только там. Строгий `tsconfig` и валидация на границе ввода — в
`v1rus-typescript`, потому что одинаково верно и для бэкенда, и для веба. Контракт API — в
`v1rus-fullstack`, потому что он неверен ни для одной половины по отдельности. Правило не копируется
в два слоя: копии расходятся.

---

## Быстрый старт

### 1. Подключить marketplace

```bash
claude plugin marketplace add v1rus-dev/v1rus-claude-plugins
# или явным URL: claude plugin marketplace add git@github.com:v1rus-dev/v1rus-claude-plugins.git
```

Для локальной разработки самих плагинов можно подключить клон:

```bash
claude plugin marketplace add ./путь/к/v1rus-claude-plugins
```

Локальный путь обязательно начинается с `./` или `/` — голое `.` не принимается.

> В репозиторий не попадает ничего, кроме конвенций: ни секретов, ни токенов, ни внутренних адресов,
> ни данных клиентов. `.gitignore` закрывает очевидное, но полагаться стоит на дисциплину.

### 2. Поставить плагин под свой стек

```bash
claude plugin install v1rus-kmp@v1rus-dev        # приедут v1rus-compose, v1rus-kotlin, v1rus-core
claude plugin install v1rus-android@v1rus-dev    # то же самое, без iOS-части
claude plugin install v1rus-flutter@v1rus-dev    # приедет v1rus-core
claude plugin install v1rus-dotnet@v1rus-dev     # приедет v1rus-core
claude plugin install v1rus-go@v1rus-dev         # приедет v1rus-core
claude plugin install v1rus-rust-backend@v1rus-dev  # приедут v1rus-rust, v1rus-core
claude plugin install v1rus-node@v1rus-dev       # приедут v1rus-typescript, v1rus-core
claude plugin install v1rus-react@v1rus-dev      # то же самое, веб-половина
claude plugin install v1rus-fullstack@v1rus-dev  # приедут обе половины и всё под ними
```

| Чем занимаешься | Что ставить |
|---|---|
| KMP / Compose Multiplatform | `v1rus-kmp` |
| Нативный Android | `v1rus-android` |
| Flutter | `v1rus-flutter` |
| Kotlin-бэкенд, Gradle-инфраструктура, библиотека | `v1rus-kotlin` |
| Бэкенд на C# / ASP.NET Core | `v1rus-dotnet` |
| Go-сервис, CLI или библиотека | `v1rus-go` |
| Rust: CLI, библиотека, любой крейт | `v1rus-rust` |
| Rust-сервис (axum / tonic / sqlx) | `v1rus-rust-backend` |
| Rust-ядро под Android-приложением | `v1rus-rust-android` |
| Прошивка на Rust (ESP32, embassy) | `v1rus-rust-embedded` |
| Бэкенд на Node.js / NestJS | `v1rus-node` |
| Веб-фронтенд на React / Next | `v1rus-react` |
| Монорепа, где бэкенд и веб живут вместе | `v1rus-fullstack` |
| TypeScript-библиотека или CLI без фреймворка | `v1rus-typescript` |
| Не мобильная разработка, нужны только процесс и ревью | `v1rus-core` |

### 3. Выбрать scope

```bash
claude plugin install v1rus-kmp@v1rus-dev --scope user      # для всех своих проектов (по умолчанию)
claude plugin install v1rus-kmp@v1rus-dev --scope project   # для этого репозитория, попадает в git
claude plugin install v1rus-kmp@v1rus-dev --scope local      # только для себя в этом репозитории
```

- **`user`** — обычный выбор разработчика.
- **`project`** — когда команда должна получить одинаковый набор: запись уходит в
  `.claude/settings.json` репозитория, и у всех подтягивается автоматически.
- **`local`** — попробовать, ничего не ломая: пишется в `.claude/settings.local.json`.

Всё то же самое доступно интерактивно — команда `/plugin` внутри сессии.

---

## Что внутри

Подробности — в README самих плагинов.

### [`v1rus-core`](plugins/v1rus-core/) — база, стек-агностичная

| | |
|---|---|
| **Инженерный чартер** | Инжектится в каждую сессию: язык и тон общения, жёсткие правила (то, что механически блокирует `git-guard`, плюс PR и зависимости только по запросу), принципы (минимальный дифф, не соглашаться по умолчанию, эмпирическая проверка), гейты и маршрутизация к агентам. До 2 КБ |
| **Хуки-предохранители** | `git-guard` блокирует `sudo`, `--no-verify`, plain `--force`, коммит и push из `main`/`master`/`develop`. `secrets-guard` — доступ к секретам и команды-эксфильтраторы |
| **Правила как скиллы** | `v1rus-workflow` (гейты, маршрутизация по типам задач, шкала сложности и стратегия тестов), `v1rus-code-policies`, `v1rus-sources` (уровни доверия к источникам S1–S4), `v1rus-logging`. Поиск по коду: плагин `ast-index` (ставится отдельно) и агент `explorer` |
| **Процессные скиллы** | `check` (build + анализ + тесты), `finalize` (review→fix→simplify до PASS), `interview` (расспросить разработчика и изучить вопрос до старта), `write-spec`, `write-plan`, `write-tests`, `generate-test-plan`, `multiexpert-review`, `research`, `evaluate-dependency` |
| **Воркеры** | Одиннадцать агентов по этапам работы, знания о стеке — в скиллах: `explorer` (поиск, вместо встроенного Explore), `planner` (план и тест-план, вместо встроенного Plan), `implementer`, `test-writer`, `verifier` (сборка и тесты), `reviewer` (ревью диффа), `expert-reviewer` (независимое ревью через линзу architecture / security / product / performance), `challenger` (критик подхода и враждебный исполнитель спеки или плана), `researcher`, `designer`, `jira-fetcher` |
| **Feature-pipeline** | `/feature` и `/bugfix` — многоагентный конвейер: требования → план и тест-план (`planner`) → дизайн (опционально) → гейт подтверждения со скорингом сложности → разработка → тесты (сложность ≥7) → проверка → `finalize` (ревью и экспертные линзы) → отчёт, коммиты-майлстоуны (T2 — три, T3 — по коммиту на шаг миссии) и resume через `STATE.md`. Агенты конвейера стек-агностичны: словарь стека приходит из профиля, который везёт слой технологии (`*-pipeline-profile`), — один каркас на все стеки вместо копии конвейера под каждый |
| **Уровни и миссии** | Режимов и флагов нет: конвейер сам оценивает задачу (T0 — правка в одном месте, T1 — один модуль, T2 — несколько модулей или риск-флаг: auth, платежи, миграции, публичный API, зависимости; T3 — несколько фич, долгая работа) и берёт столько процесса, сколько нужно. Сначала разведка по всем источникам проекта (код, трекер, вики, дизайн, code host, мониторинг), затем вступительное интервью — раунды до 4 вопросов, в конце список допущений; дальше останавливается только на эффекте за пределами своей ветки (деплой, чужая ветка, реальная БД, прод-системы; push своей ветки разрешён), неясной цели, недостающем доступе, без которого не проверить критерий приёмки, или аномалии. Зависимости, API, схему БД и миграции решает сам и выносит в отчёт как DECISION; бо́льшая задача поднимает уровень. Окружение проверяется пробной сборкой до интервью, найденные инструменты пишутся в env.sh; ключи никогда не ищет — обходит фейками и пишет «Not verified». T3 после плана уходит в **миссию**: раннер `scripts/v1rus-mission` (Python, без зависимостей) ведёт её по этапам (milestones) и запускает на каждый шаг `mission.json` свежую сессию `claude -p`. Подробно спланирован только текущий этап; следующий планирует сессия планирования, когда до него дошла очередь, глядя на уже написанный код. План меняется по ходу работы, а требования и цель — нет: слишком большой шаг сам разбивается на подшаги; работу, которую план упустил, сессия шага сообщает вместе с готовым шагом, и её планирует сессия перепланирования (или откладывает в follow-up, если ни один критерий `AC-N` её не требует); красная проверка ставит шаг-исправление. Раннер сам проверяет шаги (новый коммит + быстрая проверка до 3 минут: ничего не сломано; что дольше или пока непроверяемо, ждёт конца этапа) и этапы (полная проверка этапа доказывает все его шаги, затем облегчённый `finalize` на дифф этапа на Sonnet, если в нём от 300 строк; этап меньше проверяется в финале), пережидает лимит токенов и обрывы сети с продолжением прерванной сессии, отклоняет и откатывает сессию планирования, которая тронула код или готовые шаги, ставит миссию на паузу, когда план сам разросся вдвое (подшаги разбиения и работа, добавленная разработчиком, ростом не считаются), этапу понадобилось больше 3 перепланирований подряд без готового шага или достигнут лимит стоимости, блокирует шаг после 3 попыток без прогресса и пушит ветку после каждого этапа и в конце (полный `finalize`, глубокий скан повторно — только по крупным этапам). Сессия, запустившая миссию, по умолчанию следит за ней (`v1rus-mission watch` в фоне: строка на каждый шаг, разбор блокера, итог по REPORT.md); новая сессия в проекте подхватывает наблюдение, если никто не следит, а о прерванной миссии (раннер умер) говорит одной строкой — продолжает `/v1rus-core:mission resume`, прерванная сессия шага продолжается через `--resume`. На Linux с пользовательским systemd раннер запускается как служба (`v1rus-mission-<slug>-<id>`), поэтому закрытие запустившей сессии миссию не останавливает, а после аварийной смерти systemd перезапускает его сам; обрыв сети проверяется раз в минуту. Управление — `/mission status | watch | resume | add | stop` (`add` — новая работа от разработчика посреди миссии) |
| **`/review`** | Независимое ревью пути, модуля или рабочего диффа с автоматической эскалацией к экспертам |
| **Проверка миссий** | Слову агента раннер не верит: сам перезапускает проверку шага, не принимает работу с незакоммиченными файлами, закрывает этап только с пройденным ревью, после финала ещё раз гоняет проверки всех этапов. Один и тот же сбой в третий раз блокирует шаг. Ветка отправляется после каждого завершённого этапа и в конце; похожее на секрет в папке задачи задерживает отправку |
| **Автоочистка** | `scripts/v1rus-clean` раз в день в фоне и после каждой законченной миссии удаляет её старые файлы: сборки через 3 дня, остальное через 14, сверх 500 МБ — начиная с самых старых. Незаконченные задачи и файлы из git не трогает. Посмотреть заранее: `v1rus-clean --dry-run`, список удалённого — `.claude/reports/clean.log` |
| **Дизайн** | Стиль создаёт разработчик в OpenDesign или Figma, харнесс по нему работает. Скилл `design` забирает готовый дизайн в `design/` в репозитории и заказывает недостающий экран в этом стиле. Миссия при необходимости сама поднимает локальный OpenDesign (`scripts/v1rus-opendesign`), принимает экран по проверкам и помечает в отчёте как принятый без разработчика; без стиля шаг откладывается |
| **`/mvp-init`** | Создание нового приложения с нуля из описания продукта: бриф → выбор стека → план каркаса с графом модулей и зависимостями → обязательный гейт → бутстрап → `CLAUDE.md` целевого проекта → сборка → бэклог MVP командами `/feature`. Команда стек-агностична; как именно инициализировать конкретную технологию, знает её слой — скилл `*-mvp-blueprint` (контракт: [`references/mvp-blueprint.md`](plugins/v1rus-core/references/mvp-blueprint.md)) |

### [`v1rus-kotlin`](plugins/v1rus-kotlin/) — Kotlin, JVM, Gradle

Правила видимости и коллекций, коroutine/Flow-ловушки, `implementation` против `api`, version catalogs,
`ksrc` и dependency-intelligence, bearer-авторизация Ktor. Своих агентов нет: код пишет главная сессия или `v1rus-core:implementer`.

### [`v1rus-compose`](plugins/v1rus-compose/) — Compose на любом таргете

Всё, что одинаково верно для Compose Multiplatform и Jetpack Compose: разделение Destination ⇄ Screen,
MVI-презентация, чеклист состояний экрана и доступности, один composable на файл с превью, анимации,
типизированные роуты с диалогами и bottom sheets как destination'ами, Koin, локализация — плюс
скилл `compose-performance` (stability inference, strong skipping, трассировка рекомпозиций,
lazy-layouts, отложенные чтения state, `Modifier.Node`, R8, baseline profiles, release-режим,
CI-гейты; основан на `skydoves/compose-performance-skills`, Apache-2.0). Правило `compose-files.md`.

Отдельно ставить обычно не нужно — приезжает с `v1rus-kmp` или `v1rus-android`.

### [`v1rus-kmp`](plugins/v1rus-kmp/) — KMP и iOS

Только собственно многоплатформенное: `commonMain` и `expect/actual`, граф модулей и source sets,
data-layer с Room-билдером и Ktor-клиентом через `expect/actual`, `commonTest`, профиль
`kmp-pipeline-profile`, конвенции iOS-стороны `swift-conventions` и `swiftui-conventions`. Compose-часть
приходит из `v1rus-compose`.

### [`v1rus-android`](plugins/v1rus-android/) — нативный Android

Граф Gradle-модулей Android-приложения без source sets, манифест и разрешения, дисциплина `Context` и
жизненного цикла, data-layer на Room + Ktor поверх OkHttp + DataStore, разделение `src/test` и
`src/androidTest`, профиль `android-pipeline-profile`. Своих агентов нет: сборку и тесты гоняет
`v1rus-core:verifier`, код пишет `v1rus-core:implementer` по скиллам стека.

### [`v1rus-flutter`](plugins/v1rus-flutter/) — Flutter и Dart

Слои `core / design_system / domain / data / features` с границами, которые держит analyzer-плагин;
Bloc на экраны и Cubit на компоненты; эффекты отдельным потоком; sealed `Result` на границе data; Retrofit
поверх Dio с single-flight refresh; Drift + secure storage + preferences; get_it модулями по фичам;
типизированные роуты go_router; модели без кодогенерации — нативные `sealed`-классы + `equatable`;
ARB + `gen-l10n` с проверкой синхронности локалей в CI; профиль `flutter-pipeline-profile`, которым
feature-pipeline получает Flutter-словарь. Своих агентов нет: код пишет `v1rus-core:implementer`, сборку и тесты гоняет `v1rus-core:verifier`.

### [`v1rus-dotnet`](plugins/v1rus-dotnet/) — C# и ASP.NET Core

Бэкенд на .NET: четыре проекта `Api / Application / Domain / Infrastructure`, направление зависимостей
держат project references и architecture-тесты; minimal API endpoint-модулями вместо контроллеров;
`Result<T>` с закрытой иерархией `DomainError` на ожидаемые отказы и один `IExceptionHandler` →
`ProblemDetails` на всё остальное; use case без медиатора; EF Core в Infrastructure за репозиториями,
миграции — шаг деплоя, не startup; типизированные клиенты через `IHttpClientFactory`; options pattern и
запрет секретов в `appsettings.json`; `ILogger<T>` message templates; xUnit + `WebApplicationFactory` +
Testcontainers с явным запретом EF in-memory. Правила инжектятся по типу файла: `csharp.md` на любой
`.cs`, `aspnetcore.md` на `Program.cs` и эндпоинты, `efcore.md` на `DbContext`, миграции и репозитории.
Профиль `dotnet-pipeline-profile`, блюпринт `dotnet-mvp-blueprint`. Своих агентов нет: код пишет `v1rus-core:implementer`, сборку и тесты гоняет `v1rus-core:verifier`.

### [`v1rus-go`](plugins/v1rus-go/) — Go

Path-scoped правила для `.go`, `go.mod`, тестов, SQL и build-конфигов; `go-conventions` с чеклистом
ревью по приоритетам; скиллы под HTTP-эндпоинты, БД, ошибки и логирование, тесты, релизную сборку,
модернизацию и производительность. Профиль `go-pipeline-profile` (сервис, CLI, библиотека; порядок
проверок для verifier), блюпринт `go-mvp-blueprint`. Своих агентов нет: код пишет `v1rus-core:implementer`, сборку и тесты гоняет `v1rus-core:verifier`.

### [`v1rus-rust`](plugins/v1rus-rust/) — Rust: ядро и профили крейтов

Ядро плюс подплагины по видам крейтов, по модели Kotlin → Android/Compose/KMP. Профиль определяется
**по каждому крейту** по его `Cargo.toml`: в одном workspace сервис, CLI, библиотека и прошивка получают
каждый свои правила (ключи `manifest:` / `manifest-any` / `manifest-none` в frontmatter правил,
разбираются общим `path-rules.py`). Ядро `v1rus-rust`: правила для любого крейта (владение вместо
`clone`, `unwrap`, `unsafe` с `SAFETY`, clippy-гейт), для std-крейтов (`thiserror`/`anyhow`, `tracing`,
tokio), для CLI на clap и публикуемых библиотек; хуки `cargo check` после правки `.rs` и гейт
clippy + nextest/test перед завершением; отчёт на старте сессии, какие профили есть и какие слои
нужны; rust-analyzer через `.lsp.json`. Скиллы: `rust-fix`, `rust-deps`, `rust-new`, `rust-lib-api`,
профиль `rust-pipeline-profile`, блюпринт `rust-mvp-blueprint`. Слои: `v1rus-rust-backend` (axum, sqlx,
миграции, Dockerfile), `v1rus-rust-android` (uniffi, JNI, cargo-ndk, ABI; зависит и от
`v1rus-android`), `v1rus-rust-embedded` (no_std, embassy, esp-hal; заменяет std-правила ядра). Своих
агентов и команд нет: ревью — `v1rus-core:reviewer` с чеклистом `rust-conventions`.

### [`v1rus-typescript`](plugins/v1rus-typescript/) — TypeScript как язык

Слой без фреймворка, общий для бэкенда и веба: строгий `tsconfig` и что именно даёт каждый флаг сверх
`strict`, ESM и `moduleResolution`, `tsc --noEmit` как гейт (зелёная сборка бандлером не доказывает
ничего); моделирование типов — discriminated unions вместо мешка опциональных полей, `never`-guard в
конце `switch`, `satisfies` вместо `as`, branded id; валидация на каждой границе ввода с выводом типа из
схемы — и отдельный раздел «где валидировать не надо»; `Error` с `cause` и таблица «Result или throw»;
плавающие промисы, ограниченная конкурентность, `AbortSignal` как прокидываемый параметр; `exports`-мапа
и запрет глубоких импортов; flat-config ESLint с type-aware правилами. Агентов и профиля стека нет
намеренно: «TypeScript» — не стек, в нём нельзя разложить проект.

Отдельно ставить имеет смысл только под библиотеку или CLI; иначе приезжает с `v1rus-node` или
`v1rus-react`.

### [`v1rus-node`](plugins/v1rus-node/) — бэкенд на Node.js и NestJS

Фиче-модули, внутри которых слои — папки, а не четыре Nest-модуля: единственная граница, которую Nest
реально держит, — это `exports`; DI и ловушка request-scope, всплывающего вверх по цепочке инъекции;
DTO с `whitelist` и ответы об ошибке в формате RFC 9457; Prisma за границей репозитория, чтобы ORM-модель
не утекала в домен, N+1 и транзакции, не держащие сетевой вызов; окружение парсится один раз на старте и
инжектится типизированным конфигом; блокировки event loop, backpressure и graceful shutdown; pino с
correlation id через `AsyncLocalStorage`; BullMQ с transactional outbox; Vitest + supertest поверх
Testcontainers, без замоканной Prisma. Профиль `node-pipeline-profile`, блюпринт `node-mvp-blueprint`.
Своих агентов нет: код пишет `v1rus-core:implementer`, сборку и тесты гоняет `v1rus-core:verifier`.

### [`v1rus-react`](plugins/v1rus-react/) — веб-фронтенд на React и Next

Server components по умолчанию, `"use client"` прижат к листьям; фиче-папки рядом с деревом роутов;
серверное состояние живёт в server component или в TanStack Query и никогда не копируется в `useState`;
URL — место по умолчанию для того, что должно переживать перезагрузку и шариться ссылкой; чеклист
состояний и доступности того же калибра, что в `v1rus-compose` (loading / empty / error с повтором /
not-found / content, выход доступен в любом состоянии, фокус после навигации, настоящие элементы вместо
`div onClick`, клавиатура, контраст); токены темы вместо сырых значений; react-hook-form + zod-резолвер
с обязательной перепроверкой на сервере; next-intl с проверкой расхождения локалей в CI; Vitest +
Testing Library + MSW на транспортной границе, Playwright на сценарии. Профиль `web-pipeline-profile`,
блюпринт `web-mvp-blueprint`. Своих агентов нет: код пишет `v1rus-core:implementer`, сборку и тесты гоняет `v1rus-core:verifier`.

### [`v1rus-fullstack`](plugins/v1rus-fullstack/) — шов между бэкендом и вебом

Маленький слой намеренно: в нём только то, что неверно ни для одной половины по отдельности. pnpm
workspaces и граф задач Turborepo, кто кому имеет право быть зависимостью; контракт API объявлен один раз
в общем schema-пакете с route-дескрипторами — переименованный путь становится ошибкой typecheck, а не
404, а альтернативы (OpenAPI с генерацией клиента, end-to-end typed RPC) описаны с условиями, когда они
выигрывают; сессия через HttpOnly-куку, single-flight refresh с reuse-detection и правило двух URL для
API (браузер против серверного процесса фронтенда); разделение env с жёсткой линией «серверный секрет не
попадает в клиентский бандл»; contract-тесты и e2e через шов. Профиль `fullstack-pipeline-profile`
работает композицией — загружает профили обеих половин и переставляет план на contract-first. Агентов
нет: фичу через шов реализует `v1rus-core:implementer` по порядку контракт → бэкенд → фронтенд,
проверяет `v1rus-core:verifier` одним списком проверок на весь workspace.

---

## Как это работает

Полезно понимать механику — она объясняет, почему одни правила приходят сами, а другие надо позвать.

### Чартер вместо общего `CLAUDE.md`

Плагины Claude Code **не умеют раздавать `CLAUDE.md`** — в официальной документации это сказано прямо:
`CLAUDE.md` в корне плагина не подключается как контекст проекта, и каталога `rules/` у плагина нет.
Контекст плагин отдаёт только через скиллы, агентов и хуки.

Поэтому корпоративная база — это `SessionStart`-хук, возвращающий `additionalContext`:
[`plugins/v1rus-core/hooks/charter.md`](plugins/v1rus-core/hooks/charter.md). Хочешь изменить базовое
поведение для всей компании — правишь один этот файл.

### Path-scoped правила

`~/.claude/rules/*.md` с фронтматтером `paths:` умеют подгружаться по типу файла. У плагинов такого
механизма нет, поэтому он воспроизведён хуком `path-rules.py`: перед `Edit`/`Write` он находит правила,
чьи `paths:`-глобы совпали с файлом, и инжектит их тело.

```
lib/features/orders/bloc/order_bloc.dart  →  rules/dart.md + rules/bloc.md
shared/domain/.../UseCase.kt              →  rules/kotlin-style.md + rules/coroutines.md + rules/commonmain.md
build.gradle.kts                          →  rules/gradle-style.md
```

Тело правила инжектится **один раз за сессию** (и ещё раз после компактификации контекста — `PreCompact`
сбрасывает отметку). Каждый слой везёт свою копию `path-rules.py`: `${CLAUDE_PLUGIN_ROOT}` резолвится
по-плагинно, и слой не может прочитать `rules/` соседа — это то, что делает слои независимо
устанавливаемыми.

### Скиллы подгружаются по описанию

Глубокие правила лежат скиллами и грузятся, когда релевантны. Поэтому `description` у скилла — не
документация, а **условие срабатывания**: там перечислены и темы, и триггерные формулировки. Скилл с
размытым описанием не вызовется никогда.

Позвать вручную: `/v1rus-core:v1rus-workflow`, `/v1rus-flutter:flutter-architecture`.

### Namespacing и приоритеты

Компоненты плагина неймспейснуты именем плагина: `/v1rus-core:feature`,
агент `v1rus-core:reviewer`. Поэтому:

- **Проектная копия выигрывает.** Если в репозитории есть свой `.claude/commands/feature.md`, `/feature`
  останется проектным — плагинный доступен как `/v1rus-core:feature`. Конфликта нет, миграцию можно
  делать постепенно.
- **`CLAUDE.md` проекта важнее чартера.** Расхождение проговаривается один раз и решается в пользу
  проекта.
- **Плагин везёт паттерн, проект везёт имена.** Конкретные пути модулей, реальные имена `AppNavigator`,
  `StoreViewModel`, `AppTheme`, названия gradle-таск — читаются из `CLAUDE.md` проекта. Ни один агент не
  придумывает путь и не угадывает команду сборки.

### Что стало проверяемым, а не устным

| Правило | Чем держится |
|---|---|
| Не коммить в `main`, не обходить хуки, не `sudo` | `git-guard` — `PreToolUse` на Bash, блокирует до выполнения |
| Не читать секреты, не эксфильтрировать | `secrets-guard` |
| Конвенции языка приходят до написания кода (Kotlin, Dart, C#, TypeScript, React) | `path-rules` инжектит правило перед правкой файла |
| Фичи не зависят друг от друга (Flutter) | `import_lint` — нарушение падает как error в `dart analyze` и ломает CI |
| Каждый ключ переведён во всех локалях (Flutter) | `untranslated-messages-file` в `l10n.yaml` — CI падает, если файл не пуст |
| Каждый ключ переведён во всех локалях (Web) | проверка расхождения ключей и ICU-аргументов в CI |
| Слои .NET не зависят друг от друга не в ту сторону | project references + architecture-тесты в `tests/<Product>.ArchitectureTests` |
| Бэкенд и веб не расходятся по контракту API | общий schema-пакет + `typecheck` по всей монорепе + contract-тесты |

---

## Стоимость контекста

Always-on — описания скиллов, агентов и команд: они грузятся в каждую сессию, тела — только при вызове.
Бюджет описания 300 символов держит `scripts/check-plugins.py`. Оценка по объёму описаний (≈4 символа на
токен; чартер ещё ~2.2k токенов, инжектится хуком):

| Плагин | Always-on | Компоненты | Path-rules |
|---|---|---|---|
| `v1rus-core` | ~1.9k | 15 скиллов, 11 агентов, 6 команд | — |
| `v1rus-kotlin` | ~0.3k | 5 скиллов | 9.9 KB |
| `v1rus-compose` | ~0.3k | 5 скиллов | 1.0 KB |
| `v1rus-kmp` | ~0.4k | 7 скиллов | 1.0 KB |
| `v1rus-android` | ~0.4k | 7 скиллов | 2.2 KB |
| `v1rus-flutter` | ~1.0k | 15 скиллов | 3.8 KB |
| `v1rus-dotnet` | ~0.9k | 13 скиллов | 6.1 KB |
| `v1rus-go` | ~0.7k | 10 скиллов | 9.2 KB |
| `v1rus-rust` | ~0.7k | 10 скиллов | 10.5 KB |
| `v1rus-rust-backend` | ~0.1k | 2 скилла | 3.8 KB |
| `v1rus-rust-android` | ~0.1k | 1 скилл | 3.4 KB |
| `v1rus-rust-embedded` | ~0.1k | 1 скилл | 2.8 KB |
| `v1rus-typescript` | ~0.9k | 13 скиллов | 5.9 KB |
| `v1rus-node` | ~0.9k | 13 скиллов | 4.8 KB |
| `v1rus-react` | ~0.9k | 13 скиллов | 5.7 KB |
| `v1rus-fullstack` | ~0.5k | 7 скиллов | 2.6 KB |

Path-rules — сумма всех правил слоя; в сессию попадают только те, чьи `paths:` совпали с правкой, каждое
один раз. Агенты есть только в `v1rus-core`: стековые слои дают знания скиллами и профилем.
Точную цифру для установленного слоя показывает:

```bash
claude plugin details v1rus-kmp@v1rus-dev
```

Если для конкретного проекта слой лишний — его можно отключить, не удаляя:

```bash
claude plugin disable v1rus-kmp --scope project
```

---

## Требования и ограничения

- **`python3` в `PATH`** — на нём работают хуки. Если его нет, хуки не запускаются (fail-open: сессия не
  ломается, но чартер и предохранители не активны). На Windows либо WSL, либо шим `python3`; установщик
  python.org сам его не создаёт.
- **Dart 3.10+ / Flutter 3.38+** — для `import_lint` в Flutter-проектах, поскольку раньше не было
  механизма analyzer-плагинов. На более старом SDK правила границ остаются в `CLAUDE.md` проекта и
  проверяются на ревью — и это проговаривается явно, а не замалчивается.
- **Никаких версий пакетов в плагинах.** Внутри только имена; версия резолвится на этапе плана через
  гейт `evaluate-dependency` (`maven-mcp` для JVM, `dart pub outdated` и pub.dev для Dart). Пин в
  документации гниёт быстрее, чем его успевают обновить.

---

## Codex и OpenCode

> **Статус: реализованы фазы 1-3 как генератор `scripts/build-targets.py` (строго аддитивно: `plugins/` и
> `.claude-plugin/` не меняются, Claude Code не затронут).** Что проверено:
> - **OpenCode — проверено эмпирически** на установленном OpenCode 2.x в изолированном окружении (отдельные
>   HOME/XDG, mock OpenAI-compatible провайдер вместо LLM, реальный цикл инструментов): все 157 скиллов видны модели (в списке OpenCode 159 - два лишних, происхождение не выясняли),
>   чартер из `instructions` попадает в system prompt, `read .env` и `sudo` блокируются хуками, path-rule
>   инжектируется один раз и сбрасывается после compaction, агент `code-reviewer` получает ровно `read/glob/grep`.
> - **OpenCode 1.x — по документации, не запускалось** (плагин содержит ветку `server()` под V1 API).
> - **Codex — только по документации, не запускалось** (бинаря нет): проверена лишь структурная валидность
>   JSON/TOML и работа адаптера на подложенных событиях. Всё, что про поведение Codex (загрузка плагина, trust-flow
>   хуков, форма `apply_patch`, пути в скиллах, лимит 2500 токенов), остаётся неподтверждённым.
> - Дистрибуция OpenCode без клона: `install.sh` + release-архив (см. ниже); npm и публикация marketplace Codex не делались.

Единый источник правды остаётся в `plugins/` (формат Claude Code). `dist/` генерируется и **не коммитится**
(добавлен в `.gitignore`): сборка детерминирована, поэтому артефакт воспроизводится командой, а не хранится.

### Сборка

```
python3 scripts/build-targets.py                 # -> dist/opencode, dist/codex
python3 scripts/build-targets.py --check         # CI: собрать дважды во временный каталог, провалидировать, сравнить; ничего не пишет
python3 scripts/build-targets.py --opencode-root "$HOME/.config/opencode" --codex-root "$HOME/.codex"   # значения по умолчанию (~/...)
```

`--opencode-root` / `--codex-root` определяют, какой путь подставляется в тексты агентов и команд (у них нет
«базовой папки»); в скиллах пути относительные и работают из любого места установки. Тесты:
`python3 -m unittest discover -s tests` (включая `tests/test_build_targets.py`).

Что делает генератор:
- `${CLAUDE_PLUGIN_ROOT}` заменяется во всех текстах (скиллы - относительным путём от папки скилла, агенты и команды -
  путём под `--*-root`); ссылка на несуществующий файл или оставшийся токен - ошибка сборки.
- Коллизия имён скиллов - ошибка с указанием обоих плагинов. Одноимённые агенты из разных плагинов в выводе
  получают суффикс стека (`<агент>-<стек>`); сейчас агенты есть только в `v1rus-core`, так что коллизий нет.
- Хуки (`git-guard.py`, `secrets-guard.py`, `inject-charter.py`, `path-rules.py`) копируются **без изменений**.

### OpenCode

#### Установка без клона репозитория (`install.sh`)

Установщик - POSIX `sh` + `curl` + `tar` (+ `python3` для правки `opencode.json`; он же нужен хукам в рантайме).
Он скачивает release-архив из GitHub Releases `v1rus-dev/v1rus-claude-plugins`, **проверяет sha256 до распаковки**
и раскладывает файлы в `~/.config/opencode/` (или `$XDG_CONFIG_HOME/opencode`, или `<DIR>/.opencode` для `--project`).

Однострочник (URL рабочий после слияния в `main`; `curl | sh` исполняет то, что пришло по сети, не глядя):

```
curl -fsSL https://raw.githubusercontent.com/v1rus-dev/v1rus-claude-plugins/main/install.sh | sh -s opencode
```

Безопаснее - «скачать, прочитать, запустить» (и зафиксировать версию):

```
curl -fsSLO https://raw.githubusercontent.com/v1rus-dev/v1rus-claude-plugins/main/install.sh
less install.sh                                   # прочитать
sh install.sh opencode --print --version vX.Y.Z  # dry-run: что будет скачано/создано/изменено
sh install.sh opencode --version vX.Y.Z
```

Опции: `--version vX.Y.Z|latest` (по умолчанию `latest`), `--project DIR`, `--print`, `--uninstall`, `--yes`.

- **`--print`** - dry-run: архив скачивается и проверяется во временный каталог, печатается список новых/обновляемых/
  конфликтующих файлов и что будет с `opencode.json`; в каталог установки не пишется ничего.
- **Обновление** - повторный запуск с нужной `--version`: файлы прошлой установки (по манифесту) заменяются, ушедшие из
  релиза удаляются. Повторный запуск той же версии ничего не меняет.
- **Конфликты.** Файл, который уже есть и **не** принадлежит прошлой установке (или правился после неё), не перезаписывается
  молча. В интерактивном терминале установщик показывает список и спрашивает; без терминала (`curl | sh`) он прерывается с
  кодом 1 и ничего не меняет. Решение: посмотреть список (`--print`), затем повторить с `--yes` - оригиналы сохраняются как
  `<имя>.bak` рядом, при `--uninstall` они возвращаются на место.
- **`opencode.json`.** Нет файла - создаётся; есть - в `instructions` добавляется путь чартера (без дублей, остальное
  сохраняется; перед изменением копия в `opencode.json.bak`). Если файл не парсится как JSON (JSONC с комментариями,
  `opencode.jsonc`) - он не трогается, установщик печатает строку для ручного добавления.
- **`--uninstall`** - удаляет только файлы из манифеста `<root>/v1rus/.install-manifest`, возвращает `.bak`, убирает **только свою**
  запись из `instructions` (если `opencode.json` не менялся после установки - восстанавливает его байт-в-байт), подчищает
  пустые каталоги, созданные установкой. Файлы, которые вы правили после установки, сохраняются как `.bak`.
- **`--project DIR`** - ставит в `DIR/.opencode` (скиллы, агенты, плагин и `opencode.json` с чартером - только для проекта).
- **Путь установки.** В архиве в текстах агентов и команд стоит плейсхолдер `@@V1RUS_OPENCODE_ROOT@@`, установщик подставляет
  реальный абсолютный путь и падает, если плейсхолдер остался. Скиллы используют относительные пути, плагин находит хуки
  относительно собственного файла - от каталога установки больше ничего не зависит.
- **Переопределение источника:** `V1RUS_RELEASE_BASE_URL` (по умолчанию `https://github.com/v1rus-dev/v1rus-claude-plugins/releases`;
  структура под ним как на GitHub: `download/<tag>/v1rus-opencode-<tag>.tar.gz[.sha256]` и `latest/download/v1rus-opencode.tar.gz[.sha256]`).
  `V1RUS_RELEASE_LAYOUT=gitlab` переключает на структуру GitLab Releases: `<tag>/downloads/<asset>` и
  `permalink/latest/downloads/<asset>`. Работает и с `file://`.

Что проверено, а что нет: установщик и упаковщик покрыты тестами `tests/test_install_sh.py` (без сети, `file://`-релиз,
изолированный HOME: раскладка, отказ при несовпадении sha256, конфликты с `--yes` и без, идемпотентность, `--print`,
`--uninstall` с возвратом дерева и пользовательского `opencode.json` к исходному состоянию, JSONC, нестандартный каталог,
запуск через pipe). Эмпирически (OpenCode 2.x, изолированные HOME/XDG, mock-провайдер вместо LLM): после установки через
`install.sh` - глобально и с `--project` в каталог с пробелом - OpenCode видит 159 скиллов (157 наших + 2 лишних, как и раньше), чартер попадает в
system prompt, `read .env` и `sudo` блокируются хуками, path-rule инжектируется, субагенты (`code-reviewer`) в списке.
**Не проверено:** реальный релиз не публиковался, поэтому URL из однострочника заработает только после первого тега `vX.Y.Z`
(workflow `.github/workflows/release.yml` не запускался, не валидировался в Actions); `shellcheck` в окружении не было,
скрипт проверен только `sh -n` и тестами под `sh` (bash) - на dash/busybox/macOS не гонялся; Windows не поддерживается.

Релиз: тег `vX.Y.Z` -> workflow прогоняет `check-plugins.py --all`, unit-тесты и `build-targets.py --check`, собирает архив
`python3 scripts/package-release.py --version vX.Y.Z` (детерминированный `v1rus-opencode-vX.Y.Z.tar.gz` + `.sha256`) и
публикует GitHub Release через `gh release create`.

#### Установка из клона (для разработки)

```
python3 scripts/build-targets.py
cp -R dist/opencode/. ~/.config/opencode/        # для проекта - в <project>/.opencode/
```

В этом режиме пути в текстах агентов берутся из `--opencode-root` (по умолчанию `~/.config/opencode`), `opencode.json` и
манифест не ведутся. Чартер нужно добавить вручную (`instructions` принимает `~/`-пути):

```json
{ "instructions": ["~/.config/opencode/v1rus/charter.md"] }
```

Состав `dist/opencode/`: `skills/` (все 157 скиллов), `agents/`, `commands/`, `plugins/v1rus.js`,
`v1rus/<plugin>/{rules,references,hooks}`, `v1rus/charter.md`. Нужен `python3` в PATH: плагин - тонкий ESM-мост на чистом JS
без зависимостей и сборки, он вызывает оригинальные python-хуки по протоколу Claude Code (stdin JSON, exit 2 = deny).

- **Два API плагинов.** Установленный OpenCode 2.x читает только `default export { id, setup }` (V1-плагин в виде
  `export const X = async () => ...` он отвергает: «Plugin must export a default definition»). Наш `v1rus.js` экспортирует
  один объект с `setup` (V2) и `server` (V1, нужен OpenCode >= 1.18.29 по документации V2).
- **Блокировка.** `read .env`, `sudo ...`, plain `--force`, коммит из main и т.д. - бросок исключения в
  `tool.execute.before` (V2: `ctx.tool.hook`), инструмент не выполняется, модель получает текст ошибки хука.
- **Path-scoped rules - ограничение.** В OpenCode нет способа внедрить контекст *до* вызова инструмента. V2: текст
  правил добавляется в system prompt всех последующих запросов модели сессии (хук `context`), то есть после первой
  правки подходящего файла, а не до неё. V1: текст дописывается к результату инструмента. Один раз за сессию
  (маркеры `path-rules.py`); сброс после compaction (V2 - хук `compaction`, проверено; V1 - `experimental.session.compacting`
  и событие `session.compacted`, не проверено).
- **Проектные правила.** Файл проекта `.claude/rules/<name>.md` с тем же именем, что у правила плагина, заменяет
  его и здесь: адаптеры задают `V1RUS_HOST`, и `path-rules.py` внедряет проектную копию вместо плагинной, если её
  `paths:` подходят (сам OpenCode и Codex `.claude/rules/` не читают). Отчёт о заменах при старте сессии есть
  только в Claude Code.
- **Агенты.** `description` + `mode: subagent`; `model` **опущен** (алиасы `sonnet/opus` не имеют надёжного
  маппинга на `provider/model-id`, субагент использует модель вызывающего агента); `tools` -> `permission`
  (deny-all плюс allow для перечисленных); `color`, `memory`, `maxTurns`, `effort`, `skills`, `disallowedTools` убраны
  (OpenCode передаёт неизвестные ключи провайдеру как опции модели).
- **Ограничения.** Описания 18 скиллов длиннее 1024 символов: OpenCode 2.x их принимает (проверено), в документации 1.x
  заявлен лимит 1024 (не проверено; сборка печатает предупреждение). Команды (`commands/`) скопированы, но не
  прогонялись. Инструмент `execute` (code mode) и MCP-инструменты хуками не покрываются.

### Codex (по документации, не запускалось)

```
codex plugin marketplace add ./dist/codex           # путь к корню маркетплейса (внутри .agents/plugins/marketplace.json)
# затем включить ОДИН плагин, например в .codex/config.toml:
#   [plugins."v1rus-kotlin@v1rus-dev"]
#   enabled = true
cp dist/codex/agents/*.toml ~/.codex/agents/        # агенты не компонент плагина
cp -R dist/codex/v1rus ~/.codex/v1rus               # файлы, на которые ссылаются агенты
```

- Каждый плагин в `dist/codex/plugins/<name>/` - **самодостаточный бандл**: зависимости слиты (kmp содержит core, kotlin,
  compose), поэтому ставится один слой, не несколько (иначе дубли чартера и хуков).
- Манифест - корневой `plugin.json` со схемой agent-plugins.org 1.0.0, хуки - `extensions.com.openai.hooks`; маркетплейс
  `.agents/plugins/marketplace.json` с `policy.installation = AVAILABLE`, `policy.authentication = ON_INSTALL` (значение
  взято из примера доки) и `category` из нашего маркетплейса.
- Хуки идут через адаптер `hooks/codex-adapter.py` (исходник `scripts/adapters/codex_hook_adapter.py`): он приводит
  вход `apply_patch` (по доке патч лежит в `tool_input.command`) к формату Claude Code и запускает неизменённый хук.
  Разбор патча защитный (также `file_path`/`path`/`patch`/`patchText`), форма не подтверждена на живом Codex.
- Хуки плагинов в Codex требуют ручного trust-ревью (`/hooks`) и поддержаны только для вручную установленных desktop-плагинов
  [док]; это best-effort граница, не полный enforcement.
- Агенты: `name`, `description`, `developer_instructions`; `model` и `sandbox_mode` не выставляются (нет проверенного маппинга).
- `commands/` ядра лежат в бандле как обычные файлы (на них ссылаются скиллы), но слэш-командами в Codex не являются.
- Чартер ~7.6 КБ укладывается в лимит SessionStart-контекста (~2500 токенов) по оценке 3.6 символа на токен;
  не проверялось, сборка предупредит при росте.

### Фазы и критерии приёмки

| Фаза | Содержание | Статус |
|---|---|---|
| 1. Skills + чартер | OpenCode: skills + `instructions`; Codex: плагин со skills | OpenCode - сделано и проверено (скиллы и чартер в system prompt). Codex - сгенерировано, не запускалось |
| 2. Агенты | md -> OpenCode md / Codex toml | OpenCode - проверено (права транслированы, субагент запущен с `read/glob/grep`). Codex - toml валиден, не запускалось; `model` не транслируется намеренно |
| 3. Хуки и правила | адаптер + JS-плагин | OpenCode - проверено e2e (блокировка, once-per-session, сброс после compaction). Codex - адаптер проверен на подложенных событиях, в самом Codex не запускалось |
| 4. Дистрибуция | marketplace Codex, npm для OpenCode | не делалась (сейчас - копирование из `dist/`) |

### Спайки

Выполнены (OpenCode 2.x, изолированное окружение, mock-провайдер):
- (6) Терпимость к лишним ключам frontmatter: скилл с `paths` и `argument-hint` принимается и попадает в список скиллов.
- (7) `instructions` читает файл по `~/`- и абсолютному пути (чартер в system prompt); rules с `paths` в `instructions` не подавались.
- Плагин загружается, блокирует `sudo` и `read .env`, e2e через цикл инструментов. Скилл при загрузке сообщает
  «Base directory for this skill», так что относительные пути в скиллах работают.

Остаются (Codex, бинаря нет) и всё не подтверждено:
1. Подстановка/разрешение путей в скиллах Codex (мы используем относительные пути от папки скилла).
2. Реальная форма `tool_input` у `apply_patch` (по доке `command`).
3. Trust-flow хуков в CLI.
4. Установка Codex-плагина без desktop.
5. Лимит 2500 токенов против размера `charter.md`.
6. Принимает ли Codex `plugin.json` с нашими полями и `policy.authentication = ON_INSTALL` для плагина без авторизации.
7. Поведение OpenCode 1.x (плагин `server()`, лимит описаний 1024).

### Источники

- <https://developers.openai.com/codex/plugins/build>
- <https://learn.chatgpt.com/docs/hooks>
- <https://developers.openai.com/codex/subagents>
- <https://opencode.ai/docs/plugins/>
- <https://opencode.ai/docs/skills/>
- <https://opencode.ai/docs/agents/>
- <https://opencode.ai/docs/rules/>

---

## Обновление и удаление

```bash
claude plugin marketplace update v1rus-dev     # подтянуть новые версии из репозитория
claude plugin update v1rus-kmp             # обновить плагин (нужен рестарт сессии)
claude plugin list                          # что установлено, в каком scope, включено ли
claude plugin details v1rus-core@v1rus-dev    # инвентарь компонентов и стоимость
claude plugin disable v1rus-kmp            # выключить, не удаляя
claude plugin uninstall v1rus-kmp --prune  # удалить вместе с осиротевшими зависимостями
claude plugin prune                         # подчистить auto-installed зависимости
claude plugin marketplace remove v1rus-dev     # отключить marketplace целиком
```

`--prune` удаляет только то, что приехало как зависимость и больше никому не нужно; установленное руками
не трогается.

---

## Доработка

### Куда что кладётся

```
CLAUDE.md                      правила работы с этим репозиторием (для агента)
scripts/check-plugins.py       проверка версий и структуры
.githooks/pre-commit           локальный гейт

plugins/<плагин>/
  .claude-plugin/plugin.json   манифест: имя, версия, описание, dependencies
  hooks/hooks.json             регистрация хуков
  hooks/*.py                   сами хуки
  rules/*.md                   path-scoped правила (фронтматтер paths:)
  skills/<имя>/SKILL.md        скилл; references/ рядом для глубокого материала
  agents/<имя>.md              субагент
  commands/<имя>.md            команда (плоский .md)
  README.md
```

Каталоги — дефолтные, поэтому пути компонентов в `plugin.json` **не указываются**: явное
`"agents": "./agents"` валидатор отвергает.

### Решить, на каком слое место правилу

Один вопрос: **на каком самом верхнем слое это правило всё ещё верно?** Там ему и жить. Правило,
верное для Kotlin и Dart одновременно, — в `core`. Верное для любого Kotlin-проекта, включая бэкенд, —
в `v1rus-kotlin`. Верное для Compose на любом таргете — в `v1rus-compose`. Только для CMP/iOS — в
`v1rus-kmp`, только для нативного Android — в `v1rus-android`.

### Правило или скилл

| Кладите правилом (`rules/`) | Кладите скиллом (`skills/`) |
|---|---|
| Бесполезно, если придёт после правки файла | Можно и нужно позвать по теме |
| Привязано к типу файла | Привязано к задаче |
| Компактно (инжектится целиком) | Может быть большим |

Дублировать текст между `rules/` и `skills/` нельзя. Тело живёт в `rules/`, а скилл — тонкая «входная
дверь» со ссылкой `${CLAUDE_PLUGIN_ROOT}/rules/<файл>.md` для ревью и планирования, где правки нет и
инжекта не будет.

### Про `description`

Это условие вызова. Перечисляйте темы и формулировки, по которым скилл должен сработать, и явно пишите,
когда он **не** нужен. Правило хорошего описания: прочитав только его, можно понять, стоит ли грузить
скилл, не открывая тело.

### Агенты

Фронтматтер агента — YAML. Многострочное `description` пишите **блочным скаляром**:

```yaml
description: |-
  Первая строка…

  <example>…</example>
```

Кавычки со строками, начинающимися с нулевой колонки, YAML не разбирает — агент тогда загружается с
пустыми метаданными и **не появляется в списке доступных вообще**. Это молчаливая поломка: `tools`,
`model`, `disallowedTools` просто отбрасываются. Именно так были сломаны четыре агента, перенесённых в
эти плагины.

### Версии — обязательный bump

`version` в `plugin.json` **пинит плагин**: изменил содержимое, не поднял версию — у команды не приедет
ничего, молча и без ошибки. Это единственная ошибка в этом репозитории, которую не видно на ревью, поэтому
её ловит тулинг.

**Любое изменение внутри `plugins/<имя>/` сопровождается bump'ом `version` в том же коммите.**

| Разряд | Когда |
|---|---|
| **patch** | правка без изменения поведения агента: опечатка, переформулировка, уточнение примера |
| **minor** | новый скилл / агент / команда / path-правило, новый раздел в существующем скилле |
| **major** | удаление или переименование скилла/агента/команды, смена `dependencies`, разворот правила |

Переименование скилла — major даже без правки тела: на него ссылаются другие скиллы и агенты.

### Проверка перед PR

```bash
git config core.hooksPath .githooks                  # один раз на клон — включает pre-commit
python3 scripts/check-plugins.py --staged            # версии + структура (то же, что хук)
python3 scripts/check-plugins.py --all               # только структура, без git
claude plugin validate ./plugins/<плагин> --strict   # каждый изменённый плагин
claude plugin validate . --strict                    # marketplace.json
```

`scripts/check-plugins.py` проверяет: поднята ли версия у затронутых плагинов и растёт ли она
монотонно; `name` скилла против имени каталога; semver и форму `dependencies`; существование
файлов по относительным ссылкам и по `${CLAUDE_PLUGIN_ROOT}`; соответствие `marketplace.json`
каталогам плагинов; ссылки на агентов, не определённых в плагине и его зависимостях (предупреждение).
Версии сравнивает и режим `--base <ref>` — для прогона на CI, где локальный хук мог быть не включён.

Чек-лист:

- [ ] `--strict` зелёный на изменённых плагинах и на marketplace
- [ ] `name` в `SKILL.md` совпадает с именем каталога
- [ ] нет битых относительных ссылок и `${CLAUDE_PLUGIN_ROOT}`-путей
- [ ] новое правило не дублирует текст из другого слоя
- [ ] нет захардкоженных версий пакетов
- [ ] `version` в `plugin.json` поднят по таблице выше — проверяется хуком автоматически
- [ ] хук проверен вручную — `echo '<json>' | python3 hooks/<хук>.py`
- [ ] новый агент действительно появился в списке (`claude plugin details`)

Хуки тестируются подачей события на stdin:

```bash
echo '{"session_id":"t","tool_name":"Edit","tool_input":{"file_path":"/x/lib/a.dart"}}' \
  | python3 plugins/v1rus-flutter/hooks/path-rules.py
```

### Публикация для команды

`marketplace.json` живёт в `.claude-plugin/` корня репозитория; каждая запись ссылается на
`./plugins/<имя>`. Дальше — обычный git: команда добавляет marketplace по URL репозитория, обновления
приезжают через `claude plugin marketplace update v1rus-dev`.

---

## Диагностика

| Симптом | Что смотреть |
|---|---|
| Плагин не появился | `claude plugin list` — установлен? включён? в том ли scope? |
| Агента нет в списке | Фронтматтер не разобрался как YAML — см. про блочный скаляр выше; проверить `claude plugin validate --strict` |
| Скилл не вызывается | `description` не покрывает формулировку; позвать явно `/<плагин>:<скилл>` и переписать описание |
| Правило не приходит перед правкой | Глобы `paths:` не совпали, или тело уже инжектилось в этой сессии (по дизайну — один раз) |
| Чартер не действует | Нет `python3` в `PATH`; проверить руками: `echo '{}' \| python3 plugins/v1rus-core/hooks/inject-charter.py` |
| Хук блокирует нужное | Сообщение блокировки называет причину и правило. Для работы на дефолтной ветке репозитория (docs, wiki) — `V1RUS_ALLOW_PROTECTED_BRANCH=1` |
| Изменения в плагине не подхватились | `claude plugin marketplace update v1rus-dev`, затем рестарт сессии; для версионного обновления — bump `version` в `plugin.json` |

---

## Состояние

Слои `v1rus-core`, `v1rus-kotlin`, `v1rus-compose`, `v1rus-kmp`, `v1rus-android`, `v1rus-flutter`,
`v1rus-dotnet`, `v1rus-typescript`, `v1rus-node`, `v1rus-react`, `v1rus-fullstack`, `v1rus-go`,
`v1rus-rust`, `v1rus-rust-backend`, `v1rus-rust-android`, `v1rus-rust-embedded`
проходят `scripts/check-plugins.py --all` и `claude plugin validate --strict`.

Дальше: обкатка `v1rus-android` и остальных новых слоёв на реальных проектах — слои написаны от
конвенций и официальных гайдов, а не сняты с живого кода, поэтому первые правки ожидаемы.
