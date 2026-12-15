"""Download comic chapters and check the magazine lineup for updates."""
# 参照パスはimage-downloaderリポジトリのルート基準。
from __future__ import annotations

import re
from collections.abc import Mapping
from datetime import UTC, datetime
from urllib.parse import urldefrag, urljoin, urlsplit

from bs4 import BeautifulSoup

# devtools:imports:begin
from image_downloader import (
    AuthFlow,
    AuthMode,
    Chapter,
    DownloadManifest,
    ImageArtifact,
    ImageFetchRequest,
    ImageResource,
    PluginError,
    PluginExecutionContext,
    RequestResponse,
    RequestSpec,
    TransformContext,
    UpdateCandidate,
    UpdateSnapshot,
)

# devtools:imports:end

HOST_NAME = 'host.jp'
SITE_HOST = f'comic.{HOST_NAME}'
LINEUP_URL = f'https://{SITE_HOST}/lineup_magazine/'

class FlPlugin:
    # devtools:begin validate_config
    def validate_config(self, config: Mapping[str, object], app_settings: Mapping[str, object]) -> None:
        # 実装: 固有configの型・必須値を検証し、不正ならValueError。設定不要ならreturn None。
        # 注意: 同期・副作用なし。通信、資格情報取得、ファイル操作を行わない。
        # コンテキストは読取り専用。新しいDTOを返す。
        # 契約: docs/v3/reference/plugin-hooks.md
        # 順序・並行性: docs/v3/explanation/execution-lifecycle.md
        # サンプル: plugin-sources/resize-processor/resize_processor.py
        return None
    # devtools:end validate_config

    # devtools:begin matches
    def matches(self, url: str, config: Mapping[str, object], app_settings: Mapping[str, object]) -> bool:
        # 実装: URL・固有config・app_settingsで判定してboolを返す。判定に必要な不正設定にはFalse。
        # 注意: 同期・副作用なし。通信や認証、リソース確保を行わない。
        # コンテキストは読取り専用。新しいDTOを返す。
        # 契約: docs/v3/reference/plugin-hooks.md
        # 順序・並行性: docs/v3/explanation/execution-lifecycle.md
        # サンプル: plugin-sources/public-gallery/public_gallery.py
        return HOST_NAME in url
    # devtools:end matches

    async def get_readable_episode_url(self, url: str, context: PluginExecutionContext) -> list[str]:
        if re.search('magazine/(.+)/?.*', url):
            return await self._get_episode_urls(url, context)
        return [url] if '/manga/' in url else []

    async def _get_episode_urls(self, work_url: str, context: PluginExecutionContext) -> list[str]:
        response = await context.requests.execute(RequestSpec(work_url))
        soup = BeautifulSoup(response.body, 'html.parser')
        links = soup.select('.cb-story-desc ~ .cb-story-links .cb-story-links__item > a[href]')
        episode_urls = {}
        for link in links:
            href = link.get('href', '').strip()
            if not href:
                continue
            episode_url = urldefrag(urljoin(response.url, href)).url
            episode = urlsplit(episode_url)
            if episode.scheme not in {'http', 'https'} or episode.hostname != SITE_HOST:
                continue
            if episode.path.startswith('/manga/'):
                episode_urls[episode_url] = None
        return list(episode_urls)

    # devtools:begin check_updates
    async def check_updates(self, url: str, context: PluginExecutionContext) -> UpdateSnapshot:
        response = await context.requests.execute(RequestSpec(LINEUP_URL))
        soup = BeautifulSoup(response.body, 'html.parser')
        if soup.select_one('.lineup-magazine__list') is None:
            raise PluginError('Magazine lineup was not found.')

        work_urls = {}
        for link in soup.select('.lineup-magazine__list ul li a[href]'):
            href = link.get('href', '').strip()
            if not href or link.select_one('.lineup-magazine__list--label._end') is not None:
                continue
            work_url = urldefrag(urljoin(response.url, href)).url
            work = urlsplit(work_url)
            if work.scheme != 'https' or work.netloc != SITE_HOST:
                continue
            if re.fullmatch('/lineup_magazine/[^/]+/?', work.path):
                work_urls[work_url] = None

        episode_urls = {}
        for work_url in work_urls:
            episode_urls.update(dict.fromkeys(await self._get_episode_urls(work_url, context)))

        candidates = tuple(UpdateCandidate(url=episode_url) for episode_url in episode_urls)
        return UpdateSnapshot(source_url=url, candidates=candidates, checked_at=datetime.now(UTC))
    # devtools:end check_updates

    async def get_chapter_info(self,url: str, context: PluginExecutionContext):
        response = await context.requests.execute(RequestSpec(url))
        image_urls = []
        title = ''
        subtitle = ''
        soup = BeautifulSoup(response.body,'html.parser')
        image_elements = soup.select('.manga-content__image img')
        image_urls = [
            urljoin(f'https://comic.{HOST_NAME}', img['src']) for img in image_elements if img.get('src')
        ]
        expected_image_count = len(image_elements)
        if len(image_urls) != expected_image_count:
            raise PluginError(f'Expected {expected_image_count} image URLs, found {len(image_urls)}')
        if expected_image_count == 0:
            raise PluginError('No images detected. Expected at least one image.')
        title = soup.select('.manga-header__name > [class*=manga-header__name--]')[0].text
        subtitle = soup.select('.manga-header__title')[0].text
        return (title,subtitle,image_urls)

    # devtools:begin inspect
    async def inspect(self, url: str, context: PluginExecutionContext) -> DownloadManifest:
        # 実装: HTML/JSON解析、ページ分割、重複排除・上限・停止条件を実装し、有限で完全なDownloadManifestを返す。
        # 注意: 章number・画像indexを採番する。画像本体の取得・保存は本体へ任せる。部分結果で成功させない。
        # コンテキストは読取り専用。新しいDTOを返す。
        # 契約: docs/v3/reference/plugin-hooks.md
        # 順序・並行性: docs/v3/explanation/execution-lifecycle.md
        # サンプル: plugin-sources/cursor-api-gallery/cursor_api_gallery.py
        chapter_urls = await self.get_readable_episode_url(url,context)
        chapters = []
        title = ''
        for idx,chapter_url in enumerate(chapter_urls,1):
            title,subtitle,image_urls = await self.get_chapter_info(chapter_url,context)
            images = tuple(ImageResource(src, index=index) for index, src in enumerate(image_urls, 1))
            chapters.append(
                Chapter(number=idx, title=subtitle, subtitle=subtitle, images=images, page_url=chapter_url)
            )
        return DownloadManifest(title=title,chapters=tuple(chapters))
    # devtools:end inspect

    # devtools:begin create_image_request
    async def create_image_request(
        self, image: ImageResource, context: PluginExecutionContext
    ) -> RequestSpec | ImageFetchRequest:
        # 実装: locator/image_idから絶対HTTP(S)要求を組み立てる。短命URLはここで発行する。
        # 注意: 補助APIはcontext.requestsを使う。画像本体は取得せずRequestSpecまたはImageFetchRequestを返す。
        # コンテキストは読取り専用。新しいDTOを返す。
        # 契約: docs/v3/reference/plugin-hooks.md
        # 順序・並行性: docs/v3/explanation/execution-lifecycle.md
        # サンプル: plugin-sources/signed-cdn-gallery/signed_cdn_gallery.py
        return RequestSpec(image.url,referer=image.referer,auth=AuthMode.NONE)
    # devtools:end create_image_request

    # devtools:begin recover_image_request
    async def recover_image_request(
        self, image: ImageResource, failed: RequestSpec, response: RequestResponse, context: PluginExecutionContext
    ) -> RequestSpec | ImageFetchRequest | None:
        # 実装: 認証更新後も残るHTTPエラー時のURL再発行。利用しない場合はreturn None。最大一回。
        # 注意: transport障害時には呼ばれない。独自の無制限再試行をしない。bare RequestSpecは直前データを維持する。
        # コンテキストは読取り専用。新しいDTOを返す。
        # 契約: docs/v3/reference/plugin-hooks.md
        # 順序・並行性: docs/v3/explanation/execution-lifecycle.md
        # サンプル: examples/plugin-v3-feature-lab/short-lived-gallery/plugin.py
        return None
    # devtools:end recover_image_request

    # devtools:begin auth_flow
    def auth_flow(self, context: PluginExecutionContext) -> AuthFlow | None:
        # 実装: 独自AuthFlowを構築する。認証不要ならreturn None。scaffolds/auth_flow.pyも参照。
        # 注意: 秘密値をconfig/metadataへ保存しない。認証通信はAuthContext.requests、同期applyでは通信しない。
        # コンテキストは読取り専用。新しいDTOを返す。
        # 契約: docs/v3/reference/plugin-hooks.md
        # 順序・並行性: docs/v3/explanation/execution-lifecycle.md
        # サンプル: plugin-sources/oauth-media-api/oauth_media_api.py
        return None
    # devtools:end auth_flow

    # devtools:begin transform_image
    def transform_image(self, artifact: ImageArtifact, context: TransformContext) -> ImageArtifact:
        # 実装: サイト側の同期画像変換。変換不要ならreturn artifact。
        # 新しいImageArtifactのdata/content_type/extensionを整合させ、source_url/image_idを保持する。
        # 注意: 通信・資格情報取得・最終ファイル保存は禁止。同一インスタンスへのスレッド並行呼出しに対応する。
        # コンテキストは読取り専用。新しいDTOを返す。
        # 契約: docs/v3/reference/plugin-hooks.md
        # 順序・並行性: docs/v3/explanation/execution-lifecycle.md
        # サンプル: examples/plugin-v3-metadata-bridge/site-plugin/metadata_bridge_gallery.py
        return artifact
    # devtools:end transform_image
