"""Agent comment link dưới bài fanpage (core/assets/fbupload_agent.js, action "comment").

Nhãn lấy từ trang thật 12/12/2026: bài CHƯA có comment thì có sẵn ô "Comment as <Page>"; bài ĐÃ có
comment thì phải bấm nút "Comment on <Page>'s post, 1 comment" rồi comment mới tải.
"""
import os
import re

import pytest

from tests.conftest import GOC


@pytest.fixture(scope="module")
def js():
    with open(os.path.join(GOC, "core", "assets", "fbupload_agent.js"), encoding="utf-8") as f:
        return f.read()


def _mau(js, ten):
    return re.compile(re.search(rf"var {ten} = /(.+)/i;", js).group(1), re.I)


def test_nut_binh_luan_nhan_ca_nhan_co_duoi(js):
    mau = _mau(js, "NUT_CMT")
    for chu in ("Comment", "Comment on Beltway Brief's post, 1 comment", "Leave a comment",
                "Bình luận", "Viết bình luận", "Bình luận về bài viết của Beltway Brief"):
        assert mau.search(chu), chu
    for chu in ("Comments", "1 comment", "Commented", "Share Beltway Brief's post",
                "React with Like to Beltway Brief's post", "Actions for this post by Beltway Brief"):
        assert not mau.search(chu), chu


def test_doc_so_comment_tu_nhan_nut(js):
    than = js[js.index("function soCmtCmt("):js.index("function enterCmt(")]
    mau = re.compile(re.search(r"/(.+)/i\.exec", than).group(1), re.I)
    assert mau.search("Comment on Beltway Brief's post, 1 comment").group(1) == "1"
    assert mau.search("Bình luận về bài viết, 1.234 bình luận").group(1) == "1.234"
    assert not mau.search("Leave a comment")


def test_bai_da_co_comment_thi_xet_link_truoc_khi_go(js):
    """Bấm nút bình luận xong: phải xét link đã có (và đợi comment tải) TRƯỚC khi gõ -> không trùng."""
    than = js[js.index("function choCmtHien("):js.index("function goVao(")]
    assert than.index("daCoCmt(") < than.index("goVao(")
    assert "soCmtCmt(nut)" in than
    mo = js[js.index("function moO(bai)"):js.index("function choCmtHien(")]
    assert mo.index("daCoCmt(bai, cmd)") < mo.index("goVao(")
    assert "choCmtHien(" in mo


def test_tim_bai_doi_ca_link_lan_chu_cua_bai(js):
    """Chỉ link thì khớp nhầm bài cũ chung link: phải có link (khi caption có link) VÀ chữ đầu bài."""
    than = js[js.index("function khopChuCmt("):]
    than = than[:than.index("\n  }\n") + 4]
    assert "cmd.coLink" in than and "cmd.dau" in than
    assert than.index("cmd.coLink") < than.index("return coDauCmt(chu, [String(cmd.dau)])")
    tim = js[js.index("(function timBai()"):js.index("function moO(bai)")]
    assert "khopBaiCmt(" in tim
    bai = js[js.index("function khopBaiCmt("):js.index("function chayCmt(")]
    assert "khopChuCmt(" in bai and "hrefCoLinkCmt(" in bai


def test_trang_tai_lai_sau_khi_gui_thi_khong_go_lan_hai(js):
    than = js[js.index('cmd.action === "comment"'):]
    than = than[:than.index("chayCmt(")]
    assert "lvc_cmt" in than and "comment-done" in than


def test_chi_comment_tren_facebook_www(js):
    than = js[js.index("var binh_luan"):]
    than = than[:than.index(";")]
    assert 'cmd.action === "comment"' in than and r"(www|web)\.facebook\.com" in than


def test_caption_bi_cat_thi_bam_see_more_truoc_khi_cuon(js):
    """Reel trong trang Page chỉ hiện dòng link, chữ bài nằm sau "See more" (đo thật 12/12): phải mở ra
    rồi xét lại, không thì không bao giờ khớp dấu và bài không được comment."""
    mau = _mau(js, "XEM_THEM_CMT")
    for chu in ("See more", "Xem thêm"):
        assert mau.search(chu)
    for chu in ("See more comments", "See translation", "Comment"):
        assert not mau.search(chu)
    tim = js[js.index("(function timBai()"):js.index("function moO(bai)")]
    assert tim.index("khopBaiCmt(") < tim.index("moXemThemCmt(") < tim.index("lan >= toiDa")
    nut = js[js.index("function nutXemThemCmt("):js.index("function moXemThemCmt(")]
    assert "a !== bai" in nut            # bỏ nút "See more" của comment
    mo = js[js.index("function moXemThemCmt("):js.index("function khopBaiCmt(")]
    assert "data-lvc-xem" in mo           # mỗi bài chỉ bấm một lần


# ------------------------------------------------------------------ tag @followers (người dùng chốt 13/12)
def _ham(js, ten, sau):
    return js[js.index(f"function {ten}("):js.index(f"function {sau}(")]


def test_goi_y_tag_followers(js):
    """Chữ gợi ý đo thật 13/12: "@followers Some followers might receive..." đứng đầu, kèm các Page có
    "94K followers" -- không được nhầm sang Page đó."""
    mau = _mau(js, "TAG_FOLLOW")
    for chu in ("@followers Some followers might receive a notification", "@Followers", "@người theo dõi"):
        assert mau.search(chu), chu
    for chu in ("စာတို Page · 94K followers", "Beltway Brief · 12K followers", "Follow", "followers"):
        assert not mau.search(chu), chu
    gh = _mau(js, "TAG_GIOI_HAN")
    for chu in ("You've reached the limit", "Đã đạt giới hạn", "You can't use @followers right now"):
        assert gh.search(chu), chu
    assert not gh.search("@followers Some followers might receive a notification")


def test_tag_truoc_roi_moi_go_cau_cta(js):
    than = _ham(js, "goVao", "ganTag")
    assert than.index("if (cmd.thu && !cmd.tag)") < than.index("ganTag(win, doc, box")
    assert than.index("ganTag(win, doc, box") < than.index("function goChu(")
    # dấu cách sau tag do ganTag gõ thật -> goChu chỉ gõ câu CTA + link
    assert "cach[i](win, doc, box, muon)" in than


def test_co_tag_thi_go_dau_cach_that_de_ra_khoi_tag(js):
    """Chạy thật 13/12 (2 page): chọn được tag nhưng gõ CTA thì hỏng -- hàm gõ đặt con trỏ ở cuối text node
    cuối cùng = BÊN TRONG tag (segmented), Lexical không nhận chữ -> mất tag. Gõ dấu cách THẬT ngay sau Tab
    (con trỏ Lexical đang đứng sau tag) để có text node thường sau tag, kiểm có rồi mới báo xong."""
    tag = _ham(js, "ganTag", "goiYTag")
    sau = tag[tag.index("function kiemSauChon("):]
    assert sau.index('phimTip(win, " ", 32, "Space")') < sau.index("coTagRoiCach(") < sau.index("xong(true")
    cach = _ham(js, "coTagRoiCach", "phimTip")
    assert '=== "text"' in cach and "nutLexical(" in cach


def test_che_do_thu_co_tag_go_het_roi_xoa_khong_gui(js):
    """Chế độ thử có tag chạy trọn: tag, dấu cách, gõ CTA + link, báo trạng thái ô, XOÁ -- không Enter."""
    than = _ham(js, "goVao", "ganTag")
    go = than[than.index("function goChu("):than.index("function thuXong(")]
    assert go.index("if (cmd.thu)") < go.index("gui()")
    thu = than[than.index("function thuXong("):than.index("function gui(")]
    assert "xoaOSoan(" in thu and "comment-thu" in thu and "tomTatLexical(" in thu
    assert "enterCmt(" not in thu and "gui()" not in thu and "nutGuiCmt(" not in thu


def test_bi_gioi_han_thi_bo_tag_van_comment(js):
    tag = _ham(js, "ganTag", "goiYTag")
    assert "TAG_GIOI_HAN.test(" in tag
    bo = tag[tag.index("function boTag("):]
    assert "xoaOSoan(" in bo and "xong(false" in bo
    than = _ham(js, "goVao", "ganTag")
    cb = than[than.index("ganTag(win, doc, box"):than.index("function goChu(")]
    assert "boTagBao(" in cb and "goChu()" in cb          # bỏ tag rồi vẫn gõ CTA + link
    bao = than[than.index("function boTagBao("):than.index("if (cmd.tag)")]
    assert "coTag = false" in bao and "comment-tag-bo" in bao and "không tag" in bao


def test_gui_kem_tag_khong_duoc_thi_gui_lai_khong_tag(js):
    than = _ham(js, "goVao", "ganTag")
    gui = than[than.index("function gui("):]
    assert gui.index("if (coTag)") < gui.index("comment-failed")
    lai = gui[gui.index("if (coTag)"):gui.index("comment-failed")]
    assert "boTagBao(" in lai and "xoaOSoan(" in lai and "goChu" in lai


def test_bao_co_tag_khop_python(js):
    from core import fbbusiness
    assert fbbusiness.DAU_TAG in js


def test_chon_goi_y_bang_tab_that_khong_bao_gio_enter(js):
    """Đo thật 13/12: Facebook bỏ qua sự kiện giả khi chọn gợi ý (bấm DOM, Tab giả, Enter giả). Firefox 154
    không cho process script chuột tổng hợp; chuột native thì điều khiển chuột Windows thật -> cấm.
    Chọn bằng Tab THẬT (nsITextInputProcessor): Tab không bao giờ gửi comment, kể cả chế độ thử."""
    tag = _ham(js, "ganTag", "goiYTag")
    assert '"Enter"' not in tag and "bamVaoO(" not in tag and "sendNativeMouseEvent" not in js
    assert 'phimTip(win, "Tab", 9)' in tag and "comment-tag-chan-doan" in tag
    that = _ham(js, "phimTip", "chanDoanTag")
    assert "text-input-processor" in that and "beginInputTransactionForTests" in that and "ném" in that


def test_chi_bam_tab_khi_goi_y_dang_sang_la_followers(js):
    """Tab chọn gợi ý ĐANG SÁNG: sáng nhầm Page khác (vd "စာတို Page · 94K followers") thì sẽ tag nhầm Page."""
    tag = _ham(js, "ganTag", "goiYTag")
    chon = tag[tag.index("function chonGoiY("):tag.index("function kiemSauChon(")]
    assert chon.index("laGoiYTag(goiYSang(doc))") < chon.index('phimTip(win, "Tab", 9)')


def test_chon_khong_an_thi_go_lai_thu_them(js):
    """Gợi ý đang tải / Tab không ăn: xoá, gõ lại, thử thêm có giới hạn; đợi gợi ý ổn định rồi mới chọn."""
    tag = _ham(js, "ganTag", "goiYTag")
    chon = tag[tag.index("function chonGoiY("):tag.index("function daThanhTag(")]
    assert "thuLai(" in chon
    lai = tag[tag.index("function thuLai("):tag.index("function goTag(")]
    assert "lanThu <" in lai and "goTag(0)" in lai and "boTag(" in lai
    assert "setTimeout(chonGoiY" in tag


def test_xac_nhan_tag_bang_trang_thai_lexical(js):
    """Đo thật 13/12: chưa chọn là node `text '@followers'`; chọn được là node `actor '@followers'`
    (segmented, có entityType/id/uri). Class CSS của span thì đổi theo bản build -> không dựa vào."""
    tag = _ham(js, "daThanhTag", "phimTip")
    assert "nutLexical(" in tag and '!== "text"' in tag and "span[class]" not in tag
    doc = _ham(js, "nutLexical", "goiYTag")
    assert "__lexicalEditor" in doc and "getEditorState().toJSON()" in doc
    assert "DEBUG-" not in js


def test_go_khong_vao_gi_thi_thu_cach_sau_giu_tag(js):
    """Dò thật 13/12: textInput không vào ô có tag (ô vẫn '@followers '); xoá ô lúc đó là mất tag oan.
    Ô không đổi -> thử cách gõ sau, GIỮ tag; ô đã đổi thì mới xoá (tránh chữ đôi). Hết cách mà còn tag
    -> xoá, bỏ tag, gõ lại từ đầu không tag (vẫn comment)."""
    than = _ham(js, "goVao", "ganTag")
    go = than[than.index("function goChu("):than.index("function thuXong(")]
    assert "=== chuTruoc" in go
    loi = go[go.index("if (!daVao())"):]
    assert loi.index("=== chuTruoc") < loi.index("xoaOSoan(")
    het = go[go.index("if (i >= cach.length)"):go.index("comment-type-failed")]
    assert "if (coTag)" in het and "boTagBao(" in het and "i = 0" in het


def test_chi_go_space_that_khi_tieu_diem_o_o_soan(js):
    """Space THẬT rơi vào một NÚT đang có tiêu điểm là bấm nút đó -> chỉ gõ khi tiêu điểm ở ô soạn."""
    tag = _ham(js, "ganTag", "goiYTag")
    sau = tag[tag.index("function kiemSauChon("):]
    assert sau.index("isContentEditable") < sau.index('phimTip(win, " ", 32, "Space")')
