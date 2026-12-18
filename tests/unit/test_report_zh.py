from report_zh import render_report


def test_report_does_not_claim_real_voices_passed():
    text = render_report(
        {
            "judgment": {"summary": "只基于合成音频。", "items": []},
            "case_count": 0,
            "cases": [],
            "groups": {},
            "example_midis": ["single-c4-pyin.mid"],
        }
    )
    assert "不能宣称真实人声已经验证通过" in text
    assert "Wike-CHI/music-agent" in text
    assert "没有被修改" in text
    assert "付费" in text
