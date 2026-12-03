""" Tests for repairing the auto-generated background SVG whose spaces were form-encoded as "+". """
# pylint: disable=protected-access
import os
import re
import unittest
from urllib.parse import quote, unquote

import ddt
import mock

from drag_and_drop_v2.default_data import AUTOZONE_COLS, _autozone_background
from drag_and_drop_v2.drag_and_drop_v2 import DragAndDropBlock

from ..utils import TestCaseMixin, make_block
from . import test_basics

PREFIX = "data:image/svg+xml,"
CLEAN_URI = _autozone_background()
CLEAN_SVG = unquote(CLEAN_URI[len(PREFIX):])
# Dev corruption: every %20 became "+" (raw), or "+" that was later re-quoted to %2B.
PLUS_URI = PREFIX + CLEAN_URI[len(PREFIX):].replace("%20", "+")
PERCENT_2B_URI = PREFIX + quote(CLEAN_SVG.replace(" ", "+"), safe="")

JS_TEMPLATE_COLS = 2


def _render_editor_autozone_svg():
    """
    Render the editor's autozone-tpl (templates/html/js_templates.html) with sample values, trimmed as the editor
    does. Unlike _autozone_background(), it spans several lines and indents its attributes.
    """
    path = os.path.join(
        os.path.dirname(__file__), "..", "..", "drag_and_drop_v2", "templates", "html", "js_templates.html"
    )
    with open(path, encoding="utf-8") as template_file:
        html = template_file.read()
    tpl = re.search(r'<script class="autozone-tpl" type="text/html">(.*?)</script>', html, re.DOTALL).group(1)
    zones = [{"x": 20, "y": 20, "width": 350, "height": 120}, {"x": 390, "y": 20, "width": 350, "height": 120}]

    def render(text, values):
        return re.sub(r"\{\{(\w+)\}\}", lambda match: str(values[match.group(1)]), text)

    tpl = re.sub(
        r"\{\{#each zones\}\}(.*?)\{\{/each\}\}",
        lambda match: "".join(render(match.group(1), zone) for zone in zones),
        tpl,
        flags=re.DOTALL,
    )
    return render(tpl, {
        "width": 760, "height": 160, "cols": JS_TEMPLATE_COLS, "rows": 1, "zone_width": 350, "zone_height": 120,
    }).strip()


JS_CLEAN_SVG = _render_editor_autozone_svg()
# The editor encodes the SVG with encodeURIComponent, which leaves -_.!~*'() unescaped.
JS_CLEAN_URI = PREFIX + quote(JS_CLEAN_SVG, safe="-_.!~*'()")
JS_PLUS_URI = PREFIX + JS_CLEAN_URI[len(PREFIX):].replace("%20", "+")
JS_PERCENT_2B_URI = PREFIX + quote(JS_CLEAN_SVG.replace(" ", "+"), safe="-_.!~*'()")


@ddt.ddt
class RepairPlusEncodedSvgTests(TestCaseMixin, unittest.TestCase):
    """ Tests for DragAndDropBlock._repair_plus_encoded_svg and target_img_expanded_url """

    def setUp(self):
        self.block = make_block()
        self.block.unmixed_class = mock.Mock()
        self.block.unmixed_class.__name__ = 'dummy_block'
        self.patch_workbench()

    def test_fixture_is_really_corrupted(self):
        """ Guard: the corrupted samples differ from the clean URI and match the dev sample shape. """
        assert PLUS_URI != CLEAN_URI
        assert PLUS_URI.startswith(PREFIX + "%3Csvg+xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22+width%3D%22")
        assert "data-producer%3D%22dndv2%22" in PLUS_URI
        body = PERCENT_2B_URI[len(PREFIX):]
        assert "%2B" in body and "+" not in body

    def test_editor_template_fixture_shape(self):
        """ Guard: the editor-template samples are multi-line, fully rendered and really corrupted. """
        assert JS_CLEAN_SVG.startswith("<svg\n")
        assert "{{" not in JS_CLEAN_SVG
        assert 'data-producer="dndv2"' in JS_CLEAN_SVG
        assert JS_CLEAN_SVG.count("stroke-dasharray") == 2
        clean_body = JS_CLEAN_URI[len(PREFIX):]
        assert "%0A" in clean_body and "%20" in clean_body and "+" not in clean_body
        assert "+" in JS_PLUS_URI[len(PREFIX):] and "%20" not in JS_PLUS_URI
        body = JS_PERCENT_2B_URI[len(PREFIX):]
        assert "%2B" in body and "+" not in body

    @ddt.data(
        (PLUS_URI, CLEAN_URI),
        (PERCENT_2B_URI, CLEAN_URI),
        (JS_PLUS_URI, JS_CLEAN_URI),
        (JS_PERCENT_2B_URI, JS_CLEAN_URI),
    )
    @ddt.unpack
    def test_repair_corrupted_uri(self, corrupted, clean):
        assert DragAndDropBlock._repair_plus_encoded_svg(corrupted) == clean

    @ddt.data(CLEAN_URI, JS_CLEAN_URI)
    def test_repair_clean_uri_unchanged(self, clean):
        assert DragAndDropBlock._repair_plus_encoded_svg(clean) == clean

    def test_repair_non_dndv2_svg_with_plus_unchanged(self):
        uri = PREFIX + quote('<svg xmlns="http://www.w3.org/2000/svg"><text>1+1</text></svg>', safe="")
        assert DragAndDropBlock._repair_plus_encoded_svg(uri) == uri

    @ddt.data(
        "/static/foo+bar.png",
        "http://example.com/a+b.png",
        "data:image/png;base64,iVBOR+w0KGgo=",
        "",
    )
    def test_repair_other_urls_unchanged(self, url):
        assert DragAndDropBlock._repair_plus_encoded_svg(url) == url

    @ddt.data(PLUS_URI, PERCENT_2B_URI)
    def test_target_img_expanded_url_repairs_stored_value(self, corrupted):
        self.block.data["targetImg"] = corrupted
        assert self.block.target_img_expanded_url == CLEAN_URI

    def test_target_img_expanded_url_clean_unchanged(self):
        self.block.data["targetImg"] = CLEAN_URI
        assert self.block.target_img_expanded_url == CLEAN_URI

    def test_target_img_expanded_url_static_url_unchanged(self):
        self.block.data["targetImg"] = "/static/foo+bar.png"
        assert self.block.target_img_expanded_url == "/course/test-course/assets/foo+bar.png"

    def test_target_img_expanded_url_http_url_unchanged(self):
        self.block.data["targetImg"] = "http://example.com/a+b.png"
        assert self.block.target_img_expanded_url == "http://example.com/a+b.png"

    def test_legacy_producer_format_is_converted_and_repaired(self):
        legacy_svg = '<svg xmlns="http://www.w3.org/2000/svg" width="680" height="140"><rect/></svg>'
        legacy_uri = (
            "data:image/svg+xml;producer=%22dndv2%22;cols=3;rows=1;zone_width=200;zone_height=100,"
            + quote(legacy_svg, safe="").replace("%20", "+")
        )
        self.block.data["targetImg"] = legacy_uri
        result = self.block.target_img_expanded_url
        svg = unquote(result[len(PREFIX):])
        assert result.startswith(PREFIX)
        assert svg.startswith('<svg data-producer="dndv2"')
        assert 'data-cols="3"' in svg
        assert "+" not in svg
        assert '<svg data-producer="dndv2" data-cols="3" data-rows="1" data-zone_width="200" ' \
               'data-zone_height="100" xmlns="http://www.w3.org/2000/svg" width="680" height="140">' in svg

    @ddt.data(PLUS_URI, PERCENT_2B_URI, JS_PLUS_URI, JS_PERCENT_2B_URI)
    def test_student_view_data_decodes_to_valid_svg(self, corrupted):
        self.block.data["targetImg"] = corrupted
        url = self.block.student_view_data()["target_img_expanded_url"]
        svg = unquote(url[len(PREFIX):])
        assert svg.startswith("<svg")
        assert "<svg+" not in svg
        assert "+" not in svg

    @ddt.data(
        (PLUS_URI, AUTOZONE_COLS),
        (PERCENT_2B_URI, AUTOZONE_COLS),
        (JS_PLUS_URI, JS_TEMPLATE_COLS),
        (JS_PERCENT_2B_URI, JS_TEMPLATE_COLS),
    )
    @ddt.unpack
    def test_learner_target_img_still_strips_dashed_rects_and_counts_cols(self, corrupted, expected_cols):
        self.block.data["targetImg"] = corrupted
        url, cols = self.block._learner_target_img()
        assert cols == expected_cols
        svg = unquote(url[len(PREFIX):])
        assert svg.startswith("<svg")
        assert "+" not in svg
        assert "stroke-dasharray" not in svg

    @ddt.data(
        (PLUS_URI, CLEAN_URI),
        (PERCENT_2B_URI, CLEAN_URI),
        (CLEAN_URI, CLEAN_URI),
        (JS_PLUS_URI, JS_CLEAN_URI),
        (JS_PERCENT_2B_URI, JS_CLEAN_URI),
        (JS_CLEAN_URI, JS_CLEAN_URI),
    )
    @ddt.unpack
    def test_studio_submit_stores_repaired_target_img(self, target_img, expected):
        """ A save sends back the stored background; the repaired one is stored. """
        body = test_basics.BasicTests._make_submission(
            lambda submission: submission["data"].update({"targetImg": target_img})
        )
        res = self.call_handler('studio_submit', body)
        assert res == {'result': 'success'}
        assert self.block.data["targetImg"] == expected

    @ddt.data("%20", "+", "%2B")
    def test_studio_submit_converts_and_repairs_legacy_format(self, space):
        """ A background saved in the legacy format is stored in the current format, repaired if corrupted. """
        legacy_svg = '<svg xmlns="http://www.w3.org/2000/svg" width="680" height="140"><rect/></svg>'
        legacy_uri = (
            "data:image/svg+xml;producer=%22dndv2%22;cols=3;rows=1;zone_width=200;zone_height=100,"
            + quote(legacy_svg, safe="").replace("%20", space)
        )
        body = test_basics.BasicTests._make_submission(
            lambda submission: submission["data"].update({"targetImg": legacy_uri})
        )
        assert self.call_handler('studio_submit', body) == {'result': 'success'}
        assert self.block.data["targetImg"] == PREFIX + quote(
            '<svg data-producer="dndv2" data-cols="3" data-rows="1" data-zone_width="200" data-zone_height="100" '
            'xmlns="http://www.w3.org/2000/svg" width="680" height="140"><rect/></svg>',
            safe="",
        )

    @ddt.data(
        "/static/foo+bar.png",
        PREFIX + quote('<svg xmlns="http://www.w3.org/2000/svg"><text>1+1</text></svg>', safe=""),
        "data:image/svg+xml;charset=utf-8,%3Csvg%3E%3Ctext%3E1+1%3C%2Ftext%3E%3C%2Fsvg%3E",
    )
    def test_studio_submit_keeps_other_target_img(self, target_img):
        """ A background not generated by Studio is stored as sent, even with a "+" in it. """
        body = test_basics.BasicTests._make_submission(
            lambda submission: submission["data"].update({"targetImg": target_img})
        )
        self.call_handler('studio_submit', body)
        assert self.block.data["targetImg"] == target_img
