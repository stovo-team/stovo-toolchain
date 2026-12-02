# 🛡️ Stovo Toolchain (v1)

Централизованная инфраструктура качества, безопасности, борьбы с **когнитивным долгом**, унификации раннеров и CI/CD-пайплайнов для инженерной экосистемы **Stovo Team**.

---

## 🗺️ Архитектура CI/CD Пайплайна

Ниже представлена полная схема работы пайплайнов Toolchain от локальной разработки до гейтов в Pull Request:

```mermaid
flowchart LR
    %% Main Flow
    PR([Git Push / PR]) --> Setup["🛠️ Setup Runner<br/><code>setup-runner-env</code>"]

    subgraph Gates["Параллельные защитные гейты"]
        direction TB
        QG["⚡ <b>Quality & Cognitive Gate</b><br/>• PR Size (&le; 400 LOC) & Anti-Test-Weakening<br/>• Linters: Go, Kotlin, React, Python, Rust<br/>• Architectural Boundaries"]
        SG["🔒 <b>Security & SAST Gate</b><br/>• Gitleaks (секреты и токены)<br/>• Semgrep (SAST уязвимости)<br/>• Dependency Audits"]
        OG["🧠 <b>OKF Knowledge Gate</b><br/>• okf-agent validate & docs check<br/>• Контроль дрифта базы знаний"]
    end

    Setup --> QG
    Setup --> SG
    Setup --> OG

    QG --> Decision{Все проверки<br/>пройдены?}
    SG --> Decision
    OG --> Decision

    Decision -->|Да| Merge([✅ Merge разрешен])
    Decision -->|Нет| Blocked([❌ PR заблокирован])

    Blocked -.->|P0 Авария: [hotfix-bypass]| Merge
```

---

## 📂 Структура репозитория

Репозиторий четко разделен по зонам ответственности:

```
stovo-toolchain/
├── .github/
│   ├── workflows/
│   │   ├── reusable-quality-gate.yml   # Качество, линтинг (Go, Kotlin, React, Python, Rust, OPF)
│   │   ├── reusable-security-gate.yml  # SAST, секреты и аудит цепочек поставок
│   │   ├── reusable-okf-gate.yml       # Валидация базы знаний и предотвращение рассинхрона ИИ
│   │   └── ci-test-toolchain.yml       # Тестирование самого toolchain
│   └── PULL_REQUEST_TEMPLATE.md        # Шаблон PR с чек-листом когнитивного долга
├── actions/
│   ├── kiri-build/                    # Kiri Forge image build action
│   ├── kiri-maintenance/              # Docker, Forge cache and Kiri disk cleanup
│   └── setup-runner-env/               # Composite Action унификации runner-окружения
│       └── action.yml                  # Автодетект путей (Windows MSVC / Linux / Go / Node / Rust)
├── configs/                            # Базовые конфиги линтеров (наследуются в проектах)
│   ├── go/
│   │   └── .golangci.base.yml          # depguard (чистая архитектура), gosec, bodyclose, forbidigo
│   ├── kotlin/
│   │   └── detekt.base.yml             # Cognitive complexity <= 15, вложенность <= 4, лимиты методов
│   ├── frontend/
│   │   └── eslint.base.config.js       # React Hooks, TypeScript strict, no-explicit-any
│   ├── python/
│   │   └── ruff.base.toml              # Ruff линтинг и форматтер
│   ├── rust/
│   │   └── deny.base.toml              # Cargo deny (лицензии, безопасность)
│   └── security/
│       ├── .gitleaks.toml              # Правила поиска секретов и токенов
│       └── .semgrep.yml                # SAST правила против инъекций и шелл-инъекций
├── scripts/
│   └── check_pr_gates.py               # Контроль размера PR (<= 400 LOC) и Anti-Test-Weakening
├── tests/
│   └── test_check_pr_gates.py          # Тесты на bypass и логику гейтов
├── .pre-commit-hooks.yaml              # Готовые pre-commit хуки для репозиториев
└── README.md
```

---

## 🧠 Устранение когнитивного долга и роль OKF-Agent

### Что такое когнитивный долг в Stovo Team?
1. **Усталость от код-ревью (Review Fatigue):** Когда PR содержит 1000+ строк, рецензенты и AI-модели перестают замечать архитектурные огрехи и критические баги.
   * *Решение:* `scripts/check_pr_gates.py` ограничивает размер PR до **400 LOC** (с игнорированием lock-файлов, картинок, бинарников).
2. **Эрозия тестового покрытия (Anti-Test-Weakening):** При срочных правках разработчики или AI-агенты иногда ослабляют проверки (`assert`), удаляют тесты или вешают маркеры `@skip` / `#[ignore]`.
   * *Решение:* `scripts/check_pr_gates.py` блокирует коммит/PR при обнаружении удаления тестов, снятия проверок или добавления скип-маркеров.
3. **Эрозия архитектурных границ (Architecture Boundaries):** Просачивание деталей БД или транспорта в доменную модель.
   * *Решение:* Базовые конфиги линтеров контролируют чистую архитектуру:
     * В **Go**: `depguard` в `configs/go/.golangci.base.yml` запрещает `domain`, `ports` и `features` импортировать `adapters`, `repository` или `transport`.
     * В **Python**: `import-linter`.
4. **Рассинхрон контекста и галлюцинации ИИ (Knowledge Drift & OKF-Agent):**
   * В экосистеме Stovo кодом манипулируют как инженеры, так и ИИ-агенты (Codex, Claude Code, Cursor, Gemini CLI).
   * Если код изменился, а концепции, архитектурные инварианты и документация в `.okf/` не обновлены, следующий агент будет оперировать устаревшими знаниями и порождать деградацию системы.
   * **Где работает `okf-agent`:**
     * Локально через pre-commit: хук `okf-update` автоматически индексирует измененные файлы.
     * В CI: `reusable-okf-gate.yml` запускает `okf-agent validate` и `okf-agent gate .`, запрещая мерж, если документация или факты рассинхронизированы с кодовой базой.

---

## 🖥️ Унификация Runner-окружения (`setup-runner-env`)

Вместо сотен строк дублирующихся скриптов подготовки окружения в каждом репозитории, composite action `actions/setup-runner-env`:
* **Кроссплатформенность:** Работает прозрачно на **Linux** и **Windows** (self-hosted и cloud runner).
* **Динамическое обнаружение:** Полностью избавлен от жестко зашитых путей. Динамически определяет домашние каталоги (`$env:USERPROFILE`, `$HOME`).
* **Инструменты:**
  * **Git Permissions:** Автоматически выставляет `safe.directory "*"` и регистрирует `$GITHUB_WORKSPACE`, устраняя ошибки `fatal: detected dubious ownership`.
  * **MSVC Linker & Windows SDK:** Автоматически находит через `vswhere` актуальный компилятор MSVC, Windows 10/11 SDK, прописывает `LIB` и настраивает `CARGO_TARGET_X86_64_PC_WINDOWS_MSVC_LINKER`.
  * **Go, Node.js, Python, Rust:** Автоматически прописывает бинарники `go/bin`, `npm`, `cargo/bin`, `uv/bin`, `python.exe` в `$GITHUB_PATH`.

---

## 📦 Мультистек-конфигурации (Go, Kotlin, React, Python, Rust)

| Стек | Файл базовой конфигурации | Ключевые проверки и политики |
| :--- | :--- | :--- |
| **Go** | `configs/go/.golangci.base.yml` | Чистая архитектура (`depguard`), `gosec`, `bodyclose`, `sqlclosecheck`, `noctx`, `errorlint`, запрет `panic` (`forbidigo`) |
| **Kotlin** | `configs/kotlin/detekt.base.yml` | `CognitiveComplexMethod` ($\le 15$), `CyclomaticComplexMethod` ($\le 15$), вложенность ($\le 4$), `LongMethod` ($\le 80$) |
| **React / TS** | `configs/frontend/eslint.base.config.js` | Запрет `any` (`@typescript-eslint/no-explicit-any`), правила React Hooks, `max-depth` ($\le 4$), `max-lines-per-function` |
| **Python** | `configs/python/ruff.base.toml` | Максимальная сложность, строгие проверки PEP, автоформатирование |
| **Rust** | `configs/rust/deny.base.toml` | Запрет уязвимых зависимостей (`cargo-audit`), валидация лицензий |
| **Security** | `configs/security/.gitleaks.toml`, `.semgrep.yml` | Поиск утекших API-ключей, токенов, защита от SQL/Command Injection |

---

## 🚀 Подключение в репозиторий проекта

### Шаг 1. CI Workflow (`.github/workflows/ci.yml`)

```yaml
name: CI Quality, Security & Knowledge Gate

on:
  push:
    branches: [main]
  pull_request:
    branches: [main]

concurrency:
  group: ci-${{ github.ref }}
  cancel-in-progress: ${{ github.ref != 'refs/heads/main' }}

jobs:
  quality-gate:
    uses: stovo-team/stovo-toolchain/.github/workflows/reusable-quality-gate.yml@main
    with:
      # Включите только используемые в репозитории стеки:
      go-check: true        # для Go backend
      frontend-check: true  # для React / TypeScript
      kotlin-check: false   # для Android / Kotlin
      python-check: false   # для Python
      rust-check: false     # для Rust
      opf-check: true       # если репозиторий содержит промпты (opf.yaml / *.prompt.md)
      max-pr-loc: 400
      strict-size: false

  security-gate:
    uses: stovo-team/stovo-toolchain/.github/workflows/reusable-security-gate.yml@main
    with:
      scan-secrets: true
      scan-sast: true
      audit-go: true
      audit-frontend: true

  okf-gate:
    uses: stovo-team/stovo-toolchain/.github/workflows/reusable-okf-gate.yml@main
```

### Шаг 2. Pre-commit хуки (`.pre-commit-config.yaml`)

```yaml
repos:
  - repo: https://github.com/stovo-team/stovo-toolchain
    rev: main
    hooks:
      - id: check-pr-gates
      - id: gitleaks
      - id: okf-update
      - id: okf-gate
```

---

## 🚨 Экстренный пропуск (P0 Emergency Bypass)

Если в продакшене критический инцидент:
1. Добавьте в сообщение коммита тег `[hotfix-bypass]`:
   ```bash
   git commit -m "fix: resolve payment gateway crash [hotfix-bypass]"
   ```
2. Либо установите переменную окружения в CI: `TOOLCHAIN_EMERGENCY_BYPASS=1`.
*Гейты будут пропущены с обязательной фиксацией причины в отчете GitHub Step Summary.*

---

## 🔮 Интеграция и развитие OPF (Open Prompt Format)

В проектах с ИИ (`stovo-intelligence`, `okf-agent`, клиентские агенты) промпты не должны храниться как неструктурированные строки.
В `stovo-toolchain` добавлена поддержка **OPF-гейта (`opf-check`)**:
1. **Валидация синтаксиса:** `opf check .` проверяет frontmatter (`opf/0.2`, `opf/0.3`), наличие и обязательность полей `inputs`.
2. **Синергия OKF и OPF:** `okf-agent` хранит знания и правила поведения агента, а OPF — конкретные версионируемые шаблоны системных и пользовательских промптов.
3. **Roadmap развития OPF:**
   * **Kotlin SDK для OPF:** Добавить парсер промптов для `stovo-android` (сейчас реализованы Go, Python, Rust).
   * **Автоматические Prompt Regression Evals:** Интеграция Promptfoo / OPF evals в CI для контроля качества генерации при изменении шаблонов.
   * **Стабилизация спецификации v0.3:** Финализация расширений пространств имен и строгой типизации входов.
