# Halving a codebase safely

Step-5 reference for [`delusional-cleanup`](SKILL.md). Work top-down through the ladder so architectural simplification carries as much of the reduction as possible before structural compaction closes the gap. Run the full **gate** (including UI/platform builds excluded from fast unit targets) after every stage.

## 1. Delete verified dead code

1. Scan symbol declarations across source roots and verify zero references across both source and test trees.
2. Exclude runtime-discovered entry points before deleting: protocol conformances, serialization keys, reflection/AppIntents/DI providers, UIKit/SwiftUI/framework lifecycle hooks, and public exported entry points.
3. Remove unused previews, demo scaffolds, and stray non-code artifacts. Re-scan once after the first deletion pass to catch newly orphaned helpers.

## 2. Extract shared helpers

Profile repeated multi-line boilerplate across views, view models, and adapters (such as repeated optional-to-bool bindings, title/toolbar modifiers, retry/error wrappers, validation helpers, or encoder setup).

Replace repeated blocks with one small, canonical helper in the module that already owns that layer, then verify every call site compiles across all targets.

## 3. Consolidate fragmented files

Group small single-type files (for example `<= 140` lines) into cohesive feature or layer modules (`*Models.swift`, `*Subviews.swift`, `*Utilities.ts`).

Before merging files in a directory:

- Keep files belonging to different build targets or manifest `exclude` lists separate; update manifests (`Package.swift`, `tsconfig.json`, `Cargo.toml`, project files) in the same edit.
- Skip or rename files with conflicting file-scoped (`private`/`fileprivate`/module-local) symbols or top-level conditional compilation guards (`#if`, build tags).
- Keep files cited as canonical proof or benchmark targets intact when helpful for clarity.

## 4. Lexer-aware structural compaction

When architectural deletion and consolidation leave the repo above the 50% target, apply a lexer-aware compactor that preserves AST semantics and linter compliance:

1. **Lex properly**: track multiline strings (`"""..."""`), raw strings (`#"..."#`), escaped strings, nested block comments (`/* ... */`), preprocessor directives (`#if`/`#else`/`#endif`), and linter directives (`// swiftlint:`, `// eslint-disable`). Keep verbatim lines untouched.
2. **Transform in safe passes**:
   - Remove redundant prose comments and blank lines while preserving linter directives and license headers.
   - Pack broken multi-line argument/parameter lists and chained modifiers up to a line ceiling comfortably below the linter limit (for example 20–25 chars under max line length).
   - Fold single-statement blocks (`guard`, `if`, `switch` arms, trivial getters, simple `enum` case lists, and consecutive imperative assignments) while keeping multi-child declarative builder blocks (`@ViewBuilder`, JSX) intact.
   - Normalize multi-line declaration indentation so alignment rules (`vertical_parameter_alignment`, comma spacing, trailing newlines) stay at zero warnings.
3. **Checkpoint immediately**: run strict lint, unit tests, and full platform builds after each compaction pass, and fix any lint edge case before proceeding.
