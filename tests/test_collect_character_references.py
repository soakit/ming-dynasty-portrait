from __future__ import annotations

import json
import tempfile
import unittest
import urllib.error
from email.message import Message
from io import BytesIO
from pathlib import Path

from PIL import Image

from scripts import collect_character_references as module


class RoleCatalogTests(unittest.TestCase):
    def test_load_role_catalog_merges_same_key_across_episode_bibles(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            early = root / "early.json"
            late = root / "late.json"
            early.write_text(
                json.dumps(
                    {
                        "roles": {
                            "chou_luan": {
                                "display_name": "仇鸾",
                                "first_episode": 609,
                                "aliases": ["仇总兵"],
                                "stages": {
                                    "prime": {"label": "专权", "age": "mid 40s"},
                                    "decline": {"label": "失势", "age": "around 50"},
                                },
                            }
                        }
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            late.write_text(
                json.dumps(
                    {
                        "roles": {
                            "chou_luan": {
                                "display_name": "仇鸾",
                                "first_episode": 615,
                                "aliases": ["仇大将军"],
                                "stages": {
                                    "prime": {"label": "壮年", "age": "mid 40s"}
                                },
                            }
                        }
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            roles = module.load_role_catalog([early, late])

        self.assertEqual(len(roles), 1)
        role = roles[0]
        self.assertEqual(role.key, "chou_luan")
        self.assertEqual(role.first_episode, 609)
        self.assertEqual(role.aliases, ("仇大将军", "仇总兵"))
        self.assertEqual(role.stages, ("decline", "prime"))


class WikimediaCandidateTests(unittest.TestCase):
    def test_choose_commons_candidate_prefers_statue_over_calligraphy_and_temple(self) -> None:
        candidates = [
            module.ReferenceCandidate(
                title="File:刘基 行书春兴八首诗卷.jpg",
                image_url="https://example.test/calligraphy.jpg",
                description_url="https://example.test/calligraphy",
                license_name="Public domain",
                width=2400,
                height=800,
                mime="image/jpeg",
                source_kind="commons-search",
            ),
            module.ReferenceCandidate(
                title="File:刘基塑像 - panoramio.jpg",
                image_url="https://example.test/statue.jpg",
                description_url="https://example.test/statue",
                license_name="CC BY 3.0",
                width=900,
                height=1200,
                mime="image/jpeg",
                source_kind="commons-search",
            ),
            module.ReferenceCandidate(
                title="File:刘基庙全景 - panoramio.jpg",
                image_url="https://example.test/temple.jpg",
                description_url="https://example.test/temple",
                license_name="CC BY 3.0",
                width=1600,
                height=900,
                mime="image/jpeg",
                source_kind="commons-search",
            ),
        ]

        chosen = module.choose_reference_candidate(
            display_name="刘基",
            aliases=("刘伯温",),
            candidates=candidates,
        )

        self.assertIsNotNone(chosen)
        assert chosen is not None
        self.assertEqual(chosen.title, "File:刘基塑像 - panoramio.jpg")

    def test_commons_host_in_source_url_does_not_reject_valid_portrait(self) -> None:
        candidate = module.ReferenceCandidate(
            title="File:Xu Da.jpg",
            image_url="https://upload.wikimedia.org/wikipedia/commons/x/xu-da.jpg",
            description_url="https://commons.wikimedia.org/wiki/File:Xu_Da.jpg",
            license_name="Public domain",
            width=1685,
            height=3016,
            mime="image/jpeg",
            source_kind="wikidata-p18",
        )

        chosen = module.choose_reference_candidate(
            display_name="徐达", aliases=("徐天德",), candidates=[candidate]
        )

        self.assertEqual(chosen, candidate)

    def test_oversized_reference_uses_scaled_thumbnail_first(self) -> None:
        candidate = module.ReferenceCandidate(
            title="File:Huge portrait.jpg",
            image_url="https://example.test/original.jpg",
            description_url="https://example.test/source",
            license_name="Public domain",
            width=30000,
            height=15000,
            mime="image/jpeg",
            source_kind="wikidata-p18",
            thumbnail_url="https://example.test/thumb.jpg",
        )

        self.assertEqual(
            module.candidate_download_urls(candidate),
            [
                "https://example.test/thumb.jpg",
                "https://example.test/original.jpg",
            ],
        )

    def test_parse_bing_results_keeps_fallback_source_metadata(self) -> None:
        html = (
            '<a class="iusc" m="{&quot;murl&quot;:&quot;https://example.test/'
            'liu-ji.jpg&quot;,&quot;turl&quot;:&quot;https://example.test/thumb.jpg'
            '&quot;,&quot;purl&quot;:&quot;https://example.test/article&quot;,'
            '&quot;t&quot;:&quot;刘基画像&quot;,&quot;desc&quot;:&quot;明代刘基像'
            '&quot;}"></a>'
        )

        results = module.parse_bing_image_results(html)

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].image_url, "https://example.test/liu-ji.jpg")
        self.assertEqual(results[0].description_url, "https://example.test/article")
        self.assertEqual(results[0].title, "刘基画像")
        self.assertEqual(results[0].source_kind, "bing-image-search")
        self.assertEqual(results[0].license_name, "Unknown; private reference only")

    def test_parse_baike_card_rejects_wrong_lemma_and_keeps_exact_character(self) -> None:
        value = {
            "key": "郭子兴",
            "title": "郭子兴",
            "desc": "亳州制节元帅、滁阳王",
            "abstract": "元末江淮地区红巾军领袖，明太祖朱元璋的岳父。",
            "image": "https://example.test/guo-zixing.jpg",
            "url": "https://baike.baidu.com/item/郭子兴",
        }

        matched = module.parse_baike_card(value, "郭子兴", ("滁阳王",))
        wrong = module.parse_baike_card(value, "孙德崖", ())

        self.assertIsNotNone(matched)
        assert matched is not None
        self.assertEqual(matched.image_url, "https://example.test/guo-zixing.jpg")
        self.assertEqual(matched.source_kind, "baidu-baike")
        self.assertIn("元末江淮", matched.description)
        self.assertIsNone(wrong)

    def test_parse_baike_card_keeps_historical_lemma_when_abstract_mentions_media(self) -> None:
        value = {
            "key": "张定边",
            "title": "张定边",
            "desc": "元末著名将领",
            "abstract": "其事迹也见于后世小说和影视改编。",
            "image": "https://example.test/zhang-dingbian.jpg",
            "url": "https://baike.baidu.com/item/张定边",
        }

        matched = module.parse_baike_card(value, "张定边", ())

        self.assertIsNotNone(matched)

    def test_parse_baike_card_rejects_modern_same_name_lemma(self) -> None:
        value = {
            "key": "王振",
            "title": "王真儿",
            "desc": "中国内地女演员",
            "abstract": "原名王振，毕业于南京财经大学。",
            "image": "https://example.test/actress.jpg",
            "url": "https://baike.baidu.com/item/王真儿",
        }

        matched = module.parse_baike_card(value, "王振", ())

        self.assertIsNone(matched)

    def test_parse_360_results_keeps_source_page_and_thumbnail(self) -> None:
        value = {
            "list": [
                {
                    "title": "元末猛将张定边画像",
                    "img": "https://example.test/original.jpg",
                    "thumb": "https://example.test/thumb.jpg",
                    "link": "https://example.test/article",
                    "width": "700",
                    "height": "978",
                }
            ]
        }

        results = module.parse_360_image_results(value)

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].image_url, "https://example.test/original.jpg")
        self.assertEqual(results[0].thumbnail_url, "https://example.test/thumb.jpg")
        self.assertEqual(results[0].description_url, "https://example.test/article")
        self.assertEqual(results[0].width, 700)
        self.assertEqual(results[0].height, 978)
        self.assertEqual(results[0].source_kind, "360-image-search")

    def test_context_filter_rejects_same_name_but_wrong_profession(self) -> None:
        role = module.RoleSpec(
            key="wang_zhen",
            display_name="王振",
            first_episode=258,
        )
        correct = module.ReferenceCandidate(
            title="明朝宦官王振画像",
            image_url="https://example.test/correct.jpg",
            description_url="https://example.test/correct",
            license_name="Unknown",
            width=500,
            height=700,
            mime="image/jpeg",
            source_kind="360-image-search",
        )
        wrong = module.ReferenceCandidate(
            title="王振 中国内地女演员",
            image_url="https://example.test/wrong.jpg",
            description_url="https://example.test/wrong",
            license_name="Unknown",
            width=500,
            height=700,
            mime="image/jpeg",
            source_kind="360-image-search",
        )

        self.assertTrue(
            module.candidate_matches_role_context(
                correct, role, aliases=role.aliases
            )
        )
        self.assertFalse(
            module.candidate_matches_role_context(
                wrong, role, aliases=role.aliases
            )
        )

    def test_context_ranking_prefers_relevant_article_over_handwritten_schoolwork(self) -> None:
        role = module.RoleSpec(
            key="xia_zheng",
            display_name="夏正",
            first_episode=634,
        )
        relevant = module.ReferenceCandidate(
            title="明朝抗倭名臣胡宗宪",
            image_url="https://example.test/relevant.jpg",
            description_url="https://example.test/relevant",
            license_name="Unknown",
            width=600,
            height=400,
            mime="image/jpeg",
            source_kind="360-image-search",
        )
        irrelevant = module.ReferenceCandidate(
            title="迎元旦手抄报",
            image_url="https://example.test/irrelevant.jpg",
            description_url="https://example.test/irrelevant",
            license_name="Unknown",
            width=600,
            height=400,
            mime="image/jpeg",
            source_kind="360-image-search",
        )

        self.assertGreater(
            module.candidate_context_score(relevant, role),
            module.candidate_context_score(irrelevant, role),
        )
        self.assertTrue(module.candidate_has_blocking_content(irrelevant))

    def test_reference_scoring_rejects_tv_drama_stills(self) -> None:
        candidate = module.ReferenceCandidate(
            title="《大明王朝1566》嘉靖帝剧照",
            image_url="https://example.test/still.jpg",
            description_url="https://example.test/still",
            license_name="Unknown",
            width=1280,
            height=720,
            mime="image/jpeg",
            source_kind="360-image-search",
        )

        self.assertIsNone(
            module.reference_candidate_score(
                candidate, display_name="嘉靖帝", aliases=("朱厚熜",)
            )
        )
        self.assertTrue(module.candidate_has_blocking_content(candidate))


class DownloadTests(unittest.TestCase):
    def test_normalize_request_url_percent_encodes_non_ascii_image_path(self) -> None:
        value = module.normalize_request_url(
            "https://example.test/明朝/仇鸾画像.jpg?x=1&name=仇鸾"
        )

        self.assertEqual(
            value,
            "https://example.test/%E6%98%8E%E6%9C%9D/"
            "%E4%BB%87%E9%B8%BE%E7%94%BB%E5%83%8F.jpg?"
            "x=1&name=%E4%BB%87%E9%B8%BE",
        )

    def test_retry_delay_honors_retry_after_header(self) -> None:
        headers = Message()
        headers["Retry-After"] = "17"
        error = urllib.error.HTTPError(
            "https://example.test/api", 429, "rate limited", headers, None
        )

        try:
            self.assertEqual(
                module.retry_delay_from_error(error, default=3.0), 17.0
            )
        finally:
            error.close()

    def test_download_reference_rejects_html_before_replacing_existing_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "role_reference.jpg"
            destination.write_bytes(b"\xff\xd8\xff\xe0existing-jpeg")

            with self.assertRaises(module.ReferenceCollectionError):
                module.write_reference_bytes(
                    destination,
                    b"<!doctype html><html>blocked</html>",
                    content_type="text/html",
                )

            self.assertEqual(
                destination.read_bytes(), b"\xff\xd8\xff\xe0existing-jpeg"
            )

    def test_write_reference_bytes_atomically_writes_valid_jpeg(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "role_reference.jpg"
            buffer = BytesIO()
            Image.new("RGB", (80, 120), (164, 48, 36)).save(
                buffer, format="JPEG"
            )
            payload = buffer.getvalue()

            result = module.write_reference_bytes(
                destination, payload, content_type="image/jpeg"
            )

            self.assertEqual(destination.read_bytes(), payload)
            self.assertEqual(result["bytes"], len(payload))
            self.assertEqual(len(result["sha256"]), 64)
            self.assertEqual(
                [path.name for path in Path(directory).iterdir()],
                ["role_reference.jpg"],
            )


if __name__ == "__main__":
    unittest.main()
