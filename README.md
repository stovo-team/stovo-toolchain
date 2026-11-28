# 🛡️ Stovo Toolchain (v1)

Единый репозиторий стандартов качества, безопасности, снижения когнитивного долга и CI/CD-пайплайнов для экосистемы **Stovo Team**.

---

## 🎯 Что решает Stovo Toolchain

1. **Борьба с когнитивным долгом (Cognitive Debt Prevention):**
   * **PR Sizing Gate:** Ограничение размера PR ($\le 400$ LOC), чтобы ревью оставалось качественным и быстрым.
   * **Anti-Test-Weakening:** Запрет на удаление тестов, ослабление ассертов и добавление скип-маркеров (`@skip`, `#[ignore]`).
   * **Сложность кода:** Контроль вложенности и цикломатической сложности (`ruff` / `clippy`).
   * **Архитектурные границы:** Запрет спагетти-импортов между слоями (`import-linter` / `tach`).
2. **Синхронизация знаний и ИИ-агентов (OKF):**
   * Автоматический запуск `okf-agent` (`index`, `validate`, `docs check`, `gate`) для предотвращения рассинхрона кода и контекста.
3. **Безопасность и цепочки поставок (Supply Chain & SAST):**
   * Gitleaks (поиск секретов и утечек ключей).
   * Semgrep (SAST-правила против SQL-инъекций и небезопасного shell execution).
   * Dependency Audits (`pip-audit`, `cargo-audit`, `cargo-deny`).
4. **Унификация Runner-окружения:**
   * Автоматическая настройка Windows MSVC, Git Bash, Python и Rust на `self-hosted` машинах без сотен строк дублирующегося PowerShell в каждом репозитории.

---

## 🚀 Быстрое подключение в репозиторий (3 минуты)

### Шаг 1. Подключение в GitHub Actions (`.github/workflows/ci.yml`)

Вместо сотен строк бойлерплейта в вашем репозитории достаточно создать компактный вызов:

```yaml
name: CI & Quality Gate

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
      python-check: true
      rust-check: false
      max-pr-loc: 400
      check-import-boundaries: true

  security-gate:
    uses: stovo-team/stovo-toolchain/.github/workflows/reusable-security-gate.yml@main
    with:
      scan-secrets: true
      scan-sast: true
      audit-python: true

  okf-gate:
    uses: stovo-team/stovo-toolchain/.github/workflows/reusable-okf-gate.yml@main
```

---

### Шаг 2. Подключение Pre-commit хуков (`.pre-commit-config.yaml`)

Добавьте в корень вашего проекта:

```yaml
repos:
  - repo: https://github.com/stovo-team/stovo-toolchain
    rev: main # Рекомендуется пинить тег релиза, например v1.0.0
    hooks:
      - id: check-pr-gates
      - id: gitleaks
      - id: okf-update
      - id: okf-gate

  - repo: https://github.com/astral-sh/ruff-pre-commit
    rev: v0.9.9
    hooks:
      - id: ruff
        args: [--fix]
      - id: ruff-format
```

Установите хуки:
```bash
pre-commit install --hook-type pre-commit --hook-type pre-push
```

---

### Шаг 3. Наследование базовых конфигураций (опционально)

Если репозиторий не переопределяет конфиги, пайплайн автоматически использует централизованные настройки из `stovo-toolchain/configs/`:
* `configs/security/.gitleaks.toml`
* `configs/security/.semgrep.yml`
* `configs/python/ruff.base.toml`
* `configs/rust/deny.base.toml`

Для локального наследования в `pyproject.toml`:
```toml
[tool.ruff]
extend = ".stovo-toolchain/configs/python/ruff.base.toml"
```

---

## 🚨 Экстренный пропуск (P0 Emergency Bypass)

Если в продакшене пожар, и критический багфикс блокируется строгим гейтом на размер PR или документацию:
1. Добавьте в сообщение коммита тег `[hotfix-bypass]`:
   ```bash
   git commit -m "fix: resolve critical payment webhook crash [hotfix-bypass]"
   ```
2. Или установите переменную окружения в CI / локально: `TOOLCHAIN_EMERGENCY_BYPASS=1`.
*Гейты будут пропущены с обязательной записью причины в Step Summary.*
