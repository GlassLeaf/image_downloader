# エラー発生箇所索引

主一覧の各分類からコアの明示的なraiseへ辿るための索引。ASTから抽出した発生元の式を掲載し、最終表示は上位の捕捉境界に沿って分類した。`f'...'`や変数名はソースのテンプレートであり、ユーザーへそのまま表示されるという意味ではない。`raise`を使わない第三者ライブラリの失敗やPydantic標準制約は、主一覧の外部例外・スキーマ違反を参照する。

共有関数の管理・保存・workflow・画像取得後の分岐を含む。タイミング列で通常の開始前の主対象との関係を示す。診断一覧Dから候補が除外される経路の後続結果はC/P/fallback等であり、単独の最終エラーは決まらない。

## application/additional_files.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [application/additional_files.py:152](../../../src/image_downloader/application/additional_files.py#L152)<br>`AdditionalFiles.validate` | `raise PluginError("additional file hook must return AdditionalFileSpec values")` | N: AdditionalFileOutcome。ErrorInfoの固定文 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [application/additional_files.py:154](../../../src/image_downloader/application/additional_files.py#L154)<br>`AdditionalFiles.validate` | `raise PluginError("additional file ID must be a non-secret identifier")` | N: AdditionalFileOutcome。ErrorInfoの固定文 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [application/additional_files.py:156](../../../src/image_downloader/application/additional_files.py#L156)<br>`AdditionalFiles.validate` | `raise StorageSafetyError("additional file path must be relative")` | N: AdditionalFileOutcome。ErrorInfoの固定文 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [application/additional_files.py:160](../../../src/image_downloader/application/additional_files.py#L160)<br>`AdditionalFiles.validate` | `raise StorageSafetyError("additional file path must stay within its chapter")` | N: AdditionalFileOutcome。ErrorInfoの固定文 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [application/additional_files.py:163](../../../src/image_downloader/application/additional_files.py#L163)<br>`AdditionalFiles.validate` | `raise PluginError("additional file requires exactly one of request or data")` | N: AdditionalFileOutcome。ErrorInfoの固定文 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [application/additional_files.py:165](../../../src/image_downloader/application/additional_files.py#L165)<br>`AdditionalFiles.validate` | `raise PluginError("additional file request must be RequestSpec")` | N: AdditionalFileOutcome。ErrorInfoの固定文 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [application/additional_files.py:167](../../../src/image_downloader/application/additional_files.py#L167)<br>`AdditionalFiles.validate` | `raise PluginError("additional file content must be bytes")` | N: AdditionalFileOutcome。ErrorInfoの固定文 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [application/additional_files.py:242](../../../src/image_downloader/application/additional_files.py#L242)<br>`AdditionalFiles.check_size` | `raise StorageSafetyError("additional file exceeds the configured size limit")` | N: AdditionalFileOutcome。ErrorInfoの固定文 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |

## application/download_executor.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [application/download_executor.py:175](../../../src/image_downloader/application/download_executor.py#L175)<br>`DownloadExecutor.execute` | `raise exc.cause from None` | 既存例外の再伝播または呼出し元依存。scopeと本文の主一覧を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [application/download_executor.py:250](../../../src/image_downloader/application/download_executor.py#L250)<br>`DownloadExecutor._validate_empty_manifest_policy` | `raise PluginError("plugin returned an empty manifest")` | P: plugin operation failed | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [application/download_executor.py:253](../../../src/image_downloader/application/download_executor.py#L253)<br>`DownloadExecutor._validate_empty_manifest_policy` | `raise PluginError("plugin returned an empty image list")` | P: plugin operation failed | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [application/download_executor.py:293](../../../src/image_downloader/application/download_executor.py#L293)<br>`DownloadExecutor._output_filesystem` | `raise ConfigurationError("download URL must include a host")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |

## application/requests.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [application/requests.py:23](../../../src/image_downloader/application/requests.py#L23)<br>`_validate_selection` | `raise ConfigurationError("explicit plugin selection cannot be combined with fallback_override")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [application/requests.py:25](../../../src/image_downloader/application/requests.py#L25)<br>`_validate_selection` | `raise ConfigurationError("force_plugin requires plugin_id")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [application/requests.py:30](../../../src/image_downloader/application/requests.py#L30)<br>`_validate_format` | `raise ValueError("image_format must be ORIGINAL, JPEG, PNG, WEBP, or None")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [application/requests.py:37](../../../src/image_downloader/application/requests.py#L37)<br>`validate_image_output` | `raise ValueError("image_quality must be an integer between 0 and 100")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [application/requests.py:39](../../../src/image_downloader/application/requests.py#L39)<br>`validate_image_output` | `raise ValueError("ORIGINAL image format cannot be combined with image_quality")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [application/requests.py:49](../../../src/image_downloader/application/requests.py#L49)<br>`resolve_image_output` | `raise configuration_error(             "output.image_format ORIGINAL cannot be combined with image_quality; "             "override the format with JPEG, PNG, or WEBP",             "configuration_value",             field="output.image_format",         )` | V: 診断付き。通常はmessage、JSONはdetailsも保持 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [application/requests.py:61](../../../src/image_downloader/application/requests.py#L61)<br>`_validate_retry` | `raise ValueError("workflow_retries must be a non-negative integer")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 共有関数。workflow/画像取得後/保存時の検出も含む |
| [application/requests.py:70](../../../src/image_downloader/application/requests.py#L70)<br>`_validate_retry` | `raise ValueError(f"{name} {error}")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 共有関数。workflow/画像取得後/保存時の検出も含む |
| [application/requests.py:130](../../../src/image_downloader/application/requests.py#L130)<br>`InspectRequest.__post_init__` | `raise TypeError("resolve_image_requests must be bool")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [application/requests.py:189](../../../src/image_downloader/application/requests.py#L189)<br>`WorkflowPlanRequest.__post_init__` | `raise ValueError("download_scope must be all or updated")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 共有関数。workflow/画像取得後/保存時の検出も含む |
| [application/requests.py:227](../../../src/image_downloader/application/requests.py#L227)<br>`WorkflowRequest.__post_init__` | `raise ValueError("download_scope must be all or updated")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 共有関数。workflow/画像取得後/保存時の検出も含む |
| [application/requests.py:230](../../../src/image_downloader/application/requests.py#L230)<br>`WorkflowRequest.__post_init__` | `raise ValueError("workflow_progress_log must be bool or None")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 共有関数。workflow/画像取得後/保存時の検出も含む |

## application/site_operation.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [application/site_operation.py:115](../../../src/image_downloader/application/site_operation.py#L115)<br>`SiteSelection.claim` | `raise RuntimeError("site selection has already been claimed")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [application/site_operation.py:165](../../../src/image_downloader/application/site_operation.py#L165)<br>`SiteOperationFactory.resolve_access` | `raise validation_diagnostic(issue) from exc` | V: 診断付き。通常はmessage、JSONはdetailsも保持 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [application/site_operation.py:167](../../../src/image_downloader/application/site_operation.py#L167)<br>`SiteOperationFactory.resolve_access` | `raise ConfigurationError("invalid plugin auth_access configuration") from exc` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [application/site_operation.py:196](../../../src/image_downloader/application/site_operation.py#L196)<br>`SiteOperationFactory.select` | `raise ConfigurationError("explicit plugin selection cannot be combined with fallback_override")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [application/site_operation.py:318](../../../src/image_downloader/application/site_operation.py#L318)<br>`SiteOperationFactory.build` | `raise RuntimeError("operation context was not initialized")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |

## commands/argument_rules.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [commands/argument_rules.py:39](../../../src/image_downloader/commands/argument_rules.py#L39)<br>`_check_conflicts` | `raise argument_error("cannot combine " + " and ".join(selected), "option_conflict", options=selected)` | ARG: helperのmessageとdetails | 引数検証。共有の管理コマンド用分岐も含む |
| [commands/argument_rules.py:42](../../../src/image_downloader/commands/argument_rules.py#L42)<br>`_check_conflicts` | `raise argument_error(             "legacy Cookie options cannot be combined with a command",             "option_conflict",             options=selected,             command=str(args.command_handler),         )` | ARG: helperのmessageとdetails | 引数検証。共有の管理コマンド用分岐も含む |

## commands/parser.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [commands/parser.py:118](../../../src/image_downloader/commands/parser.py#L118)<br>`_CliArgumentParser._scan` | `raise argument_error(f"unrecognized option: {option}", "unknown_option", option=option)` | ARG: helperのmessageとdetails | 引数検証。共有の管理コマンド用分岐も含む |
| [commands/parser.py:125](../../../src/image_downloader/commands/parser.py#L125)<br>`_CliArgumentParser._scan` | `raise argument_error(f"{name} requires a value", "missing_value", option=name)` | ARG: helperのmessageとdetails | 引数検証。共有の管理コマンド用分岐も含む |
| [commands/parser.py:176](../../../src/image_downloader/commands/parser.py#L176)<br>`_CliArgumentParser._help_target` | `raise argument_error(                     "unknown or excess help target", "help_target", argument="command", choices=choices                 )` | ARG: helperのmessageとdetails | 引数検証。共有の管理コマンド用分岐も含む |
| [commands/parser.py:233](../../../src/image_downloader/commands/parser.py#L233)<br>`_CliArgumentParser.parse_args` | `raise self._value_errors[0]` | 既存例外の再伝播または呼出し元依存。scopeと本文の主一覧を参照 | 引数検証。共有の管理コマンド用分岐も含む |
| [commands/parser.py:245](../../../src/image_downloader/commands/parser.py#L245)<br>`_CliArgumentParser.error` | `raise argument_error(                 "unknown command or subcommand; choose from: " + ", ".join(choices),                 "unknown_command",                 argument="command",                 choices=choices,             )` | ARG: helperのmessageとdetails | 引数検証。共有の管理コマンド用分岐も含む |
| [commands/parser.py:253](../../../src/image_downloader/commands/parser.py#L253)<br>`_CliArgumentParser.error` | `raise argument_error(f"required argument missing: {argument}", "missing_argument", argument=argument)` | ARG: helperのmessageとdetails | 引数検証。共有の管理コマンド用分岐も含む |
| [commands/parser.py:260](../../../src/image_downloader/commands/parser.py#L260)<br>`_CliArgumentParser.error` | `raise argument_error(f"invalid value for {option}", "invalid_value", **details)` | ARG: helperのmessageとdetails | 引数検証。共有の管理コマンド用分岐も含む |
| [commands/parser.py:261](../../../src/image_downloader/commands/parser.py#L261)<br>`_CliArgumentParser.error` | `raise argument_error("unexpected positional argument", "unexpected_argument", argument="positional")` | ARG: helperのmessageとdetails | 引数検証。共有の管理コマンド用分岐も含む |

## commands/setup.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [commands/setup.py:47](../../../src/image_downloader/commands/setup.py#L47)<br>`_user_config_yaml` | `raise ConfigurationError(f"could not read configuration template: {template}") from exc` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [commands/setup.py:62](../../../src/image_downloader/commands/setup.py#L62)<br>`_write_new_user_config` | `raise ConfigurationError(f"configuration file already exists: {destination}")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [commands/setup.py:69](../../../src/image_downloader/commands/setup.py#L69)<br>`_write_new_user_config` | `raise ConfigurationError(f"configuration file already exists: {destination}") from exc` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [commands/setup.py:97](../../../src/image_downloader/commands/setup.py#L97)<br>`_persist_initial_user_config` | `raise ConfigurationError("effective configuration has no absolute storage or plugin root")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [commands/setup.py:150](../../../src/image_downloader/commands/setup.py#L150)<br>`_plugin_option_overrides` | `raise argument_error(                 f"{file_option} must contain valid JSON",                 "invalid_value",                 option=file_option,             ) from exc` | ARG: helperのmessageとdetails | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [commands/setup.py:161](../../../src/image_downloader/commands/setup.py#L161)<br>`_plugin_option_overrides` | `raise argument_error(                 f"{file_option} requires an object with plugin_id and {data_field}",                 "invalid_value",                 option=file_option,             )` | ARG: helperのmessageとdetails | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [commands/setup.py:174](../../../src/image_downloader/commands/setup.py#L174)<br>`_plugin_option_overrides` | `raise argument_error(f"{option} must have ID=<JSON-object> form", "invalid_value", option=option)` | ARG: helperのmessageとdetails | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [commands/setup.py:179](../../../src/image_downloader/commands/setup.py#L179)<br>`_plugin_option_overrides` | `raise argument_error(f"{option} JSON is invalid", "invalid_value", option=option) from exc` | ARG: helperのmessageとdetails | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [commands/setup.py:181](../../../src/image_downloader/commands/setup.py#L181)<br>`_plugin_option_overrides` | `raise argument_error(f"{option} value must be a JSON object", "invalid_value", option=option)` | ARG: helperのmessageとdetails | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [commands/setup.py:208](../../../src/image_downloader/commands/setup.py#L208)<br>`_option_file` | `raise argument_error(             f"{option} requires an absolute existing regular JSON file", "invalid_value", option=option         ) from exc` | ARG: helperのmessageとdetails | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [commands/setup.py:272](../../../src/image_downloader/commands/setup.py#L272)<br>`_resolved_config_for` | `raise ConfigurationError("--config must be an absolute path")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [commands/setup.py:275](../../../src/image_downloader/commands/setup.py#L275)<br>`_resolved_config_for` | `raise configuration_error(                 "--config must point to a configuration file, not a directory",                 "configuration_not_file",                 option="--config",             )` | V: 診断付き。通常はmessage、JSONはdetailsも保持 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [commands/setup.py:290](../../../src/image_downloader/commands/setup.py#L290)<br>`_resolved_config_for` | `raise configuration_error(             "configuration file not found; create it with 'config init'",             "configuration_missing",             source=configuration_source(raw_config_path, source),         )` | V: 診断付き。通常はmessage、JSONはdetailsも保持 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |

## commands/validation.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [commands/validation.py:79](../../../src/image_downloader/commands/validation.py#L79)<br>`_check_target_query_options` | `raise argument_error(                 f"{option} requires --query-targets-from-workflow-url for {command}",                 "option_scope",                 option=option,                 command=command,             )` | ARG: helperのmessageとdetails | 引数検証。共有の管理コマンド用分岐も含む |
| [commands/validation.py:100](../../../src/image_downloader/commands/validation.py#L100)<br>`_check_paths` | `raise argument_error(                 f"{name} requires an absolute safe {'file' if option == 'config' else 'directory'} path",                 "invalid_value",                 option=name,             ) from exc` | ARG: helperのmessageとdetails | 引数検証。共有の管理コマンド用分岐も含む |
| [commands/validation.py:121](../../../src/image_downloader/commands/validation.py#L121)<br>`_check_positional_path` | `raise argument_error(             f"{command} requires an absolute safe {argument} path", "invalid_value", argument=argument, command=command         ) from exc` | ARG: helperのmessageとdetails | 引数検証。共有の管理コマンド用分岐も含む |
| [commands/validation.py:130](../../../src/image_downloader/commands/validation.py#L130)<br>`_check_empty_values` | `raise argument_error(                 "--chrome-user-data-dir requires cookie browser-import",                 "option_not_allowed",                 option="--chrome-user-data-dir",             )` | ARG: helperのmessageとdetails | 引数検証。共有の管理コマンド用分岐も含む |
| [commands/validation.py:138](../../../src/image_downloader/commands/validation.py#L138)<br>`_check_empty_values` | `raise argument_error(                 "--chrome-user-data-dir requires an existing absolute safe directory",                 "invalid_value",                 option="--chrome-user-data-dir",             ) from None` | ARG: helperのmessageとdetails | 引数検証。共有の管理コマンド用分岐も含む |
| [commands/validation.py:149](../../../src/image_downloader/commands/validation.py#L149)<br>`_check_empty_values` | `raise argument_error(f"--{name} requires a non-empty value", "invalid_value", option="--" + name)` | ARG: helperのmessageとdetails | 引数検証。共有の管理コマンド用分岐も含む |
| [commands/validation.py:151](../../../src/image_downloader/commands/validation.py#L151)<br>`_check_empty_values` | `raise argument_error("Cookie action requires a non-empty value", "invalid_value", argument="cookie_value")` | ARG: helperのmessageとdetails | 引数検証。共有の管理コマンド用分岐も含む |
| [commands/validation.py:153](../../../src/image_downloader/commands/validation.py#L153)<br>`_check_empty_values` | `raise argument_error(f"{command} requires a non-empty ID", "invalid_value", command=command, argument="target")` | ARG: helperのmessageとdetails | 引数検証。共有の管理コマンド用分岐も含む |
| [commands/validation.py:164](../../../src/image_downloader/commands/validation.py#L164)<br>`_check_verification_values` | `raise ValueError` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 引数検証。共有の管理コマンド用分岐も含む |
| [commands/validation.py:166](../../../src/image_downloader/commands/validation.py#L166)<br>`_check_verification_values` | `raise argument_error("RUN_ID must be a canonical UUID", "invalid_value", argument="target") from exc` | ARG: helperのmessageとdetails | 引数検証。共有の管理コマンド用分岐も含む |
| [commands/validation.py:168](../../../src/image_downloader/commands/validation.py#L168)<br>`_check_verification_values` | `raise argument_error("verify workflow requires --output-dir", "missing_value", option="--output-dir")` | ARG: helperのmessageとdetails | 引数検証。共有の管理コマンド用分岐も含む |
| [commands/validation.py:175](../../../src/image_downloader/commands/validation.py#L175)<br>`_check_verification_path` | `raise argument_error("verification requires an absolute path without ..", "invalid_value", argument=argument)` | ARG: helperのmessageとdetails | 引数検証。共有の管理コマンド用分岐も含む |
| [commands/validation.py:183](../../../src/image_downloader/commands/validation.py#L183)<br>`_check_workflow_target_values` | `raise argument_error("choose TARGET_URL, --url-regex or --all", "option_conflict")` | ARG: helperのmessageとdetails | 引数検証。共有の管理コマンド用分岐も含む |
| [commands/validation.py:185](../../../src/image_downloader/commands/validation.py#L185)<br>`_check_workflow_target_values` | `raise argument_error("state changes require TARGET_URL, --url-regex or --all", "missing_value")` | ARG: helperのmessageとdetails | 引数検証。共有の管理コマンド用分岐も含む |
| [commands/validation.py:187](../../../src/image_downloader/commands/validation.py#L187)<br>`_check_workflow_target_values` | `raise argument_error("set requires --status", "missing_value", option="--status")` | ARG: helperのmessageとdetails | 引数検証。共有の管理コマンド用分岐も含む |
| [commands/validation.py:194](../../../src/image_downloader/commands/validation.py#L194)<br>`_check_workflow_target_values` | `raise argument_error(f"{name} requires an absolute HTTP(S) URL", "invalid_value", **{kind: name})` | ARG: helperのmessageとdetails | 引数検証。共有の管理コマンド用分岐も含む |
| [commands/validation.py:199](../../../src/image_downloader/commands/validation.py#L199)<br>`_check_workflow_target_values` | `raise argument_error("invalid URL regular expression", "invalid_value", option="--url-regex") from None` | ARG: helperのmessageとdetails | 引数検証。共有の管理コマンド用分岐も含む |
| [commands/validation.py:206](../../../src/image_downloader/commands/validation.py#L206)<br>`_check_image_output` | `raise argument_error("--image-quality must be between 0 and 100", "invalid_value", option="--image-quality")` | ARG: helperのmessageとdetails | 引数検証。共有の管理コマンド用分岐も含む |
| [commands/validation.py:208](../../../src/image_downloader/commands/validation.py#L208)<br>`_check_image_output` | `raise argument_error(                 "--image-quality cannot be combined with --image-format ORIGINAL",                 "option_conflict",                 options=["--image-format", "--image-quality"],             )` | ARG: helperのmessageとdetails | 引数検証。共有の管理コマンド用分岐も含む |
| [commands/validation.py:221](../../../src/image_downloader/commands/validation.py#L221)<br>`_check_values` | `raise argument_error("URL must be an absolute HTTP(S) URL with a host", "invalid_value", argument="url")` | ARG: helperのmessageとdetails | 引数検証。共有の管理コマンド用分岐も含む |
| [commands/validation.py:235](../../../src/image_downloader/commands/validation.py#L235)<br>`_check_values` | `raise argument_error(f"{option} must be {condition} and finite", "invalid_value", option=option)` | ARG: helperのmessageとdetails | 引数検証。共有の管理コマンド用分岐も含む |
| [commands/validation.py:239](../../../src/image_downloader/commands/validation.py#L239)<br>`_check_values` | `raise argument_error(                 "profile name must contain only letters, numbers, '_' or '-'",                 "invalid_value",                 **({"argument": "profile_name"} if name == "profile_name" else {"option": "--profile"}),             )` | ARG: helperのmessageとdetails | 引数検証。共有の管理コマンド用分岐も含む |
| [commands/validation.py:249](../../../src/image_downloader/commands/validation.py#L249)<br>`_check_values` | `raise ValueError` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 引数検証。共有の管理コマンド用分岐も含む |
| [commands/validation.py:253](../../../src/image_downloader/commands/validation.py#L253)<br>`_check_values` | `raise argument_error(                 "--host requires a bare host or absolute HTTP(S) URL", "invalid_value", option="--host"             ) from exc` | ARG: helperのmessageとdetails | 引数検証。共有の管理コマンド用分岐も含む |
| [commands/validation.py:261](../../../src/image_downloader/commands/validation.py#L261)<br>`_check_values` | `raise argument_error(                 "--directory-format contains unsupported or image-only format tokens",                 "invalid_value",                 option="--directory-format",             ) from exc` | ARG: helperのmessageとdetails | 引数検証。共有の管理コマンド用分岐も含む |
| [commands/validation.py:283](../../../src/image_downloader/commands/validation.py#L283)<br>`_check_values` | `raise argument_error(                 "plugin download policy: " + diagnostic.message,                 "invalid_value",                 options=options,                 field=diagnostic.details["field"],             ) from exc` | ARG: helperのmessageとdetails | 引数検証。共有の管理コマンド用分岐も含む |
| [commands/validation.py:309](../../../src/image_downloader/commands/validation.py#L309)<br>`validate_arguments` | `raise argument_error("a command or absolute HTTP(S) URL is required", "missing_command", argument="command")` | ARG: helperのmessageとdetails | 引数検証。共有の管理コマンド用分岐も含む |
| [commands/validation.py:320](../../../src/image_downloader/commands/validation.py#L320)<br>`validate_arguments` | `raise argument_error(                 f"{option} is not valid for {displayed_command}",                 "option_scope",                 option=option,                 command=displayed_command,             )` | ARG: helperのmessageとdetails | 引数検証。共有の管理コマンド用分岐も含む |
| [commands/validation.py:336](../../../src/image_downloader/commands/validation.py#L336)<br>`validate_arguments` | `raise min(value_errors, key=priority)` | 既存例外の再伝播または呼出し元依存。scopeと本文の主一覧を参照 | 引数検証。共有の管理コマンド用分岐も含む |

## configuration/auth_origins.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [configuration/auth_origins.py:35](../../../src/image_downloader/configuration/auth_origins.py#L35)<br>`_auth_pattern` | `raise AuthOriginError("wildcard" if "*" in value else "invalid") from exc` | 下位例外。上位でV/Cへ変換。本文の主一覧を参照 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/auth_origins.py:37](../../../src/image_downloader/configuration/auth_origins.py#L37)<br>`_auth_pattern` | `raise AuthOriginError("wildcard")` | 下位例外。上位でV/Cへ変換。本文の主一覧を参照 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/auth_origins.py:47](../../../src/image_downloader/configuration/auth_origins.py#L47)<br>`validate_auth_origin` | `raise AuthOriginError("reference") from exc` | 下位例外。上位でV/Cへ変換。本文の主一覧を参照 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/auth_origins.py:49](../../../src/image_downloader/configuration/auth_origins.py#L49)<br>`validate_auth_origin` | `raise AuthOriginError("reference")` | 下位例外。上位でV/Cへ変換。本文の主一覧を参照 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/auth_origins.py:51](../../../src/image_downloader/configuration/auth_origins.py#L51)<br>`validate_auth_origin` | `raise AuthOriginError("array")` | 下位例外。上位でV/Cへ変換。本文の主一覧を参照 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/auth_origins.py:66](../../../src/image_downloader/configuration/auth_origins.py#L66)<br>`expand_auth_origins` | `raise AuthOriginError("invalid") from exc` | 下位例外。上位でV/Cへ変換。本文の主一覧を参照 | 設定とパスの検証。共有APIの防御条件も含む |

## configuration/document_layers.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [configuration/document_layers.py:47](../../../src/image_downloader/configuration/document_layers.py#L47)<br>`_read` | `raise document_error("configuration", "required configuration document is missing")` | V: 診断付き。通常はmessage、JSONはdetailsも保持 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/document_layers.py:135](../../../src/image_downloader/configuration/document_layers.py#L135)<br>`_reject_old_sites` | `raise document_error(             "sites", "legacy site layout is not supported; use 'config migrate'", kind="configuration_version"         )` | V: 診断付き。通常はmessage、JSONはdetailsも保持 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/document_layers.py:162](../../../src/image_downloader/configuration/document_layers.py#L162)<br>`_read_scope` | `raise document_error("plugin-settings", "plugin setting filename must be a reverse-DNS ID")` | V: 診断付き。通常はmessage、JSONはdetailsも保持 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/document_layers.py:182](../../../src/image_downloader/configuration/document_layers.py#L182)<br>`_read_scope` | `raise document_error("plugins.<id>.bindings", "binding deletion is only allowed in a profile")` | V: 診断付き。通常はmessage、JSONはdetailsも保持 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/document_layers.py:240](../../../src/image_downloader/configuration/document_layers.py#L240)<br>`resolve_documents` | `raise document_error("configuration", "configuration migration is incomplete", kind="configuration_incomplete")` | V: 診断付き。通常はmessage、JSONはdetailsも保持 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/document_layers.py:257](../../../src/image_downloader/configuration/document_layers.py#L257)<br>`resolve_documents` | `raise document_error("profile.default", "invalid profile name")` | V: 診断付き。通常はmessage、JSONはdetailsも保持 | 設定とパスの検証。共有APIの防御条件も含む |

## configuration/documents.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [configuration/documents.py:47](../../../src/image_downloader/configuration/documents.py#L47)<br>`BindingDocument.no_null_session` | `raise ValueError("omit session to inherit the default persistence")` | 設定検証時はValidationErrorからV。許可外の制約文は一般化 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/documents.py:81](../../../src/image_downloader/configuration/documents.py#L81)<br>`AccessPatchDocument.no_explicit_null` | `raise ValueError("explicit null is not an authentication policy")` | 設定検証時はValidationErrorからV。許可外の制約文は一般化 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/documents.py:117](../../../src/image_downloader/configuration/documents.py#L117)<br>`PluginAuthDocument.valid_names` | `raise ValueError("binding names must be non-empty printable names without surrounding whitespace")` | 設定検証時はValidationErrorからV。許可外の制約文は一般化 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/documents.py:145](../../../src/image_downloader/configuration/documents.py#L145)<br>`AuthDocument.valid_ids` | `raise ValueError("plugin IDs must be reverse-DNS identifiers")` | 設定検証時はValidationErrorからV。許可外の制約文は一般化 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/documents.py:159](../../../src/image_downloader/configuration/documents.py#L159)<br>`validate_document` | `raise validation_diagnostic(exc.errors(include_input=False)[0], model=model) from exc` | V: 診断付き。通常はmessage、JSONはdetailsも保持 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/documents.py:167](../../../src/image_downloader/configuration/documents.py#L167)<br>`validate_app_document` | `raise document_error(                 "config_version",                 "configuration format 2 is required; use 'config migrate'",                 kind="configuration_version",             )` | V: 診断付き。通常はmessage、JSONはdetailsも保持 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/documents.py:178](../../../src/image_downloader/configuration/documents.py#L178)<br>`validate_app_document` | `raise document_error(key, "field is not allowed in this application document", kind="configuration_layer")` | V: 診断付き。通常はmessage、JSONはdetailsも保持 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/documents.py:181](../../../src/image_downloader/configuration/documents.py#L181)<br>`validate_app_document` | `raise document_error("network.auth_refresh_attempts", "use auth.yaml execution.auth_refresh_attempts")` | V: 診断付き。通常はmessage、JSONはdetailsも保持 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/documents.py:185](../../../src/image_downloader/configuration/documents.py#L185)<br>`validate_app_document` | `raise document_error("notification.email", "SMTP credentials belong in auth.yaml")` | V: 診断付き。通常はmessage、JSONはdetailsも保持 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/documents.py:200](../../../src/image_downloader/configuration/documents.py#L200)<br>`validate_partial_runtime.visit` | `raise document_error(                     ".".join(path), "configuration contains an unsupported field", kind="configuration_unknown_field"                 )` | V: 診断付き。通常はmessage、JSONはdetailsも保持 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/documents.py:215](../../../src/image_downloader/configuration/documents.py#L215)<br>`validate_partial_runtime.visit` | `raise validation_diagnostic(issue, model=AppConfig) from exc` | V: 診断付き。通常はmessage、JSONはdetailsも保持 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/documents.py:240](../../../src/image_downloader/configuration/documents.py#L240)<br>`validate_auth_document` | `raise document_error("smtp", "SMTP credential selection is not allowed in a site layer")` | V: 診断付き。通常はmessage、JSONはdetailsも保持 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/documents.py:243](../../../src/image_downloader/configuration/documents.py#L243)<br>`validate_auth_document` | `raise document_error("plugins." + plugin_id, "site layers allow only connection policy overrides")` | V: 診断付き。通常はmessage、JSONはdetailsも保持 | 設定とパスの検証。共有APIの防御条件も含む |

## configuration/endpoint_origins.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [configuration/endpoint_origins.py:45](../../../src/image_downloader/configuration/endpoint_origins.py#L45)<br>`site_domain` | `raise ValueError("site_domain requires a DNS host and the packaged Public Suffix List")` | 下位例外。上位でV/Cへ変換。本文の主一覧を参照 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/endpoint_origins.py:49](../../../src/image_downloader/configuration/endpoint_origins.py#L49)<br>`site_domain` | `raise ValueError("site_domain cannot determine a registrable domain from the packaged Public Suffix List")` | 下位例外。上位でV/Cへ変換。本文の主一覧を参照 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/endpoint_origins.py:63](../../../src/image_downloader/configuration/endpoint_origins.py#L63)<br>`OriginPattern.parse` | `raise ValueError("endpoint origin must not contain whitespace, controls or backslashes")` | 下位例外。上位でV/Cへ変換。本文の主一覧を参照 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/endpoint_origins.py:74](../../../src/image_downloader/configuration/endpoint_origins.py#L74)<br>`OriginPattern.parse` | `raise ValueError("endpoint origin must be an HTTP(S) origin without userinfo, path, query or fragment")` | 下位例外。上位でV/Cへ変換。本文の主一覧を参照 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/endpoint_origins.py:79](../../../src/image_downloader/configuration/endpoint_origins.py#L79)<br>`OriginPattern.parse` | `raise ValueError("endpoint wildcard must be one complete leftmost host label")` | 下位例外。上位でV/Cへ変換。本文の主一覧を参照 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/endpoint_origins.py:84](../../../src/image_downloader/configuration/endpoint_origins.py#L84)<br>`OriginPattern.parse` | `raise ValueError("endpoint origin contains an invalid host") from exc` | 下位例外。上位でV/Cへ変換。本文の主一覧を参照 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/endpoint_origins.py:87](../../../src/image_downloader/configuration/endpoint_origins.py#L87)<br>`OriginPattern.parse` | `raise ValueError("endpoint wildcard cannot target an IP address")` | 下位例外。上位でV/Cへ変換。本文の主一覧を参照 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/endpoint_origins.py:109](../../../src/image_downloader/configuration/endpoint_origins.py#L109)<br>`template_tokens` | `raise ValueError("malformed endpoint variable reference")` | 下位例外。上位でV/Cへ変換。本文の主一覧を参照 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/endpoint_origins.py:113](../../../src/image_downloader/configuration/endpoint_origins.py#L113)<br>`template_tokens` | `raise HostGroupError("legacy")` | 下位例外。上位でV/Cへ変換。本文の主一覧を参照 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/endpoint_origins.py:117](../../../src/image_downloader/configuration/endpoint_origins.py#L117)<br>`template_tokens` | `raise HostGroupError("reference")` | 下位例外。上位でV/Cへ変換。本文の主一覧を参照 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/endpoint_origins.py:121](../../../src/image_downloader/configuration/endpoint_origins.py#L121)<br>`template_tokens` | `raise ValueError(f"unsupported endpoint variable: {reference}")` | 下位例外。上位でV/Cへ変換。本文の主一覧を参照 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/endpoint_origins.py:136](../../../src/image_downloader/configuration/endpoint_origins.py#L136)<br>`_config_value` | `raise ValueError(f"undefined endpoint variable: {reference}")` | 下位例外。上位でV/Cへ変換。本文の主一覧を参照 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/endpoint_origins.py:143](../../../src/image_downloader/configuration/endpoint_origins.py#L143)<br>`_config_value` | `raise ValueError(f"endpoint variable {reference} must be a string or a non-empty string array")` | 下位例外。上位でV/Cへ変換。本文の主一覧を参照 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/endpoint_origins.py:145](../../../src/image_downloader/configuration/endpoint_origins.py#L145)<br>`_config_value` | `raise ValueError(f"endpoint variable {reference} must be non-empty and cannot contain variable references")` | 下位例外。上位でV/Cへ変換。本文の主一覧を参照 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/endpoint_origins.py:187](../../../src/image_downloader/configuration/endpoint_origins.py#L187)<br>`expand_origins` | `raise HostGroupError("arrays")` | 下位例外。上位でV/Cへ変換。本文の主一覧を参照 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/endpoint_origins.py:201](../../../src/image_downloader/configuration/endpoint_origins.py#L201)<br>`expand_origins` | `raise HostGroupError("expansion", groups[0]) from exc` | 下位例外。上位でV/Cへ変換。本文の主一覧を参照 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/endpoint_origins.py:209](../../../src/image_downloader/configuration/endpoint_origins.py#L209)<br>`_url_origin` | `raise ValueError("operation URL must be absolute HTTP(S) without userinfo")` | 下位例外。上位でV/Cへ変換。本文の主一覧を参照 | 設定とパスの検証。共有APIの防御条件も含む |

## configuration/host_groups.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [configuration/host_groups.py:41](../../../src/image_downloader/configuration/host_groups.py#L41)<br>`normalize_host_groups` | `raise HostGroupError("mapping")` | 下位例外。上位でV/Cへ変換。本文の主一覧を参照 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/host_groups.py:45](../../../src/image_downloader/configuration/host_groups.py#L45)<br>`normalize_host_groups` | `raise HostGroupError("name")` | 下位例外。上位でV/Cへ変換。本文の主一覧を参照 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/host_groups.py:47](../../../src/image_downloader/configuration/host_groups.py#L47)<br>`normalize_host_groups` | `raise HostGroupError("array", group)` | 下位例外。上位でV/Cへ変換。本文の主一覧を参照 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/host_groups.py:52](../../../src/image_downloader/configuration/host_groups.py#L52)<br>`normalize_host_groups` | `raise ValueError` | 下位例外。上位でV/Cへ変換。本文の主一覧を参照 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/host_groups.py:55](../../../src/image_downloader/configuration/host_groups.py#L55)<br>`normalize_host_groups` | `raise ValueError` | 下位例外。上位でV/Cへ変換。本文の主一覧を参照 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/host_groups.py:57](../../../src/image_downloader/configuration/host_groups.py#L57)<br>`normalize_host_groups` | `raise HostGroupError("host", group) from exc` | 下位例外。上位でV/Cへ変換。本文の主一覧を参照 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/host_groups.py:65](../../../src/image_downloader/configuration/host_groups.py#L65)<br>`resolve_host_group` | `raise HostGroupError("undefined", group)` | 下位例外。上位でV/Cへ変換。本文の主一覧を参照 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/host_groups.py:67](../../../src/image_downloader/configuration/host_groups.py#L67)<br>`resolve_host_group` | `raise HostGroupError("empty", group)` | 下位例外。上位でV/Cへ変換。本文の主一覧を参照 | 設定とパスの検証。共有APIの防御条件も含む |

## configuration/hosts.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [configuration/hosts.py:35](../../../src/image_downloader/configuration/hosts.py#L35)<br>`normalize_host` | `raise ConfigurationError("site host is empty")` | C: configuration is invalid。捕捉されるとD等もあり | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/hosts.py:43](../../../src/image_downloader/configuration/hosts.py#L43)<br>`normalize_host` | `raise ConfigurationError("site host is not valid IDNA") from exc` | C: configuration is invalid。捕捉されるとD等もあり | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/hosts.py:45](../../../src/image_downloader/configuration/hosts.py#L45)<br>`normalize_host` | `raise ConfigurationError("site host is not a DNS hostname")` | C: configuration is invalid。捕捉されるとD等もあり | 設定とパスの検証。共有APIの防御条件も含む |

## configuration/models.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [configuration/models.py:33](../../../src/image_downloader/configuration/models.py#L33)<br>`_strict_finite_number` | `raise ValueError("must be a finite number")` | 設定検証時はValidationErrorからV。許可外の制約文は一般化 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/models.py:55](../../../src/image_downloader/configuration/models.py#L55)<br>`Profile.safe_name` | `raise ValueError("must contain only letters, numbers, '_' or '-'")` | 設定検証時はValidationErrorからV。許可外の制約文は一般化 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/models.py:80](../../../src/image_downloader/configuration/models.py#L80)<br>`Output.format_tokens_are_valid` | `raise ValueError(                 f"output format cannot contain {legacy}; use explicit content, chapter, or image tokens instead"             )` | 設定検証時はValidationErrorからV。許可外の制約文は一般化 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/models.py:84](../../../src/image_downloader/configuration/models.py#L84)<br>`Output.format_tokens_are_valid` | `raise ValueError("output format contains an invalid %PLUGIN[...]% token")` | 設定検証時はValidationErrorからV。許可外の制約文は一般化 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/models.py:88](../../../src/image_downloader/configuration/models.py#L88)<br>`Output.format_tokens_are_valid` | `raise ValueError("output.directory_format cannot contain image-only tokens")` | 設定検証時はValidationErrorからV。許可外の制約文は一般化 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/models.py:120](../../../src/image_downloader/configuration/models.py#L120)<br>`Logging.safe_parameters` | `raise ValueError("safe parameter names are invalid")` | 設定検証時はValidationErrorからV。許可外の制約文は一般化 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/models.py:149](../../../src/image_downloader/configuration/models.py#L149)<br>`Network.coherent_limits` | `raise ValueError("pool_max_idle_connections must not exceed pool_max_connections")` | 設定検証時はValidationErrorからV。許可外の制約文は一般化 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/models.py:155](../../../src/image_downloader/configuration/models.py#L155)<br>`Network.coherent_limits` | `raise ValueError(f"{name} must not exceed request_concurrency")` | 設定検証時はValidationErrorからV。許可外の制約文は一般化 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/models.py:176](../../../src/image_downloader/configuration/models.py#L176)<br>`Email.smtp_reference` | `raise ValueError("SMTP credential reference must be uppercase")` | 設定検証時はValidationErrorからV。許可外の制約文は一般化 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/models.py:262](../../../src/image_downloader/configuration/models.py#L262)<br>`EndpointSettings.valid_origin` | `raise ValueError("endpoint origin must be a string or a non-empty string array")` | 設定検証時はValidationErrorからV。許可外の制約文は一般化 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/models.py:286](../../../src/image_downloader/configuration/models.py#L286)<br>`PluginConnections.consistent_origins` | `raise ValueError(f"conflicting authentication declarations for {origin}")` | 設定検証時はValidationErrorからV。許可外の制約文は一般化 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/models.py:312](../../../src/image_downloader/configuration/models.py#L312)<br>`SiteAuthAccess.exact_origins` | `raise ValueError("site origins must be a string or a non-empty string array")` | 設定検証時はValidationErrorからV。許可外の制約文は一般化 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/models.py:320](../../../src/image_downloader/configuration/models.py#L320)<br>`SiteAuthAccess.valid_references` | `raise ValueError("site secret names must be lower_snake_case and references uppercase")` | 設定検証時はValidationErrorからV。許可外の制約文は一般化 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/models.py:360](../../../src/image_downloader/configuration/models.py#L360)<br>`PluginAuthAccess.unique_origins` | `raise ValueError("site IDs must be non-empty printable names without surrounding whitespace")` | 設定検証時はValidationErrorからV。許可外の制約文は一般化 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/models.py:378](../../../src/image_downloader/configuration/models.py#L378)<br>`PluginSettings.reject_legacy_secrets` | `raise HostGroupError("legacy")` | 設定検証時はValidationErrorからV。許可外の制約文は一般化 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/models.py:380](../../../src/image_downloader/configuration/models.py#L380)<br>`PluginSettings.reject_legacy_secrets` | `raise ValueError("plugin secrets moved to auth_access.sites.<site>.secrets; migrate the user configuration")` | 設定検証時はValidationErrorからV。許可外の制約文は一般化 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/models.py:426](../../../src/image_downloader/configuration/models.py#L426)<br>`Storage.absolute_or_automatic` | `raise ValueError("must be null or an absolute path")` | 設定検証時はValidationErrorからV。許可外の制約文は一般化 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/models.py:439](../../../src/image_downloader/configuration/models.py#L439)<br>`Plugins.absolute_or_automatic` | `raise ValueError("must be null or an absolute path")` | 設定検証時はValidationErrorからV。許可外の制約文は一般化 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/models.py:451](../../../src/image_downloader/configuration/models.py#L451)<br>`ImageProcessors.unique_ids` | `raise ValueError("image processor IDs are invalid or duplicated")` | 設定検証時はValidationErrorからV。許可外の制約文は一般化 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/models.py:459](../../../src/image_downloader/configuration/models.py#L459)<br>`ImageProcessors.valid_transport_metadata_access` | `raise ValueError("transport metadata access IDs are invalid")` | 設定検証時はValidationErrorからV。許可外の制約文は一般化 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/models.py:465](../../../src/image_downloader/configuration/models.py#L465)<br>`ImageProcessors.valid_transport_metadata_access` | `raise ValueError("transport metadata access site IDs are invalid or duplicated")` | 設定検証時はValidationErrorからV。許可外の制約文は一般化 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/models.py:514](../../../src/image_downloader/configuration/models.py#L514)<br>`AppConfig.plugin_ids` | `raise ValueError("plugin setting IDs must be reverse-DNS identifiers")` | 設定検証時はValidationErrorからV。許可外の制約文は一般化 | 設定とパスの検証。共有APIの防御条件も含む |

## configuration/plugin_layers.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [configuration/plugin_layers.py:20](../../../src/image_downloader/configuration/plugin_layers.py#L20)<br>`_known_keys` | `raise configuration_error(             "plugin configuration contains an unsupported field", "configuration_unknown_field", **details         )` | V: 診断付き。通常はmessage、JSONはdetailsも保持 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/plugin_layers.py:35](../../../src/image_downloader/configuration/plugin_layers.py#L35)<br>`validate_plugin_keys` | `raise host_group_diagnostic(HostGroupError("legacy"), plugin_id=plugin_id)` | V: 診断付き。通常はmessage、JSONはdetailsも保持 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/plugin_layers.py:91](../../../src/image_downloader/configuration/plugin_layers.py#L91)<br>`_validate_endpoint_layers` | `raise validation_diagnostic(issue) from exc` | V: 診断付き。通常はmessage、JSONはdetailsも保持 | 設定とパスの検証。共有APIの防御条件も含む |

## configuration/resolution.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [configuration/resolution.py:71](../../../src/image_downloader/configuration/resolution.py#L71)<br>`validate_config` | `raise validation_diagnostic(issue, model=AppConfig) from exc` | V: 診断付き。通常はmessage、JSONはdetailsも保持 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/resolution.py:80](../../../src/image_downloader/configuration/resolution.py#L80)<br>`_read_yaml_document` | `raise configuration_error(             "configuration YAML contains a duplicate explicit key",             "configuration_duplicate_key",             source=configuration_source(original),             line=exc.problem_mark.line + 1,             column=exc.problem_mark.column + 1,         ) from exc` | V: 診断付き。通常はmessage、JSONはdetailsも保持 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/resolution.py:92](../../../src/image_downloader/configuration/resolution.py#L92)<br>`_read_yaml_document` | `raise configuration_error("configuration YAML syntax is invalid", "configuration_syntax", **details) from exc` | V: 診断付き。通常はmessage、JSONはdetailsも保持 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/resolution.py:94](../../../src/image_downloader/configuration/resolution.py#L94)<br>`_read_yaml_document` | `raise configuration_error(             "configuration file cannot be read as UTF-8", "configuration_read", source=configuration_source(original)         ) from exc` | V: 診断付き。通常はmessage、JSONはdetailsも保持 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/resolution.py:98](../../../src/image_downloader/configuration/resolution.py#L98)<br>`_read_yaml_document` | `raise configuration_error(             "configuration root must be a mapping",             "configuration_value",             field="configuration",             source=configuration_source(original),         )` | V: 診断付き。通常はmessage、JSONはdetailsも保持 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/resolution.py:124](../../../src/image_downloader/configuration/resolution.py#L124)<br>`_resolved_yaml_path` | `raise configuration_error(             "configuration file not found", "configuration_missing", source=configuration_source(path)         )` | V: 診断付き。通常はmessage、JSONはdetailsも保持 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/resolution.py:134](../../../src/image_downloader/configuration/resolution.py#L134)<br>`_resolved_yaml_path` | `raise ConfigurationError(f"configuration file escapes configuration root: {path}") from exc` | C: configuration is invalid。捕捉されるとD等もあり | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/resolution.py:163](../../../src/image_downloader/configuration/resolution.py#L163)<br>`_validate_layer_role` | `raise configuration_error(             "profile is only allowed in the main app.yaml",             "configuration_layer",             field="profile",             source=configuration_source(path, role),         )` | V: 診断付き。通常はmessage、JSONはdetailsも保持 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/resolution.py:175](../../../src/image_downloader/configuration/resolution.py#L175)<br>`_validate_layer_role` | `raise configuration_error(                 f"bootstrap settings ({', '.join(forbidden)}) are not allowed in this configuration layer",                 "configuration_layer",                 field=", ".join(forbidden),                 source=configuration_source(path, role),             )` | V: 診断付き。通常はmessage、JSONはdetailsも保持 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/resolution.py:206](../../../src/image_downloader/configuration/resolution.py#L206)<br>`_validate_layer_values` | `raise converted from exc` | 既存例外の再伝播または呼出し元依存。scopeと本文の主一覧を参照 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/resolution.py:212](../../../src/image_downloader/configuration/resolution.py#L212)<br>`_reject_profile_override` | `raise ConfigurationError(             f"profile cannot be overridden by {source}; select it with main app.yaml "             "or load_application_config(profile=...)"         )` | C: configuration is invalid。捕捉されるとD等もあり | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/resolution.py:330](../../../src/image_downloader/configuration/resolution.py#L330)<br>`_validate_effective_auth_access` | `raise error from exc` | 既存例外の再伝播または呼出し元依存。scopeと本文の主一覧を参照 | 設定とパスの検証。共有APIの防御条件も含む |

## configuration/yaml_input.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [configuration/yaml_input.py:35](../../../src/image_downloader/configuration/yaml_input.py#L35)<br>`UniqueKeySafeLoader.flatten_mapping` | `raise ConstructorError(                         problem="YAML mapping key must be hashable", problem_mark=key_node.start_mark                     )` | 下位例外。上位でV/Cへ変換。本文の主一覧を参照 | 設定とパスの検証。共有APIの防御条件も含む |
| [configuration/yaml_input.py:39](../../../src/image_downloader/configuration/yaml_input.py#L39)<br>`UniqueKeySafeLoader.flatten_mapping` | `raise DuplicateYamlKeyError(key_node)` | 下位例外。上位でV/Cへ変換。本文の主一覧を参照 | 設定とパスの検証。共有APIの防御条件も含む |

## credentials/access.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [credentials/access.py:64](../../../src/image_downloader/credentials/access.py#L64)<br>`compile_auth_access` | `raise AuthOriginError("overlap")` | 既存例外の再伝播または呼出し元依存。scopeと本文の主一覧を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/access.py:73](../../../src/image_downloader/credentials/access.py#L73)<br>`compile_auth_access` | `raise error from exc` | 既存例外の再伝播または呼出し元依存。scopeと本文の主一覧を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/access.py:82](../../../src/image_downloader/credentials/access.py#L82)<br>`compile_auth_access` | `raise error from exc` | 既存例外の再伝播または呼出し元依存。scopeと本文の主一覧を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/access.py:121](../../../src/image_downloader/credentials/access.py#L121)<br>`console_login_approver` | `raise LoginApprovalRequiredError(LoginApprovalRequiredError.reason)` | login_approval_required: login requires approval; configure auth_access for unattended use | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/access.py:160](../../../src/image_downloader/credentials/access.py#L160)<br>`CommandAuthAccess.approve` | `raise TypeError("login approver must return bool")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |

## credentials/keyring.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [credentials/keyring.py:31](../../../src/image_downloader/credentials/keyring.py#L31)<br>`MasterKeyStore._backend` | `raise VaultError("backend")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/keyring.py:38](../../../src/image_downloader/credentials/keyring.py#L38)<br>`MasterKeyStore._backend` | `raise VaultError("access") from None` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/keyring.py:51](../../../src/image_downloader/credentials/keyring.py#L51)<br>`MasterKeyStore.get` | `raise VaultError("access") from None` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/keyring.py:55](../../../src/image_downloader/credentials/keyring.py#L55)<br>`MasterKeyStore.create` | `raise VaultError("input")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/keyring.py:58](../../../src/image_downloader/credentials/keyring.py#L58)<br>`MasterKeyStore.create` | `raise VaultError("corrupt")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/keyring.py:61](../../../src/image_downloader/credentials/keyring.py#L61)<br>`MasterKeyStore.create` | `raise VaultError("access")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/keyring.py:65](../../../src/image_downloader/credentials/keyring.py#L65)<br>`MasterKeyStore.create` | `raise VaultError("access") from None` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/keyring.py:72](../../../src/image_downloader/credentials/keyring.py#L72)<br>`MasterKeyStore.delete` | `raise VaultError("access")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/keyring.py:76](../../../src/image_downloader/credentials/keyring.py#L76)<br>`MasterKeyStore.delete` | `raise VaultError("access") from None` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |

## credentials/overrides.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [credentials/overrides.py:23](../../../src/image_downloader/credentials/overrides.py#L23)<br>`validate_auth_changes` | `raise ConfigurationError("authentication overrides must be mappings")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/overrides.py:25](../../../src/image_downloader/credentials/overrides.py#L25)<br>`validate_auth_changes` | `raise ConfigurationError("legacy authentication overrides cannot be combined with replacements or patches")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/overrides.py:29](../../../src/image_downloader/credentials/overrides.py#L29)<br>`validate_auth_changes` | `raise ConfigurationError("binding replacements must be mappings")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/overrides.py:32](../../../src/image_downloader/credentials/overrides.py#L32)<br>`validate_auth_changes` | `raise ConfigurationError("binding names must be non-empty printable names")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/overrides.py:38](../../../src/image_downloader/credentials/overrides.py#L38)<br>`validate_auth_changes` | `raise configuration_error(             "invalid authentication change", "configuration_value", field="authentication_override"         ) from exc` | V: 診断付き。通常はmessage、JSONはdetailsも保持 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/overrides.py:56](../../../src/image_downloader/credentials/overrides.py#L56)<br>`operation_access` | `raise ConfigurationError("authentication change must target the selected site plugin")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |

## credentials/plugin_secrets.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [credentials/plugin_secrets.py:29](../../../src/image_downloader/credentials/plugin_secrets.py#L29)<br>`RuntimeSecrets.get` | `raise CredentialAccessDeniedError(CredentialAccessDeniedError.reason)` | credential_access_denied: credential delivery is denied for this site | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/plugin_secrets.py:34](../../../src/image_downloader/credentials/plugin_secrets.py#L34)<br>`RuntimeSecrets.get` | `raise SecretNotFoundError("required plugin secret is not configured")` | secret_not_found: required secret was not found | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |

## credentials/profile_store.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [credentials/profile_store.py:22](../../../src/image_downloader/credentials/profile_store.py#L22)<br>`reference_name` | `raise VaultError("input")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/profile_store.py:30](../../../src/image_downloader/credentials/profile_store.py#L30)<br>`plugin_name` | `raise VaultError("input")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/profile_store.py:36](../../../src/image_downloader/credentials/profile_store.py#L36)<br>`secret_value` | `raise VaultError("input")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/profile_store.py:39](../../../src/image_downloader/credentials/profile_store.py#L39)<br>`secret_value` | `raise VaultError("size")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/profile_store.py:41](../../../src/image_downloader/credentials/profile_store.py#L41)<br>`secret_value` | `raise VaultError("input") from None` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/profile_store.py:52](../../../src/image_downloader/credentials/profile_store.py#L52)<br>`validate_payload` | `raise VaultError("corrupt")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/profile_store.py:54](../../../src/image_downloader/credentials/profile_store.py#L54)<br>`validate_payload` | `raise VaultError("corrupt")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/profile_store.py:58](../../../src/image_downloader/credentials/profile_store.py#L58)<br>`validate_payload` | `raise VaultError("corrupt")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/profile_store.py:65](../../../src/image_downloader/credentials/profile_store.py#L65)<br>`validate_payload` | `raise VaultError("corrupt")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/profile_store.py:110](../../../src/image_downloader/credentials/profile_store.py#L110)<br>`ProfileCredentialStore.get_plugin` | `raise SecretNotFoundError("required plugin secret is unavailable")` | secret_not_found: required secret was not found | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/profile_store.py:118](../../../src/image_downloader/credentials/profile_store.py#L118)<br>`ProfileCredentialStore.get_smtp` | `raise SecretNotFoundError("required SMTP credential is unavailable")` | secret_not_found: required secret was not found | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/profile_store.py:150](../../../src/image_downloader/credentials/profile_store.py#L150)<br>`ProfileCredentialStore.list_entries` | `raise VaultError("input")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/profile_store.py:157](../../../src/image_downloader/credentials/profile_store.py#L157)<br>`ProfileCredentialStore.delete` | `raise VaultError("input")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |

## credentials/vault.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [credentials/vault.py:50](../../../src/image_downloader/credentials/vault.py#L50)<br>`identifier` | `raise VaultError("corrupt")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/vault.py:53](../../../src/image_downloader/credentials/vault.py#L53)<br>`identifier` | `raise ValueError` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/vault.py:55](../../../src/image_downloader/credentials/vault.py#L55)<br>`identifier` | `raise VaultError("corrupt") from None` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/vault.py:61](../../../src/image_downloader/credentials/vault.py#L61)<br>`profile_name` | `raise VaultError("input")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/vault.py:105](../../../src/image_downloader/credentials/vault.py#L105)<br>`CredentialVault.locked` | `raise VaultError("access") from None` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/vault.py:111](../../../src/image_downloader/credentials/vault.py#L111)<br>`CredentialVault._read_json` | `raise VaultError("size")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/vault.py:126](../../../src/image_downloader/credentials/vault.py#L126)<br>`CredentialVault._meta` | `raise VaultError("format")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/vault.py:131](../../../src/image_downloader/credentials/vault.py#L131)<br>`CredentialVault._meta` | `raise VaultError("corrupt")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/vault.py:135](../../../src/image_downloader/credentials/vault.py#L135)<br>`CredentialVault._meta` | `raise VaultError("corrupt")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/vault.py:137](../../../src/image_downloader/credentials/vault.py#L137)<br>`CredentialVault._meta` | `raise VaultError("corrupt")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/vault.py:143](../../../src/image_downloader/credentials/vault.py#L143)<br>`CredentialVault._key` | `raise VaultError("key_missing")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/vault.py:152](../../../src/image_downloader/credentials/vault.py#L152)<br>`CredentialVault._verify` | `raise VaultError("corrupt")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/vault.py:180](../../../src/image_downloader/credentials/vault.py#L180)<br>`CredentialVault.relative` | `raise VaultError("input")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/vault.py:187](../../../src/image_downloader/credentials/vault.py#L187)<br>`CredentialVault._initialize` | `raise VaultError("corrupt")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/vault.py:199](../../../src/image_downloader/credentials/vault.py#L199)<br>`CredentialVault._initialize` | `raise VaultError("corrupt")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/vault.py:213](../../../src/image_downloader/credentials/vault.py#L213)<br>`CredentialVault._ready` | `raise VaultError("missing" if meta is None else "pending")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/vault.py:217](../../../src/image_downloader/credentials/vault.py#L217)<br>`CredentialVault._ready` | `raise VaultError("pending")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/vault.py:221](../../../src/image_downloader/credentials/vault.py#L221)<br>`CredentialVault._ready` | `raise VaultError("rotation")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/vault.py:262](../../../src/image_downloader/credentials/vault.py#L262)<br>`CredentialVault._put` | `raise VaultError("size")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/vault.py:286](../../../src/image_downloader/credentials/vault.py#L286)<br>`CredentialVault._validated` | `raise VaultError("corrupt") from None` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/vault.py:304](../../../src/image_downloader/credentials/vault.py#L304)<br>`CredentialVault.backup` | `raise VaultError("input")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/vault.py:314](../../../src/image_downloader/credentials/vault.py#L314)<br>`CredentialVault.backup` | `raise VaultError("size")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/vault.py:317](../../../src/image_downloader/credentials/vault.py#L317)<br>`CredentialVault.backup` | `raise VaultError("size")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/vault.py:323](../../../src/image_downloader/credentials/vault.py#L323)<br>`CredentialVault.backup` | `raise VaultError("exists")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/vault.py:333](../../../src/image_downloader/credentials/vault.py#L333)<br>`CredentialVault._backup_contents` | `raise VaultError("size")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/vault.py:337](../../../src/image_downloader/credentials/vault.py#L337)<br>`CredentialVault._backup_contents` | `raise VaultError("format")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/vault.py:339](../../../src/image_downloader/credentials/vault.py#L339)<br>`CredentialVault._backup_contents` | `raise VaultError("format")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/vault.py:343](../../../src/image_downloader/credentials/vault.py#L343)<br>`CredentialVault._backup_contents` | `raise VaultError("size")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/vault.py:351](../../../src/image_downloader/credentials/vault.py#L351)<br>`CredentialVault._backup_contents` | `raise VaultError("format")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/vault.py:354](../../../src/image_downloader/credentials/vault.py#L354)<br>`CredentialVault._backup_contents` | `raise VaultError("corrupt")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/vault.py:358](../../../src/image_downloader/credentials/vault.py#L358)<br>`CredentialVault._backup_contents` | `raise VaultError("corrupt")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/vault.py:364](../../../src/image_downloader/credentials/vault.py#L364)<br>`CredentialVault._backup_contents` | `raise VaultError("corrupt")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/vault.py:367](../../../src/image_downloader/credentials/vault.py#L367)<br>`CredentialVault._backup_contents` | `raise VaultError("corrupt")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/vault.py:371](../../../src/image_downloader/credentials/vault.py#L371)<br>`CredentialVault._backup_contents` | `raise VaultError("size")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/vault.py:384](../../../src/image_downloader/credentials/vault.py#L384)<br>`CredentialVault.restore` | `raise VaultError("destination")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/vault.py:395](../../../src/image_downloader/credentials/vault.py#L395)<br>`CredentialVault.restore` | `raise VaultError("destination")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/vault.py:399](../../../src/image_downloader/credentials/vault.py#L399)<br>`CredentialVault.restore` | `raise VaultError("key_missing")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/vault.py:408](../../../src/image_downloader/credentials/vault.py#L408)<br>`CredentialVault.restore` | `raise VaultError("corrupt")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/vault.py:415](../../../src/image_downloader/credentials/vault.py#L415)<br>`CredentialVault.restore` | `raise VaultError("corrupt")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/vault.py:423](../../../src/image_downloader/credentials/vault.py#L423)<br>`CredentialVault._rotation` | `raise VaultError("corrupt")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/vault.py:428](../../../src/image_downloader/credentials/vault.py#L428)<br>`CredentialVault._rotation` | `raise VaultError("corrupt")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/vault.py:431](../../../src/image_downloader/credentials/vault.py#L431)<br>`CredentialVault._rotation` | `raise VaultError("corrupt")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/vault.py:433](../../../src/image_downloader/credentials/vault.py#L433)<br>`CredentialVault._rotation` | `raise VaultError("corrupt")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/vault.py:436](../../../src/image_downloader/credentials/vault.py#L436)<br>`CredentialVault._rotation` | `raise VaultError("corrupt")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/vault.py:439](../../../src/image_downloader/credentials/vault.py#L439)<br>`CredentialVault._rotation` | `raise VaultError("corrupt")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/vault.py:454](../../../src/image_downloader/credentials/vault.py#L454)<br>`CredentialVault.rotate_key` | `raise VaultError("missing")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/vault.py:458](../../../src/image_downloader/credentials/vault.py#L458)<br>`CredentialVault.rotate_key` | `raise VaultError("rotation")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/vault.py:462](../../../src/image_downloader/credentials/vault.py#L462)<br>`CredentialVault.rotate_key` | `raise VaultError("pending")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/vault.py:464](../../../src/image_downloader/credentials/vault.py#L464)<br>`CredentialVault.rotate_key` | `raise VaultError("no_rotation")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/vault.py:484](../../../src/image_downloader/credentials/vault.py#L484)<br>`CredentialVault._finish_rotation` | `raise VaultError("key_missing")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/vault.py:489](../../../src/image_downloader/credentials/vault.py#L489)<br>`CredentialVault._finish_rotation` | `raise VaultError("corrupt")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/vault.py:498](../../../src/image_downloader/credentials/vault.py#L498)<br>`CredentialVault._finish_rotation` | `raise VaultError("corrupt")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/vault.py:519](../../../src/image_downloader/credentials/vault.py#L519)<br>`CredentialVault._rewrap` | `raise VaultError("corrupt")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |

## credentials/vault_crypto.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [credentials/vault_crypto.py:29](../../../src/image_downloader/credentials/vault_crypto.py#L29)<br>`decode` | `raise VaultError("corrupt") from None` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/vault_crypto.py:39](../../../src/image_downloader/credentials/vault_crypto.py#L39)<br>`binary` | `raise ValueError` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/vault_crypto.py:42](../../../src/image_downloader/credentials/vault_crypto.py#L42)<br>`binary` | `raise ValueError` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/vault_crypto.py:45](../../../src/image_downloader/credentials/vault_crypto.py#L45)<br>`binary` | `raise VaultError("corrupt") from None` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/vault_crypto.py:56](../../../src/image_downloader/credentials/vault_crypto.py#L56)<br>`unseal` | `raise VaultError("corrupt")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/vault_crypto.py:59](../../../src/image_downloader/credentials/vault_crypto.py#L59)<br>`unseal` | `raise VaultError("corrupt") from None` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/vault_crypto.py:85](../../../src/image_downloader/credentials/vault_crypto.py#L85)<br>`check_payload_size` | `raise VaultError("size")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/vault_crypto.py:90](../../../src/image_downloader/credentials/vault_crypto.py#L90)<br>`open_envelope` | `raise VaultError("format")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/vault_crypto.py:92](../../../src/image_downloader/credentials/vault_crypto.py#L92)<br>`open_envelope` | `raise VaultError("corrupt")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/vault_crypto.py:94](../../../src/image_downloader/credentials/vault_crypto.py#L94)<br>`open_envelope` | `raise VaultError("scope")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/vault_crypto.py:97](../../../src/image_downloader/credentials/vault_crypto.py#L97)<br>`open_envelope` | `raise VaultError("corrupt")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/vault_crypto.py:105](../../../src/image_downloader/credentials/vault_crypto.py#L105)<br>`backup_key` | `raise VaultError("input") from None` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [credentials/vault_crypto.py:107](../../../src/image_downloader/credentials/vault_crypto.py#L107)<br>`backup_key` | `raise VaultError("input")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |

## credentials/vault_files.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [credentials/vault_files.py:50](../../../src/image_downloader/credentials/vault_files.py#L50)<br>`restrict` | `raise VaultError("access")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/vault_files.py:55](../../../src/image_downloader/credentials/vault_files.py#L55)<br>`restrict` | `raise VaultError("access")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/vault_files.py:58](../../../src/image_downloader/credentials/vault_files.py#L58)<br>`restrict` | `raise VaultError("access")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/vault_files.py:62](../../../src/image_downloader/credentials/vault_files.py#L62)<br>`restrict` | `raise VaultError("access")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/vault_files.py:64](../../../src/image_downloader/credentials/vault_files.py#L64)<br>`restrict` | `raise VaultError("access")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [credentials/vault_files.py:86](../../../src/image_downloader/credentials/vault_files.py#L86)<br>`write_private` | `raise VaultError("size")` | vault_<kind>: 公開固定文。READMEの全コード表を参照 | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |

## media/processor_chain.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [media/processor_chain.py:62](../../../src/image_downloader/media/processor_chain.py#L62)<br>`OperationProcessorChain.__aenter__` | `raise ConfigurationError(f"configured image processor is unavailable: {plugin_id}")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [media/processor_chain.py:114](../../../src/image_downloader/media/processor_chain.py#L114)<br>`OperationProcessorChain._close` | `raise first_error` | 既存例外の再伝播または呼出し元依存。scopeと本文の主一覧を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |

## observability/log_sinks.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [observability/log_sinks.py:49](../../../src/image_downloader/observability/log_sinks.py#L49)<br>`LogSink.write` | `raise NotImplementedError` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [observability/log_sinks.py:67](../../../src/image_downloader/observability/log_sinks.py#L67)<br>`ChapterFileSink.__init__` | `raise ValueError("ChapterFileSink requires path or filesystem with relative_path")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |

## observability/notification_delivery.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [observability/notification_delivery.py:68](../../../src/image_downloader/observability/notification_delivery.py#L68)<br>`_refused_domains` | `raise ValueError("invalid diagnostic address")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [observability/notification_delivery.py:97](../../../src/image_downloader/observability/notification_delivery.py#L97)<br>`_validate_smtp_auth` | `raise ConfigurationError("SMTP authentication requires TLS; enable notification.email.use_tls")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [observability/notification_delivery.py:106](../../../src/image_downloader/observability/notification_delivery.py#L106)<br>`validate_notification_delivery` | `raise ConfigurationError("enabled notification categories require at least one delivery method")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [observability/notification_delivery.py:109](../../../src/image_downloader/observability/notification_delivery.py#L109)<br>`validate_notification_delivery` | `raise ConfigurationError("desktop notification requires image-downloader[notify]")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [observability/notification_delivery.py:111](../../../src/image_downloader/observability/notification_delivery.py#L111)<br>`validate_notification_delivery` | `raise ConfigurationError("email notification requires smtp_host, from, and to")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [observability/notification_delivery.py:121](../../../src/image_downloader/observability/notification_delivery.py#L121)<br>`DesktopNotificationSender.send` | `raise RuntimeError("desktop notification requires image-downloader[notify]") from exc` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [observability/notification_delivery.py:136](../../../src/image_downloader/observability/notification_delivery.py#L136)<br>`EmailNotificationSender.send` | `raise RuntimeError("email notification requires smtp_host, from, and to")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [observability/notification_delivery.py:140](../../../src/image_downloader/observability/notification_delivery.py#L140)<br>`EmailNotificationSender.send` | `raise ConfigurationError("email notification requires a profile credential store")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [observability/notification_delivery.py:144](../../../src/image_downloader/observability/notification_delivery.py#L144)<br>`EmailNotificationSender.send` | `raise ConfigurationError("legacy SMTP credentials are unused; configure credential_reference")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [observability/notification_delivery.py:188](../../../src/image_downloader/observability/notification_delivery.py#L188)<br>`_send_mail` | `raise _PartialRecipientRefusalError(refused)` | 既存例外の再伝播または呼出し元依存。scopeと本文の主一覧を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |

## output/output_allocator.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [output/output_allocator.py:42](../../../src/image_downloader/output/output_allocator.py#L42)<br>`OutputFormatContext.__post_init__` | `raise TypeError("manifest and chapter must be their public DTO types")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [output/output_allocator.py:44](../../../src/image_downloader/output/output_allocator.py#L44)<br>`OutputFormatContext.__post_init__` | `raise TypeError("operation_url and plugin_id must be strings")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [output/output_allocator.py:46](../../../src/image_downloader/output/output_allocator.py#L46)<br>`OutputFormatContext.__post_init__` | `raise TypeError("image must be ImageResource or None")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [output/output_allocator.py:48](../../../src/image_downloader/output/output_allocator.py#L48)<br>`OutputFormatContext.__post_init__` | `raise TypeError("extension must be str or None")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [output/output_allocator.py:50](../../../src/image_downloader/output/output_allocator.py#L50)<br>`OutputFormatContext.__post_init__` | `raise TypeError("original_filename must be str or None")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [output/output_allocator.py:54](../../../src/image_downloader/output/output_allocator.py#L54)<br>`OutputFormatContext.__post_init__` | `raise TypeError("plugin_values must map plugin IDs to string mappings")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [output/output_allocator.py:58](../../../src/image_downloader/output/output_allocator.py#L58)<br>`OutputFormatContext.__post_init__` | `raise TypeError("plugin_values must contain only string keys and values")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [output/output_allocator.py:88](../../../src/image_downloader/output/output_allocator.py#L88)<br>`OutputAllocation._finish` | `raise RuntimeError("output allocation has already been completed")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 共有関数。workflow/画像取得後/保存時の検出も含む |
| [output/output_allocator.py:133](../../../src/image_downloader/output/output_allocator.py#L133)<br>`OutputAllocator.allocate` | `raise ValueError("filename allocation requires image and extension in OutputFormatContext")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [output/output_allocator.py:156](../../../src/image_downloader/output/output_allocator.py#L156)<br>`OutputAllocator.allocate_relative` | `raise ExistingFileConflictError(base)` | existing_file_conflict: output file already exists and existing-file=error prevents overwrite | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [output/output_allocator.py:165](../../../src/image_downloader/output/output_allocator.py#L165)<br>`OutputAllocator.allocate_relative` | `raise ExistingFileConflictError(existing)` | existing_file_conflict: output file already exists and existing-file=error prevents overwrite | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [output/output_allocator.py:194](../../../src/image_downloader/output/output_allocator.py#L194)<br>`OutputAllocator._finish` | `raise RuntimeError("output allocation reservation is no longer active")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 共有関数。workflow/画像取得後/保存時の検出も含む |
| [output/output_allocator.py:229](../../../src/image_downloader/output/output_allocator.py#L229)<br>`OutputAllocator._unique_candidate` | `raise OutputAllocationError("could not allocate a unique output filename")` | output_allocation_error: could not allocate a unique output filename | 共有関数。workflow/画像取得後/保存時の検出も含む |
| [output/output_allocator.py:239](../../../src/image_downloader/output/output_allocator.py#L239)<br>`OutputAllocator._renamed_candidate` | `raise ConfigurationError("output component limit is too short for a collision suffix")` | C: configuration is invalid。捕捉されるとD等もあり | 共有関数。workflow/画像取得後/保存時の検出も含む |
| [output/output_allocator.py:262](../../../src/image_downloader/output/output_allocator.py#L262)<br>`OutputAllocator._format_filename` | `raise ValueError("filename formatting requires image and extension in OutputFormatContext")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 共有関数。workflow/画像取得後/保存時の検出も含む |

## plugins/format_values.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [plugins/format_values.py:35](../../../src/image_downloader/plugins/format_values.py#L35)<br>`collect_plugin_format_values` | `raise RuntimeError(f"duplicate output-format participant: {plugin_id}")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |

## plugins/lifecycle.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [plugins/lifecycle.py:143](../../../src/image_downloader/plugins/lifecycle.py#L143)<br>`PluginDiscovery.discover` | `raise PluginError("manifest kind does not match containing directory")` | 探索/prepareでD。実行時の直接伝播ならP | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/lifecycle.py:151](../../../src/image_downloader/plugins/lifecycle.py#L151)<br>`PluginDiscovery.discover` | `raise ConfigurationError("duplicate plugin manifest ID")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/lifecycle.py:296](../../../src/image_downloader/plugins/lifecycle.py#L296)<br>`PluginClassLoader.register_class` | `raise PluginError("plugin entry class is invalid")` | 探索/prepareでD。実行時の直接伝播ならP | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/lifecycle.py:329](../../../src/image_downloader/plugins/lifecycle.py#L329)<br>`PluginClassLoader._import_class` | `raise PluginError("plugin entry source cannot be loaded")` | 探索/prepareでD。実行時の直接伝播ならP | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/lifecycle.py:336](../../../src/image_downloader/plugins/lifecycle.py#L336)<br>`PluginClassLoader._import_class` | `raise PluginError("plugin entry class is invalid")` | 探索/prepareでD。実行時の直接伝播ならP | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/lifecycle.py:342](../../../src/image_downloader/plugins/lifecycle.py#L342)<br>`PluginClassLoader._import_class` | `raise PluginError("plugin entry import failed") from exc` | 探索/prepareでD。実行時の直接伝播ならP | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/lifecycle.py:399](../../../src/image_downloader/plugins/lifecycle.py#L399)<br>`PluginClassLoader._ensure_open` | `raise PluginError("plugin class loader is closed")` | 探索/prepareでD。実行時の直接伝播ならP | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/lifecycle.py:407](../../../src/image_downloader/plugins/lifecycle.py#L407)<br>`PluginClassLoader.construct` | `raise PluginError("plugin construction failed") from exc` | 探索/prepareでD。実行時の直接伝播ならP | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/lifecycle.py:411](../../../src/image_downloader/plugins/lifecycle.py#L411)<br>`PluginClassLoader.site_instance` | `raise PluginError("plugin record is not a site plugin")` | 探索/prepareでD。実行時の直接伝播ならP | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/lifecycle.py:414](../../../src/image_downloader/plugins/lifecycle.py#L414)<br>`PluginClassLoader.site_instance` | `raise PluginError("plugin class does not implement the v3 contract")` | 探索/prepareでD。実行時の直接伝播ならP | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/lifecycle.py:421](../../../src/image_downloader/plugins/lifecycle.py#L421)<br>`PluginClassLoader.processor_instance` | `raise PluginError("plugin record is not an image processor")` | 探索/prepareでD。実行時の直接伝播ならP | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/lifecycle.py:424](../../../src/image_downloader/plugins/lifecycle.py#L424)<br>`PluginClassLoader.processor_instance` | `raise PluginError("plugin class does not implement the v3 contract")` | 探索/prepareでD。実行時の直接伝播ならP | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/lifecycle.py:434](../../../src/image_downloader/plugins/lifecycle.py#L434)<br>`PluginClassLoader._require_save_options` | `raise PluginError("image_save_options must be callable")` | 探索/prepareでD。実行時の直接伝播ならP | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/lifecycle.py:442](../../../src/image_downloader/plugins/lifecycle.py#L442)<br>`PluginClassLoader._require_sync_transform` | `raise PluginError(f"{hook} must be synchronous in revised v3; replace async def with def")` | 探索/prepareでD。実行時の直接伝播ならP | 共有関数。workflow/画像取得後/保存時の検出も含む |

## plugins/plugin_catalog.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [plugins/plugin_catalog.py:53](../../../src/image_downloader/plugins/plugin_catalog.py#L53)<br>`PluginCatalog.__init__` | `raise ConfigurationError("plugin catalog contains duplicate IDs")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_catalog.py:67](../../../src/image_downloader/plugins/plugin_catalog.py#L67)<br>`PluginCatalog.load` | `raise ValueError("schema")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_catalog.py:71](../../../src/image_downloader/plugins/plugin_catalog.py#L71)<br>`PluginCatalog.load` | `raise ValueError("entry schema")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_catalog.py:81](../../../src/image_downloader/plugins/plugin_catalog.py#L81)<br>`PluginCatalog.load` | `raise ValueError("content-pinned entry values")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_catalog.py:94](../../../src/image_downloader/plugins/plugin_catalog.py#L94)<br>`PluginCatalog.load` | `raise ValueError("entry schema")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_catalog.py:102](../../../src/image_downloader/plugins/plugin_catalog.py#L102)<br>`PluginCatalog.load` | `raise ValueError("identity")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_catalog.py:107](../../../src/image_downloader/plugins/plugin_catalog.py#L107)<br>`PluginCatalog.load` | `raise ValueError("hash")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_catalog.py:115](../../../src/image_downloader/plugins/plugin_catalog.py#L115)<br>`PluginCatalog.load` | `raise ValueError("entry values")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_catalog.py:139](../../../src/image_downloader/plugins/plugin_catalog.py#L139)<br>`PluginCatalog.load` | `raise ConfigurationError("plugin catalog is invalid") from exc` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |

## plugins/plugin_files.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [plugins/plugin_files.py:29](../../../src/image_downloader/plugins/plugin_files.py#L29)<br>`_is_link` | `raise PluginError(f"cannot inspect plugin path: {path}") from exc` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_files.py:37](../../../src/image_downloader/plugins/plugin_files.py#L37)<br>`_require_regular` | `raise PluginError(message)` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_files.py:45](../../../src/image_downloader/plugins/plugin_files.py#L45)<br>`_read_json` | `raise PluginError("plugin JSON is invalid") from exc` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |

## plugins/plugin_invoker.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [plugins/plugin_invoker.py:108](../../../src/image_downloader/plugins/plugin_invoker.py#L108)<br>`PluginInvoker._invoke_async` | `raise self._error(hook, "plugin hook failed") from exc` | P: plugin operation failed。plugin/hookの本文は非表示 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_invoker.py:116](../../../src/image_downloader/plugins/plugin_invoker.py#L116)<br>`PluginInvoker._invoke_sync` | `raise self._error(hook, "plugin hook failed") from exc` | P: plugin operation failed。plugin/hookの本文は非表示 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_invoker.py:122](../../../src/image_downloader/plugins/plugin_invoker.py#L122)<br>`PluginInvoker._required_async.invoke` | `raise self._error(hook, "additional file hook must be async")` | P: plugin operation failed。plugin/hookの本文は非表示 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_invoker.py:142](../../../src/image_downloader/plugins/plugin_invoker.py#L142)<br>`PluginInvoker.additional_file_hook_points` | `raise self._error(hook, "additional file methods must be paired callables")` | P: plugin operation failed。plugin/hookの本文は非表示 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_invoker.py:147](../../../src/image_downloader/plugins/plugin_invoker.py#L147)<br>`PluginInvoker.additional_file_hook_points` | `raise self._error(hook, "additional file declaration must be synchronous")` | P: plugin operation failed。plugin/hookの本文は非表示 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_invoker.py:149](../../../src/image_downloader/plugins/plugin_invoker.py#L149)<br>`PluginInvoker.additional_file_hook_points` | `raise self._error(hook, "invalid additional file hook points")` | P: plugin operation failed。plugin/hookの本文は非表示 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_invoker.py:151](../../../src/image_downloader/plugins/plugin_invoker.py#L151)<br>`PluginInvoker.additional_file_hook_points` | `raise self._error(hook, "duplicate additional file hook points")` | P: plugin operation failed。plugin/hookの本文は非表示 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_invoker.py:163](../../../src/image_downloader/plugins/plugin_invoker.py#L163)<br>`PluginInvoker.additional_files` | `raise self._error("additional_files", "additional file hook must return a tuple")` | P: plugin operation failed。plugin/hookの本文は非表示 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_invoker.py:177](../../../src/image_downloader/plugins/plugin_invoker.py#L177)<br>`PluginInvoker.additional_file_callback` | `raise self._error(name, "additional file callback must be callable")` | P: plugin operation failed。plugin/hookの本文は非表示 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_invoker.py:180](../../../src/image_downloader/plugins/plugin_invoker.py#L180)<br>`PluginInvoker.additional_file_callback` | `raise self._error(name, "additional file callback must return None")` | P: plugin operation failed。plugin/hookの本文は非表示 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_invoker.py:191](../../../src/image_downloader/plugins/plugin_invoker.py#L191)<br>`PluginInvoker.validate_config` | `raise self._error("validate_config", "validate_config must return None")` | P: plugin operation failed。plugin/hookの本文は非表示 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_invoker.py:200](../../../src/image_downloader/plugins/plugin_invoker.py#L200)<br>`PluginInvoker.output_format_values` | `raise self._error(hook, "output_format_values must be callable")` | P: plugin operation failed。plugin/hookの本文は非表示 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_invoker.py:203](../../../src/image_downloader/plugins/plugin_invoker.py#L203)<br>`PluginInvoker.output_format_values` | `raise self._error(hook, "output_format_values must return Mapping[str, str]")` | P: plugin operation failed。plugin/hookの本文は非表示 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_invoker.py:207](../../../src/image_downloader/plugins/plugin_invoker.py#L207)<br>`PluginInvoker.output_format_values` | `raise self._error(hook, "output_format_values returned an invalid key")` | P: plugin operation failed。plugin/hookの本文は非表示 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_invoker.py:209](../../../src/image_downloader/plugins/plugin_invoker.py#L209)<br>`PluginInvoker.output_format_values` | `raise self._error(hook, "output_format_values returned a non-string value")` | P: plugin operation failed。plugin/hookの本文は非表示 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_invoker.py:230](../../../src/image_downloader/plugins/plugin_invoker.py#L230)<br>`PluginInvoker.matches` | `raise self._error(hook, "plugin match hook must return bool")` | P: plugin operation failed。plugin/hookの本文は非表示 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_invoker.py:263](../../../src/image_downloader/plugins/plugin_invoker.py#L263)<br>`PluginInvoker.auth_flow` | `raise self._error(                 hook,                 "auth_flow must return new AuthFlow or None; migrate initialize/apply/classify_response/verify/refresh",             )` | P: plugin operation failed。plugin/hookの本文は非表示 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_invoker.py:370](../../../src/image_downloader/plugins/plugin_invoker.py#L370)<br>`PluginInvoker.image_save_options` | `raise self._error(hook, "image_save_options must be callable")` | P: plugin operation failed。plugin/hookの本文は非表示 | 共有関数。workflow/画像取得後/保存時の検出も含む |
| [plugins/plugin_invoker.py:382](../../../src/image_downloader/plugins/plugin_invoker.py#L382)<br>`PluginInvoker._invoke_transform` | `raise self._error(hook, "image transforms must be synchronous; replace async def with def")` | P: plugin operation failed。plugin/hookの本文は非表示 | 共有関数。workflow/画像取得後/保存時の検出も含む |
| [plugins/plugin_invoker.py:392](../../../src/image_downloader/plugins/plugin_invoker.py#L392)<br>`PluginInvoker.cleanup_after_use` | `raise self._error(hook, "cleanup hook must be callable")` | P: plugin operation failed。plugin/hookの本文は非表示 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_invoker.py:398](../../../src/image_downloader/plugins/plugin_invoker.py#L398)<br>`PluginInvoker.cleanup_after_use` | `raise self._error(hook, "plugin hook failed") from exc` | P: plugin operation failed。plugin/hookの本文は非表示 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_invoker.py:400](../../../src/image_downloader/plugins/plugin_invoker.py#L400)<br>`PluginInvoker.cleanup_after_use` | `raise self._error(hook, "plugin hook failed") from exc` | P: plugin operation failed。plugin/hookの本文は非表示 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_invoker.py:402](../../../src/image_downloader/plugins/plugin_invoker.py#L402)<br>`PluginInvoker.cleanup_after_use` | `raise self._error(hook, "cleanup hook must return None")` | P: plugin operation failed。plugin/hookの本文は非表示 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_invoker.py:416](../../../src/image_downloader/plugins/plugin_invoker.py#L416)<br>`PluginInvoker.initialize_auth` | `raise self._error("auth_initialize", "initialize must return AuthLease")` | P: plugin operation failed。plugin/hookの本文は非表示 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_invoker.py:423](../../../src/image_downloader/plugins/plugin_invoker.py#L423)<br>`PluginInvoker.login_auth` | `raise self._error("auth_login", "login must return AuthLease")` | P: plugin operation failed。plugin/hookの本文は非表示 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_invoker.py:430](../../../src/image_downloader/plugins/plugin_invoker.py#L430)<br>`PluginInvoker.refresh_auth` | `raise self._error("auth_refresh", "refresh must return AuthLease; refresh(failed, response) was removed")` | P: plugin operation failed。plugin/hookの本文は非表示 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_invoker.py:437](../../../src/image_downloader/plugins/plugin_invoker.py#L437)<br>`PluginInvoker.verify_auth` | `raise self._error("auth_verify", "verify must return AuthVerification")` | P: plugin operation failed。plugin/hookの本文は非表示 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_invoker.py:440](../../../src/image_downloader/plugins/plugin_invoker.py#L440)<br>`PluginInvoker.verify_auth` | `raise self._error("auth_verify", "verification lease must be AuthLease")` | P: plugin operation failed。plugin/hookの本文は非表示 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_invoker.py:447](../../../src/image_downloader/plugins/plugin_invoker.py#L447)<br>`PluginInvoker.classify_auth` | `raise self._error("auth_classify_response", "classify_response must return AuthDecision")` | P: plugin operation failed。plugin/hookの本文は非表示 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |

## plugins/plugin_manifest.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [plugins/plugin_manifest.py:70](../../../src/image_downloader/plugins/plugin_manifest.py#L70)<br>`_relative_path` | `raise PluginError("manifest path is invalid")` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_manifest.py:73](../../../src/image_downloader/plugins/plugin_manifest.py#L73)<br>`_relative_path` | `raise PluginError("manifest path escapes plugin directory")` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_manifest.py:75](../../../src/image_downloader/plugins/plugin_manifest.py#L75)<br>`_relative_path` | `raise PluginError(f"manifest path must end in {suffix}")` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_manifest.py:140](../../../src/image_downloader/plugins/plugin_manifest.py#L140)<br>`_manifest_file_tree` | `raise PluginError("manifest file tree is invalid")` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_manifest.py:145](../../../src/image_downloader/plugins/plugin_manifest.py#L145)<br>`_manifest_file_tree` | `raise PluginError("manifest file tree hash is invalid")` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_manifest.py:148](../../../src/image_downloader/plugins/plugin_manifest.py#L148)<br>`_manifest_file_tree` | `raise PluginError("entry and author config must be included in file tree")` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_manifest.py:150](../../../src/image_downloader/plugins/plugin_manifest.py#L150)<br>`_manifest_file_tree` | `raise PluginError("manifest file tree digest is invalid")` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_manifest.py:161](../../../src/image_downloader/plugins/plugin_manifest.py#L161)<br>`_validate_manifest` | `raise PluginError("manifest wrapper is invalid")` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_manifest.py:164](../../../src/image_downloader/plugins/plugin_manifest.py#L164)<br>`_validate_manifest` | `raise PluginError("manifest schema/API is unsupported")` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_manifest.py:174](../../../src/image_downloader/plugins/plugin_manifest.py#L174)<br>`_validate_manifest` | `raise PluginError("manifest identity is invalid")` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_manifest.py:178](../../../src/image_downloader/plugins/plugin_manifest.py#L178)<br>`_validate_manifest` | `raise PluginError("manifest version is not PEP 440") from exc` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_manifest.py:184](../../../src/image_downloader/plugins/plugin_manifest.py#L184)<br>`_validate_manifest` | `raise PluginError("manifest capabilities or priority is invalid")` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_manifest.py:192](../../../src/image_downloader/plugins/plugin_manifest.py#L192)<br>`_validate_manifest` | `raise PluginError("manifest entry is invalid")` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_manifest.py:198](../../../src/image_downloader/plugins/plugin_manifest.py#L198)<br>`_validate_manifest` | `raise PluginError("manifest public key is invalid") from exc` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_manifest.py:200](../../../src/image_downloader/plugins/plugin_manifest.py#L200)<br>`_validate_manifest` | `raise PluginError("manifest key ID is invalid")` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_manifest.py:204](../../../src/image_downloader/plugins/plugin_manifest.py#L204)<br>`_validate_manifest` | `raise PluginError("manifest signature is invalid") from exc` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_manifest.py:206](../../../src/image_downloader/plugins/plugin_manifest.py#L206)<br>`_validate_manifest` | `raise PluginError("manifest signature is invalid")` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_manifest.py:227](../../../src/image_downloader/plugins/plugin_manifest.py#L227)<br>`_validate_relaxed_manifest` | `raise PluginError("manifest wrapper is invalid")` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_manifest.py:230](../../../src/image_downloader/plugins/plugin_manifest.py#L230)<br>`_validate_relaxed_manifest` | `raise PluginError("manifest signature is invalid")` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_manifest.py:234](../../../src/image_downloader/plugins/plugin_manifest.py#L234)<br>`_validate_relaxed_manifest` | `raise PluginError("manifest identity is invalid")` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_manifest.py:242](../../../src/image_downloader/plugins/plugin_manifest.py#L242)<br>`_validate_relaxed_manifest` | `raise PluginError("manifest entry is invalid")` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_manifest.py:247](../../../src/image_downloader/plugins/plugin_manifest.py#L247)<br>`_validate_relaxed_manifest` | `raise PluginError("manifest capabilities or priority is invalid")` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_manifest.py:266](../../../src/image_downloader/plugins/plugin_manifest.py#L266)<br>`read_manifest` | `raise PluginError(str(exc)) from exc` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_manifest.py:280](../../../src/image_downloader/plugins/plugin_manifest.py#L280)<br>`author_settings` | `raise PluginError("plugin author config must be a regular non-link file")` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_manifest.py:286](../../../src/image_downloader/plugins/plugin_manifest.py#L286)<br>`author_settings` | `raise PluginError("plugin author YAML is invalid") from exc` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_manifest.py:292](../../../src/image_downloader/plugins/plugin_manifest.py#L292)<br>`author_settings` | `raise PluginError("plugin author YAML must contain config and optional authentication/endpoints mappings")` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |

## plugins/plugin_validation.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [plugins/plugin_validation.py:43](../../../src/image_downloader/plugins/plugin_validation.py#L43)<br>`validate_plugin_data` | `raise plugin_error(plugin_id, hook, "invalid structured plugin data") from exc` | P: plugin operation failed。plugin/hookの本文は非表示 | manifest/リクエスト検証、共有DTOの検証 |
| [plugins/plugin_validation.py:48](../../../src/image_downloader/plugins/plugin_validation.py#L48)<br>`validate_manifest` | `raise plugin_error(plugin_id, hook, "inspect must return DownloadManifest")` | P: plugin operation failed。plugin/hookの本文は非表示 | manifest/リクエスト検証、共有DTOの検証 |
| [plugins/plugin_validation.py:52](../../../src/image_downloader/plugins/plugin_validation.py#L52)<br>`validate_manifest` | `raise plugin_error(plugin_id, hook, "inspect returned an invalid title")` | P: plugin operation failed。plugin/hookの本文は非表示 | manifest/リクエスト検証、共有DTOの検証 |
| [plugins/plugin_validation.py:55](../../../src/image_downloader/plugins/plugin_validation.py#L55)<br>`validate_manifest` | `raise plugin_error(plugin_id, hook, "inspect returned invalid manifest metadata")` | P: plugin operation failed。plugin/hookの本文は非表示 | manifest/リクエスト検証、共有DTOの検証 |
| [plugins/plugin_validation.py:57](../../../src/image_downloader/plugins/plugin_validation.py#L57)<br>`validate_manifest` | `raise plugin_error(plugin_id, hook, "inspect returned invalid manifest metadata")` | P: plugin operation failed。plugin/hookの本文は非表示 | manifest/リクエスト検証、共有DTOの検証 |
| [plugins/plugin_validation.py:59](../../../src/image_downloader/plugins/plugin_validation.py#L59)<br>`validate_manifest` | `raise plugin_error(plugin_id, hook, "inspect returned invalid allow_empty_chapters")` | P: plugin operation failed。plugin/hookの本文は非表示 | manifest/リクエスト検証、共有DTOの検証 |
| [plugins/plugin_validation.py:62](../../../src/image_downloader/plugins/plugin_validation.py#L62)<br>`validate_manifest` | `raise plugin_error(plugin_id, hook, f"inspect returned an invalid chapter at chapters[{chapter_index}]")` | P: plugin operation failed。plugin/hookの本文は非表示 | manifest/リクエスト検証、共有DTOの検証 |
| [plugins/plugin_validation.py:70](../../../src/image_downloader/plugins/plugin_validation.py#L70)<br>`validate_chapter` | `raise plugin_error(plugin_id, hook, f"inspect returned an invalid chapter number at chapters[{chapter_index}]")` | P: plugin operation failed。plugin/hookの本文は非表示 | manifest/リクエスト検証、共有DTOの検証 |
| [plugins/plugin_validation.py:72](../../../src/image_downloader/plugins/plugin_validation.py#L72)<br>`validate_chapter` | `raise plugin_error(plugin_id, hook, f"inspect returned invalid chapter text at chapters[{chapter_index}]")` | P: plugin operation failed。plugin/hookの本文は非表示 | manifest/リクエスト検証、共有DTOの検証 |
| [plugins/plugin_validation.py:74](../../../src/image_downloader/plugins/plugin_validation.py#L74)<br>`validate_chapter` | `raise plugin_error(plugin_id, hook, f"inspect returned an invalid chapter ID at chapters[{chapter_index}]")` | P: plugin operation failed。plugin/hookの本文は非表示 | manifest/リクエスト検証、共有DTOの検証 |
| [plugins/plugin_validation.py:76](../../../src/image_downloader/plugins/plugin_validation.py#L76)<br>`validate_chapter` | `raise plugin_error(plugin_id, hook, "inspect returned invalid allow_empty_images")` | P: plugin operation failed。plugin/hookの本文は非表示 | manifest/リクエスト検証、共有DTOの検証 |
| [plugins/plugin_validation.py:80](../../../src/image_downloader/plugins/plugin_validation.py#L80)<br>`validate_chapter` | `raise plugin_error(plugin_id, hook, f"inspect returned an invalid image at {path}")` | P: plugin operation failed。plugin/hookの本文は非表示 | manifest/リクエスト検証、共有DTOの検証 |
| [plugins/plugin_validation.py:88](../../../src/image_downloader/plugins/plugin_validation.py#L88)<br>`validate_publication` | `raise plugin_error(plugin_id, hook, "inspect returned invalid publication fields") from exc` | P: plugin operation failed。plugin/hookの本文は非表示 | manifest/リクエスト検証、共有DTOの検証 |
| [plugins/plugin_validation.py:96](../../../src/image_downloader/plugins/plugin_validation.py#L96)<br>`validate_image` | `raise plugin_error(plugin_id, hook, f"inspect returned an invalid image index at {path}")` | P: plugin operation failed。plugin/hookの本文は非表示 | manifest/リクエスト検証、共有DTOの検証 |
| [plugins/plugin_validation.py:102](../../../src/image_downloader/plugins/plugin_validation.py#L102)<br>`validate_image` | `raise plugin_error(plugin_id, hook, f"inspect returned an invalid image ID at {path}")` | P: plugin operation failed。plugin/hookの本文は非表示 | manifest/リクエスト検証、共有DTOの検証 |
| [plugins/plugin_validation.py:109](../../../src/image_downloader/plugins/plugin_validation.py#L109)<br>`validate_image` | `raise plugin_error(plugin_id, hook, f"inspect returned an invalid original filename at {path}")` | P: plugin operation failed。plugin/hookの本文は非表示 | manifest/リクエスト検証、共有DTOの検証 |
| [plugins/plugin_validation.py:114](../../../src/image_downloader/plugins/plugin_validation.py#L114)<br>`validate_update_snapshot` | `raise plugin_error(plugin_id, hook, "check_updates must return UpdateSnapshot")` | P: plugin operation failed。plugin/hookの本文は非表示 | 共有関数。workflow/画像取得後/保存時の検出も含む |
| [plugins/plugin_validation.py:117](../../../src/image_downloader/plugins/plugin_validation.py#L117)<br>`validate_update_snapshot` | `raise plugin_error(plugin_id, hook, "check_updates returned an invalid checked_at value")` | P: plugin operation failed。plugin/hookの本文は非表示 | 共有関数。workflow/画像取得後/保存時の検出も含む |
| [plugins/plugin_validation.py:120](../../../src/image_downloader/plugins/plugin_validation.py#L120)<br>`validate_update_snapshot` | `raise plugin_error(plugin_id, hook, f"check_updates returned an invalid candidate at candidates[{index}]")` | P: plugin operation failed。plugin/hookの本文は非表示 | 共有関数。workflow/画像取得後/保存時の検出も含む |
| [plugins/plugin_validation.py:128](../../../src/image_downloader/plugins/plugin_validation.py#L128)<br>`validate_update_snapshot` | `raise plugin_error(plugin_id, hook, f"check_updates returned an invalid content ID at candidates[{index}]")` | P: plugin operation failed。plugin/hookの本文は非表示 | 共有関数。workflow/画像取得後/保存時の検出も含む |
| [plugins/plugin_validation.py:130](../../../src/image_downloader/plugins/plugin_validation.py#L130)<br>`validate_update_snapshot` | `raise plugin_error(plugin_id, hook, f"check_updates returned an invalid revision at candidates[{index}]")` | P: plugin operation failed。plugin/hookの本文は非表示 | 共有関数。workflow/画像取得後/保存時の検出も含む |
| [plugins/plugin_validation.py:138](../../../src/image_downloader/plugins/plugin_validation.py#L138)<br>`validate_request` | `raise plugin_error(plugin_id, hook, f"{hook} must return {expected}")` | P: plugin operation failed。plugin/hookの本文は非表示 | manifest/リクエスト検証、共有DTOの検証 |
| [plugins/plugin_validation.py:141](../../../src/image_downloader/plugins/plugin_validation.py#L141)<br>`validate_request` | `raise plugin_error(plugin_id, hook, f"{hook} returned an invalid HTTP method")` | P: plugin operation failed。plugin/hookの本文は非表示 | manifest/リクエスト検証、共有DTOの検証 |
| [plugins/plugin_validation.py:149](../../../src/image_downloader/plugins/plugin_validation.py#L149)<br>`validate_request` | `raise plugin_error(plugin_id, hook, f"{hook} returned invalid request flags")` | P: plugin operation failed。plugin/hookの本文は非表示 | manifest/リクエスト検証、共有DTOの検証 |
| [plugins/plugin_validation.py:163](../../../src/image_downloader/plugins/plugin_validation.py#L163)<br>`validate_image_fetch_request` | `raise plugin_error(plugin_id, hook, f"{hook} must return {expected}")` | P: plugin operation failed。plugin/hookの本文は非表示 | manifest/リクエスト検証、共有DTOの検証 |
| [plugins/plugin_validation.py:168](../../../src/image_downloader/plugins/plugin_validation.py#L168)<br>`validate_artifact` | `raise plugin_error(plugin_id, hook, f"{hook} must return ImageArtifact")` | P: plugin operation failed。plugin/hookの本文は非表示 | 共有関数。workflow/画像取得後/保存時の検出も含む |
| [plugins/plugin_validation.py:170](../../../src/image_downloader/plugins/plugin_validation.py#L170)<br>`validate_artifact` | `raise plugin_error(plugin_id, hook, f"{hook} returned invalid image data")` | P: plugin operation failed。plugin/hookの本文は非表示 | 共有関数。workflow/画像取得後/保存時の検出も含む |
| [plugins/plugin_validation.py:173](../../../src/image_downloader/plugins/plugin_validation.py#L173)<br>`validate_artifact` | `raise plugin_error(plugin_id, hook, f"{hook} returned an invalid image ID")` | P: plugin operation failed。plugin/hookの本文は非表示 | 共有関数。workflow/画像取得後/保存時の検出も含む |
| [plugins/plugin_validation.py:175](../../../src/image_downloader/plugins/plugin_validation.py#L175)<br>`validate_artifact` | `raise plugin_error(plugin_id, hook, f"{hook} returned an invalid extension")` | P: plugin operation failed。plugin/hookの本文は非表示 | 共有関数。workflow/画像取得後/保存時の検出も含む |
| [plugins/plugin_validation.py:177](../../../src/image_downloader/plugins/plugin_validation.py#L177)<br>`validate_artifact` | `raise plugin_error(plugin_id, hook, f"{hook} returned an invalid history")` | P: plugin operation failed。plugin/hookの本文は非表示 | 共有関数。workflow/画像取得後/保存時の検出も含む |
| [plugins/plugin_validation.py:184](../../../src/image_downloader/plugins/plugin_validation.py#L184)<br>`validate_save_options` | `raise plugin_error(plugin_id, hook, "image_save_options must return ImageSaveOptions or None")` | P: plugin operation failed。plugin/hookの本文は非表示 | 共有関数。workflow/画像取得後/保存時の検出も含む |
| [plugins/plugin_validation.py:193](../../../src/image_downloader/plugins/plugin_validation.py#L193)<br>`validate_save_options` | `raise plugin_error(plugin_id, hook, f"invalid save option: {name}")` | P: plugin operation failed。plugin/hookの本文は非表示 | 共有関数。workflow/画像取得後/保存時の検出も含む |
| [plugins/plugin_validation.py:197](../../../src/image_downloader/plugins/plugin_validation.py#L197)<br>`validate_save_options` | `raise plugin_error(plugin_id, hook, f"invalid save option: {name}")` | P: plugin operation failed。plugin/hookの本文は非表示 | 共有関数。workflow/画像取得後/保存時の検出も含む |
| [plugins/plugin_validation.py:202](../../../src/image_downloader/plugins/plugin_validation.py#L202)<br>`validate_http_url` | `raise plugin_error(plugin_id, hook, message)` | P: plugin operation failed。plugin/hookの本文は非表示 | manifest/リクエスト検証、共有DTOの検証 |
| [plugins/plugin_validation.py:205](../../../src/image_downloader/plugins/plugin_validation.py#L205)<br>`validate_http_url` | `raise plugin_error(plugin_id, hook, message)` | P: plugin operation failed。plugin/hookの本文は非表示 | manifest/リクエスト検証、共有DTOの検証 |
| [plugins/plugin_validation.py:210](../../../src/image_downloader/plugins/plugin_validation.py#L210)<br>`validate_locator` | `raise plugin_error(plugin_id, hook, message)` | P: plugin operation failed。plugin/hookの本文は非表示 | manifest/リクエスト検証、共有DTOの検証 |
| [plugins/plugin_validation.py:215](../../../src/image_downloader/plugins/plugin_validation.py#L215)<br>`validate_string_mapping` | `raise plugin_error(plugin_id, hook, message)` | P: plugin operation failed。plugin/hookの本文は非表示 | manifest/リクエスト検証、共有DTOの検証 |
| [plugins/plugin_validation.py:217](../../../src/image_downloader/plugins/plugin_validation.py#L217)<br>`validate_string_mapping` | `raise plugin_error(plugin_id, hook, message)` | P: plugin operation failed。plugin/hookの本文は非表示 | manifest/リクエスト検証、共有DTOの検証 |

## plugins/plugin_verification.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [plugins/plugin_verification.py:25](../../../src/image_downloader/plugins/plugin_verification.py#L25)<br>`collect_plugin_file_tree` | `raise PluginError("plugin tree contains a link or reparse point")` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_verification.py:29](../../../src/image_downloader/plugins/plugin_verification.py#L29)<br>`collect_plugin_file_tree` | `raise PluginError("plugin tree contains a link or reparse point")` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_verification.py:33](../../../src/image_downloader/plugins/plugin_verification.py#L33)<br>`collect_plugin_file_tree` | `raise PluginError("plugin tree contains a link or reparse point")` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_verification.py:55](../../../src/image_downloader/plugins/plugin_verification.py#L55)<br>`_verified_plugin_tree` | `raise PluginError("manifest file tree is invalid")` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_verification.py:58](../../../src/image_downloader/plugins/plugin_verification.py#L58)<br>`_verified_plugin_tree` | `raise PluginError("plugin file tree hash does not match")` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_verification.py:71](../../../src/image_downloader/plugins/plugin_verification.py#L71)<br>`verify_plugin_signature` | `raise ValueError("signature missing")` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_verification.py:74](../../../src/image_downloader/plugins/plugin_verification.py#L74)<br>`verify_plugin_signature` | `raise ValueError("public key missing")` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_verification.py:80](../../../src/image_downloader/plugins/plugin_verification.py#L80)<br>`verify_plugin_signature` | `raise PluginError("plugin signature is invalid") from exc` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_verification.py:130](../../../src/image_downloader/plugins/plugin_verification.py#L130)<br>`_verify_manifest_with_tree` | `raise PluginError("plugin catalog is unavailable")` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_verification.py:133](../../../src/image_downloader/plugins/plugin_verification.py#L133)<br>`_verify_manifest_with_tree` | `raise PluginError("plugin is not trusted")` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_verification.py:147](../../../src/image_downloader/plugins/plugin_verification.py#L147)<br>`_verify_manifest_with_tree` | `raise PluginError("plugin catalog pin does not match manifest")` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/plugin_verification.py:150](../../../src/image_downloader/plugins/plugin_verification.py#L150)<br>`_verify_manifest_with_tree` | `raise PluginError("plugin catalog pin does not match manifest")` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |

## plugins/runtime.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [plugins/runtime.py:114](../../../src/image_downloader/plugins/runtime.py#L114)<br>`PluginSelector.select` | `raise PluginError("no plugin can handle URL")` | P: plugin operation failed | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/runtime.py:117](../../../src/image_downloader/plugins/runtime.py#L117)<br>`PluginSelector.select` | `raise PluginError("no enabled site plugin matched and generic fallback is disabled")` | P: plugin operation failed | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/runtime.py:131](../../../src/image_downloader/plugins/runtime.py#L131)<br>`PluginSelector._winner` | `raise PluginError("plugin priority conflict for URL")` | P: plugin operation failed | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/runtime.py:138](../../../src/image_downloader/plugins/runtime.py#L138)<br>`PluginSelector._fallback` | `raise PluginError("generic fallback is unavailable")` | P: plugin operation failed | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/runtime.py:188](../../../src/image_downloader/plugins/runtime.py#L188)<br>`PluginRuntime.validate_settings` | `raise ConfigurationError(f"plugin_settings contains unknown plugin ID: {sorted(invalid)[0]}")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/runtime.py:191](../../../src/image_downloader/plugins/runtime.py#L191)<br>`PluginRuntime.validate_settings` | `raise ConfigurationError("core.generic-html accepts only auth_access and host_groups in plugin_settings")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/runtime.py:203](../../../src/image_downloader/plugins/runtime.py#L203)<br>`PluginRuntime.validate_settings` | `raise ConfigurationError(f"image processor {record.id} cannot declare auth_access or host_groups")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/runtime.py:209](../../../src/image_downloader/plugins/runtime.py#L209)<br>`PluginRuntime.validate_settings` | `raise ConfigurationError(f"configured image processor is unavailable: {plugin_id}")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/runtime.py:218](../../../src/image_downloader/plugins/runtime.py#L218)<br>`PluginRuntime.validate_settings` | `raise ConfigurationError(f"transport metadata processor is unavailable: {processor_id}")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/runtime.py:222](../../../src/image_downloader/plugins/runtime.py#L222)<br>`PluginRuntime.validate_settings` | `raise ConfigurationError(f"transport metadata site plugin is unavailable: {site_id}")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/runtime.py:238](../../../src/image_downloader/plugins/runtime.py#L238)<br>`PluginRuntime.effective_config` | `raise ConfigurationError(f"runtime plugin override for {record.id} must be a mapping")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/runtime.py:252](../../../src/image_downloader/plugins/runtime.py#L252)<br>`PluginRuntime.effective_download_policy` | `raise ConfigurationError(f"runtime download policy override for {record.id} must be a mapping")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/runtime.py:257](../../../src/image_downloader/plugins/runtime.py#L257)<br>`PluginRuntime.effective_download_policy` | `raise ConfigurationError(f"runtime download policy override for {record.id} is invalid") from exc` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/runtime.py:285](../../../src/image_downloader/plugins/runtime.py#L285)<br>`PluginRuntime.effective_connections` | `raise configuration_error(diagnostic.message, kind, **details) from exc` | V: 診断付き。通常はmessage、JSONはdetailsも保持 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/runtime.py:290](../../../src/image_downloader/plugins/runtime.py#L290)<br>`PluginRuntime.effective_connections` | `raise validation_diagnostic(issue) from exc` | V: 診断付き。通常はmessage、JSONはdetailsも保持 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/runtime.py:292](../../../src/image_downloader/plugins/runtime.py#L292)<br>`PluginRuntime.effective_connections` | `raise ConfigurationError(f"authentication/endpoints configuration for {record.id} is invalid") from exc` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/runtime.py:303](../../../src/image_downloader/plugins/runtime.py#L303)<br>`PluginRuntime.validate_download_policy_overrides` | `raise ConfigurationError(f"runtime download policy targets an unselected plugin: {sorted(unexpected)[0]}")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/runtime.py:305](../../../src/image_downloader/plugins/runtime.py#L305)<br>`PluginRuntime.validate_download_policy_overrides` | `raise ConfigurationError("runtime download policy override must be a mapping")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/runtime.py:323](../../../src/image_downloader/plugins/runtime.py#L323)<br>`PluginRuntime.validate_operation_overrides` | `raise ConfigurationError(f"runtime plugin config targets an unselected plugin: {sorted(unexpected)[0]}")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/runtime.py:325](../../../src/image_downloader/plugins/runtime.py#L325)<br>`PluginRuntime.validate_operation_overrides` | `raise ConfigurationError("runtime plugin override must be a mapping")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/runtime.py:348](../../../src/image_downloader/plugins/runtime.py#L348)<br>`PluginRuntime.validate_candidate_overrides` | `raise ConfigurationError(f"runtime plugin config targets an unavailable plugin: {sorted(unexpected)[0]}")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/runtime.py:350](../../../src/image_downloader/plugins/runtime.py#L350)<br>`PluginRuntime.validate_candidate_overrides` | `raise ConfigurationError("runtime plugin override must be a mapping")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/runtime.py:438](../../../src/image_downloader/plugins/runtime.py#L438)<br>`PluginRuntime.resolve` | `raise ConfigurationError("force_plugin requires plugin_id")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/runtime.py:459](../../../src/image_downloader/plugins/runtime.py#L459)<br>`PluginRuntime.resolve` | `raise ConfigurationError(f"requested site plugin is unavailable: {plugin_id}")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/runtime.py:474](../../../src/image_downloader/plugins/runtime.py#L474)<br>`PluginRuntime.resolve` | `raise PluginError("requested plugin did not match URL")` | P: plugin operation failed | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/runtime.py:486](../../../src/image_downloader/plugins/runtime.py#L486)<br>`PluginRuntime.processor` | `raise ConfigurationError(f"configured image processor is unavailable: {plugin_id}")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |

## plugins/source_loader.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [plugins/source_loader.py:32](../../../src/image_downloader/plugins/source_loader.py#L32)<br>`_SourceContext.check_directory` | `raise PluginError("plugin import directory is unsafe") from exc` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/source_loader.py:47](../../../src/image_downloader/plugins/source_loader.py#L47)<br>`_SourceContext.read_source` | `raise PluginError("plugin source changed before read")` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/source_loader.py:57](../../../src/image_downloader/plugins/source_loader.py#L57)<br>`_SourceContext.read_source` | `raise PluginError("plugin source changed during read")` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/source_loader.py:59](../../../src/image_downloader/plugins/source_loader.py#L59)<br>`_SourceContext.read_source` | `raise PluginError("plugin source cannot be read safely") from exc` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/source_loader.py:63](../../../src/image_downloader/plugins/source_loader.py#L63)<br>`_SourceContext.read_source` | `raise PluginError("plugin source is not in the verified file tree")` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/source_loader.py:65](../../../src/image_downloader/plugins/source_loader.py#L65)<br>`_SourceContext.read_source` | `raise PluginError("plugin source hash does not match the verified file tree")` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/source_loader.py:115](../../../src/image_downloader/plugins/source_loader.py#L115)<br>`_NamespaceFinder.find_spec` | `raise PluginError("plugin import package path is unavailable")` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/source_loader.py:121](../../../src/image_downloader/plugins/source_loader.py#L121)<br>`_NamespaceFinder.find_spec` | `raise ModuleNotFoundError(f"No module named {fullname!r}", name=fullname)` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [plugins/source_loader.py:128](../../../src/image_downloader/plugins/source_loader.py#L128)<br>`_NamespaceFinder.find_spec` | `raise PluginError("plugin modules must use Python source; bytecode and native extensions are unsupported")` | 探索/prepareではD。再生成や遅延importの失敗は呼出し境界次第 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |

## storage/cookies.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [storage/cookies.py:45](../../../src/image_downloader/storage/cookies.py#L45)<br>`CookieStore.__init__` | `raise ValueError("CookieStore filesystem must match its profile store")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/cookies.py:73](../../../src/image_downloader/storage/cookies.py#L73)<br>`CookieStore._load_unlocked` | `raise AuthenticationError("encrypted cookie file cannot be decrypted") from None` | A: authentication failed | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/cookies.py:87](../../../src/image_downloader/storage/cookies.py#L87)<br>`CookieStore._save_unlocked` | `raise AuthenticationError("could not persist encrypted cookie file") from None` | A: authentication failed | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [storage/cookies.py:91](../../../src/image_downloader/storage/cookies.py#L91)<br>`CookieStore.export_file` | `raise AuthenticationError("cookie export passphrase is required")` | A: authentication failed | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [storage/cookies.py:98](../../../src/image_downloader/storage/cookies.py#L98)<br>`CookieStore.export_file` | `raise AuthenticationError("could not write cookie export") from exc` | A: authentication failed | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [storage/cookies.py:102](../../../src/image_downloader/storage/cookies.py#L102)<br>`CookieStore.import_file` | `raise AuthenticationError("cookie import passphrase is required")` | A: authentication failed | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [storage/cookies.py:107](../../../src/image_downloader/storage/cookies.py#L107)<br>`CookieStore.import_file` | `raise StorageError("could not read cookie import") from exc` | storage_error: storage operation failed | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [storage/cookies.py:113](../../../src/image_downloader/storage/cookies.py#L113)<br>`CookieStore.import_file` | `raise AuthenticationError("cookie import cannot be decrypted") from None` | A: authentication failed | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [storage/cookies.py:141](../../../src/image_downloader/storage/cookies.py#L141)<br>`CookieStore._discover_browser` | `raise AuthenticationError("browser cookie import requires browser-cookie3") from exc` | A: authentication failed | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [storage/cookies.py:227](../../../src/image_downloader/storage/cookies.py#L227)<br>`_normalize_browser_cookies` | `raise AuthenticationError("browser cookie data is invalid") from None` | A: authentication failed | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [storage/cookies.py:233](../../../src/image_downloader/storage/cookies.py#L233)<br>`_encrypt` | `raise AuthenticationError("cookie encryption key is missing")` | A: authentication failed | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [storage/cookies.py:245](../../../src/image_downloader/storage/cookies.py#L245)<br>`_object` | `raise ValueError("cookie data must be an object")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/cookies.py:252](../../../src/image_downloader/storage/cookies.py#L252)<br>`_binary_field` | `raise ValueError("invalid cookie binary field")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/cookies.py:259](../../../src/image_downloader/storage/cookies.py#L259)<br>`_export_salt` | `raise ValueError("unsupported cookie export")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [storage/cookies.py:262](../../../src/image_downloader/storage/cookies.py#L262)<br>`_export_salt` | `raise ValueError("invalid cookie export salt")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 共有関数の保守/保存/管理経路。通常の開始前の主対象外 |
| [storage/cookies.py:269](../../../src/image_downloader/storage/cookies.py#L269)<br>`_decrypt` | `raise ValueError("unsupported cookie format")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/cookies.py:271](../../../src/image_downloader/storage/cookies.py#L271)<br>`_decrypt` | `raise ValueError("unsupported cookie cipher")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/cookies.py:275](../../../src/image_downloader/storage/cookies.py#L275)<br>`_decrypt` | `raise ValueError("invalid cookie encrypted data")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/cookies.py:296](../../../src/image_downloader/storage/cookies.py#L296)<br>`_deserialize` | `raise ValueError("cookie payload must be a list")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/cookies.py:300](../../../src/image_downloader/storage/cookies.py#L300)<br>`_deserialize` | `raise ValueError("invalid cookie item")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/cookies.py:326](../../../src/image_downloader/storage/cookies.py#L326)<br>`_string_field` | `raise ValueError("invalid cookie string field")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/cookies.py:334](../../../src/image_downloader/storage/cookies.py#L334)<br>`_bool_field` | `raise ValueError("invalid cookie boolean field")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/cookies.py:368](../../../src/image_downloader/storage/cookies.py#L368)<br>`_cookie_from_record` | `raise ValueError("invalid cookie value")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/cookies.py:373](../../../src/image_downloader/storage/cookies.py#L373)<br>`_cookie_from_record` | `raise ValueError("invalid cookie expiry")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/cookies.py:376](../../../src/image_downloader/storage/cookies.py#L376)<br>`_cookie_from_record` | `raise ValueError("invalid cookie attributes")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |

## storage/filesystem.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [storage/filesystem.py:57](../../../src/image_downloader/storage/filesystem.py#L57)<br>`FileSystem.__init__` | `raise ValueError("FileSystem root must be absolute")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/filesystem.py:120](../../../src/image_downloader/storage/filesystem.py#L120)<br>`FileSystem.read_bytes_bounded` | `raise ValueError("byte limit must be non-negative")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/filesystem.py:125](../../../src/image_downloader/storage/filesystem.py#L125)<br>`FileSystem.read_bytes_bounded` | `raise StorageSafetyError("storage file changed before read")` | storage_safety_error: storage operation would escape its trusted root | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/filesystem.py:130](../../../src/image_downloader/storage/filesystem.py#L130)<br>`FileSystem.read_bytes_bounded` | `raise StorageSafetyError("additional file exceeds the configured size limit")` | storage_safety_error: storage operation would escape its trusted root | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/filesystem.py:147](../../../src/image_downloader/storage/filesystem.py#L147)<br>`FileSystem._write_bytes_atomic` | `raise StorageSafetyError("storage parent disappeared during write")` | storage_safety_error: storage operation would escape its trusted root | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/filesystem.py:175](../../../src/image_downloader/storage/filesystem.py#L175)<br>`FileSystem._write_bytes_atomic` | `raise StorageSafetyError("file was published but its temporary link could not be removed")` | storage_safety_error: storage operation would escape its trusted root | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/filesystem.py:185](../../../src/image_downloader/storage/filesystem.py#L185)<br>`FileSystem.open_text_append` | `raise StorageSafetyError("storage parent disappeared during append")` | storage_safety_error: storage operation would escape its trusted root | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/filesystem.py:193](../../../src/image_downloader/storage/filesystem.py#L193)<br>`FileSystem.open_text_append` | `raise StorageSafetyError("storage file changed during append")` | storage_safety_error: storage operation would escape its trusted root | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/filesystem.py:212](../../../src/image_downloader/storage/filesystem.py#L212)<br>`FileSystem._parts` | `raise StorageSafetyError("storage path must be a non-empty relative path")` | storage_safety_error: storage operation would escape its trusted root | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/filesystem.py:215](../../../src/image_downloader/storage/filesystem.py#L215)<br>`FileSystem._parts` | `raise StorageSafetyError("storage path must be a non-empty relative path")` | storage_safety_error: storage operation would escape its trusted root | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/filesystem.py:218](../../../src/image_downloader/storage/filesystem.py#L218)<br>`FileSystem._parts` | `raise StorageSafetyError("storage path contains an unsafe component")` | storage_safety_error: storage operation would escape its trusted root | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/filesystem.py:225](../../../src/image_downloader/storage/filesystem.py#L225)<br>`FileSystem._assert_safe_ancestors` | `raise StorageSafetyError("storage path escapes root") from exc` | storage_safety_error: storage operation would escape its trusted root | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/filesystem.py:235](../../../src/image_downloader/storage/filesystem.py#L235)<br>`FileSystem._require_regular_file` | `raise FileNotFoundError(path)` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/filesystem.py:242](../../../src/image_downloader/storage/filesystem.py#L242)<br>`FileSystem._assert_directory` | `raise StorageSafetyError(f"storage directory is unsafe: {path}")` | storage_safety_error: storage operation would escape its trusted root | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/filesystem.py:246](../../../src/image_downloader/storage/filesystem.py#L246)<br>`FileSystem._assert_regular` | `raise StorageSafetyError(f"storage file is unsafe: {path}")` | storage_safety_error: storage operation would escape its trusted root | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/filesystem.py:265](../../../src/image_downloader/storage/filesystem.py#L265)<br>`FileSystem._assert_same` | `raise StorageSafetyError("storage path changed during operation")` | storage_safety_error: storage operation would escape its trusted root | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/filesystem.py:289](../../../src/image_downloader/storage/filesystem.py#L289)<br>`_remove_temporary` | `raise interruption` | 既存例外の再伝播または呼出し元依存。scopeと本文の主一覧を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |

## storage/interprocess_lock.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [storage/interprocess_lock.py:53](../../../src/image_downloader/storage/interprocess_lock.py#L53)<br>`_directory_state` | `raise OSError(errno.EINVAL, "unsafe inter-process lock directory")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/interprocess_lock.py:59](../../../src/image_downloader/storage/interprocess_lock.py#L59)<br>`_check_directory` | `raise OSError(errno.EIO, "inter-process lock directory changed")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/interprocess_lock.py:64](../../../src/image_downloader/storage/interprocess_lock.py#L64)<br>`_check_regular` | `raise OSError(errno.EINVAL, "unsafe inter-process lock file")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/interprocess_lock.py:78](../../../src/image_downloader/storage/interprocess_lock.py#L78)<br>`_write_lock_byte` | `raise OSError(errno.EIO, "incomplete lock initialization write")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/interprocess_lock.py:114](../../../src/image_downloader/storage/interprocess_lock.py#L114)<br>`_open_existing_append` | `raise _LockOpenError(error) from error` | 既存例外の再伝播または呼出し元依存。scopeと本文の主一覧を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/interprocess_lock.py:125](../../../src/image_downloader/storage/interprocess_lock.py#L125)<br>`_remove_owned_temporary` | `raise OSError(errno.EIO, "temporary lock file changed")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/interprocess_lock.py:152](../../../src/image_downloader/storage/interprocess_lock.py#L152)<br>`_publish_windows_lock_file` | `raise OSError(errno.EIO, "temporary lock file changed before publication")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/interprocess_lock.py:161](../../../src/image_downloader/storage/interprocess_lock.py#L161)<br>`_publish_windows_lock_file` | `raise FileNotFoundError(errno.ENOENT, "published lock file disappeared") from None` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/interprocess_lock.py:247](../../../src/image_downloader/storage/interprocess_lock.py#L247)<br>`InterProcessFileLock.__init__` | `raise ValueError("lock timeout must be finite and nonnegative")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/interprocess_lock.py:255](../../../src/image_downloader/storage/interprocess_lock.py#L255)<br>`InterProcessFileLock.acquire` | `raise InterProcessLockError("inter-process file lock is already acquired")` | interprocess_lock_error: inter-process lock operation failed | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/interprocess_lock.py:264](../../../src/image_downloader/storage/interprocess_lock.py#L264)<br>`InterProcessFileLock.acquire` | `raise InterProcessLockError(f"timed out acquiring inter-process file lock: {self.path}")` | interprocess_lock_error: inter-process lock operation failed | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/interprocess_lock.py:273](../../../src/image_downloader/storage/interprocess_lock.py#L273)<br>`InterProcessFileLock.acquire` | `raise InterProcessLockError(f"cannot acquire inter-process file lock: {self.path}") from exc` | interprocess_lock_error: inter-process lock operation failed | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/interprocess_lock.py:279](../../../src/image_downloader/storage/interprocess_lock.py#L279)<br>`InterProcessFileLock.acquire_async` | `raise InterProcessLockError("inter-process file lock is already acquired")` | interprocess_lock_error: inter-process lock operation failed | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/interprocess_lock.py:288](../../../src/image_downloader/storage/interprocess_lock.py#L288)<br>`InterProcessFileLock.acquire_async` | `raise InterProcessLockError(f"timed out acquiring inter-process file lock: {self.path}")` | interprocess_lock_error: inter-process lock operation failed | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/interprocess_lock.py:297](../../../src/image_downloader/storage/interprocess_lock.py#L297)<br>`InterProcessFileLock.acquire_async` | `raise InterProcessLockError(f"cannot acquire inter-process file lock: {self.path}") from exc` | interprocess_lock_error: inter-process lock operation failed | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/interprocess_lock.py:313](../../../src/image_downloader/storage/interprocess_lock.py#L313)<br>`InterProcessFileLock.release` | `raise InterProcessLockError(f"cannot release inter-process file lock: {self.path}") from exc` | interprocess_lock_error: inter-process lock operation failed | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/interprocess_lock.py:332](../../../src/image_downloader/storage/interprocess_lock.py#L332)<br>`InterProcessFileLock._open_for_acquisition` | `raise primary` | 既存例外の再伝播または呼出し元依存。scopeと本文の主一覧を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/interprocess_lock.py:338](../../../src/image_downloader/storage/interprocess_lock.py#L338)<br>`InterProcessFileLock._open_for_acquisition` | `raise primary` | 既存例外の再伝播または呼出し元依存。scopeと本文の主一覧を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/interprocess_lock.py:348](../../../src/image_downloader/storage/interprocess_lock.py#L348)<br>`InterProcessFileLock._open_for_acquisition_async` | `raise primary` | 既存例外の再伝播または呼出し元依存。scopeと本文の主一覧を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/interprocess_lock.py:354](../../../src/image_downloader/storage/interprocess_lock.py#L354)<br>`InterProcessFileLock._open_for_acquisition_async` | `raise primary` | 既存例外の再伝播または呼出し元依存。scopeと本文の主一覧を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/interprocess_lock.py:364](../../../src/image_downloader/storage/interprocess_lock.py#L364)<br>`InterProcessFileLock._open_windows_stream` | `raise FileNotFoundError(errno.ENOENT, "published lock file disappeared")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/interprocess_lock.py:373](../../../src/image_downloader/storage/interprocess_lock.py#L373)<br>`InterProcessFileLock._open_verified_windows_stream` | `raise FileNotFoundError(errno.ENOENT, "published lock file disappeared")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/interprocess_lock.py:375](../../../src/image_downloader/storage/interprocess_lock.py#L375)<br>`InterProcessFileLock._open_verified_windows_stream` | `raise OSError(errno.EIO, "inter-process lock file changed before open")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/interprocess_lock.py:380](../../../src/image_downloader/storage/interprocess_lock.py#L380)<br>`InterProcessFileLock._open_verified_windows_stream` | `raise _LockOpenError(failure.cause, retry) from failure.cause` | 既存例外の再伝播または呼出し元依存。scopeと本文の主一覧を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [storage/interprocess_lock.py:387](../../../src/image_downloader/storage/interprocess_lock.py#L387)<br>`InterProcessFileLock._open_verified_windows_stream` | `raise OSError(errno.EIO, "inter-process lock file changed during open")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |

## storage/path_safety.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [storage/path_safety.py:33](../../../src/image_downloader/storage/path_safety.py#L33)<br>`canonical_path` | `raise ConfigurationError(f"{label} must be an absolute path")` | 直伝播はC。CLI引数でARG、設定layerでVに包む経路あり | 設定とパスの検証。共有APIの防御条件も含む |
| [storage/path_safety.py:35](../../../src/image_downloader/storage/path_safety.py#L35)<br>`canonical_path` | `raise ConfigurationError(f"{label} must not contain relative path components: {path}")` | 直伝播はC。CLI引数でARG、設定layerでVに包む経路あり | 設定とパスの検証。共有APIの防御条件も含む |
| [storage/path_safety.py:44](../../../src/image_downloader/storage/path_safety.py#L44)<br>`canonical_path` | `raise ConfigurationError(f"could not inspect {label}: {path}") from exc` | 直伝播はC。CLI引数でARG、設定layerでVに包む経路あり | 設定とパスの検証。共有APIの防御条件も含む |
| [storage/path_safety.py:48](../../../src/image_downloader/storage/path_safety.py#L48)<br>`canonical_path` | `raise ConfigurationError(f"{label} must not contain a symbolic link or reparse point: {current}")` | 直伝播はC。CLI引数でARG、設定layerでVに包む経路あり | 設定とパスの検証。共有APIの防御条件も含む |
| [storage/path_safety.py:59](../../../src/image_downloader/storage/path_safety.py#L59)<br>`existing_regular_file` | `raise ConfigurationError(f"{label} not found: {path}") from None` | 直伝播はC。CLI引数でARG、設定layerでVに包む経路あり | 設定とパスの検証。共有APIの防御条件も含む |
| [storage/path_safety.py:62](../../../src/image_downloader/storage/path_safety.py#L62)<br>`existing_regular_file` | `raise ConfigurationError(f"could not inspect {label}: {path}") from exc` | 直伝播はC。CLI引数でARG、設定layerでVに包む経路あり | 設定とパスの検証。共有APIの防御条件も含む |
| [storage/path_safety.py:64](../../../src/image_downloader/storage/path_safety.py#L64)<br>`existing_regular_file` | `raise ConfigurationError(f"{label} must be a regular non-link file: {path}")` | 直伝播はC。CLI引数でARG、設定layerでVに包む経路あり | 設定とパスの検証。共有APIの防御条件も含む |
| [storage/path_safety.py:75](../../../src/image_downloader/storage/path_safety.py#L75)<br>`existing_directory` | `raise ConfigurationError(f"{label} not found: {path}") from None` | 直伝播はC。CLI引数でARG、設定layerでVに包む経路あり | 設定とパスの検証。共有APIの防御条件も含む |
| [storage/path_safety.py:78](../../../src/image_downloader/storage/path_safety.py#L78)<br>`existing_directory` | `raise ConfigurationError(f"could not inspect {label}: {path}") from exc` | 直伝播はC。CLI引数でARG、設定layerでVに包む経路あり | 設定とパスの検証。共有APIの防御条件も含む |
| [storage/path_safety.py:80](../../../src/image_downloader/storage/path_safety.py#L80)<br>`existing_directory` | `raise ConfigurationError(f"{label} must be a directory without links or reparse points: {path}")` | 直伝播はC。CLI引数でARG、設定layerでVに包む経路あり | 設定とパスの検証。共有APIの防御条件も含む |

## transport/auth.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [transport/auth.py:91](../../../src/image_downloader/transport/auth.py#L91)<br>`OperationAuthSession.__init__` | `raise AuthScopeError("endpoints.operation is reserved for the operation origin")` | auth_scope_error: request origin has no compatible authentication declaration | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/auth.py:131](../../../src/image_downloader/transport/auth.py#L131)<br>`OperationAuthSession.guard` | `raise AuthReentryError("authentication hooks must use AuthContext.requests, not context.requests/auth")` | auth_reentry_error: authentication hooks must use AuthContext.requests | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/auth.py:133](../../../src/image_downloader/transport/auth.py#L133)<br>`OperationAuthSession.guard` | `raise PluginError("authentication operation is closed")` | P: plugin operation failed | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/auth.py:137](../../../src/image_downloader/transport/auth.py#L137)<br>`OperationAuthSession.configure` | `raise PluginError(                 "auth_flow must return the new AuthFlow contract or None: initialize, synchronous apply, "                 "classify_response, verify, refresh(auth_context); remove is_auth_failure/allowed_origins"             )` | P: plugin operation failed | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/auth.py:143](../../../src/image_downloader/transport/auth.py#L143)<br>`OperationAuthSession.configure` | `raise AuthScopeError("endpoint declares session authentication but auth_flow returned None")` | auth_scope_error: request origin has no compatible authentication declaration | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/auth.py:156](../../../src/image_downloader/transport/auth.py#L156)<br>`OperationAuthSession.check_credentials` | `raise AuthReentryError("credentials are available only inside asynchronous authentication hooks")` | auth_reentry_error: authentication hooks must use AuthContext.requests | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/auth.py:161](../../../src/image_downloader/transport/auth.py#L161)<br>`OperationAuthSession.check_auth_request` | `raise AuthReentryError("initialize must not send requests; use login/refresh or verify")` | auth_reentry_error: authentication hooks must use AuthContext.requests | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/auth.py:189](../../../src/image_downloader/transport/auth.py#L189)<br>`OperationAuthSession.require_declared_origin` | `raise self.scope_error("author_origin_undeclared")` | 診断付きauth_scope_error: kindごとの安全な説明 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/auth.py:191](../../../src/image_downloader/transport/auth.py#L191)<br>`OperationAuthSession.require_declared_origin` | `raise self.scope_error("user_origin_denied")` | 診断付きauth_scope_error: kindごとの安全な説明 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/auth.py:197](../../../src/image_downloader/transport/auth.py#L197)<br>`OperationAuthSession.require_authenticated_origin` | `raise self.scope_error("author_origin_undeclared")` | 診断付きauth_scope_error: kindごとの安全な説明 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/auth.py:206](../../../src/image_downloader/transport/auth.py#L206)<br>`OperationAuthSession.resolve` | `raise AuthScopeError("REQUIRED request has no authentication flow")` | auth_scope_error: request origin has no compatible authentication declaration | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/auth.py:210](../../../src/image_downloader/transport/auth.py#L210)<br>`OperationAuthSession.resolve` | `raise self.scope_error("author_origin_undeclared")` | 診断付きauth_scope_error: kindごとの安全な説明 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/auth.py:213](../../../src/image_downloader/transport/auth.py#L213)<br>`OperationAuthSession.resolve` | `raise AuthScopeError("REQUIRED request targets an endpoint declared auth: none")` | auth_scope_error: request origin has no compatible authentication declaration | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/auth.py:216](../../../src/image_downloader/transport/auth.py#L216)<br>`OperationAuthSession.resolve` | `raise self.scope_error("user_origin_denied")` | 診断付きauth_scope_error: kindごとの安全な説明 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/auth.py:237](../../../src/image_downloader/transport/auth.py#L237)<br>`OperationAuthSession._ensure_ready` | `raise AuthScopeError("authentication verification requires an AuthFlow")` | auth_scope_error: request origin has no compatible authentication declaration | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/auth.py:242](../../../src/image_downloader/transport/auth.py#L242)<br>`OperationAuthSession._ensure_ready` | `raise self._failure` | 既存例外の再伝播または呼出し元依存。scopeと本文の主一覧を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/auth.py:258](../../../src/image_downloader/transport/auth.py#L258)<br>`OperationAuthSession.request_login` | `raise TypeError("login reason must be a string")` | 直接CLIへ伝播すればU。hook内はP、保管庫等のcatchで別変換もある | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/auth.py:262](../../../src/image_downloader/transport/auth.py#L262)<br>`OperationAuthSession.request_login` | `raise AuthScopeError("login requires an AuthFlow")` | auth_scope_error: request origin has no compatible authentication declaration | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/auth.py:268](../../../src/image_downloader/transport/auth.py#L268)<br>`OperationAuthSession.request_login` | `raise self._failure` | 既存例外の再伝播または呼出し元依存。scopeと本文の主一覧を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/auth.py:290](../../../src/image_downloader/transport/auth.py#L290)<br>`OperationAuthSession._renew` | `raise LoginDeniedError(LoginDeniedError.reason)` | login_denied: login or credential renewal is denied for this site | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/auth.py:333](../../../src/image_downloader/transport/auth.py#L333)<br>`OperationAuthSession._verify` | `raise AuthStateUnknownError("verify returned UNKNOWN; implement a verifier or adjust the site policy")` | auth_state_unknown: authentication state could not be verified | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/auth.py:372](../../../src/image_downloader/transport/auth.py#L372)<br>`OperationAuthSession.apply` | `raise AuthScopeError("AuthFlow.apply must not change the request origin or authentication mode")` | auth_scope_error: request origin has no compatible authentication declaration | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/auth.py:387](../../../src/image_downloader/transport/auth.py#L387)<br>`OperationAuthSession.invalidate` | `raise AuthScopeError("response has no authentication receipt for this operation")` | auth_scope_error: request origin has no compatible authentication declaration | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/auth.py:410](../../../src/image_downloader/transport/auth.py#L410)<br>`OperationAuthSession.response_failed` | `raise self._failure` | 既存例外の再伝播または呼出し元依存。scopeと本文の主一覧を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |

## transport/endpoint_rules.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [transport/endpoint_rules.py:46](../../../src/image_downloader/transport/endpoint_rules.py#L46)<br>`expand_connections` | `raise host_group_diagnostic(exc, reference_field="endpoints.<endpoint>.origin") from exc` | V: 診断付き。通常はmessage、JSONはdetailsも保持 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/endpoint_rules.py:48](../../../src/image_downloader/transport/endpoint_rules.py#L48)<br>`expand_connections` | `raise ConfigurationError(f"endpoints.{name}.origin: {exc}") from exc` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/endpoint_rules.py:53](../../../src/image_downloader/transport/endpoint_rules.py#L53)<br>`expand_connections` | `raise ConfigurationError("conflicting expanded endpoint authentication declarations") from exc` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |

## transport/gateway.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [transport/gateway.py:254](../../../src/image_downloader/transport/gateway.py#L254)<br>`RequestGateway._transport` | `raise HttpTransportError("HTTP transport failed after configured attempts") from exc` | http_transport_error: HTTP transport failed | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/gateway.py:259](../../../src/image_downloader/transport/gateway.py#L259)<br>`RequestGateway._transport` | `raise HttpTransportError("HTTP request failed") from last_error` | http_transport_error: HTTP transport failed | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/gateway.py:277](../../../src/image_downloader/transport/gateway.py#L277)<br>`RequestGateway._once` | `raise AuthScopeError("authentication redirect targets an undeclared endpoint")` | auth_scope_error: request origin has no compatible authentication declaration | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/gateway.py:282](../../../src/image_downloader/transport/gateway.py#L282)<br>`RequestGateway._once` | `raise RedirectPolicyError(                             "HTTP redirect limit exceeded",                             request_url=str(response.url),                             redirect_url=str(next_request.url),                             http_status=response.status_code,                         )` | redirect_policy_error: HTTP redirect violates the configured policy | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/gateway.py:359](../../../src/image_downloader/transport/gateway.py#L359)<br>`RequestGateway._checked_redirect` | `raise AuthScopeError("authenticated redirect cannot downgrade to HTTP")` | auth_scope_error: request origin has no compatible authentication declaration | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/gateway.py:361](../../../src/image_downloader/transport/gateway.py#L361)<br>`RequestGateway._checked_redirect` | `raise AuthScopeError("authenticated redirect is outside the configured origins")` | auth_scope_error: request origin has no compatible authentication declaration | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/gateway.py:368](../../../src/image_downloader/transport/gateway.py#L368)<br>`RequestGateway._checked_redirect` | `raise RedirectPolicyError("cross-origin redirect with a request body is not allowed")` | redirect_policy_error: HTTP redirect violates the configured policy | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/gateway.py:381](../../../src/image_downloader/transport/gateway.py#L381)<br>`RequestGateway._read_response` | `raise UnsupportedSiteFeatureError("server-sent events are not supported")` | unsupported_site_feature: site requires an unsupported feature | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/gateway.py:387](../../../src/image_downloader/transport/gateway.py#L387)<br>`RequestGateway._read_response` | `raise ResponseSizeLimitError(                         "HTTP response exceeds the configured byte limit",                         response_url=str(response.url),                         http_status=response.status_code,                         limit_bytes=limit,                     )` | response_size_limit_error: HTTP response exceeds the configured byte limit | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/gateway.py:399](../../../src/image_downloader/transport/gateway.py#L399)<br>`RequestGateway._read_response` | `raise ResponseSizeLimitError(                     "HTTP response exceeds the configured byte limit",                     response_url=str(response.url),                     http_status=response.status_code,                     limit_bytes=limit,                 )` | response_size_limit_error: HTTP response exceeds the configured byte limit | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/gateway.py:445](../../../src/image_downloader/transport/gateway.py#L445)<br>`RequestGateway._validate_protocol` | `raise UnsupportedSiteFeatureError("only absolute HTTP(S) requests are supported")` | unsupported_site_feature: site requires an unsupported feature | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/gateway.py:447](../../../src/image_downloader/transport/gateway.py#L447)<br>`RequestGateway._validate_protocol` | `raise UnsupportedSiteFeatureError("server-sent events are not supported")` | unsupported_site_feature: site requires an unsupported feature | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/gateway.py:478](../../../src/image_downloader/transport/gateway.py#L478)<br>`RequestGateway.close` | `raise next((error for error in failures if not isinstance(error, Exception)), failures[0])` | 既存例外の再伝播または呼出し元依存。scopeと本文の主一覧を参照 | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |

## transport/metadata.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [transport/metadata.py:45](../../../src/image_downloader/transport/metadata.py#L45)<br>`_request_origin` | `raise ConfigurationError("request URL must be absolute HTTP(S)")` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/metadata.py:51](../../../src/image_downloader/transport/metadata.py#L51)<br>`_request_origin` | `raise ConfigurationError("request URL contains an invalid port") from exc` | C: configuration is invalid。捕捉されるとD等もあり | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |

## transport/operation.py

| 発生元 | 内部の例外生成式 | 表示へ至る経路 | 適用範囲 |
| --- | --- | --- | --- |
| [transport/operation.py:113](../../../src/image_downloader/transport/operation.py#L113)<br>`OperationRequestGateway._track_request` | `raise AuthScopeError("authentication operation is closed")` | auth_scope_error: request origin has no compatible authentication declaration | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/operation.py:186](../../../src/image_downloader/transport/operation.py#L186)<br>`OperationRequestGateway._execute` | `raise AuthenticationError("authentication failed after configured refresh attempts")` | A: authentication failed | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/operation.py:191](../../../src/image_downloader/transport/operation.py#L191)<br>`OperationRequestGateway._execute` | `raise AuthenticationError(                             "authentication retry requires retry_non_idempotent=True for this method"                         )` | A: authentication failed | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/operation.py:203](../../../src/image_downloader/transport/operation.py#L203)<br>`OperationRequestGateway._execute` | `raise HttpStatusError(response.status, response_url=response.url)` | http_status_error: HTTP server returned an error response | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/operation.py:246](../../../src/image_downloader/transport/operation.py#L246)<br>`_UnavailableSecrets.get` | `raise SecretNotFoundError("no secret provider is bound to this operation")` | secret_not_found: required secret was not found | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |
| [transport/operation.py:259](../../../src/image_downloader/transport/operation.py#L259)<br>`_AuthenticationRequests.execute` | `raise AuthScopeError("authentication operation is closed")` | auth_scope_error: request origin has no compatible authentication declaration | 開始前に到達しうる共有経路。実際の捕捉位置に依存 |

