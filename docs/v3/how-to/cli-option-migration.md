# 通常CLIのオプション移行

通常CLIの操作対象と副作用を表す名前へ統一しました。旧指定は別名として受理しません。
開発支援用CLI、公開Python API、設定形式、保存状態・履歴の形式は変更しません。
成功時JSONの`download_scope`・`updated_urls`・`removed`等のキーも維持します。

| 旧指定 | 新指定・操作 |
| --- | --- |
| `--export-cookies PATH` | `cookie export PATH` |
| `--import-cookies PATH` | `cookie import PATH` |
| `--import-browser-cookies DOMAIN` | `cookie browser-import DOMAIN` |
| `--plugin-auth-access ID=JSON` | 用途に応じてbinding置換かpolicy patchへ移行 |
| `--plugin-auth-access-replace[-file]` | `--auth-binding-replace`／`--auth-binding-replace-file` |
| `--plugin-auth-access-patch[-file]` | `--auth-policy-patch`／`--auth-policy-patch-file` |
| `--download-scope updated\|all` | `--candidate-scope updated\|all` |
| `--all` | `--all-matching-targets` |
| `verify workflow --output-dir PATH` | `verify workflow --source-dir PATH` |
| `--list-updated-urls` | `--refresh-update-snapshot` |

削除された名称は未知オプションとして終了コード2になります。`--output-dir`は取得用には残り、
verifyで使うと適用範囲エラーになります。新名称の省略形は受理しません。

## 認証設定の移行

旧方式の任意の部分マージはCLIから除去しました。変更内容を確認して手動で移行してください。
保管庫の秘密値を登録する操作は引き続き`credential plugin set`です。

- ログイン許可・資格情報利用許可・セッション保存方針だけを変える場合はpolicy patchを使います。
- originや資格情報参照を変える場合は完全なbindingを指定します。必須項目は`origins`・`credential_access`・`login`です。
- bindingの`credentials`省略時は空になり、以前の参照は残りません。`session`の省略時は既定保存方針を継承します。
- 名前を指定したbindingだけを全置換し、指定しないbindingは維持します。bindingの値`null`は今回の設定からの削除です。
- 旧最上位の`mode`は既定値だけを変え、独自modeを持つbindingには適用されません。選択結果を変更するpatchへ機械的に置換すると適用範囲が変わります。既定値・ホスト変数の変更は設定・プロファイルへ明示してください。

例えば今回だけログインを禁止し、一時セッションを使う場合、`C:\Overrides\auth-policy.json`を作成します。

```json
{
  "plugin_id": "com.example.gallery",
  "patch": {
    "login": "deny",
    "session": {"persistence": "ephemeral"}
  }
}
```

```text
image-downloader inspect https://example.test/gallery --auth-policy-patch-file "C:\Overrides\auth-policy.json"
```

binding置換ファイルは`{"plugin_id":"com.example.gallery","bindings":{"personal":null}}`のような形式です。
インラインは両系統とも`ID=JSON`を受け取り、ファイル・インラインとも繰り返し指定できます。
すべてのファイルを指定順に合成した後、インラインを指定順に合成します。
同名bindingの最後の指定は完全置換、policyは指定フィールドのみ上書きします。
処理順はbinding置換→開始URLによる選択・継承→policy patchです。設定へ保存しません。

`credential_access: deny`はログイン方針を変更せず、`login: deny`は既存Cookieの利用を禁止しません。
`ephemeral`は保存済みCookieを読まず終了時も保存しませんが、許可されたログインは実行できます。
bindingの削除は資格情報・保存済みCookieの削除ではありません。
Python APIの旧部分マージと新しい2系統の要求フィールドは維持します。

## 候補範囲と対象選択

`--candidate-scope updated`（既定）は新規・変更・未完了候補、`all`は現在の全候補です。
stateで使う場合は`--query-targets-from-workflow-url`が必要です。
`--all-matching-targets`は他の絞り込み条件に一致する対象を全選択し、候補範囲は変えません。
TARGET_URL・`--url-regex`・`--all-matching-targets`は相互排他で、set/resetではいずれかが必須です。

```text
image-downloader workflow https://example.test/feed --candidate-scope all --dry-run
image-downloader state workflow set --query-targets-from-workflow-url https://example.test/feed --candidate-scope all --all-matching-targets --status completed --dry-run
```

## 検証と更新スナップショット

`--source-dir`は取得時の画像出力ルートで、既存画像と章ログの検証元です。新しい出力先ではありません。
download・workflowの画像出力先は従来どおり`--output-dir`で変更します。

```text
image-downloader verify workflow RUN_ID --source-dir "C:\Downloads" --json
image-downloader download https://example.test/feed --refresh-update-snapshot
image-downloader help download --refresh-update-snapshot
```

更新確認モードは通信・認証を伴い、差分を計算した後、プロファイル内の比較用スナップショットを最新状態へ保存します。
追加・変更URLと削除件数を表示し、画像は取得しません。任意ファイルへのエクスポートではありません。
同じ内容を再確認すると通常は差分がなくなります。この比較状態はworkflowの完了状態から独立しています。
`--inspect-only`とは併用できません。既存の出力・画像設定の無効指定の扱いは維持します。
