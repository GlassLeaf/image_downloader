# Windows資格情報ストアの制限と現行実装への影響

2026-10-30にMicrosoft公式API資料、使用中のkeyring 25.7.0、インストール済みpywin32-ctypes、現行本体を照合した。実際の資格情報の読み書き、件数上限まで登録する実験、レジストリ変更は行っていない。

## 調査対象のAPI

現在の `keyring.backends.Windows.WinVaultKeyring` は `CredWriteW` / `CredReadW` と `CRED_TYPE_GENERIC` を使用する。WinRTの `Windows.Security.Credentials.PasswordVault` を使用するCredential LockerとはAPIが異なる。

Microsoftが公開する「Credential Lockerは1アプリ20件」という制限を、このアプリにそのまま適用する根拠は確認できなかった。Win32の `CredWriteW` / `CREDENTIALW` の公式API資料には、格納件数・ストア全体の総容量について保証された固定上限の記載を確認できなかった。これは「無制限」や「任意の大量登録が保証される」という意味ではない。したがって残り登録可能件数や、最大何サイトまで使えるかを、今回の資料から数値で示すことはできない。

根拠:

- [Microsoft: Credential locker](https://learn.microsoft.com/en-us/windows/apps/develop/security/credential-locker)
- [Microsoft: CredWriteW](https://learn.microsoft.com/en-us/windows/win32/api/wincred/nf-wincred-credwritew)
- [使用バージョンのkeyring Windowsバックエンド](https://github.com/jaraco/keyring/blob/v25.7.0/keyring/backends/Windows.py)

## 公開された個別制限

| 項目 | 制限 | 現行実装への対応 |
| --- | --- | --- |
| 秘密データ `CredentialBlob` | 1項目2,560バイト | サイト資格情報、トークン、Cookie暗号鍵の格納値 |
| `UserName` | 最大513文字 | サイト資格情報では参照名、Cookie鍵ではパスのSHA-256 |
| 汎用資格情報の `TargetName` | 最大32,767文字 | keyringのサービス名、または参照名とサービス名の複合名 |
| `Comment` | 最大256文字 | keyringは固定の短いコメントを使用 |

以上は[Microsoft: CREDENTIALW](https://learn.microsoft.com/en-us/windows/win32/api/wincred/ns-wincred-credentialw)の仕様。全フィールドを合算して2,560バイトという意味ではなく、秘密データ部分の制限である。

keyringは文字列をUTF-16として格納する。ASCIIなら1,280文字が2,560バイト、1,281文字は2,562バイトになる。これはWindows上のインストール済みアダプターで `CREDENTIAL` をメモリー内構築して確認した。絵文字等のサロゲートペアを使う文字は4バイトになるため、一般のUnicode文字列を単純な文字数だけで判定すべきではない。

根拠: [pywin32-ctypesのCREDENTIAL構築処理](https://github.com/enthought/pywin32-ctypes/blob/main/win32ctypes/core/ctypes/_authentication.py)。OSへの保存成功・失敗そのものを境界値で実測した結果ではない。

## 現行実装から分かる制限

1. **Cookie本体のサイズにはこの上限は直接適用されない。** Cookie jarは暗号化ファイルに保存する。ストアに入れるのは32バイトの鍵をBase64化した44文字であり、UTF-16格納時も88バイト。Cookie増加によってこの鍵データが大きくなることはない。
2. **長いトークンをkeyringへ登録できない場合がある。** ASCIIで1,281文字以上なら上限超過。現行本体には外部登録を代替する汎用保存API、分割保存、サイズ別の暗号化ファイル保存がない。全サイト分をJSON等にまとめてkeyringの1項目に入れる案も、同じ上限を早く使い切る。
3. **設定の参照名にWindows上限の検査がない。** `PluginSettings.secrets` は文字種のみ検証し、513文字を超える参照名もモデル上受理する。ダミーの514文字参照名で確認した。実際のサイトのログイン名は秘密値としてBlobに入るので、この513文字制限の対象と混同しないこと。
4. **件数増加と残存を管理できない。** プラグインID／参照名の追加とCookieの新保存先によって項目が増える。不要項目の整理、対応先一覧、削除対象の判定機能は本体にない。固定の件数上限が確認できなくても、この運用上の制約は残る。
5. **keyring 25.7.0の複合ターゲットに古い値が残る場合がある。** `set_password` は同じサービスの既存主レコードを `<old-username>@<service>` に書いてから、新しい値をサービス名の主レコードへ書く。USERNAME登録→PASSWORD登録→同じPASSWORD更新を、本来のメソッドとメモリー内ストアで模擬すると、物理レコードは1→2→3件となり、旧PASSWORDのコピーが残った。同じ更新のたびに際限なく増えるという意味ではない。両方のターゲットを扱うkeyringの削除APIと、サービス名の1レコードだけを人が削除する操作は同じではない。
6. **ストア障害を未登録と区別しにくい。** `credentials/keyring.py` は読み取りの例外をすべて `None` に変換する。Cookie鍵の作成・取得失敗も固定のアクセスエラーにまとめる。サイズ超過の資格情報登録は外部ツール側で失敗し、本体では未登録に見える場合がある。残容量不足等による書き込み失敗が発生しても、本体から容量原因を特定する専用診断はない。

本体の根拠:

- `src/image_downloader/credentials/plugin_secrets.py:24`
- `src/image_downloader/credentials/keyring.py:6`
- `src/image_downloader/storage/cookies.py:32,191,225`
- `src/image_downloader/configuration/models.py:226`

また、`CredWriteW` は現在のトークンのログオンセッションに結び付いた資格情報セットを使用し、ネットワークログオンセッションにはそのセットがないと公式資料に記載されている。別アカウントや異なる実行環境への移行では、同じアプリでも以前の資格情報が利用可能とは限らない。使用中keyringの既定永続化指定は `CRED_PERSIST_ENTERPRISE` であり、同一PCだけへの保存に固定する指定ではない。

## 設計上の判断

短いパスワードとCookie暗号鍵を現在の形式で保存することは、1項目のサイズ上限に対して余裕がある。一方、一般的なOAuthトークンも扱う保管方式としては、長さに依存して利用できなくなる制限がある。

先に値を表示しない一覧、参照元と所有関係、削除・移行、エラー原因分類を整備することを推奨する。長いトークンとOSストア項目数の両方へ対応するなら、安定した保管庫IDに対応する小さなマスター鍵だけをkeyringへ置き、資格情報をアプリの暗号化保管庫へ保存する方式が候補になる。Cookieで既に採用している「小さな鍵はkeyring、データ本体は暗号化ファイル」という分担を資格情報にも適用する考え方である。OSストア1項目へ秘密データ全体を直接集約する方式は、2,560バイト上限のため推奨しない。
