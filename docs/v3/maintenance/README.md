<a id="maintenance-index"></a>

# 保守資料の索引

| 担当する内容 | 正本の文書 |
| --- | --- |
| 初めて保守を担当するときの読み順・レビュー対応状況・残課題 | [開発・保守引き継ぎ書](handover.md) |
| レビュー指摘への反証が成立する条件と変更時の回帰テスト | [イベント例外・workflow 逐次ログ・verify の判定](testing.md#review-assumptions) |
| レビュー後に現行仕様を維持した理由と見直し条件 | [設計・運用上の判断12件と回帰テスト](review-decisions.md) |
| テストと文書の契約 | [検証](testing.md) |
| 実装済み機能とプラグイン使用例の対応・不足箇所 | [機能とプラグイン例の対応調査（2026-10-29）](plugin-feature-example-matrix-2026-10-29.md) |
| 今回のリファクタリング進捗・検証結果 | [リファクタリングの進捗](refactoring-progress.md) |
| 2026-10-03基準の実装棚卸しと計画 | [実装計画](implementation-plan.md) |
| 2026-10-03基準の開発課題と受入基準 | [開発タスク](development-tasks.md) |
| v2/v3の状態・設定の移行 | [移行](migration.md) |
| パッケージと一般公開 | [リリース](release.md) |
| 内部構造と非公開の実装境界 | [アーキテクチャ](architecture.md) |
| アプリケーションのリクエストAPIと型付きワークフロー例外 | [アプリケーションAPIの移行](application-api-migration.md) |
| 現行API内での保存条件フックへの破壊的移行 | [画像保存条件の移行](image-save-options-migration.md) |
| API v3内での選択フック統一 | [設定付きmatchesへの移行](configured-matching.md) |
| 認証API 3の破壊的更新 | [認証状態管理のリリースノート](authentication-redesign-release-notes.md) |
| 過去の記述の保全 | [旧資料の対応台帳](legacy-coverage.md) |
| 外部依存と保守担当者の方針に関する課題 | [文書の未決事項](open-documentation-todos.md) |

保守資料はリポジトリの保守担当者向けです。利用者向けの安定したインターフェースは、[参照資料](../README.md)を正本とします。

他AIのコードレビュー指摘に対する改修履歴と残存課題の再評価は、[2026-12-20時点の対応状況](../../investigations/ai-review-followup-2026-12-20/README.md)を参照してください。
