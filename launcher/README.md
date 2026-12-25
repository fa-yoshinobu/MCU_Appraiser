# Launcher

`MCU_Appraiser.exe` は同梱の Python で `app/app.py` を起動します。配布物の作成には、リポジトリのルートから [README](../README.md#配布用ビルド--build-a-release-package) のビルドコマンドを使用します。

The launcher starts `app/app.py` with the bundled Python. Build the package from the repository root using the command in the [README](../README.md#配布用ビルド--build-a-release-package).

```text
MCU_Appraiser/
  MCU_Appraiser.exe
  app/
  python/
  licenses/
  LICENSE
  THIRD-PARTY-NOTICES.md
```

## リリース準備 / Prepare a release

- `app/mcuid/version.py` と `launcher/launcher.rc` の製品版を `MAJOR.MINOR.PATCH` で揃えます。バージョン判断には、チップの読み取り結果、履歴の保存形式と CSV の互換性を用います。 / Match both product versions to `MAJOR.MINOR.PATCH`. Base version changes on compatibility of identification results, stored history, and CSV exports.
- [CHANGELOG](../CHANGELOG.md) の今回分を日付付きのバージョン節に移し、`.github/release-notes.md` の Changes を英語で更新します。 / Move the release entries into a dated version section and update Changes in the English release notes.
- `python .github/scripts/release_assets.py --release-tag v0.1.0` でタグの整合性を確認し、`artifacts/release/release-notes.md` も生成します。タグは対象バージョンに合わせて指定します。 / Pass the target tag to validate the version and generate the release notes.
- タグを push すると ZIP とチェックサムを公開し、公開された ZIP 内の EXE を検査します。VirusTotal 検査にはリポジトリの Actions シークレット `VT_API_KEY` を設定します。 / Pushing a version tag publishes the ZIP and checksum, then scans the executables in the published ZIP. Configure the `VT_API_KEY` repository Actions secret for scanning.
- 再検査は Actions の **Scan release with VirusTotal** で公開済みタグを指定します。 / To rescan, run **Scan release with VirusTotal** with the published tag.
