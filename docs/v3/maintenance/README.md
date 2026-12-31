<a id="maintenance-index"></a>

# 保守資料の索引

## 現行の保守手順と判断記録

| 担当する内容 | 参照先 |
| --- | --- |
| 初めて保守を担当するときの読み順・レビュー対応状況・残課題 | [開発・保守引き継ぎ書](handover.md) |
| レビュー指摘への反証が成立する条件と変更時の回帰テスト | [イベント例外・workflow 逐次ログ・verify の判定](testing.md#review-assumptions) |
| レビュー後に現行仕様を維持した理由と見直し条件 | [設計・運用上の判断12件と回帰テスト](review-decisions.md) |
| テストと文書の契約 | [検証](testing.md) |
| CLI の引数・選択肢・設定項目の追加 | [CLI 定義と設定の保守](cli-definition-extensions.md) |
| 保存画像の照合と再開、対象0件の判定 | [検証コマンド](../reference/cli.md#保存画像の内容照合)・[自動処理の判定例](testing.md#review-verify-status) |
| 画像変換フックの並列実行と終了処理 | [同期画像変換](synchronous-image-transforms.md) |
| v2/v3の状態・設定の移行 | [移行](migration.md) |
| パッケージと一般公開 | [リリース](release.md) |
| 内部構造と非公開の実装境界 | [アーキテクチャ](architecture.md) |
| アプリケーションのリクエストAPIと型付きワークフロー例外 | [アプリケーションAPIの移行](application-api-migration.md) |
| 現行API内での保存条件フックへの破壊的移行 | [画像保存条件の移行](image-save-options-migration.md) |
| API v3内での選択フック統一 | [設定付きmatchesへの移行](configured-matching.md) |
| 認証API 3の破壊的更新 | [認証状態管理のリリースノート](authentication-redesign-release-notes.md) |
| CLI の診断表示と JSON の移行 | [CLI 診断の変更](cli-diagnostics-migration.md) |
| 資格情報・Cookie の保管方式の移行 | [マスターキー方式への切替](master-key-release-notes.md)・[現行の保管庫仕様](../reference/credential-vault.md) |
| 外部依存と保守担当者の方針に関する課題 | [文書の未決事項](open-documentation-todos.md) |

## 過去の調査・計画と検証記録

日付は調査・照合の基準日。改修の着手時には [引き継ぎ書](handover.md) の基準コミットと、対象機能の実装・テストを確認する。

| 基準日・テーマ | 当時の判断と調査資料 |
| --- | --- |
| 2026-10-03 実装の棚卸しと受入基準 | [実装計画](implementation-plan.md)・[開発タスク](development-tasks.md) |
| 2026-10-17 リファクタリングの照合 | [進捗と検証記録](refactoring-progress.md) |
| 2026-10-24 クラスの責務と依存関係 | [設計レビュー](class-design-review-2026-10-24.md)・[構造レビュー](class-structure-review-2026-10-24.md) |
| 2026-10-29 実装済み機能とプラグイン例の対応 | [機能と使用例の調査](plugin-feature-example-matrix-2026-10-29.md) |
| 2026-10-30 資格情報の保存と移行判断 | [資格情報の保存調査](credential-storage-review-2026-10-30.md)・[Windows の制限](windows-credential-store-limits-2026-10-30.md)・[マスターキー方式の影響調査](master-key-storage-impact-review-2026-10-30.md) |
| 画像検証の設計案と負荷見積り | [保存画像の検証計画](artifact-verification-plan.md) |
| 過去の記述の保全 | [旧資料の対応台帳](legacy-coverage.md) |

保守資料はリポジトリの保守担当者向けです。利用者向けの安定したインターフェースは、[参照資料](../README.md)を正本とします。

他AIのコードレビュー指摘に対する改修履歴と残存課題の再評価は、[2026-12-20時点の対応状況](../../investigations/ai-review-followup-2026-12-20/README.md)を参照してください。
